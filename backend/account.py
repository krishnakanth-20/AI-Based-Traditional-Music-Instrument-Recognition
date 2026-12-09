from hashlib import sha256
import logging
from secrets import token_urlsafe
import smtplib
from time import time
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from backend.auth import DatabaseSession, revoke_user_sessions
from backend.config import Settings
from backend.mail import send_account_email
from backend.models import AccountToken, User
from backend.security import password_hasher

router = APIRouter(prefix="/api/auth", tags=["account recovery"])
logger = logging.getLogger(__name__)
Purpose = Literal["verify", "reset"]
TOKEN_MAIL = {"verify": ("Verify your email", 30), "reset": ("Reset your password", 15)}
REQUEST_ACCEPTED = {"message": "If the account is eligible, an email will be sent."}


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=254)


class CodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr = Field(min_length=1, max_length=128)


class PasswordReset(CodeRequest):
    new_password: SecretStr = Field(min_length=12, max_length=128)


def token_digest(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def deliver_code(
    factory: sessionmaker[Session], settings: Settings, email: str, purpose: Purpose
) -> None:
    subject, minutes = TOKEN_MAIL[purpose]
    token = token_urlsafe(32)
    try:
        with factory() as db:
            user = db.scalar(select(User).where(User.email == email).with_for_update())
            if user is None or not user.is_active or (purpose == "verify" and user.is_verified):
                return
            account_token = db.get(AccountToken, (user.id, purpose))
            if account_token is None:
                account_token = AccountToken(user_id=user.id, purpose=purpose)
                db.add(account_token)
            account_token.digest = token_digest(token)
            account_token.expires_at = int(time()) + minutes * 60
            db.commit()
        send_account_email(settings, email, subject, token, minutes)
    except (SQLAlchemyError, OSError, smtplib.SMTPException, ValueError):
        logger.warning("Account email could not be delivered.")


def limit_code_request(request: Request, purpose: Purpose, email: str | None = None) -> None:
    client = request.client.host if request.client else "unknown"
    limiter = request.app.state.account_limiter
    action = "request" if email is not None else "consume"
    limiter.check(f"{purpose}:{action}:ip:{client}")
    if email is not None:
        limiter.check(f"{purpose}:request:email:{token_digest(email)}")


def request_code(body: EmailRequest, request: Request, tasks: BackgroundTasks, purpose: Purpose):
    email = body.email.lower()
    limit_code_request(request, purpose, email)
    settings = request.app.state.settings
    factory = request.app.state.session_factory
    if settings.mail_mode != "disabled" and factory is not None:
        tasks.add_task(deliver_code, factory, settings, email, purpose)
    return REQUEST_ACCEPTED


@router.post("/request-verification", status_code=202)
def request_verification(body: EmailRequest, request: Request, tasks: BackgroundTasks) -> dict[str, str]:
    return request_code(body, request, tasks, "verify")


@router.post("/forgot-password", status_code=202)
def forgot_password(body: EmailRequest, request: Request, tasks: BackgroundTasks) -> dict[str, str]:
    return request_code(body, request, tasks, "reset")


def consume_code(db: Session, body: CodeRequest, purpose: Purpose) -> User:
    digest = token_digest(body.token.get_secret_value())
    user_id = db.scalar(select(AccountToken.user_id).where(
        AccountToken.digest == digest, AccountToken.purpose == purpose
    ))
    if user_id is not None:
        user = db.get(User, user_id, with_for_update=True, populate_existing=True)
        account_token = db.get(AccountToken, (user_id, purpose))
        if (
            user is not None and user.is_active and account_token is not None
            and account_token.digest == digest and account_token.expires_at > int(time())
        ):
            db.delete(account_token)
            return user
    raise HTTPException(status_code=400, detail="Invalid or expired code")


@router.post("/verify-email", status_code=204)
def verify_email(body: CodeRequest, request: Request, db: DatabaseSession) -> Response:
    limit_code_request(request, "verify")
    user = consume_code(db, body, "verify")
    user.is_verified = True
    db.commit()
    return Response(status_code=204)


@router.post("/reset-password", status_code=204)
def reset_password(body: PasswordReset, request: Request, db: DatabaseSession) -> Response:
    limit_code_request(request, "reset")
    user = consume_code(db, body, "reset")
    user.hashed_password = password_hasher.hash(body.new_password.get_secret_value())
    revoke_user_sessions(db, user)
    db.execute(delete(AccountToken).where(AccountToken.user_id == user.id))
    db.commit()
    return Response(status_code=204)
