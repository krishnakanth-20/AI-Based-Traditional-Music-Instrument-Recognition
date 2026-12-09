import asyncio
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
from socket import socket
from uuid import UUID, uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
import httpx
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.orm import sessionmaker

from backend.config import Settings
from backend.database import create_database_engine
from backend.distributed_limits import RedisRateLimiter, redis_client
from backend.main import create_app
from backend.models import AdminAuditEvent, PredictionJob, User
from test_audio import wav_bytes
from test_auth import anyio_backend, bearer, client, database_sessions, registered_tokens, registration, settings
from workers.dispatcher import dispatch_one
from workers.state import claim, execute_job, finish, recover_interrupted

pytestmark = pytest.mark.anyio
SITAR = Path(__file__).resolve().parents[1] / "data" / "demo" / "sitar.ogg"


class ReachableBroker:
    def ping(self):
        return True


async def upload(client, headers, content=None, filename="test.wav"):
    response = await client.post("/api/audio/upload", headers=headers,
                                 files={"file": (filename, wav_bytes() if content is None else content)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def enqueue(client, headers, analysis_id):
    response = await client.post("/api/predict", headers=headers, json={"upload_id": analysis_id, "top_k": 3})
    assert response.status_code == 202, response.text
    return response.json()


@pytest.fixture
def background(client, settings, tmp_path):
    # The HTTP/outbox tests use PostgreSQL for state, without pretending to run Redis.
    settings.background_predictions = True
    settings.audio_storage_dir = tmp_path
    client._transport.app.state.redis = ReachableBroker()


async def test_queued_job_privacy_failure_and_admin_retry(client, background, registration, database_sessions, settings):
    owner = bearer((await registered_tokens(client, registration))["access_token"])
    other_account = {**registration, "email": f"job-other-{uuid4().hex}@example.com"}
    other = bearer((await registered_tokens(client, other_account))["access_token"])
    analysis_id = await upload(client, owner)
    job = await enqueue(client, owner, analysis_id)
    assert job["stage"] == "waiting" and job["attempt"] == 0
    assert (await enqueue(client, owner, analysis_id))["id"] == job["id"]
    path = "/api/jobs/" + job["id"]
    assert (await client.get(path)).status_code == 401
    assert (await client.get(path, headers=other)).status_code == 404
    assert (await client.get(path, headers=owner)).json()["status"] == "queued"
    assert (await client.get("/api/admin/jobs", headers=other)).status_code == 403
    # A worker receives a job whose staging file is now missing.
    (settings.audio_storage_dir / f"{UUID(analysis_id).hex}.audio").unlink()
    execute_job(database_sessions, settings.audio_storage_dir, UUID(job["id"]))
    failed = (await client.get(path, headers=owner)).json()
    assert failed["status"] == "failed" and failed["attempt"] == 1
    assert failed["error"] == "The uploaded audio is no longer available."
    retry_path = "/api/admin/jobs/" + job["id"] + "/retry"
    assert (await client.post(retry_path, headers=other)).status_code == 403
    with database_sessions.begin() as db:
        db.scalar(select(User).where(User.email == other_account["email"])).role = "admin"
    response = await client.post(retry_path, headers=other)
    assert response.status_code == 202
    new_job = response.json()
    assert new_job["id"] != job["id"] and new_job["status"] == "queued"
    assert (await client.post(retry_path, headers=other)).json()["id"] == new_job["id"]
    with database_sessions() as db:
        assert db.scalar(select(AdminAuditEvent)).action == "prediction.retried"


async def test_dispatch_failure_and_interrupted_run_recovery(client, background, registration, database_sessions):
    owner = bearer((await registered_tokens(client, registration))["access_token"])
    analysis_id = await upload(client, owner)
    job_id = UUID((await enqueue(client, owner, analysis_id))["id"])

    def broker_failure(_job_id):
        raise OSError("test transport failure")

    with pytest.raises(OSError):
        dispatch_one(database_sessions, broker_failure)
    published = []
    assert dispatch_one(database_sessions, published.append)
    assert published == [str(job_id)]
    assert not dispatch_one(database_sessions, published.append)
    for attempt in range(1, 4):
        claimed = claim(database_sessions, job_id)
        assert claimed and claim(database_sessions, job_id) is None
        with database_sessions.begin() as db:
            db.execute(update(PredictionJob).where(PredictionJob.id == job_id)
                       .values(lease_until=datetime.now(UTC) - timedelta(seconds=1)))
        recover_interrupted(database_sessions)
        finish(database_sessions, UUID(analysis_id), job_id, claimed[3], error="Obsolete worker write")
        with database_sessions.begin() as db:
            row = db.get(PredictionJob, job_id)
            assert row.attempt == attempt
            if attempt < 3:
                assert row.status == "queued" and row.stage == "retry_wait" and row.published_at is None
                row.available_at = datetime.now(UTC) - timedelta(seconds=1)
            else:
                assert row.status == "failed" and row.error == "The worker stopped before analysis finished."


async def test_redis_connection_failure_is_fail_closed(client, registration, settings, monkeypatch):
    owner = bearer((await registered_tokens(client, registration))["access_token"])
    with socket() as unavailable:
        unavailable.bind(("127.0.0.1", 0))
        redis = redis_client(Settings(redis_url=f"redis://127.0.0.1:{unavailable.getsockname()[1]}/0"))
        state = client._transport.app.state
        for endpoint in ("upload", "predict", "report"):
            monkeypatch.setattr(state, f"{endpoint}_limiter", RedisRateLimiter(redis, endpoint, "limit", limit=1, window=60))
        missing = str(uuid4())
        responses = [
            await client.post("/api/audio/upload", headers=owner),
            await client.post("/api/predict", headers=owner, json={"upload_id": missing}),
            await client.get(f"/api/analysis/{missing}/report", headers=owner),
        ]
        assert all(response.status_code == 503 and response.headers["Retry-After"] == "5" for response in responses)
        redis.close()
    with pytest.raises(ValueError, match="REDIS_URL is required"):
        Settings(_env_file=None, app_environment="production", redis_url="")


@pytest.mark.skipif(os.getenv("AUDIO_TEST_REAL") != "1", reason="Set AUDIO_TEST_REAL=1")
async def test_real_audio_background_task(client, background, registration, settings, database_sessions):
    owner = bearer((await registered_tokens(client, registration))["access_token"])
    analysis_id = await upload(client, owner, SITAR.read_bytes(), SITAR.name)
    job_id = (await enqueue(client, owner, analysis_id))["id"]
    execute_job(database_sessions, settings.audio_storage_dir, UUID(job_id))
    job = (await client.get("/api/jobs/" + job_id, headers=owner)).json()
    assert job["status"] == "completed" and job["processing_ms"] > 0
    analysis = (await client.get("/api/analysis/" + analysis_id, headers=owner)).json()
    assert analysis["job"]["id"] == job_id
    assert analysis["prediction"]["threshold"] == 0.5
    assert analysis["prediction"]["instruments"][0]["instrument"] == "sitar"
    print(f"Background sitar score {analysis['prediction']['instruments'][0]['score']:.4f}, "
          f"{job['processing_ms']:.1f} ms")
    cached = await client.post("/api/predict", headers=owner, json={"upload_id": analysis_id})
    assert cached.status_code == 200


@pytest.fixture
def concurrent_database():
    if os.getenv("AUTH_TEST_POSTGRES") != "1":
        pytest.skip("Requires PostgreSQL for concurrent transaction tests")
    engine = create_database_engine(Settings())
    schema = "jobs_test_" + uuid4().hex
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
            scripts = ScriptDirectory.from_config(Config("alembic.ini"))
            with Operations.context(MigrationContext.configure(connection)):
                for migration in reversed(list(scripts.walk_revisions())):
                    migration.module.upgrade()
        yield sessionmaker(bind=engine.execution_options(schema_translate_map={None: schema}))
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        engine.dispose()


async def test_concurrent_uploads_and_duplicate_requests(concurrent_database, settings, registration, tmp_path):
    settings.audio_storage_dir = tmp_path
    app = create_app(settings)
    settings.background_predictions = True
    app.state.session_factory = concurrent_database
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        owner = bearer((await registered_tokens(client, registration))["access_token"])
        first, second = await asyncio.gather(upload(client, owner), upload(client, owner))
        assert first != second
        jobs = await asyncio.gather(enqueue(client, owner, first), enqueue(client, owner, second),
                                    enqueue(client, owner, first))
        assert jobs[0]["id"] == jobs[2]["id"] != jobs[1]["id"]


@pytest.mark.skipif(os.getenv("AUDIO_TEST_REAL") != "1", reason="Set AUDIO_TEST_REAL=1")
@pytest.mark.parametrize("backend", [
    "pytorch",
    pytest.param("onnx", marks=pytest.mark.skipif(os.getenv("ONNX_TEST_REAL") != "1",
                                                  reason="Set ONNX_TEST_REAL=1")),
])
async def test_real_audio_over_celery_memory_transport(concurrent_database, settings, registration, tmp_path, monkeypatch, backend):
    from celery.contrib.testing.worker import start_worker
    from workers.celery_app import TASK_NAME, build_celery

    settings.audio_storage_dir = tmp_path
    settings.inference_backend = backend
    settings.onnx_fallback = False
    settings.queue_namespace = "raga-test-" + uuid4().hex[:20]
    app = create_app(settings)
    settings.background_predictions = True
    app.state.session_factory = concurrent_database
    monkeypatch.setattr("workers.celery_app.worker_database", lambda: (settings, concurrent_database))
    celery = build_celery(settings)
    assert celery.conf.broker_url == "memory://"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        owner = bearer((await registered_tokens(client, registration))["access_token"])
        ident = await upload(client, owner, SITAR.read_bytes(), SITAR.name)
        job = await enqueue(client, owner, ident)
        with start_worker(celery, pool="solo", perform_ping_check=False, shutdown_timeout=30):
            assert dispatch_one(concurrent_database, lambda task_id:
                                celery.send_task(TASK_NAME, args=[task_id], task_id=task_id, retry=False))
            for _ in range(120):
                status = (await client.get("/api/jobs/" + job["id"], headers=owner)).json()
                if status["status"] in ("failed", "completed"):
                    break
                await asyncio.sleep(1)
            assert status["status"] == "completed", status
            prediction = (await client.get("/api/analysis/" + ident, headers=owner)).json()["prediction"]
            assert prediction["instruments"][0]["instrument"] == "sitar"
            assert prediction["inference_backend"] == backend
            print(f"Celery memory transport {backend} sitar score {prediction['instruments'][0]['score']:.4f}, "
                  f"{status['processing_ms']:.1f} ms")


@pytest.mark.skipif(not os.getenv("TEST_REDIS_URL"), reason="Set TEST_REDIS_URL to a real test Redis server")
async def test_live_redis_and_celery(concurrent_database, settings, registration, tmp_path, monkeypatch):
    from celery.contrib.testing.worker import start_worker
    from workers.celery_app import TASK_NAME, build_celery

    settings = Settings(_env_file=None, redis_url=os.environ["TEST_REDIS_URL"], background_predictions=True,
                        jwt_secret=settings.jwt_secret, queue_namespace="raga-test-" + uuid4().hex[:20],
                        audio_storage_dir=tmp_path, predict_rate_limit=1)
    app = create_app(settings)
    app.state.session_factory = concurrent_database
    monkeypatch.setattr("workers.celery_app.worker_database", lambda: (settings, concurrent_database))
    celery = build_celery(settings)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        owner = bearer((await registered_tokens(client, registration))["access_token"])
        ident = await upload(client, owner, SITAR.read_bytes(), SITAR.name)
        job = await enqueue(client, owner, ident)
        assert (await client.post("/api/predict", headers=owner, json={"upload_id": ident})).status_code == 429
        with start_worker(celery, pool="solo", perform_ping_check=False, shutdown_timeout=30):
            assert dispatch_one(concurrent_database, lambda task_id:
                                celery.send_task(TASK_NAME, args=[task_id], task_id=task_id, retry=False))
            for _ in range(120):
                status = (await client.get("/api/jobs/" + job["id"], headers=owner)).json()
                if status["status"] in ("failed", "completed"):
                    break
                await asyncio.sleep(1)
            assert status["status"] == "completed", status
    app.state.redis.close()
