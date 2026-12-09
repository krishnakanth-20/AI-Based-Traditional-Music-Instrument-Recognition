"""Offline audio augmentation utilities for future training.

These functions operate on numpy arrays and DO NOT write over original files.
They are not used in the live inference path and no accuracy claims are made.
"""

from __future__ import annotations

import numpy as np
import librosa


def ensure_mono_float32(y) -> np.ndarray:
    arr = np.asarray(y, dtype=np.float32)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=-1).astype(np.float32)
    return arr


def add_noise(y: np.ndarray, snr_db: float = 20.0, seed: int | None = None) -> np.ndarray:
    """Add Gaussian noise at a target SNR (dB)."""
    x = ensure_mono_float32(y)
    rng = np.random.default_rng(seed)
    signal_power = float(np.mean(x ** 2))
    if signal_power <= 1e-12:
        return x.copy()
    snr_linear = 10 ** (float(snr_db) / 10.0)
    noise_power = signal_power / snr_linear
    noise = rng.normal(0.0, np.sqrt(noise_power), size=x.shape).astype(np.float32)
    return (x + noise).astype(np.float32)


def time_stretch(y: np.ndarray, rate: float = 1.1) -> np.ndarray:
    x = ensure_mono_float32(y)
    if rate <= 0:
        raise ValueError("rate must be > 0")
    return librosa.effects.time_stretch(x, rate=float(rate)).astype(np.float32)


def pitch_shift(y: np.ndarray, sr: int, n_steps: float = 2.0) -> np.ndarray:
    x = ensure_mono_float32(y)
    return librosa.effects.pitch_shift(x, sr=int(sr), n_steps=float(n_steps)).astype(np.float32)


def simple_reverb(y: np.ndarray, sr: int, decay: float = 0.35, delay_ms: float = 40.0, repeats: int = 4) -> np.ndarray:
    """Small deterministic convolution-free reverb (echo tail)."""
    x = ensure_mono_float32(y)
    delay = max(1, int(sr * (float(delay_ms) / 1000.0)))
    out = x.astype(np.float32).copy()
    gain = 1.0
    for i in range(1, int(repeats) + 1):
        gain *= float(decay)
        if gain < 1e-4:
            break
        offset = delay * i
        if offset >= len(out):
            break
        out[offset:] += x[: len(out) - offset] * gain
    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 1.0:
        out = out / peak
    return out.astype(np.float32)


def spec_augment_spectrogram(spec: np.ndarray, *, freq_masks: int = 1, time_masks: int = 1,
                             freq_width: int = 8, time_width: int = 10, seed: int | None = None) -> np.ndarray:
    """Apply SpecAugment-style masks to a 2D spectrogram (copy)."""
    s = np.asarray(spec).copy()
    if s.ndim != 2:
        raise ValueError("spec must be 2D [freq, time]")
    rng = np.random.default_rng(seed)
    f, t = s.shape
    for _ in range(int(freq_masks)):
        w = int(rng.integers(0, min(freq_width, f) + 1)) if f else 0
        if w <= 0:
            continue
        f0 = int(rng.integers(0, max(1, f - w + 1)))
        s[f0:f0 + w, :] = s.min() if s.size else 0
    for _ in range(int(time_masks)):
        w = int(rng.integers(0, min(time_width, t) + 1)) if t else 0
        if w <= 0:
            continue
        t0 = int(rng.integers(0, max(1, t - w + 1)))
        s[:, t0:t0 + w] = s.min() if s.size else 0
    return s


def augment_for_training(y: np.ndarray, sr: int = 16000, seed: int | None = None) -> dict[str, np.ndarray]:
    """Return a small set of augmented examples (copies)."""
    x = ensure_mono_float32(y)
    return {
        "noise": add_noise(x, snr_db=20.0, seed=seed),
        "time_stretch": time_stretch(x, rate=1.05),
        "pitch_shift": pitch_shift(x, sr=sr, n_steps=2.0),
        "reverb": simple_reverb(x, sr=sr),
    }
