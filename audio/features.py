"""Audio feature extraction for analysis visualizations.

Extracts features from already-decoded 16 kHz mono audio using librosa.
This does NOT change the pretrained AST input path (AST uses its own
feature extractor inside ml/pretrained.py).
"""

from __future__ import annotations

from base64 import b64encode
from io import BytesIO
from math import ceil

import librosa
import numpy as np
from PIL import Image


def display_chunks(samples, rate, hop_length, width):
    """Bound long STFT operations and allocate columns across the recording."""
    if len(samples) <= 60 * rate:
        yield samples, None
        return
    chunk_size = (12 * rate // hop_length) * hop_length
    for start in range(0, len(samples), chunk_size):
        chunk = samples[start:start + chunk_size]
        left = round(start / len(samples) * width)
        right = round((start + len(chunk)) / len(samples) * width)
        yield chunk, max(1, right - left)


def pool_frames(values, columns):
    if columns is None or values.shape[1] <= columns:
        return values
    edges = np.linspace(0, values.shape[1], columns + 1, dtype=int)
    return np.add.reduceat(values, edges[:-1], axis=1) / np.diff(edges).astype(values.dtype)


def _image_png(array_2d: np.ndarray, *, width: int = 900, height: int = 220, cmap: str = "magma") -> str:
    # normalize to 0..255
    arr = np.asarray(array_2d, dtype=np.float32)
    if arr.size == 0:
        arr = np.zeros((8, 8), dtype=np.float32)
    finite = np.isfinite(arr)
    if not finite.any():
        arr = np.zeros_like(arr)
    else:
        vmin = float(np.min(arr[finite]))
        vmax = float(np.max(arr[finite]))
        if vmax - vmin < 1e-9:
            arr = np.zeros_like(arr)
        else:
            arr = (arr - vmin) / (vmax - vmin)
            arr = np.where(finite, arr, 0.0)
    arr = np.flipud(arr)
    # simple colormap (magma-like-ish) without matplotlib dependency at render time
    if cmap == "gray":
        rgb = np.stack([arr, arr, arr], axis=-1)
    else:
        # purple->orange gradient
        r = np.clip(0.2 + 0.95 * arr, 0, 1)
        g = np.clip(0.1 + 0.75 * (arr ** 1.4), 0, 1)
        b = np.clip(0.35 + 0.45 * (1 - arr), 0, 1)
        rgb = np.stack([r, g, b], axis=-1)
    pixels = np.rint(rgb * 255).clip(0, 255).astype(np.uint8)
    image = Image.fromarray(pixels, mode="RGB").resize((width, height), Image.Resampling.LANCZOS)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return b64encode(buf.getvalue()).decode("ascii")


def extract_features(samples: np.ndarray, sample_rate: int = 16000) -> dict:
    """Return feature summaries and PNG visualizations.

    Input is expected to be float32 mono audio already decoded/resampled by the
    existing preprocessing pipeline.
    """
    y = np.asarray(samples, dtype=np.float32)
    if y.ndim != 1:
        y = np.mean(y, axis=-1).astype(np.float32)
    if y.size == 0:
        raise ValueError("Audio is empty")

    # STFT/mel params chosen for display (not AST model input).
    n_fft = 1024
    hop_length = 256
    n_mels = 128
    mels, chromas, contrasts = [], [], []
    for chunk, columns in display_chunks(y, sample_rate, hop_length, 900):
        magnitude = np.abs(librosa.stft(chunk, n_fft=n_fft, hop_length=hop_length))
        power = magnitude ** 2
        mels.append(pool_frames(librosa.feature.melspectrogram(
            S=power, sr=sample_rate, n_fft=n_fft, n_mels=n_mels,
        ), columns))
        chromas.append(pool_frames(librosa.feature.chroma_stft(
            S=power, sr=sample_rate, n_fft=n_fft,
        ), columns))
        contrasts.append(pool_frames(librosa.feature.spectral_contrast(
            S=magnitude, sr=sample_rate, n_fft=n_fft,
        ), columns))
    mel = np.concatenate(mels, axis=1)
    log_mel = librosa.power_to_db(mel, ref=np.max)
    mfcc = librosa.feature.mfcc(S=log_mel, n_mfcc=20)
    chroma = np.concatenate(chromas, axis=1)
    contrast = np.concatenate(contrasts, axis=1)

    def stats(arr: np.ndarray) -> dict:
        a = np.asarray(arr, dtype=np.float32)
        return {
            "shape": [int(x) for x in a.shape],
            "min": float(np.min(a)),
            "max": float(np.max(a)),
            "mean": float(np.mean(a)),
            "std": float(np.std(a)),
        }

    return {
        "sample_rate": int(sample_rate),
        "frame_hop_length": hop_length,
        "n_fft": n_fft,
        "mel_spectrogram": {
            **stats(mel),
            "n_mels": n_mels,
            "image_png_base64": _image_png(log_mel),
        },
        "log_mel_spectrogram": {
            **stats(log_mel),
            "n_mels": n_mels,
            "image_png_base64": _image_png(log_mel),
        },
        "mfcc": {
            **stats(mfcc),
            "n_mfcc": int(mfcc.shape[0]),
            "image_png_base64": _image_png(mfcc),
        },
        "chroma": {
            **stats(chroma),
            "n_chroma": int(chroma.shape[0]),
            "image_png_base64": _image_png(chroma),
        },
        "spectral_contrast": {
            **stats(contrast),
            "bands": int(contrast.shape[0]),
            "image_png_base64": _image_png(contrast),
        },
    }
