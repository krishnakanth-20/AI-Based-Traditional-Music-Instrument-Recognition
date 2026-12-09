import base64
from io import BytesIO
import os
from pathlib import Path
import subprocess
import wave

import numpy as np
from PIL import Image
import pytest
from sqlalchemy import select

from audio.preprocessing import RATE, ffmpeg_executable, overlapping_windows
from backend import audio_api
from backend.models import AudioAnalysis
from test_auth import (
    anyio_backend, bearer, client, database_sessions, registered_tokens, registration, settings,
)


pytestmark = pytest.mark.anyio
FIXTURE = Path(__file__).resolve().parents[1] / "data" / "demo" / "sitar.ogg"


def wav_bytes(seconds=1, *, silence=False):
    output = BytesIO()
    samples = 12000 * np.sin(np.arange(round(RATE * seconds)) * (440 * 2 * np.pi / RATE))
    if silence:
        samples.fill(0)
    with wave.open(output, "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(RATE)
        recording.writeframes(samples.astype("<i2").tobytes())
    return output.getvalue()


async def upload(client, headers, filename, content):
    return await client.post("/api/audio/upload", headers=headers, files={"file": (filename, content)})


async def test_owned_history_and_deletion(client, settings, registration, tmp_path):
    settings.audio_storage_dir = tmp_path
    owner = bearer((await registered_tokens(client, registration))["access_token"])
    other = bearer((await registered_tokens(
        client, {**registration, "email": "audio-other@example.com"}
    ))["access_token"])
    assert (await upload(client, {}, "sample.wav", wav_bytes())).status_code == 401
    response = await upload(client, owner, "sample.wav", wav_bytes(9))
    assert response.status_code == 201, response.text
    metadata = response.json()
    analysis_id = metadata["id"]
    detail = f"/api/analysis/{analysis_id}"
    assert metadata["duration_seconds"] == 9
    assert metadata["filename"] == "sample.wav"
    assert [path.name for path in tmp_path.iterdir()] == [analysis_id.replace("-", "") + ".audio"]
    assert (await client.get(detail, headers=other)).status_code == 404
    assert (await client.get(f"{detail}/audio")).status_code == 401
    assert (await client.get(f"{detail}/audio", headers=other)).status_code == 404
    playback = await client.get(f"{detail}/audio", headers=owner)
    assert playback.status_code == 200
    assert playback.headers["content-type"] == "audio/wav"
    assert playback.headers["cache-control"] == "private, no-store"
    with wave.open(BytesIO(playback.content), "rb") as audio:
        assert (audio.getframerate(), audio.getnchannels(), audio.getnframes()) == (RATE, 1, 9 * RATE)
    assert (await client.delete(detail, headers=other)).status_code == 404
    assert (await client.post("/api/predict", headers=other, json={"upload_id": analysis_id})).status_code == 404
    assert (await client.get("/api/analysis/history", headers=other)).json() == []
    assert (await client.get("/api/analysis/history", headers=owner)).json() == [metadata]
    data = (await client.get(detail, headers=owner)).json()
    assert data["prediction"] is None
    preview = data["preview"]
    assert len(preview["waveform"]) == 512
    with Image.open(BytesIO(base64.b64decode(preview["mel_spectrogram_png_base64"]))) as image:
        assert image.format == "PNG" and image.height == 64
    segments = preview["segments"]
    assert segments[0] == {"start_seconds": 0, "end_seconds": 4}
    assert segments[1]["start_seconds"] == 2
    assert segments[-1]["end_seconds"] == 9
    assert (await client.delete(detail, headers=owner)).status_code == 204
    assert (await client.get(detail, headers=owner)).status_code == 404
    assert (await client.get(f"{detail}/audio", headers=owner)).status_code == 404
    assert list(tmp_path.iterdir()) == []


async def test_validation_and_limits(client, settings, registration, tmp_path):
    settings.audio_storage_dir = tmp_path
    settings.audio_max_duration_seconds = 60
    owner = bearer((await registered_tokens(client, registration))["access_token"])
    for name, data, status, message in [
        ("sample.txt", b"not audio", 415, "Unsupported audio format"),
        ("empty.wav", b"", 422, "empty"),
        ("corrupt.wav", b"RIFFxxxxWAVEbroken", 422, "corrupt"),
        ("mismatch.mp3", wav_bytes(), 422, "does not match"),
        ("silent.wav", wav_bytes(silence=True), 422, "silent"),
        ("long.wav", wav_bytes(60.2), 413, "duration"),
    ]:
        response = await upload(client, owner, name, data)
        assert response.status_code == status, response.text
        assert message in response.json()["detail"]
    settings.audio_max_upload_mib = 1
    response = await upload(client, owner, "oversize.wav", wav_bytes(34))
    assert response.status_code == 413

    async def chunks():
        yield b'--part\r\nContent-Disposition: form-data; name="file"; filename="sample.wav"\r\n\r\n'
        yield wav_bytes(36)
        yield b"\r\n--part--\r\n"

    response = await client.post(
        "/api/audio/upload", content=chunks(),
        headers={**owner, "content-type": "multipart/form-data; boundary=part"},
    )
    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []


async def test_audio_limits_publish_runtime_values(client, settings):
    settings.audio_max_duration_seconds = 420
    settings.audio_max_upload_mib = 80
    settings.audio_prediction_timeout_seconds = 700
    result = await client.get("/api/audio/limits")
    assert result.status_code == 200
    assert result.json() == {
        "max_bytes": 80 * 1024 * 1024, "max_duration_seconds": 420,
        "upload_timeout_seconds": 300, "prediction_timeout_seconds": 790,
    }


async def test_long_audio_upload_is_supported_when_configured(client, settings, registration, tmp_path):
    settings.audio_storage_dir = tmp_path
    settings.audio_max_duration_seconds = 660  # > previous 600s default
    settings.audio_max_upload_mib = 100
    owner = bearer((await registered_tokens(client, registration))["access_token"])

    response = await upload(client, owner, "long-recording.wav", wav_bytes(610))
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["duration_seconds"] == 610
    assert data["filename"] == "long-recording.wav"

    detail = await client.get(f"/api/analysis/{data['id']}", headers=owner)
    assert detail.status_code == 200
    preview = detail.json()["preview"]
    assert preview["end_seconds"] == 610
    assert len(preview["waveform"]) == 512
    assert preview["segments"][0] == {"start_seconds": 0, "end_seconds": 4}
    assert preview["segments"][-1]["end_seconds"] == 610


async def test_overlapping_windows_cover_short_clip_and_tail():
    assert overlapping_windows(2, 4, 2) == [(0, 2)]
    assert overlapping_windows(9, 4, 2) == [(0, 4), (2, 6), (4, 8), (5, 9)]


@pytest.mark.skipif(os.getenv("AUDIO_TEST_REAL") != "1", reason="Set AUDIO_TEST_REAL=1 for local pretrained inference")
async def test_real_formats_and_prediction(client, settings, registration, tmp_path, database_sessions):
    assert FIXTURE.is_file(), "Use the licensed sitar.ogg fixture described in the compatibility report"
    settings.audio_storage_dir = tmp_path / "uploads"
    tokens = await registered_tokens(client, registration)
    owner = bearer(tokens["access_token"])
    formats = [
        ("wav", "pcm_s16le", "wav"), ("mp3", "libmp3lame", "mp3"),
        ("flac", "flac", "flac"), ("m4a", "aac", "m4a"),
        ("webm", "libopus", "webm"), ("ogg", "libopus", "ogg"),
        ("mp4", "aac", "m4a"),
    ]
    for extension, codec, expected_format in formats:
        converted = tmp_path / f"sitar.{extension}"
        options = ["-movflags", "frag_keyframe+empty_moov"] if extension == "mp4" else []
        subprocess.run([
            ffmpeg_executable(), "-nostdin", "-v", "error", "-i", str(FIXTURE),
            "-t", "10.24", "-vn", "-c:a", codec, *options, str(converted),
        ], check=True)
        response = await upload(client, owner, converted.name, converted.read_bytes())
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["format"] == expected_format
        assert data["duration_seconds"] == pytest.approx(10.24, abs=0.1)
        body = {"upload_id": data["id"], "top_k": 3}
        response = await client.post("/api/predict", headers=owner, json=body)
        assert response.status_code == 200, response.text
        prediction = response.json()["prediction"]
        assert prediction["status"] == "detected"
        assert prediction["instruments"][0]["instrument"] == "sitar"
        assert prediction["instruments"][0]["score"] >= prediction["threshold"] == 0.5
        assert prediction["processing_ms"] >= prediction["forward_ms"] > 0
        assert len(prediction["top_k"]) == 3
        activity = prediction["activity"]
        assert activity["window_seconds"] == 4 and activity["stride_seconds"] == 2
        assert activity["dominant_instrument"]["instrument"] == "sitar"
        assert activity["families"][0]["family"] == "strings"
        assert [segment["start_seconds"] for segment in activity["segments"]] == [0, 2, 4, 6, 8]
        assert activity["segments"][-1]["end_seconds"] == data["duration_seconds"]
        assert all(len(segment["target_scores"]) == 3 for segment in activity["segments"])
        if extension != "wav":
            continue
        # A cold inference can outlive the access token on a slow test host.
        refreshed = await client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert refreshed.status_code == 200, refreshed.text
        owner = bearer(refreshed.json()["access_token"])
        repeat = await client.post("/api/predict", headers=owner, json={**body, "top_k": 1})
        assert repeat.status_code == 200, repeat.text
        assert repeat.json()["prediction"]["top_k"] == prediction["top_k"][:1]
        assert len(repeat.json()["prediction"]["activity"]["segments"][0]["top_k"]) == 1
        assert repeat.json()["prediction"]["processing_ms"] == prediction["processing_ms"]
        persisted = await client.get(f"/api/analysis/{data['id']}", headers=owner)
        assert persisted.json()["prediction"] == prediction
        with database_sessions() as db:
            row = db.scalar(select(AudioAnalysis))
            row.prediction = {key: value for key, value in row.prediction.items() if key != "activity"}
            db.commit()
        legacy = await client.get(f"/api/analysis/{data['id']}", headers=owner)
        assert legacy.json()["prediction"]["activity"] is None
        upgraded = await client.post("/api/predict", headers=owner, json=body)
        assert upgraded.json()["prediction"]["activity"] == activity
