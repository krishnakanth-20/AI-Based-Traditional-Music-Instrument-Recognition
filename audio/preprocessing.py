"""Bounded decoding and display preparation for uploaded recordings."""

from base64 import b64encode
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryFile
import subprocess


RATE = 16000
MAX_UPLOAD_MIB = 100
MAX_SECONDS = 600
MAX_CONFIGURABLE_SECONDS = 3600
MAX_CONFIGURABLE_UPLOAD_MIB = 500
DECODE_TIMEOUT_SECONDS = 60


def decode_timeout_seconds(max_seconds=MAX_SECONDS):
    # Long recordings need more ffmpeg time, but keep a bounded ceiling.
    return max(DECODE_TIMEOUT_SECONDS, min(900, int(max_seconds / 2) + 30))
SILENCE_PEAK = 0.0001
EXTENSIONS = {
    ".wav": "wav", ".wave": "wav", ".mp3": "mp3", ".flac": "flac",
    ".m4a": "m4a", ".mp4": "m4a", ".webm": "webm",
    ".ogg": "ogg", ".oga": "ogg", ".opus": "ogg",
}
DEMUXERS = {"m4a": "mov", "webm": "matroska"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class AudioError(ValueError):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


@lru_cache(maxsize=1)
def ffmpeg_executable():
    """Detect the bundled binary or an IMAGEIO_FFMPEG_EXE override."""
    try:
        import imageio_ffmpeg

        executable = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [executable, "-version"], check=True, timeout=5, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW,
        )
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise AudioError("FFmpeg decoder is unavailable", 503) from exc
    return executable


def audio_format(filename):
    extension = Path(filename).suffix.lower()
    if extension not in EXTENSIONS:
        raise AudioError("Unsupported audio format. Use WAV, MP3, FLAC, M4A, WebM or Ogg.", 415)
    return EXTENSIONS[extension]


def decode_audio(path, format_name, *, max_seconds=MAX_SECONDS):
    """Decode one local audio stream to float32 mono without unbounded output.

    The byte limit is based on the configured maximum duration, so long-audio
    support can be enabled by raising runtime config without changing code.
    """
    import numpy as np

    with path.open("rb") as stream:
        header = stream.read(12)
    if not header:
        raise AudioError("Audio file is empty")
    signatures = {
        "wav": header[:4] in (b"RIFF", b"RF64", b"RIFX") and header[8:] == b"WAVE",
        "mp3": header.startswith(b"ID3") or (
            len(header) > 1 and header[0] == 255 and header[1] & 0xE0 == 0xE0
        ),
        "flac": header.startswith(b"fLaC"),
        "m4a": header[4:8] == b"ftyp",
        "webm": header.startswith(bytes.fromhex("1a45dfa3")),
        "ogg": header.startswith(b"OggS"),
    }
    if not signatures[format_name]:
        raise AudioError("Audio content is corrupt or does not match its file extension")
    demuxer = DEMUXERS.get(format_name, format_name)
    max_samples = int(max_seconds) * RATE
    # Allow a tiny ffmpeg decode overrun, but enforce the configured duration limit.
    byte_limit = max_samples * 4
    decode_byte_limit = (max_samples + RATE // 10) * 4
    command = [
        ffmpeg_executable(), "-nostdin", "-v", "error", "-xerror",
        "-protocol_whitelist", "file", "-f", demuxer, "-threads", "1",
        *(["-enable_drefs", "0", "-use_absolute_path", "0"] if demuxer == "mov" else []),
        "-i", str(path), "-map", "0:a:0", "-vn", "-sn", "-dn",
        "-t", str(max_seconds + 0.1), "-fs", str(decode_byte_limit),
        "-ac", "1", "-ar", str(RATE),
        "-c:a", "pcm_f32le", "-f", "f32le", "pipe:1",
    ]
    try:
        with TemporaryFile() as output:
            result = subprocess.run(command, stdout=output, stderr=subprocess.DEVNULL,
                                    timeout=decode_timeout_seconds(max_seconds), creationflags=NO_WINDOW)
            size = output.seek(0, 2)
            if result.returncode or size % 4:
                raise AudioError("Audio is corrupt or contains no readable audio track")
            if size > byte_limit:
                raise AudioError(f"Audio exceeds the {max_seconds}-second duration limit", 413)
            output.seek(0)
            samples = np.fromfile(output, dtype="<f4")
    except subprocess.TimeoutExpired as exc:
        raise AudioError("Audio decoding exceeded the time limit") from exc
    except OSError as exc:
        raise AudioError("FFmpeg decoder is unavailable", 503) from exc
    if not len(samples) or not np.isfinite(samples).all():
        raise AudioError("Audio contains no valid samples")
    if np.max(np.abs(samples)) <= SILENCE_PEAK:
        raise AudioError("Audio is silent or too quiet to analyze")
    return samples


def overlapping_windows(length, window, hop):
    """Return half-open windows including the final sample."""
    if length <= window:
        return [(0, length)]
    end_start = length - window
    starts = list(range(0, end_start + 1, hop))
    if starts[-1] != end_start:
        starts.append(end_start)
    return [(start, start + window) for start in starts]


def audio_preview(samples):
    """Display the full recording while preserving the original model input."""
    import librosa
    import numpy as np
    from PIL import Image
    from audio.features import display_chunks, pool_frames

    peak = np.max(np.abs(samples))
    gain = min(10.0, 0.99 / float(peak))
    waveform = [
        [round(float(chunk.min()) * gain, 5), round(float(chunk.max()) * gain, 5)]
        for chunk in np.array_split(samples, min(512, len(samples)))
    ]
    mel = np.concatenate([
        pool_frames(librosa.feature.melspectrogram(
            y=np.pad(chunk, (0, max(0, 512 - len(chunk)))), sr=RATE, n_fft=512,
            hop_length=256, n_mels=64,
        ), columns)
        for chunk, columns in display_chunks(samples, RATE, 256, 768)
    ], axis=1)
    db = librosa.power_to_db(mel, ref=np.max, top_db=80)
    pixels = np.rint((np.flipud(db) + 80) * (255 / 80)).clip(0, 255).astype(np.uint8)
    image = Image.fromarray(pixels)
    if image.width > 768:
        image = image.resize((768, 64), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return {
        "sample_rate": RATE,
        "start_seconds": 0,
        "end_seconds": len(samples) / RATE,
        "waveform": waveform,
        "mel_spectrogram_png_base64": b64encode(buffer.getvalue()).decode("ascii"),
        "segments": [
            {"start_seconds": left / RATE, "end_seconds": right / RATE}
            for left, right in overlapping_windows(len(samples), 4 * RATE, 2 * RATE)
        ],
    }
