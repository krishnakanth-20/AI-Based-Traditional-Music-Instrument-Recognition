from functools import lru_cache
from secrets import token_urlsafe
from threading import Lock
from time import monotonic, time
from typing import NamedTuple
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException

from backend.auth_schemas import TokenResponse
from backend.models import AuthSession

ACCESS_LIFETIME = 15 * 60
REFRESH_LIFETIME = 7 * 24 * 60 * 60
TOKEN_ISSUER = "music-instrument-api"
TOKEN_AUDIENCE = "music-instrument-client"
password_hasher = PasswordHasher()


@lru_cache(maxsize=1)
def dummy_password_hash() -> str:
    return password_hasher.hash(token_urlsafe(32))


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return password_hasher.verify(hashed_password, password)
    except (VerificationError, InvalidHashError):
        return False


def invalid_token() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )


class TokenClaims(NamedTuple):
    user_id: UUID
    session_id: UUID
    token_id: UUID


def decode_token(token: str, token_type: str, secret: str) -> TokenClaims:
    try:
        if len(token) > 4096:
            raise ValueError
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            audience=TOKEN_AUDIENCE,
            options={"require": ["sub", "sid", "jti", "iat", "exp", "type"]},
        )
        if claims["type"] != token_type:
            raise ValueError
        return TokenClaims(UUID(claims["sub"]), UUID(claims["sid"]), UUID(claims["jti"]))
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        raise invalid_token() from None


def issue_tokens(auth_session: AuthSession, secret: str) -> TokenResponse:
    now = int(time())

    def encode(token_type: str, token_id: UUID, expires_at: int) -> str:
        return jwt.encode(
            {
                "iss": TOKEN_ISSUER,
                "aud": TOKEN_AUDIENCE,
                "sub": str(auth_session.user_id),
                "sid": str(auth_session.id),
                "jti": str(token_id),
                "iat": now,
                "exp": expires_at,
                "type": token_type,
            },
            secret,
            algorithm="HS256",
        )

    return TokenResponse(
        access_token=encode("access", uuid4(), min(now + ACCESS_LIFETIME, auth_session.expires_at)),
        refresh_token=encode("refresh", auth_session.refresh_id, auth_session.expires_at),
    )


class RequestRateLimiter:
    window = 60
    limit = 5
    max_clients = 10_000

    def __init__(self, message: str = "Too many requests", *, limit: int | None = None, window: int | None = None) -> None:
        self.message = message
        if limit is not None:
            self.limit = limit
        if window is not None:
            self.window = window
        self.lock = Lock()
        self.reset_at = 0.0
        self.attempts: dict[str, int] = {}

    def check(self, *clients: str) -> None:
        with self.lock:
            now = monotonic()
            if now >= self.reset_at:
                self.reset_at = now + self.window
                self.attempts.clear()

            new_clients = set(clients).difference(self.attempts)
            if any(self.attempts.get(client, 0) >= self.limit for client in clients) or (
                len(self.attempts) + len(new_clients) > self.max_clients
            ):
                raise HTTPException(
                    status_code=429,
                    detail=self.message,
                    headers={"Retry-After": str(max(1, int(self.reset_at - now) + 1))},
                )
            for client in clients:
                self.attempts[client] = self.attempts.get(client, 0) + 1
