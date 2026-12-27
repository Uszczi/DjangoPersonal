import math
from dataclasses import dataclass

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Float, bindparam, delete, select
from sqlalchemy.orm import Session

from personal.infra.models import NoteChunk as NoteChunkModel
from personal.infra.models import User, Whiteboard


@dataclass(frozen=True)
class ScoredChunk:
    chunk: NoteChunkModel
    #: Cosine similarity with the query vector, in [-1, 1].
    score: float


class NoteChunkRepository:
    """Every database access answering questions about Notatki needs.

    :meth:`search` ranks in the database (pgvector), so only the ``k`` best chunks leave it.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for(self, whiteboard: Whiteboard, *, user: User) -> list[NoteChunkModel]:
        """The Notatka's chunks, in order."""
        query = (
            select(NoteChunkModel)
            .where(
                NoteChunkModel.whiteboard_id == whiteboard.id,
                NoteChunkModel.user_id == user.id,
            )
            .order_by(NoteChunkModel.position)
        )
        return list(self.session.scalars(query))

    def hashes_for(self, whiteboard: Whiteboard, *, user: User, model: str) -> list[str]:
        """The ``content_hash`` of the Notatka's chunks embedded by ``model``, in order.

        Only the hashes, not the vectors: enough to tell that a Notatka is up to date, which
        is checked for every Notatka before every question.
        """
        query = (
            select(NoteChunkModel.content_hash)
            .where(
                NoteChunkModel.whiteboard_id == whiteboard.id,
                NoteChunkModel.user_id == user.id,
                NoteChunkModel.embedding_model == model,
            )
            .order_by(NoteChunkModel.position)
        )
        return list(self.session.scalars(query))

    def replace(self, whiteboard: Whiteboard, chunks: list[NoteChunkModel]) -> None:
        """Make ``chunks`` the Notatka's only chunks, numbered in the given order."""
        self.session.execute(
            delete(NoteChunkModel).where(NoteChunkModel.whiteboard_id == whiteboard.id)
        )
        for position, chunk in enumerate(chunks):
            chunk.user_id = whiteboard.user_id
            chunk.whiteboard_id = whiteboard.id
            chunk.position = position
            self.session.add(chunk)
        self.session.flush()

    def search(self, *, user: User, vector: list[float], model: str, k: int) -> list[ScoredChunk]:
        """The ``k`` chunks of ``user`` embedded by ``model`` closest to ``vector``, best first.

        A zero vector has no direction, so it is close to nothing.
        """
        if not any(vector):
            return []
        # ``<=>`` is the cosine distance, 1 - cosine; NaN for a zero chunk vector, which
        # sorts last. Filtering by model first matters: vectors of different dimensions
        # make the operator fail.
        query = bindparam("query", vector, type_=VECTOR())
        distance = NoteChunkModel.embedding.op("<=>", return_type=Float)(query)
        rows = self.session.execute(
            select(NoteChunkModel, distance)
            .where(NoteChunkModel.user_id == user.id, NoteChunkModel.embedding_model == model)
            .order_by(distance, NoteChunkModel.id)
            .limit(k)
        )
        return [
            ScoredChunk(chunk=chunk, score=0.0 if math.isnan(d) else 1.0 - d) for chunk, d in rows
        ]
