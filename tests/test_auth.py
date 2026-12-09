import os
from secrets import token_urlsafe
from time import time
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
import httpx
import jwt
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.auth_schemas import RegisterRequest
from backend.config import Settings
from backend.create_admin import bootstrap_admin
from backend.database import Base, create_database_engine
from backend.main import create_app
from backend.models import AccountToken, User

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def database_sessions():
    if os.getenv("AUTH_TEST_POSTGRES") == "1":
        engine = create_database_engine(Settings())
        assert engine is not None, "Configure PostgreSQL in .env for integration tests"
        try:
            with engine.connect() as connection:
                transaction = connection.begin()
                try:
                    schema = f"auth_test_{uuid4().hex}"
                    connection.execute(text(f"CREATE SCHEMA {schema}"))
                    connection.execute(text(f"SET LOCAL search_path TO {schema}"))
                    scripts = ScriptDirectory.from_config(Config("alembic.ini"))
                    with Operations.context(MigrationContext.configure(connection)):
                        for revision in reversed(list(scripts.walk_revisions())):
                            revision.module.upgrade()
                    yield sessionmaker(bind=connection, join_transaction_mode="create_savepoint")
                finally:
                    transaction.rollback()
        finally:
            engine.dispose()
    else:
        engine = create_engine(
            "sqlite://",
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
        try:
            Base.metadata.create_all(engine)
            yield sessionmaker(bind=engine)
        finally:
            engine.dispose()


@pytest.fixture
def settings():
    return Settings(_env_file=None, db_user="", jwt_secret=token_urlsafe(48), mail_mode="disabled")


@pytest.fixture
async def client(database_sessions, settings):
    app = create_app(settings)
    app.state.session_factory = database_sessions
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client


@pytest.fixture
def registration():
    return {
        "full_name": "Test Musician",
        "email": f"step6-{uuid4().hex}@example.com",
        "password": token_urlsafe(24),
    }


async def registered_tokens(client, registration):
    assert (await client.post("/api/auth/register", json=registration)).status_code == 201
    response = await client.post(
        "/api/auth/login",
        json={"email": registration["email"], "password": registration["password"]},
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def test_register_hashes_password_and_rejects_duplicate(client, registration, database_sessions):
    response = await client.post("/api/auth/register", json=registration)
    assert response.status_code == 201
    profile = response.json()
    assert profile["email"] == registration["email"]
    assert profile["role"] == "user"
    assert profile["is_active"] is True
    assert profile["is_verified"] is False
    assert "hashed_password" not in profile
    with database_sessions() as db:
        user = db.scalar(select(User).where(User.email == registration["email"]))
        assert user.hashed_password.startswith("$argon2id$")
        assert registration["password"] not in user.hashed_password

    duplicate = {**registration, "email": registration["email"].upper()}
    assert (await client.post("/api/auth/register", json=duplicate)).status_code == 409


@pytest.mark.parametrize("invalid_fields", [
    {"email": "invalid-email"},
    {"password": "too-short"},
    {"role": "admin"},
    {"role": "contributor"},
])
async def test_register_rejects_invalid_or_privileged_input(client, registration, invalid_fields):
    response = await client.post("/api/auth/register", json={**registration, **invalid_fields})
    assert response.status_code == 422
    assert registration["password"] not in response.text
    assert "too-short" not in response.text


async def test_login_and_get_current_user(client, registration):
    tokens = await registered_tokens(client, registration)
    assert tokens["token_type"] == "bearer"
    response = await client.get("/api/auth/me", headers=bearer(tokens["access_token"]))
    assert response.status_code == 200
    assert response.json()["email"] == registration["email"]


async def test_login_rate_limit_and_generic_invalid_credentials(client, registration):
    assert (await client.post("/api/auth/register", json=registration)).status_code == 201
    for email in [registration["email"], "missing@example.com"] * 2 + [registration["email"]]:
        response = await client.post("/api/auth/login", json={"email": email, "password": "wrong"})
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid email or password"}
    response = await client.post(
        "/api/auth/login",
        json={"email": registration["email"], "password": registration["password"]},
    )
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


async def test_me_rejects_missing_invalid_expired_and_wrong_type_tokens(client, registration, settings):
    tokens = await registered_tokens(client, registration)
    claims = jwt.decode(tokens["access_token"], options={"verify_signature": False})
    claims["iat"] = int(time()) - 120
    claims["exp"] = int(time()) - 60
    expired = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    assert (await client.get("/api/auth/me")).status_code == 401
    for token in ("invalid", expired, tokens["refresh_token"]):
        assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401


async def test_refresh_rotates_and_replay_revokes_session(client, registration):
    tokens = await registered_tokens(client, registration)
    old_refresh = {"refresh_token": tokens["refresh_token"]}
    response = await client.post("/api/auth/refresh", json=old_refresh)
    assert response.status_code == 200
    rotated = response.json()
    assert rotated["refresh_token"] != tokens["refresh_token"]
    assert (await client.get("/api/auth/me", headers=bearer(rotated["access_token"]))).status_code == 200
    assert (await client.post("/api/auth/refresh", json=old_refresh)).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer(rotated["access_token"]))).status_code == 401
    response = await client.post("/api/auth/refresh", json={"refresh_token": rotated["refresh_token"]})
    assert response.status_code == 401


async def test_logout_revokes_access_and_refresh(client, registration):
    tokens = await registered_tokens(client, registration)
    body = {"refresh_token": tokens["refresh_token"]}
    response = await client.post("/api/auth/logout", json=body)
    assert response.status_code == 204
    assert response.content == b""
    assert (await client.get("/api/auth/me", headers=bearer(tokens["access_token"]))).status_code == 401
    assert (await client.post("/api/auth/refresh", json=body)).status_code == 401


async def test_auth_cors_allows_json_and_bearer(client):
    response = await client.options(
        "/api/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"


@pytest.fixture
def admin_registration(database_sessions, registration):
    details = {**registration, "email": f"admin-{uuid4().hex}@example.com"}
    with database_sessions() as db:
        bootstrap_admin(db, RegisterRequest(**details))
    return details


async def login(client, details):
    return await client.post("/api/auth/login", json={
        "email": details["email"], "password": details["password"],
    })


async def login_headers(client, details):
    response = await login(client, details)
    assert response.status_code == 200
    return bearer(response.json()["access_token"])


async def test_first_admin_and_last_admin_protection(
    client, registration, admin_registration, database_sessions
):
    with database_sessions() as db, pytest.raises(ValueError, match="An admin already exists"):
        bootstrap_admin(db, RegisterRequest(**registration))
    headers = await login_headers(client, admin_registration)
    response = await client.get("/api/admin/users", headers=headers)
    assert response.status_code == 200
    [admin] = response.json()
    assert admin["role"] == "admin"
    assert "hashed_password" not in admin
    target = f"/api/admin/users/{admin['id']}"
    assert (await client.patch(f"{target}/role", headers=headers, json={"role": "user"})).status_code == 409
    assert (await client.patch(f"{target}/status", headers=headers, json={"is_active": False})).status_code == 409
    assert (await client.get("/api/access/contributor", headers=headers)).status_code == 200


async def test_role_changes_and_contributor_cannot_escalate(client, registration, admin_registration):
    tokens = await registered_tokens(client, registration)
    user_headers = bearer(tokens["access_token"])
    profile = (await client.get("/api/auth/me", headers=user_headers)).json()
    target = f"/api/admin/users/{profile['id']}/role"
    assert (await client.get("/api/admin/users")).status_code == 401
    assert (await client.get("/api/access/contributor", headers=user_headers)).status_code == 403
    assert (await client.patch(target, headers=user_headers, json={"role": "admin"})).status_code == 403

    admin = await login_headers(client, admin_registration)
    response = await client.patch(target, headers=admin, json={"role": "contributor"})
    assert response.status_code == 200
    assert response.json()["role"] == "contributor"
    assert (await client.get("/api/auth/me", headers=user_headers)).status_code == 401
    contributor = await login_headers(client, registration)
    assert (await client.get("/api/access/contributor", headers=contributor)).status_code == 200
    assert (await client.get("/api/admin/users", headers=contributor)).status_code == 403
    assert (await client.patch(target, headers=contributor, json={"role": "admin"})).status_code == 403


async def test_disabled_users_lose_sessions_and_cannot_log_in(client, registration, admin_registration):
    tokens = await registered_tokens(client, registration)
    user_headers = bearer(tokens["access_token"])
    profile = (await client.get("/api/auth/me", headers=user_headers)).json()
    admin = await login_headers(client, admin_registration)
    target = f"/api/admin/users/{profile['id']}/status"
    assert (await client.patch(target, headers=admin, json={"is_active": False})).status_code == 200
    assert (await client.get("/api/auth/me", headers=user_headers)).status_code == 401
    body = {"refresh_token": tokens["refresh_token"]}
    assert (await client.post("/api/auth/refresh", json=body)).status_code == 401
    assert (await login(client, registration)).status_code == 401
    assert (await client.patch(target, headers=admin, json={"is_active": True})).status_code == 200
    assert (await client.get("/api/auth/me", headers=user_headers)).status_code == 401
    assert (await login(client, registration)).status_code == 200


@pytest.fixture
def outbox(settings, tmp_path):
    settings.mail_mode = "local"
    settings.mail_outbox = tmp_path
    return tmp_path


async def obtain_code(client, registration, outbox, request_route):
    known = await client.post(f"/api/auth/{request_route}", json={"email": registration["email"]})
    missing = await client.post(f"/api/auth/{request_route}", json={"email": "missing@example.com"})
    [message] = outbox.glob("*.eml")
    lines = message.read_text(encoding="utf-8").splitlines()
    code = next(line.removeprefix("Code: ") for line in lines if line.startswith("Code: "))
    assert known.status_code == missing.status_code == 202
    assert known.json() == missing.json()
    assert code not in known.text
    return code


async def test_email_verification_is_generic_and_single_use(client, registration, outbox, database_sessions):
    tokens = await registered_tokens(client, registration)
    code = await obtain_code(client, registration, outbox, "request-verification")
    with database_sessions() as db:
        assert db.scalar(select(AccountToken.digest)) != code
    body = {"token": code}
    assert (await client.post("/api/auth/verify-email", json=body)).status_code == 204
    assert (await client.post("/api/auth/verify-email", json=body)).status_code == 400
    profile = await client.get("/api/auth/me", headers=bearer(tokens["access_token"]))
    assert profile.json()["is_verified"] is True


async def test_password_reset_revokes_sessions_and_replaces_password(client, registration, outbox):
    tokens = await registered_tokens(client, registration)
    code = await obtain_code(client, registration, outbox, "forgot-password")
    assert (await client.post("/api/auth/verify-email", json={"token": code})).status_code == 400
    body = {"token": code, "new_password": token_urlsafe(24)}
    assert (await client.post("/api/auth/reset-password", json=body)).status_code == 204
    assert (await client.post("/api/auth/reset-password", json=body)).status_code == 400
    assert (await client.get("/api/auth/me", headers=bearer(tokens["access_token"]))).status_code == 401
    refresh = {"refresh_token": tokens["refresh_token"]}
    assert (await client.post("/api/auth/refresh", json=refresh)).status_code == 401
    assert (await login(client, registration)).status_code == 401
    assert (await login(client, {**registration, "password": body["new_password"]})).status_code == 200


@pytest.mark.parametrize(("request_route", "consume_route", "fields"), [
    ("request-verification", "verify-email", {}),
    ("forgot-password", "reset-password", {"new_password": token_urlsafe(24)}),
])
async def test_expired_account_code_is_rejected(
    client, registration, outbox, database_sessions, request_route, consume_route, fields
):
    await registered_tokens(client, registration)
    code = await obtain_code(client, registration, outbox, request_route)
    with database_sessions() as db:
        db.scalar(select(AccountToken)).expires_at = int(time()) - 1
        db.commit()
    response = await client.post(f"/api/auth/{consume_route}", json={"token": code, **fields})
    assert response.status_code == 400


@pytest.mark.parametrize(("path", "body", "expected"), [
    ("request-verification", {"email": "missing@example.com"}, 202),
    ("forgot-password", {"email": "missing@example.com"}, 202),
    ("verify-email", {"token": "invalid"}, 400),
    ("reset-password", {"token": "invalid", "new_password": token_urlsafe(24)}, 400),
])
async def test_account_requests_are_rate_limited(client, path, body, expected):
    for _ in range(5):
        assert (await client.post(f"/api/auth/{path}", json=body)).status_code == expected
    response = await client.post(f"/api/auth/{path}", json=body)
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0
