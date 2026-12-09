"""Shared synchronous and background prediction pipeline."""

from time import perf_counter

from audio.preprocessing import AudioError, decode_audio


def run_prediction(path, format_name, top_k, *, settings=None, stage=lambda _stage: None):
    started = perf_counter()

    def check_deadline():
        if settings is not None and perf_counter() - started >= settings.audio_prediction_timeout_seconds:
            raise AudioError("Analysis exceeded the processing time limit. Try a shorter recording.", 504)

    stage("decoding")
    max_seconds = settings.audio_max_duration_seconds if settings is not None else None
    decode_kwargs = {"max_seconds": max_seconds} if max_seconds is not None else {}
    samples = decode_audio(path, format_name, **decode_kwargs)
    decode_ms = (perf_counter() - started) * 1000
    stage("inference")
    from ml.pretrained import predict_recording

    options = {"options": settings.inference_options()} if settings is not None else {}
    result = predict_recording(samples, top_k=527, check_deadline=check_deadline, **options)
    return {**result, "decode_ms": decode_ms, "requested_top_k": top_k,
            "processing_ms": (perf_counter() - started) * 1000}
