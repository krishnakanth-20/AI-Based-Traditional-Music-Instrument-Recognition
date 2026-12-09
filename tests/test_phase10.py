import numpy as np
import pytest

from audio.augmentation import add_noise, pitch_shift, simple_reverb, spec_augment_spectrogram, time_stretch
from audio.features import extract_features
from backend.config import Settings
from backend.main import create_app
from backend.security import RequestRateLimiter
from test_auth import anyio_backend, bearer, client, database_sessions, registered_tokens, registration, settings


pytestmark = pytest.mark.anyio


def test_feature_extraction_outputs_expected_keys():
    sr = 16000
    t = np.linspace(0, 1.0, sr, endpoint=False)
    y = (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    feats = extract_features(y, sr)
    for key in ['mel_spectrogram', 'log_mel_spectrogram', 'mfcc', 'chroma', 'spectral_contrast']:
        assert key in feats
        assert feats[key]['image_png_base64']
        assert len(feats[key]['shape']) == 2
    assert feats['mel_spectrogram']['n_mels'] == 128
    assert feats['mfcc']['n_mfcc'] == 20
    assert feats['chroma']['n_chroma'] == 12


def test_augmentation_utilities_return_arrays():
    sr = 16000
    y = (0.1 * np.sin(2 * np.pi * 440 * np.linspace(0, 1, sr, endpoint=False))).astype(np.float32)
    noisy = add_noise(y, snr_db=20, seed=1)
    stretched = time_stretch(y, rate=1.1)
    shifted = pitch_shift(y, sr, n_steps=2)
    reverbed = simple_reverb(y, sr)
    assert noisy.shape == y.shape
    assert stretched.ndim == 1 and len(stretched) > 0
    assert shifted.shape == y.shape
    assert reverbed.shape == y.shape
    spec = np.random.default_rng(0).normal(size=(32, 40)).astype(np.float32)
    masked = spec_augment_spectrogram(spec, freq_masks=1, time_masks=1, freq_width=4, time_width=6, seed=2)
    assert masked.shape == spec.shape
    assert not np.array_equal(masked, spec)


def test_rate_limiter_returns_429():
    limiter = RequestRateLimiter('Too many requests', limit=2, window=60)
    limiter.check('user:1')
    limiter.check('user:1')
    with pytest.raises(Exception) as exc:
        limiter.check('user:1')
    assert getattr(exc.value, 'status_code', None) == 429


async def test_upload_rate_limit_returns_429(client, settings, registration, monkeypatch, tmp_path):
    settings.audio_storage_dir = tmp_path
    settings.upload_rate_limit = 1
    settings.rate_limit_window_seconds = 60
    # rebuild app state limiter via direct mutation
    client._transport.app.state.upload_limiter = RequestRateLimiter('Too many upload requests. Try again later.', limit=1, window=60)
    owner = bearer((await registered_tokens(client, registration))['access_token'])
    from tests.test_audio import wav_bytes
    first = await client.post('/api/audio/upload', headers=owner, files={'file': ('a.wav', wav_bytes())})
    assert first.status_code == 201
    second = await client.post('/api/audio/upload', headers=owner, files={'file': ('b.wav', wav_bytes())})
    assert second.status_code == 429


async def test_report_rate_limit_returns_429(client, settings, registration, tmp_path):
    settings.audio_storage_dir = tmp_path
    app = client._transport.app
    app.state.report_limiter = RequestRateLimiter('Too many report requests. Try again later.', limit=1, window=60)
    owner = bearer((await registered_tokens(client, registration))['access_token'])
    # create analysis row without prediction then call report twice to hit 409/429 behavior? need predicted row for 200 path
    # easier: call report endpoint on missing id to count as request; ownership passes only for existing row. use upload then predict? heavy.
    # Instead create row directly.
    from sqlalchemy import select
    from backend.models import AudioAnalysis
    from uuid import uuid4
    analysis_id = uuid4()
    with app.state.session_factory() as db:
        user = db.scalar(select(__import__('backend.models', fromlist=['User']).User))
        row = AudioAnalysis(id=analysis_id, owner_id=user.id, filename='x.wav', format='wav', size_bytes=1, duration_seconds=1.0,
            upload_processing_ms=1.0, preview={'start_seconds':0,'end_seconds':1,'sample_rate':16000,'waveform':[[0,0]],'mel_spectrogram_png_base64':'','segments':[]},
            prediction={'model':'m','revision':'r','status':'unknown','reason':'x','instruments':[],'top_k':[],'supported_instruments':['sitar'],'unsupported_instruments':[],'threshold':0.5,'analyzed_seconds':1.0,'scored_windows':1,'processing_ms':1.0,'forward_ms':1.0,'model_load_ms':1.0,'preprocess_ms':1.0,'requested_top_k':5,'activity':{'window_seconds':4,'stride_seconds':2,'segments':[],'timeline':[],'dominant_instrument':None,'families':[]}})
        db.add(row); db.commit()
    r1 = await client.get(f'/api/analysis/{analysis_id}/report', headers=owner)
    assert r1.status_code == 200
    r2 = await client.get(f'/api/analysis/{analysis_id}/report', headers=owner)
    assert r2.status_code == 429
