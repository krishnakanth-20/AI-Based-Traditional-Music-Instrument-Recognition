"""Local audio tagging with the pinned Distil AST AudioSet checkpoint."""

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import perf_counter

import librosa
import numpy as np
import soundfile as sf
import torch
from huggingface_hub import snapshot_download
from transformers import ASTConfig, ASTFeatureExtractor, ASTForAudioClassification

from audio.preprocessing import RATE, SILENCE_PEAK
from ml.activity import MAX_SEGMENT_LABELS, activity_windows, summarize_activity
from ml.onnx_engine import OnnxEngine, OnnxUnavailable, artifact_path


MODEL_ID = "bookbot/distil-ast-audioset"
REVISION = "ee34abb1b013c2692980a7805eaa90750537055e"
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "pretrained"
MODEL_FILES = ["config.json", "preprocessor_config.json", "model.safetensors"]
TARGET_LABELS = {"Sitar": "sitar", "Tabla": "tabla", "Violin, fiddle": "violin"}
UNSUPPORTED_INSTRUMENTS = (
    "veena", "sarod", "bansuri", "mridangam", "harmonium", "tanpura",
    "nadaswaram", "shehnai", "santoor",
)
CLIP_SECONDS = 10.24

_model_lock = Lock()
_runtime = None
_onnx_lock = Lock()
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InferenceOptions:
    backend: str = "pytorch"
    fallback: bool = True
    threads: int = 4
    batch_size: int = 4
    optimize: bool = True


@lru_cache(maxsize=4)
def _load_onnx(cache_dir, options):
    path = artifact_path(cache_dir, REVISION)
    try:
        engine = OnnxEngine(path, REVISION, threads=options.threads, optimize=options.optimize)
        try:
            extractor = ASTFeatureExtractor.from_pretrained(cache_dir, local_files_only=True)
            config = ASTConfig.from_pretrained(cache_dir, local_files_only=True)
        except (OSError, ValueError) as exc:
            raise OnnxUnavailable("The original AST preprocessing files are unavailable") from exc
    except OnnxUnavailable:
        if not options.fallback:
            raise
        logger.warning("ONNX initialization failed; using PyTorch for this configuration")
        return None
    return extractor, config.id2label, engine


def _pytorch_runtime():
    extractor, model = load_model()

    def forward(features):
        with torch.inference_mode():
            return model(input_values=torch.from_numpy(features)).logits.numpy()

    return extractor, model.config.id2label, forward


def load_model():
    """Download and initialize lazily, including under concurrent first calls."""
    global _runtime
    with _model_lock:
        if _runtime is None:
            directory = snapshot_download(
                MODEL_ID, revision=REVISION, local_dir=CACHE_DIR,
                allow_patterns=MODEL_FILES,
            )
            extractor = ASTFeatureExtractor.from_pretrained(directory)
            model = ASTForAudioClassification.from_pretrained(
                directory, use_safetensors=True
            ).eval()
            _runtime = extractor, model
        return _runtime


def preprocess_audio(path, sample_rate):
    """Decode and resample the CLI's opening AST window."""
    with sf.SoundFile(path) as audio:
        source_rate = audio.samplerate
        samples = audio.read(
            round(CLIP_SECONDS * source_rate), dtype="float32", always_2d=True
        )
    if not samples.size or not np.isfinite(samples).all():
        raise ValueError("Audio must contain finite samples")
    mono = samples.mean(axis=1)
    if source_rate != sample_rate and np.any(mono):
        mono = librosa.resample(mono, orig_sr=source_rate, target_sr=sample_rate)
    return mono, len(samples) / source_rate


def predict(path, *, top_k=5, threshold=0.5, options=InferenceOptions()):
    """Return model scores and independently thresholded supported instruments."""
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise ValueError("top_k must be a positive integer")
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be in (0, 1]")
    return _predict(lambda: preprocess_audio(path, RATE), top_k, threshold,
                    segmented=False, options=options)


def predict_recording(samples, *, top_k=5, options=InferenceOptions(), check_deadline=lambda: None):
    """Score four-second windows using the checkpoint's 16 kHz AST extractor."""
    return _predict(lambda: (samples, len(samples) / RATE), top_k, 0.5,
                    segmented=True, options=options, check_deadline=check_deadline)


def rank_scores(scores, labels):
    if scores is None:
        return []
    return sorted(
        ({"label": labels[index], "score": score} for index, score in enumerate(scores.tolist())),
        key=lambda item: item["score"], reverse=True,
    )


def instrument_scores(ranked):
    return [
        {**item, "instrument": TARGET_LABELS[item["label"]]}
        for item in ranked if item["label"] in TARGET_LABELS
    ]


def detection_status(ranked, instruments):
    return {
        "status": "detected" if instruments else "unknown",
        "reason": None if instruments else (
            "no_supported_label_above_threshold" if ranked else "silence"
        ),
    }


def _predict(read_samples, top_k, threshold, *, segmented, options, check_deadline=lambda: None):
    started = perf_counter()
    runtime = None
    if options.backend == "onnx":
        with _onnx_lock:
            runtime = _load_onnx(CACHE_DIR, options)
    backend = "onnx" if runtime is not None else "pytorch"
    extractor, labels, forward = runtime or _pytorch_runtime()
    model_load_ms = (perf_counter() - started) * 1000
    preprocess_started = perf_counter()
    samples, analyzed_seconds = read_samples()
    sample_rate = extractor.sampling_rate
    assert sample_rate == RATE
    windows = list(activity_windows(len(samples), RATE)) if segmented else [(0, len(samples))]
    peak = SILENCE_PEAK if segmented else 0
    active = [index for index, (start, end) in enumerate(windows)
              if np.max(np.abs(samples[start:end]), initial=0) > peak]
    preprocess_ms = (perf_counter() - preprocess_started) * 1000
    feature_ms = forward_ms = 0.0
    batch_size = options.batch_size if backend == "onnx" else 1
    logits = []
    offset = 0
    while offset < len(active):
        check_deadline()
        feature_started = perf_counter()
        clips = [samples[start:end] for start, end in
                 (windows[index] for index in active[offset:offset + batch_size])]
        batch = extractor(clips, sampling_rate=sample_rate, return_tensors="np").input_values
        feature_ms += (perf_counter() - feature_started) * 1000
        forward_started = perf_counter()
        try:
            logits.append(forward(batch))
        except OnnxUnavailable:
            if not options.fallback:
                raise
            forward_ms += (perf_counter() - forward_started) * 1000
            logger.warning("ONNX execution failed; retrying the recording with PyTorch")
            backend = "pytorch"
            load_started = perf_counter()
            _, _, forward = _pytorch_runtime()
            model_load_ms += (perf_counter() - load_started) * 1000
            batch_size = 1
            if offset:
                # Re-run prior batches so the recording reports one actual backend.
                logits.clear()
                offset = 0
                continue
            forward_started = perf_counter()
            for row in batch:
                check_deadline()
                logits.append(forward(row[None, ...]))
        forward_ms += (perf_counter() - forward_started) * 1000
        offset += len(clips)
    check_deadline()
    postprocess_started = perf_counter()
    # Use the same sigmoid and aggregation for both backends.
    probabilities = torch.from_numpy(np.concatenate(logits)).sigmoid().numpy() if logits else None
    window_scores = dict(zip(active, probabilities, strict=True)) if logits else {}
    scores = probabilities.max(axis=0) if logits else None
    segments = []
    if segmented:
        for index, (start, end) in enumerate(windows):
            ranked = rank_scores(window_scores.get(index), labels)
            targets = instrument_scores(ranked)
            hits = [item for item in targets if item["score"] >= threshold]
            segments.append({
                "start_seconds": start / RATE, "end_seconds": end / RATE,
                "top_k": ranked[:MAX_SEGMENT_LABELS], "target_scores": targets,
                "instruments": hits, **detection_status(ranked, hits),
            })
    ranked = rank_scores(scores, labels)
    instruments = [item for item in instrument_scores(ranked) if item["score"] >= threshold]
    activity = {"activity": summarize_activity(segments)} if segmented else {}
    return {
        **activity,
        "model": MODEL_ID,
        "revision": REVISION,
        "inference_backend": backend if logits else None,
        **detection_status(ranked, instruments),
        "top_k": ranked[:top_k],
        "instruments": instruments,
        "unsupported_instruments": UNSUPPORTED_INSTRUMENTS,
        "supported_instruments": tuple(TARGET_LABELS.values()),
        "threshold": threshold,
        "analyzed_seconds": analyzed_seconds,
        "model_load_ms": model_load_ms,
        "preprocess_ms": preprocess_ms + feature_ms,
        "audio_preprocess_ms": preprocess_ms,
        "feature_extraction_ms": feature_ms,
        "postprocess_ms": (perf_counter() - postprocess_started) * 1000,
        "forward_ms": forward_ms if active else None,
        "scored_windows": len(active),
        "total_ms": (perf_counter() - started) * 1000,
    }
