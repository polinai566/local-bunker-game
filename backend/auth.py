import os
import secrets
import time

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


SESSION_TTL_SECONDS = 12 * 60 * 60

_active_sessions: dict[str, float] = {}

bearer_scheme = HTTPBearer(auto_error=False)


def get_admin_password() -> str:
    password = os.getenv("ADMIN_PASSWORD")

    if not password:
        raise RuntimeError("ADMIN_PASSWORD is not configured")

    return password


def create_admin_session(password: str) -> str:
    expected_password = get_admin_password()

    if not secrets.compare_digest(password, expected_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный пароль",
        )

    now = time.monotonic()

    expired_tokens = [
        token
        for token, expires_at in _active_sessions.items()
        if expires_at <= now
    ]

    for token in expired_tokens:
        del _active_sessions[token]

    token = secrets.token_urlsafe(32)
    _active_sessions[token] = now + SESSION_TTL_SECONDS

    return token


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация администратора",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    expires_at = _active_sessions.get(token)

    if expires_at is None or expires_at <= time.monotonic():
        _active_sessions.pop(token, None)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Сессия истекла или недействительна",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return token


def revoke_admin_session(token: str) -> None:
    _active_sessions.pop(token, None)
