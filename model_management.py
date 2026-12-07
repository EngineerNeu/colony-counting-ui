"""Local registration and validation of CPU ONNX colony-counting models."""
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

MODEL_FILENAME = "yolo11n_aug_v1.onnx"
MAX_MODEL_SIZE_MB = 20
MAX_MODEL_BYTES = MAX_MODEL_SIZE_MB * 1024 * 1024


class ModelRegistrationError(ValueError):
    """Raised when an uploaded file is not a supported colony-counting model."""


@dataclass(frozen=True)
class ModelInfo:
    size_bytes: int
    sha256: str
    input_shape: tuple
    output_shape: tuple


def model_path(model_dir: str | Path) -> Path:
    return Path(model_dir) / "onnx" / MODEL_FILENAME


def validate_model_io(inputs, outputs) -> tuple[tuple, tuple]:
    if len(inputs) != 1 or len(outputs) != 1:
        raise ModelRegistrationError("入出力が1つずつのONNXモデルを指定してください。")

    model_input = inputs[0]
    model_output = outputs[0]
    input_shape = tuple(model_input.shape)
    output_shape = tuple(model_output.shape)
    if model_input.type != "tensor(float)" or input_shape != (1, 3, 640, 640):
        raise ModelRegistrationError(
            "入力形式が対応していません。float32 [1,3,640,640] が必要です。"
        )
    if (
        model_output.type != "tensor(float)"
        or len(output_shape) != 3
        or output_shape[0] != 1
        or output_shape[1] != 5
        or (isinstance(output_shape[2], int) and output_shape[2] < 1)
    ):
        raise ModelRegistrationError(
            "出力形式が対応していません。[1,5,N] の float32 出力が必要です。"
        )
    return input_shape, output_shape


def inspect_model(path: str | Path | bytes) -> tuple[tuple, tuple]:
    import onnxruntime as ort

    if isinstance(path, bytes):
        content = path
    else:
        path = Path(path)
        if not path.is_file():
            raise ModelRegistrationError("モデルファイルがありません。")
        content = path.read_bytes()
    try:
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.log_severity_level = 4
        # Bytes prohibit resolving external tensor files relative to an upload path.
        session = ort.InferenceSession(
            content, sess_options=options, providers=["CPUExecutionProvider"]
        )
    except (
        OSError,
        RuntimeError,
        ValueError,
        ort.capi.onnxruntime_pybind11_state.Fail,
        ort.capi.onnxruntime_pybind11_state.InvalidArgument,
        ort.capi.onnxruntime_pybind11_state.InvalidGraph,
        ort.capi.onnxruntime_pybind11_state.InvalidProtobuf,
        ort.capi.onnxruntime_pybind11_state.RuntimeException,
    ) as exc:
        raise ModelRegistrationError("ONNXモデルを読み込めません。単体のONNXファイルを確認してください。") from exc

    return validate_model_io(session.get_inputs(), session.get_outputs())


def register_model(
    model_dir: str | Path, filename: str, content: bytes
) -> ModelInfo:
    target = model_path(model_dir)
    if Path(filename).suffix.lower() != ".onnx":
        raise ModelRegistrationError("拡張子が .onnx のモデルを選択してください。")
    if not content:
        raise ModelRegistrationError("選択したモデルファイルが空です。")
    if len(content) > MAX_MODEL_BYTES:
        raise ModelRegistrationError(
            f"モデルファイルは{MAX_MODEL_SIZE_MB} MB以下にしてください。"
        )

    # Validate before creating any file, including when the worker times out.
    input_shape, output_shape = inspect_model(content)
    digest = hashlib.sha256(content).hexdigest()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=target.parent, suffix=".tmp.onnx", delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(content)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        os.replace(temporary_path, target)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    return ModelInfo(len(content), digest, input_shape, output_shape)
