from time import time
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.auth_schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenResponse, UserResponse
from backend.database import get_session
from backend.models import AuthSession, Role, User
from backend.security import (
    REFRESH_LIFETIME,
    TokenClaims,
    decode_token,
    dummy_password_hash,
    invalid_token,
    issue_tokens,
    password_hasher,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)
DatabaseSession = Annotated[Session, Depends(get_session)]


def jwt_secret(request: Request) -> str:
    secret = request.app.state.settings.jwt_secret.get_secret_value()
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication unavailable")
    return secret


JwtSecret = Annotated[str, Depends(jwt_secret)]


def find_session(
    db: Session, claims: TokenClaims, *, for_update: bool = False
) -> tuple[AuthSession, User]:
    statement = (
        select(AuthSession, User)
        .join(User, User.id == AuthSession.user_id)
        .where(AuthSession.id == claims.session_id)
    )
    if for_update:
        statement = statement.with_for_update(of=AuthSession)
    result = db.execute(statement).one_or_none()
    if result is None:
        raise invalid_token()
    auth_session, user = result
    if (
        auth_session.user_id != claims.user_id
        or auth_session.revoked
        or auth_session.expires_at <= int(time())
        or not user.is_active
    ):
        raise invalid_token()
    return auth_session, user


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    secret: JwtSecret,
    db: DatabaseSession,
) -> User:
    if credentials is None:
        raise invalid_token()
    claims = decode_token(credentials.credentials, "access", secret)
    _, user = find_session(db, claims)
    return user


def require_roles(*roles: Role):
    def authorize(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user

    return authorize


def revoke_user_sessions(db: Session, user: User) -> None:
    db.execute(update(AuthSession).where(AuthSession.user_id == user.id).values(revoked=True))


@router.post("/register", status_code=201, response_model=UserResponse)
def register(body: RegisterRequest, db: DatabaseSession) -> User:
    email = body.email.lower()
    user = User(
        full_name=body.full_name,
        email=email,
        hashed_password=password_hasher.hash(body.password.get_secret_value()),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise HTTPException(status_code=409, detail="Email already registered") from None
        raise
    db.refresh(user)
    return user


@router.post("/login")
def login(
    body: LoginRequest, request: Request, response: Response, secret: JwtSecret, db: DatabaseSession
) -> TokenResponse:
    request.app.state.login_limiter.check(request.client.host if request.client else "unknown")
    user = db.scalar(select(User).where(User.email == body.email.lower()).with_for_update())
    password = body.password.get_secret_value()
    valid = verify_password(password, user.hashed_password if user else dummy_password_hash())
    if user is None or not valid or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if password_hasher.check_needs_rehash(user.hashed_password):
        user.hashed_password = password_hasher.hash(password)
    auth_session = AuthSession(user_id=user.id, expires_at=int(time()) + REFRESH_LIFETIME)
    db.add(auth_session)
    db.flush()
    tokens = issue_tokens(auth_session, secret)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return tokens


@router.post("/refresh")
def refresh(
    body: RefreshRequest, response: Response, secret: JwtSecret, db: DatabaseSession
) -> TokenResponse:
    claims = decode_token(body.refresh_token.get_secret_value(), "refresh", secret)
    auth_session, _ = find_session(db, claims, for_update=True)
    if auth_session.refresh_id != claims.token_id:
        auth_session.revoked = True
        db.commit()
        raise invalid_token()

    auth_session.refresh_id = uuid4()
    tokens = issue_tokens(auth_session, secret)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return tokens


@router.post("/logout", status_code=204)
def logout(body: RefreshRequest, secret: JwtSecret, db: DatabaseSession) -> Response:
    claims = decode_token(body.refresh_token.get_secret_value(), "refresh", secret)
    auth_session, _ = find_session(db, claims, for_update=True)
    is_current = auth_session.refresh_id == claims.token_id
    auth_session.revoked = True
    db.commit()
    if not is_current:
        raise invalid_token()
    return Response(status_code=204)


@router.get("/me", response_model=UserResponse)
def me(user: Annotated[User, Depends(current_user)]) -> User:
    return user
