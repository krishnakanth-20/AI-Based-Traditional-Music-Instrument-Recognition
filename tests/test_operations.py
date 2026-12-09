import os
from io import BytesIO
from uuid import uuid4

import httpx
import pytest

from backend.config import Settings
from backend.database import Base
from backend.main import create_app
from backend.models import AuthSession, ModelVersion, Role, User
from backend.security import issue_tokens

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def make_wav_bytes(seconds=1.0, rate=16000):
    import numpy as np, wave
    t = np.linspace(0, seconds, int(rate * seconds), endpoint=False)
    audio = (0.1 * np.sin(2 * np.pi * 440 * t)).astype('<f4')
    buf = BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes((audio.clip(-1, 1) * 32767).astype('<i2').tobytes())
    return buf.getvalue()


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
        yield client, db_sessions, settings


def auth(db_sessions, user):
    with db_sessions() as db:
        session = AuthSession(user_id=user.id, expires_at=int(__import__('time').time()) + 3600)
        db.add(session)
        db.commit()
        db.refresh(session)
        token = issue_tokens(session, "test-secret-" + "x" * 40)
        return {"Authorization": f"Bearer {token.access_token}"}


def seed_user(db_sessions, *, role=Role.USER, email=None, name="User"):
    with db_sessions() as db:
        user = User(full_name=name, email=email or f"{uuid4().hex}@example.com", hashed_password="x", role=role, is_active=True, is_verified=True)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


async def test_dataset_submission_review_export_and_permissions(app_client):
    client, db_sessions, settings = app_client
    admin = seed_user(db_sessions, role=Role.ADMIN, name="Admin")
    contributor = seed_user(db_sessions, role=Role.CONTRIBUTOR, name="Contributor")
    other = seed_user(db_sessions, role=Role.USER, name="Other")

    wav = make_wav_bytes()
    meta = '{"instrument":"sitar","recording_type":"solo","source_url":"https://example.com/source","artist":"Artist","license":"CC BY 4.0","description":"Test recording"}'
    r = await client.post('/api/contributor/submissions', headers=auth(db_sessions, other),
        files={'file': ('a.wav', wav, 'audio/wav')}, data={'metadata': meta})
    assert r.status_code == 403

    r = await client.post('/api/contributor/submissions', headers=auth(db_sessions, contributor),
        files={'file': ('a.wav', wav, 'audio/wav')}, data={'metadata': meta})
    assert r.status_code == 201
    sub = r.json()
    assert sub['status'] == 'pending'
    assert sub['instrument'] == 'sitar'
    sub_id = sub['id']

    r = await client.get('/api/admin/dataset', headers=auth(db_sessions, admin),
        params={'status': 'pending', 'contributor': str(contributor.id)})
    assert r.status_code == 200
    [listed] = r.json()
    assert listed['id'] == sub_id and listed['contributor']['id'] == str(contributor.id)
    assert listed['review'] is None

    r = await client.post('/api/contributor/submissions', headers=auth(db_sessions, contributor),
        files={'file': ('copy.wav', wav, 'audio/wav')}, data={'metadata': meta})
    assert r.status_code == 409

    r = await client.get('/api/contributor/submissions', headers=auth(db_sessions, contributor))
    assert r.status_code == 200
    assert len(r.json()) == 1

    r = await client.get(f'/api/contributor/submissions/{sub_id}/audio', headers=auth(db_sessions, other))
    assert r.status_code == 403
    r = await client.get(f'/api/contributor/submissions/{sub_id}/audio', headers=auth(db_sessions, contributor))
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('audio/wav')

    r = await client.post('/api/contributor/submissions', headers=auth(db_sessions, admin),
        files={'file': ('b.wav', make_wav_bytes(0.5), 'audio/wav')}, data={'metadata': meta})
    assert r.status_code == 201
    own_id = r.json()['id']
    r = await client.post(f'/api/admin/dataset/{own_id}/review', headers=auth(db_sessions, admin),
        json={'decision':'approved','license_verified':True,'attribution_verified':True,'feedback':''})
    assert r.status_code == 403

    r = await client.post(f'/api/admin/dataset/{sub_id}/review', headers=auth(db_sessions, admin),
        json={'decision':'approved','license_verified':True,'attribution_verified':False,'feedback':''})
    assert r.status_code == 422
    r = await client.post(f'/api/admin/dataset/{sub_id}/review', headers=auth(db_sessions, admin),
        json={'decision':'rejected','license_verified':False,'attribution_verified':False,'feedback':''})
    assert r.status_code == 422

    r = await client.post(f'/api/admin/dataset/{sub_id}/review', headers=auth(db_sessions, admin),
        json={'decision':'approved','license_verified':True,'attribution_verified':True,'feedback':'Looks good'})
    assert r.status_code == 200
    assert r.json()['status'] == 'approved'

    r = await client.post(f'/api/admin/dataset/{sub_id}/review', headers=auth(db_sessions, admin),
        json={'decision':'rejected','license_verified':False,'attribution_verified':False,'feedback':'no'})
    assert r.status_code == 409

    r = await client.get('/api/admin/dataset/export', headers=auth(db_sessions, admin))
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('text/csv')
    body = r.text
    assert 'sitar' in body
    assert 'Artist' in body
    assert 'id,instrument' in body.splitlines()[0]

    r = await client.get('/api/admin/audit', headers=auth(db_sessions, admin))
    assert r.status_code == 200
    actions = [e['action'] for e in r.json()]
    assert 'dataset.approved' in actions
    assert 'dataset.metadata_exported' in actions

    r = await client.get('/api/admin/dataset', headers=auth(db_sessions, contributor))
    assert r.status_code == 403


async def test_admin_overview_and_models(app_client):
    client, db_sessions, _settings = app_client
    admin = seed_user(db_sessions, role=Role.ADMIN, name="Admin")
    with db_sessions() as db:
        db.add(ModelVersion(version='ast-audioset-1', model_name='bookbot/distil-ast-audioset', architecture='Distilled AST',
            checkpoint_revision='ee34abb1b013c2692980a7805eaa90750537055e', threshold=0.5, stage='active',
            supported_instruments=['sitar','tabla','violin'], unsupported_instruments=['veena']))
        db.commit()
    r = await client.get('/api/admin/overview', headers=auth(db_sessions, admin))
    assert r.status_code == 200
    data = r.json()
    for key in ['total_users','active_users','total_analyses','dataset_submissions','daily_analyses','detections','processing']:
        assert key in data
    r = await client.get('/api/admin/models', headers=auth(db_sessions, admin))
    assert r.status_code == 200
    models = r.json()
    assert len(models) == 1
    assert models[0]['version'] == 'ast-audioset-1'
    assert 'metrics' in models[0]
