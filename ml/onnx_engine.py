"""CPU ONNX Runtime execution for the pinned AST feature tensor."""

import numpy as np


class OnnxUnavailable(RuntimeError):
    pass


def artifact_path(cache_dir, revision):
    return cache_dir / "onnx" / revision / "classifier.onnx"


class OnnxEngine:
    def __init__(self, path, revision, *, threads, optimize=True):
        try:
            import onnxruntime as ort
            from onnxruntime.capi.onnxruntime_pybind11_state import (
                EngineError, Fail, InvalidArgument, InvalidGraph, InvalidProtobuf,
                NoSuchFile, NotImplemented, RuntimeException,
            )
        except ImportError as exc:
            raise OnnxUnavailable("ONNX Runtime is unavailable") from exc
        self.errors = (EngineError, Fail, InvalidArgument, InvalidGraph, InvalidProtobuf,
                       NoSuchFile, NotImplemented, RuntimeException, OSError)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.graph_optimization_level = (
            ort.GraphOptimizationLevel.ORT_ENABLE_ALL if optimize
            else ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        )
        try:
            self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        except self.errors as exc:
            raise OnnxUnavailable("Could not initialize the ONNX artifact") from exc
        if self.session.get_modelmeta().custom_metadata_map.get("checkpoint_revision") != revision:
            raise OnnxUnavailable("The ONNX artifact does not match the configured checkpoint")
        inputs, outputs = self.session.get_inputs(), self.session.get_outputs()
        if (len(inputs) != 1 or inputs[0].name != "input_values"
                or inputs[0].type != "tensor(float)" or inputs[0].shape[1:] != [1024, 128]
                or len(outputs) != 1 or outputs[0].name != "logits"
                or outputs[0].shape[1:] != [527]):
            raise OnnxUnavailable("The ONNX artifact has an incompatible tensor contract")

    def __call__(self, features):
        try:
            logits = self.session.run(["logits"], {"input_values": features})[0]
        except self.errors as exc:
            raise OnnxUnavailable("ONNX Runtime could not execute the classifier") from exc
        if logits.shape != (len(features), 527) or not np.isfinite(logits).all():
            raise OnnxUnavailable("ONNX Runtime returned invalid logits")
        return logits
