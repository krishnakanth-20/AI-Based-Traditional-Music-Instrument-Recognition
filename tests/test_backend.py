from unittest.mock import MagicMock

import httpx
import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.database import create_database_engine
from backend.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    return create_app(Settings(_env_file=None, db_user=""))


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as test_client:
        yield test_client


async def test_welcome(client):
    response = await client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Welcome to AI-Based Traditional Music Instrument Recognition!"
    }


async def test_health(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_database_health_executes_select_and_closes_session(app, client):
    session = MagicMock(spec=Session)
    session.__enter__.return_value = session
    session.execute.return_value.scalar_one.return_value = 1
    app.state.session_factory = lambda: session

    response = await client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert str(session.execute.call_args.args[0]) == "SELECT 1"
    session.__exit__.assert_called_once()


async def test_database_health_hides_connection_details(app, client):
    session = MagicMock(spec=Session)
    session.__enter__.return_value = session
    session.execute.side_effect = OperationalError(None, None, RuntimeError("private details"))
    app.state.session_factory = lambda: session

    response = await client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    session.__exit__.assert_called_once()


async def test_database_health_without_configuration(client):
    response = await client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert (await client.get("/health")).status_code == 200


def test_database_engine_preserves_password_characters():
    password = "test@:/%#"
    settings = Settings(_env_file=None, db_user="test-user", db_password=password)
    engine = create_database_engine(settings)

    assert engine is not None
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.password == password
        assert password not in str(engine.url)
    finally:
        engine.dispose()


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
async def test_local_frontend_cors(client, origin):
    response = await client.options(
        "/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin


async def test_environment_settings(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        'APP_NAME="Example API"\nCORS_ORIGINS=["http://localhost:3000"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("APP_NAME", "Configured API")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    transport = httpx.ASGITransport(app=create_app(Settings(_env_file=env_file, db_user="")))
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/health", headers={"Origin": "http://localhost:3000"})
        welcome = await client.get("/")

        assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
        assert welcome.json() == {"message": "Welcome to Configured API!"}


async def test_swagger_and_openapi(client):
    docs = await client.get("/docs")
    response = await client.get("/openapi.json")

    assert docs.status_code == 200
    assert response.status_code == 200
    assert {"/", "/health", "/health/db"} <= set(response.json()["paths"])
