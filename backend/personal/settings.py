"""Settings shared by every entrypoint (HTTP API, MCP server, admin panel).

Every field is read from the environment (``deployment/.env`` in Docker).
"""

from datetime import timedelta
from pathlib import Path
from typing import Annotated

from pydantic import BeforeValidator, Field
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

BASE_DIR = Path(__file__).resolve().parent.parent

# Development only; production always sets ``SECRET_KEY`` and ``ADMIN_SECRET_KEY``
# (``deploy.sh`` checks).
INSECURE_DEV_SECRET_KEY = "insecure-dev-secret-key-fx3p4zlypep1i5lkulik9g8nfmp9sr"
INSECURE_DEV_ADMIN_SECRET_KEY = "insecure-dev-admin-session-key"


def _env_bool(value: object) -> object:
    """Only 1/true/yes/on mean true, anything else false."""
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return value


def _env_list(value: object) -> object:
    """A comma-separated list, blanks dropped."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


EnvBool = Annotated[bool, BeforeValidator(_env_bool)]
EnvList = Annotated[list[str], NoDecode, BeforeValidator(_env_list)]


class Settings(BaseSettings):
    # ``populate_by_name`` lets code (and tests) pass ``debug=True`` next to the env aliases.
    model_config = SettingsConfigDict(extra="ignore", populate_by_name=True)

    secret_key: str = Field(default=INSECURE_DEV_SECRET_KEY, validation_alias="SECRET_KEY")
    #: Signs the admin panel's session cookie; separate from the JWT key.
    admin_secret_key: str = Field(
        default=INSECURE_DEV_ADMIN_SECRET_KEY, validation_alias="ADMIN_SECRET_KEY"
    )
    debug: EnvBool = Field(default=False, validation_alias="DEBUG")
    #: The deployed commit, baked into the image (``deploy.sh`` passes the git SHA);
    #: Grafana shows it so a stale deploy is visible at a glance.
    app_version: str = Field(default="dev", validation_alias="APP_VERSION")
    allowed_hosts: EnvList = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"],
        validation_alias="ALLOWED_HOSTS",
    )

    postgres_host: str | None = Field(default=None, validation_alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, validation_alias="POSTGRES_PORT")
    postgres_db: str = Field(default="djangopersonal_db", validation_alias="POSTGRES_DB")
    postgres_user: str = Field(default="app_user", validation_alias="POSTGRES_USER")
    postgres_password: str = Field(default="supersecret", validation_alias="POSTGRES_PASSWORD")
    sqlite_path: Path = Field(default=BASE_DIR / "db.sqlite3", validation_alias="SQLITE_PATH")

    #: Shared state such as the login rate limits (``redis://host:6379/0``).
    #: Unset, each process counts in its own memory.
    redis_url: str | None = Field(default=None, validation_alias="REDIS_URL")

    # How long a pooled Postgres connection is reused.
    db_connection_max_age_seconds: int = 60

    #: OTLP/HTTP collector base URL (Alloy, e.g. ``http://alloy:4318``). Unset
    #: means tracing is off: local dev and the test suite export nothing.
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None, validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT"
    )

    #: Temporal frontend (``host:port``) for the event relay and the delivery
    #: worker. Unset means off: Domain events are still recorded and simply
    #: wait in the event log, so local development and the tests need no
    #: Temporal server.
    temporal_address: str | None = Field(default=None, validation_alias="TEMPORAL_ADDRESS")
    temporal_namespace: str = Field(default="default", validation_alias="TEMPORAL_NAMESPACE")
    temporal_task_queue: str = Field(default="webhooks", validation_alias="TEMPORAL_TASK_QUEUE")

    ollama_url: str = Field(default="http://localhost:11434", validation_alias="OLLAMA_URL")
    embedding_model: str = Field(
        default="embeddinggemma-2:270m", validation_alias="EMBEDDING_MODEL"
    )
    #: Chunks scoring below this are not shown to the answer model. Depends on the
    #: embedding model: 0.65 was measured for ``embeddinggemma-2:270m`` on the seeded Notatki.
    notes_min_score: float = Field(default=0.65, validation_alias="NOTES_MIN_SCORE")

    #: Any OpenAI-compatible chat completions API: Ollama's ``/v1`` or a hosted provider.
    llm_base_url: str = Field(default="http://localhost:11434/v1", validation_alias="LLM_BASE_URL")
    #: Unset, questions about Notatki fail with 503: there is no model to write the answer.
    llm_model: str | None = Field(default=None, validation_alias="LLM_MODEL")
    llm_api_key: str | None = Field(default=None, validation_alias="LLM_API_KEY")
    #: A local model on a CPU can take minutes to answer.
    llm_timeout_seconds: float = Field(default=300.0, validation_alias="LLM_TIMEOUT_SECONDS")

    access_token_lifetime: timedelta = timedelta(minutes=15)
    refresh_token_lifetime: timedelta = timedelta(days=14)

    @property
    def uses_postgres(self) -> bool:
        return bool(self.postgres_host)

    @property
    def database_url(self) -> URL:
        """Postgres when ``POSTGRES_HOST`` is set, the local SQLite file otherwise."""
        if self.postgres_host:
            return URL.create(
                "postgresql+psycopg",
                username=self.postgres_user,
                password=self.postgres_password,
                host=self.postgres_host,
                port=self.postgres_port,
                database=self.postgres_db,
            )
        return URL.create("sqlite+pysqlite", database=str(self.sqlite_path))

    @property
    def trusted_hosts(self) -> list[str]:
        """``allowed_hosts`` in Starlette's syntax.

        A leading-dot entry (``.example.com``) means the domain and every
        subdomain; Starlette spells that as two entries.
        """
        hosts: list[str] = []
        for host in self.allowed_hosts:
            if host.startswith("."):
                hosts.extend([host[1:], f"*{host}"])
            else:
                hosts.append(host)
        return hosts
