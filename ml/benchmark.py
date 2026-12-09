"""Measure decode-to-prediction latency on portions of a licensed recording."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter

import numpy as np
import psutil
import soundfile as sf
import torch

from audio.prediction import run_prediction
from ml.pretrained import InferenceOptions


METRICS = ("processing_ms", "decode_ms", "audio_preprocess_ms",
           "feature_extraction_ms", "forward_ms", "postprocess_ms", "model_load_ms")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("pytorch", "onnx"), required=True)
    parser.add_argument("--seconds", type=int, choices=(5, 10, 30), required=True)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--torch-threads", type=int)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--disable-optimization", action="store_true")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    if args.torch_threads:
        torch.set_num_threads(args.torch_threads)
    options = InferenceOptions(args.backend, False, args.threads, args.batch,
                               not args.disable_optimization)

    class BenchmarkSettings:
        def inference_options(self):
            return options

    process = psutil.Process()
    mib = 1024 ** 2
    stopped = Event()
    peak = process.memory_info().rss

    def sample_memory():
        nonlocal peak
        while not stopped.wait(0.02):
            peak = max(peak, process.memory_info().rss)

    with TemporaryDirectory(dir="data") as directory, sf.SoundFile("data/demo/jazz-violin.ogg") as source:
        frames = source.read(args.seconds * source.samplerate, dtype="float32")
        if len(frames) != args.seconds * source.samplerate:
            raise ValueError("The demo recording is shorter than the requested excerpt")
        path = Path(directory) / "excerpt.wav"
        sf.write(path, frames, source.samplerate, subtype="FLOAT")
        sampler = Thread(target=sample_memory, daemon=True)
        sampler.start()
        try:
            cold_rss = process.memory_info().rss / mib
            cold = run_prediction(path, "wav", 5, settings=BenchmarkSettings())
            cold_peak = max(peak, process.memory_info().rss) / mib
            peak = process.memory_info().rss
            warm = [run_prediction(path, "wav", 5, settings=BenchmarkSettings())
                    for _ in range(args.repeats)]
        finally:
            stopped.set()
            sampler.join()
    print(json.dumps({
        **vars(args), "torch_threads_effective": torch.get_num_threads(),
        "cold": {key: cold[key] for key in METRICS},
        "warm": {key: {f"p{p}": float(np.percentile([result[key] for result in warm], p))
                       for p in (50, 95)} for key in METRICS},
        "cold_before_rss_mib": cold_rss, "cold_peak_rss_mib": cold_peak,
        "warm_peak_rss_mib": max(peak, process.memory_info().rss) / mib,
        "windows": cold["scored_windows"], "actual_backend": cold["inference_backend"],
    }))


if __name__ == "__main__":
    main()
