"""Export and validate the pinned AST classifier without replacing its extractor."""

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import onnx
import torch

from ml.pretrained import CACHE_DIR, REVISION, load_model


class Classifier(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, input_values):
        return self.model(input_values=input_values).logits


def main():
    from ml.onnx_engine import OnnxEngine, artifact_path

    destination = artifact_path(CACHE_DIR, REVISION)
    destination.parent.mkdir(parents=True, exist_ok=True)
    extractor, model = load_model()
    waveform = np.zeros(4 * extractor.sampling_rate, dtype=np.float32)
    features = extractor([waveform, waveform], sampling_rate=extractor.sampling_rate,
                         return_tensors="pt").input_values
    wrapper = Classifier(model).eval()
    with TemporaryDirectory(dir=destination.parent) as temporary, torch.no_grad():
        candidate = Path(temporary) / destination.name
        torch.onnx.export(
            wrapper, (features[:1],), candidate, dynamo=False, opset_version=17,
            input_names=["input_values"], output_names=["logits"],
            dynamic_axes={"input_values": {0: "batch"}, "logits": {0: "batch"}},
            external_data=False,
        )
        graph = onnx.load(candidate)
        onnx.helper.set_model_props(graph, {"checkpoint_revision": REVISION})
        onnx.checker.check_model(graph, full_check=True)
        onnx.save(graph, candidate)
        session = OnnxEngine(candidate, REVISION, threads=2)
        actual = session(features.numpy())
        np.testing.assert_allclose(actual, wrapper(features).numpy(), rtol=1e-4, atol=1e-4)
        del session
        candidate.replace(destination)
    print(f"Validated ONNX export: {destination}")


if __name__ == "__main__":
    main()
