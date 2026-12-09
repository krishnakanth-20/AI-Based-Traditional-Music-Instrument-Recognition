from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

import httpx
import pytest

from backend.config import Settings
from backend.database import Base
from backend.main import create_app
from backend.models import AudioAnalysis, AuthSession, Role, User
from backend.security import issue_tokens

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def db_sessions():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    try:
        yield sessionmaker(bind=engine)
    finally:
        engine.dispose()


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, db_user="", jwt_secret="test-secret-" + "x" * 40,
                    audio_storage_dir=tmp_path / "audio", dataset_storage_dir=tmp_path / "dataset")


@pytest.fixture
async def app_client(db_sessions, settings):
    app = create_app(settings)
    app.state.session_factory = db_sessions
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        yield client, db_sessions


def auth(db_sessions, user):
    with db_sessions() as db:
        session = AuthSession(user_id=user.id, expires_at=int(__import__('time').time()) + 3600)
        db.add(session)
        db.commit()
        db.refresh(session)
        token = issue_tokens(session, "test-secret-" + "x" * 40)
        return {"Authorization": f"Bearer {token.access_token}"}


def seed_user(db_sessions, *, role=Role.USER, name="User"):
    with db_sessions() as db:
        user = User(full_name=name, email=f"{uuid4().hex}@example.com", hashed_password="x", role=role, is_active=True, is_verified=True)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def seed_analysis(db_sessions, owner_id, *, prediction=None, filename="sitar.ogg"):
    preview = {
        "start_seconds": 0.0, "end_seconds": 2.0, "sample_rate": 16000,
        "waveform": [[-0.1, 0.1], [-0.2, 0.2], [-0.1, 0.1]],
        "mel_spectrogram_png_base64": __import__('base64').b64encode(__import__('zlib').compress(b'fake')).decode(),
        "segments": [{"start_seconds": 0.0, "end_seconds": 2.0}],
    }
    # make a tiny valid png for report image embedding
    from PIL import Image
    buf = BytesIO()
    Image.new('RGB', (64, 32), color=(120, 100, 200)).save(buf, format='PNG')
    preview["mel_spectrogram_png_base64"] = __import__('base64').b64encode(buf.getvalue()).decode()
    with db_sessions() as db:
        row = AudioAnalysis(id=uuid4(), owner_id=owner_id, filename=filename, format="ogg", size_bytes=1234,
            duration_seconds=2.0, upload_processing_ms=10.0, preview=preview, prediction=prediction)
        db.add(row)
        db.commit()
        return row.id


def sample_prediction(*, status="detected"):
    if status == "unknown":
        return {
            "model": "bookbot/distil-ast-audioset", "revision": "ee34abb", "status": "unknown",
            "reason": "no supported instrument above threshold",
            "instruments": [], "top_k": [{"label": "Speech", "score": 0.22}, {"label": "Rain", "score": 0.18}],
            "supported_instruments": ["sitar", "tabla", "violin"],
            "unsupported_instruments": ["veena","sarod","bansuri","mridangam","harmonium","tanpura","nadaswaram","shehnai","santoor"],
            "threshold": 0.5, "analyzed_seconds": 2.0, "scored_windows": 1, "processing_ms": 1234.0,
            "forward_ms": 1000.0, "model_load_ms": 100.0, "preprocess_ms": 20.0, "requested_top_k": 5,
            "activity": {"window_seconds": 4, "stride_seconds": 2, "segments": [], "timeline": [], "dominant_instrument": None, "families": []},
        }
    return {
        "model": "bookbot/distil-ast-audioset", "revision": "ee34abb1b013c2692980a7805eaa90750537055e", "status": "detected",
        "reason": None,
        "instruments": [{"instrument": "sitar", "label": "Sitar", "score": 0.9354}],
        "top_k": [{"label": "Sitar", "score": 0.9354}, {"label": "Music", "score": 0.88}],
        "supported_instruments": ["sitar", "tabla", "violin"],
        "unsupported_instruments": ["veena","sarod","bansuri","mridangam","harmonium","tanpura","nadaswaram","shehnai","santoor"],
        "threshold": 0.5, "analyzed_seconds": 10.24, "scored_windows": 4, "processing_ms": 2345.0,
        "forward_ms": 2000.0, "model_load_ms": 100.0, "preprocess_ms": 50.0, "requested_top_k": 5,
        "activity": {"window_seconds": 4, "stride_seconds": 2,
            "segments": [{"start_seconds":0.0,"end_seconds":4.0,"status":"detected","reason":None,
                "top_k":[{"label":"Sitar","score":0.93}],"target_scores":[{"instrument":"sitar","label":"Sitar","score":0.93}],
                "instruments":[{"instrument":"sitar","label":"Sitar","score":0.93}]}],
            "timeline": [{"instrument":"sitar","start_seconds":0.0,"end_seconds":10.0,"peak_score":0.9354,"segment_count":4}],
            "dominant_instrument": {"instrument":"sitar","active_seconds":10.0,"score_seconds":8.2,"peak_score":0.9354},
            "families": [{"family":"strings","instruments":["sitar"],"active_seconds":10.0,"score_seconds":8.2,"peak_score":0.9354}]},
    }


async def test_report_download_success_and_filename(app_client):
    client, db_sessions = app_client
    user = seed_user(db_sessions)
    analysis_id = seed_analysis(db_sessions, user.id, prediction=sample_prediction())
    r = await client.get(f"/api/analysis/{analysis_id}/report", headers=auth(db_sessions, user))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert "attachment;" in r.headers["content-disposition"]
    assert r.headers["content-disposition"].endswith('.pdf"')
    assert r.content.startswith(b"%PDF")
    assert len(r.content) > 1000


async def test_report_unknown_prediction(app_client):
    client, db_sessions = app_client
    user = seed_user(db_sessions)
    analysis_id = seed_analysis(db_sessions, user.id, prediction=sample_prediction(status="unknown"), filename="rain.ogg")
    r = await client.get(f"/api/analysis/{analysis_id}/report", headers=auth(db_sessions, user))
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF")


async def test_report_respects_top_k_and_preserves_literal_filename(app_client, monkeypatch):
    from backend import report

    client, db_sessions = app_client
    user = seed_user(db_sessions)
    prediction = sample_prediction()
    prediction["requested_top_k"] = 1
    filename = "sample <take>.ogg"
    analysis_id = seed_analysis(db_sessions, user.id, prediction=prediction, filename=filename)
    render_table = report._table
    ranked_tables = []
    rendered_filenames = []

    def capture_table(rows, widths):
        if rows[0] == ["Rank", "Label", "Score"]:
            ranked_tables.append(rows)
        for key, value, *rest in rows:
            if not rest and hasattr(key, "getPlainText") and key.getPlainText() == "Original filename":
                rendered_filenames.append(value.getPlainText())
        return render_table(rows, widths)

    monkeypatch.setattr(report, "_table", capture_table)
    response = await client.get(f"/api/analysis/{analysis_id}/report", headers=auth(db_sessions, user))
    assert response.status_code == 200
    assert ranked_tables == [[["Rank", "Label", "Score"], ["1", "Sitar", "93.5%"]]]
    assert rendered_filenames == [filename]
    offset = timezone(timedelta(hours=5, minutes=30))
    assert report._format_utc(datetime(2026, 12, 9, 14, 32, tzinfo=offset)) == "2026-12-09 09:02:00 UTC"


async def test_report_requires_prediction(app_client):
    client, db_sessions = app_client
    user = seed_user(db_sessions)
    analysis_id = seed_analysis(db_sessions, user.id, prediction=None)
    r = await client.get(f"/api/analysis/{analysis_id}/report", headers=auth(db_sessions, user))
    assert r.status_code == 409


async def test_report_enforces_ownership_and_auth(app_client):
    client, db_sessions = app_client
    owner = seed_user(db_sessions, name="Owner")
    other = seed_user(db_sessions, name="Other")
    analysis_id = seed_analysis(db_sessions, owner.id, prediction=sample_prediction())
    # unauthenticated
    r = await client.get(f"/api/analysis/{analysis_id}/report")
    assert r.status_code == 401
    # other user
    r = await client.get(f"/api/analysis/{analysis_id}/report", headers=auth(db_sessions, other))
    assert r.status_code == 404
    # owner
    r = await client.get(f"/api/analysis/{analysis_id}/report", headers=auth(db_sessions, owner))
    assert r.status_code == 200
