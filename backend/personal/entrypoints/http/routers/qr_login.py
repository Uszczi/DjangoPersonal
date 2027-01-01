"""Signing a browser in by QR code: the browser starts and polls, the app approves."""

from fastapi import APIRouter, Response, status

from personal.core.accounts import handlers
from personal.core.accounts.contracts import (
    QrLoginCode,
    QrLoginDetails,
    QrLoginPoll,
    QrLoginStarted,
    QrLoginStatus,
)
from personal.entrypoints.http.deps import (
    ClientAddress,
    CurrentUser,
    QrLoginRepositoryDep,
    RateLimiterDep,
    TokenServiceDep,
    UserAgent,
    UserRepositoryDep,
)

router = APIRouter(tags=["personal"])


@router.post(
    "/auth/qr/",
    status_code=status.HTTP_201_CREATED,
    operation_id="auth_qr_create",
)
def start(
    qr_logins: QrLoginRepositoryDep,
    limiter: RateLimiterDep,
    client: ClientAddress,
    user_agent: UserAgent,
) -> QrLoginStarted:
    handler = handlers.StartQrLogin(qr_logins, limiter, client=client, user_agent=user_agent)
    return handler.execute()


@router.post("/auth/qr/poll/", operation_id="auth_qr_poll")
def poll(
    payload: QrLoginPoll,
    qr_logins: QrLoginRepositoryDep,
    users: UserRepositoryDep,
    tokens: TokenServiceDep,
) -> QrLoginStatus:
    return handlers.PollQrLogin(qr_logins, users, tokens).execute(payload)


@router.post("/auth/qr/describe/", operation_id="auth_qr_describe")
def describe(
    payload: QrLoginCode, user: CurrentUser, qr_logins: QrLoginRepositoryDep
) -> QrLoginDetails:
    return handlers.DescribeQrLogin(qr_logins).execute(payload)


@router.post(
    "/auth/qr/approve/",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    operation_id="auth_qr_approve",
)
def approve(payload: QrLoginCode, user: CurrentUser, qr_logins: QrLoginRepositoryDep) -> None:
    handlers.ApproveQrLogin(qr_logins).execute(user, payload)
