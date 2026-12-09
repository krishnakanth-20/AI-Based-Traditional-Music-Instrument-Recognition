"""Populate the shared cache with the pinned checkpoint and optional ONNX export."""

import argparse

from huggingface_hub import snapshot_download

from ml.onnx_engine import artifact_path
from ml.pretrained import CACHE_DIR, MODEL_FILES, MODEL_ID, REVISION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("pytorch", "onnx"), default="pytorch")
    args = parser.parse_args()
    snapshot_download(MODEL_ID, revision=REVISION, local_dir=CACHE_DIR, allow_patterns=MODEL_FILES)
    if any(not (CACHE_DIR / filename).is_file() for filename in MODEL_FILES):
        raise SystemExit("Pinned checkpoint is incomplete. Check the shared model cache.")
    if args.backend == "onnx" and not artifact_path(CACHE_DIR, REVISION).is_file():
        from ml.export_onnx import main as export

        export()
    print(f"Prepared {MODEL_ID} revision {REVISION}")


if __name__ == "__main__":
    main()
