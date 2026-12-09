"""Run pretrained inference from the repository root."""

import argparse
import json

from ml.pretrained import InferenceOptions, predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", nargs="+", help="Audio files to classify")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--backend", choices=("pytorch", "onnx"), default="pytorch")
    parser.add_argument("--no-fallback", action="store_true", help="Fail if ONNX cannot run")
    args = parser.parse_args()
    for path in args.audio:
        try:
            result = predict(path, top_k=args.top_k, threshold=args.threshold,
                             options=InferenceOptions(args.backend, not args.no_fallback))
        except (OSError, RuntimeError, ValueError) as exc:
            parser.exit(1, f"{path}: {exc}\n")
        print(json.dumps({"audio": path, **result}, indent=2))


if __name__ == "__main__":
    main()
