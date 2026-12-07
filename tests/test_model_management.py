import hashlib

import pytest

import model_management
from model_management import (
    ModelRegistrationError,
    model_path,
    register_model,
    validate_model_io,
)


class TensorInfo:
    def __init__(self, shape, tensor_type="tensor(float)"):
        self.shape = shape
        self.type = tensor_type


def test_model_path_uses_the_single_configured_checkpoint(tmp_path):
    assert model_path(tmp_path) == tmp_path / "onnx" / "yolo11n_aug_v1.onnx"


def test_validate_model_io_accepts_supported_yolo_contract():
    shapes = validate_model_io(
        [TensorInfo([1, 3, 640, 640])],
        [TensorInfo([1, 5, 8400])],
    )

    assert shapes == ((1, 3, 640, 640), (1, 5, 8400))


def test_validate_model_io_accepts_dynamic_detection_count():
    shapes = validate_model_io(
        [TensorInfo([1, 3, 640, 640])],
        [TensorInfo([1, 5, "num_detections"])],
    )

    assert shapes == ((1, 3, 640, 640), (1, 5, "num_detections"))


@pytest.mark.parametrize(
    ("inputs", "outputs", "message"),
    [
        ([TensorInfo([1, 3, 320, 320])], [TensorInfo([1, 5, 8400])], "入力形式"),
        ([TensorInfo([1, 3, 640, 640])], [TensorInfo([1, 6, 8400])], "出力形式"),
        (
            [TensorInfo([1, 3, 640, 640])],
            [TensorInfo([1, 5, 8400], "tensor(float16)")],
            "出力形式",
        ),
        (
            [TensorInfo([1, 3, 640, 640]), TensorInfo([1, 3, 640, 640])],
            [TensorInfo([1, 5, 8400])],
            "入出力",
        ),
    ],
)
def test_validate_model_io_rejects_incompatible_shapes(inputs, outputs, message):
    with pytest.raises(ModelRegistrationError, match=message):
        validate_model_io(inputs, outputs)


def test_inspect_model_rejects_malformed_onnx(tmp_path):
    path = tmp_path / "malformed.onnx"
    path.write_bytes(b"not an ONNX model")

    with pytest.raises(ModelRegistrationError, match="ONNXモデルを読み込めません"):
        model_management.inspect_model(path)


def test_register_model_validates_before_replacing_existing_model(tmp_path, monkeypatch):
    target = model_path(tmp_path)
    target.parent.mkdir()
    target.write_bytes(b"existing-model")

    def reject_model(_path):
        raise ModelRegistrationError("invalid output shape")

    monkeypatch.setattr(model_management, "inspect_model", reject_model)
    with pytest.raises(ModelRegistrationError, match="invalid output shape"):
        register_model(tmp_path, "replacement.onnx", b"new-model")

    assert target.read_bytes() == b"existing-model"
    assert list(target.parent.iterdir()) == [target]


def test_register_model_atomically_saves_validated_model(tmp_path, monkeypatch):
    monkeypatch.setattr(
        model_management,
        "inspect_model",
        lambda _path: ((1, 3, 640, 640), (1, 5, 8400)),
    )
    content = b"validated-onnx"

    info = register_model(tmp_path, "new-model.onnx", content)

    target = model_path(tmp_path)
    assert target.read_bytes() == content
    assert info.size_bytes == len(content)
    assert info.sha256 == hashlib.sha256(content).hexdigest()
    assert info.input_shape == (1, 3, 640, 640)
    assert info.output_shape == (1, 5, 8400)


@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("model.pt", b"not-onnx", "拡張子"),
        ("model.onnx", b"", "空です"),
    ],
)
def test_register_model_rejects_unsupported_upload(tmp_path, filename, content, message):
    with pytest.raises(ModelRegistrationError, match=message):
        register_model(tmp_path, filename, content)


def test_register_model_rejects_oversized_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(model_management, "MAX_MODEL_BYTES", 3)

    with pytest.raises(ModelRegistrationError, match="MB以下"):
        register_model(tmp_path, "model.onnx", b"large")
