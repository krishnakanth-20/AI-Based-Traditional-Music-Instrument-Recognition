import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from audio.preprocessing import audio_format, decode_audio
from ml import pretrained
from ml.onnx_engine import OnnxUnavailable


REAL_ONNX = pytest.mark.skipif(os.getenv("ONNX_TEST_REAL") != "1",
                             reason="Export the local ONNX artifact and set ONNX_TEST_REAL=1")
ONNX = pretrained.InferenceOptions("onnx", fallback=False)


def test_missing_artifact_falls_back_and_strict_mode_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(pretrained, "CACHE_DIR", tmp_path)
    engine_calls = []

    class Extractor:
        sampling_rate = 16000

        def __call__(self, clips, **kwargs):
            return SimpleNamespace(input_values=np.ones((len(clips), 1024, 128), dtype=np.float32))

    def fake_torch_model():
        def forward(features):
            engine_calls.append(len(features))
            return np.full((len(features), 1), 1.0, dtype=np.float32)
        return Extractor(), {0: "Sitar"}, forward

    monkeypatch.setattr(pretrained, "_pytorch_runtime", fake_torch_model)
    audio = np.ones(64000, dtype=np.float32)
    fallback = pretrained.predict_recording(audio, options=pretrained.InferenceOptions("onnx"))
    assert fallback["inference_backend"] == "pytorch"
    assert fallback["instruments"][0]["instrument"] == "sitar"
    with pytest.raises(OnnxUnavailable):
        pretrained.predict_recording(audio, options=ONNX)
    assert engine_calls == [1]


def test_execution_failure_reuses_features_for_whole_recording(monkeypatch):
    extracted = []
    calls = []

    def extract(clips, **kwargs):
        extracted.append(len(clips))
        return SimpleNamespace(input_values=np.ones((len(clips), 1024, 128), dtype=np.float32))

    def broken_onnx(features):
        raise OnnxUnavailable("test execution failure")

    def torch_forward(features):
        calls.append(len(features))
        return np.zeros((len(features), 1), dtype=np.float32)

    class Extractor:
        sampling_rate = 16000
        __call__ = staticmethod(extract)

    monkeypatch.setattr(pretrained, "_load_onnx", lambda *_: (Extractor(), {0: "Sitar"}, broken_onnx))
    monkeypatch.setattr(pretrained, "_pytorch_runtime", lambda: (Extractor(), {0: "Sitar"}, torch_forward))
    audio = np.ones(8 * 16000, dtype=np.float32)
    prediction = pretrained.predict_recording(audio, options=pretrained.InferenceOptions("onnx"))
    assert prediction["inference_backend"] == "pytorch"
    assert extracted == [3]
    assert calls == [1, 1, 1]


def test_ten_minute_inference_extracts_bounded_batches(monkeypatch):
    class Extractor:
        sampling_rate = 16000

        def __call__(self, clips, **kwargs):
            assert not pending, "Each feature batch must be inferred before the next extraction"
            pending.extend(clips)
            return SimpleNamespace(input_values=np.zeros((len(clips), 2), dtype=np.float32))

    def forward(features):
        batch_sizes.append(len(features))
        pending.clear()
        return np.ones((len(features), 1), dtype=np.float32)

    pending, batch_sizes = [], []
    monkeypatch.setattr(pretrained, "_load_onnx", lambda *_: (Extractor(), {0: "Sitar"}, forward))
    result = pretrained.predict_recording(np.ones(600 * 16000, dtype=np.float32), options=ONNX)
    assert not pending and sum(batch_sizes) == 299 and max(batch_sizes) <= ONNX.batch_size
    assert result["analyzed_seconds"] == 600
    segments = result["activity"]["segments"]
    assert segments[0]["start_seconds"] == 0
    assert segments[-1]["start_seconds"] == 596
    assert segments[-1]["end_seconds"] == 600


@REAL_ONNX
def test_onnx_single_clip_and_session_reuse():
    path = Path("data/demo/sitar.ogg")
    first = pretrained.predict(path, top_k=1, options=ONNX)
    cached = pretrained._load_onnx(pretrained.CACHE_DIR, ONNX)[2]
    second = pretrained.predict(path, top_k=1, options=ONNX)
    assert pretrained._load_onnx(pretrained.CACHE_DIR, ONNX)[2] is cached
    assert first["inference_backend"] == second["inference_backend"] == "onnx"
    assert first["top_k"] == second["top_k"]
    assert first["analyzed_seconds"] == pytest.approx(10.24)
    assert first["instruments"][0]["instrument"] == "sitar"


@REAL_ONNX
@pytest.mark.parametrize("filename", ["sitar.ogg", "tabla-loop.mp3", "violin.ogg", "sitar-tabla.oga", "rain.ogg"])
def test_onnx_real_recording_parity(filename, tmp_path):
    path = Path("data/demo") / filename
    if filename == "sitar-tabla.oga":
        with sf.SoundFile(path) as source:
            excerpt = source.read(10 * source.samplerate, dtype="float32")
            path = tmp_path / "ensemble.wav"
            sf.write(path, excerpt, source.samplerate, subtype="FLOAT")
    samples = decode_audio(path, audio_format(path.name))
    torch = pretrained.predict_recording(samples, top_k=527)
    onnx = pretrained.predict_recording(samples, top_k=527, options=ONNX)
    assert torch["inference_backend"] == "pytorch"
    assert onnx["inference_backend"] == "onnx"
    assert torch["revision"] == onnx["revision"] == pretrained.REVISION
    assert torch["threshold"] == onnx["threshold"] == 0.5
    assert torch["status"] == onnx["status"]
    by_label = [{item["label"]: item["score"] for item in run["top_k"]} for run in (torch, onnx)]
    assert len(by_label[0]) == len(by_label[1]) == 527
    delta = max(abs(value - by_label[1][label]) for label, value in by_label[0].items())
    assert delta <= 1e-4
    assert [item["label"] for item in torch["top_k"][:5]] == [item["label"] for item in onnx["top_k"][:5]]
    assert [item["instrument"] for item in torch["instruments"]] == [item["instrument"] for item in onnx["instruments"]]
    activities = [result["activity"] for result in (torch, onnx)]
    for left, right in zip(*(item["timeline"] for item in activities), strict=True):
        for key in ("instrument", "start_seconds", "end_seconds", "segment_count"):
            assert left[key] == right[key]
        assert left["peak_score"] == pytest.approx(right["peak_score"], abs=1e-4)
    for left, right in zip(*(item["segments"] for item in activities), strict=True):
        for key in ("start_seconds", "end_seconds", "status"):
            assert left[key] == right[key]
        assert {item["instrument"] for item in left["instruments"]} == {
            item["instrument"] for item in right["instruments"]
        }
        scores = {item["label"]: item["score"] for item in right["target_scores"]}
        for item in left["target_scores"]:
            assert item["score"] == pytest.approx(scores[item["label"]], abs=1e-4)
    dominant = [(item["dominant_instrument"] or {}).get("instrument") for item in activities]
    assert dominant[0] == dominant[1]
    assert [(item["family"], item["instruments"]) for item in activities[0]["families"]] == [
        (item["family"], item["instruments"]) for item in activities[1]["families"]
    ]
    print(f"{filename}: {onnx['status']}, max absolute score delta {delta:.8g}, "
          f"top five {[item['label'] for item in onnx['top_k'][:5]]}, "
          f"target detections {onnx['instruments']}, timeline {activities[1]['timeline']}")
