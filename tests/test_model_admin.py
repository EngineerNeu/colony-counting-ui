"""Administrative tests use fake bytes/mocked inspection, never a model fixture."""
import base64
import hashlib

import pytest

import model_admin
import model_management
from model_admin import process_admin
from model_management import MODEL_FILENAME, ModelRegistrationError, model_path


def upload(raw=b'fake-model', **overrides):
    return {'operation': 'register', 'filename': MODEL_FILENAME, 'confirmed': True,
            'content': base64.b64encode(raw).decode(), **overrides}


def test_missing_and_invalid_status(tmp_path):
    assert process_admin({'operation': 'status'}, tmp_path) == {'status': 'missing'}
    target = model_path(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(b'not-onnx')
    assert process_admin({'operation': 'status'}, tmp_path) == {'status': 'invalid'}


@pytest.mark.parametrize('values', [
    {'filename': 'holdout123_other.onnx'}, {'filename': '../yolo11n_aug_v1.onnx'},
    {'confirmed': False}, {'confirmed': 'true'}, {'content': '!!!'},
    {'content': ''}, {'operation': 'delete'},
])
def test_rejected_upload_never_writes(tmp_path, values):
    with pytest.raises(ValueError):
        process_admin(upload(**values), tmp_path)
    assert not model_path(tmp_path).exists()


def test_bounded_base64(tmp_path, monkeypatch):
    monkeypatch.setattr(model_admin, 'MAX_MODEL_BYTES', 2)
    with pytest.raises(ValueError):
        process_admin(upload(b'too-long'), tmp_path)
    assert not model_path(tmp_path).exists()


def test_invalid_upload_preserves_existing_and_no_path_in_error(tmp_path):
    target = model_path(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(b'existing-model')
    with pytest.raises(ValueError) as caught:
        process_admin(upload(b'not-onnx'), tmp_path)
    assert str(tmp_path) not in str(caught.value)
    assert target.read_bytes() == b'existing-model'
    assert list(target.parent.iterdir()) == [target]


def test_mocked_registration_and_status(tmp_path, monkeypatch):
    shapes = ((1, 3, 640, 640), (1, 5, 8400))
    def inspect(content):
        assert isinstance(content, bytes)
        # Validation must happen before any temporary file exists.
        assert not model_path(tmp_path).parent.exists()
        return shapes
    monkeypatch.setattr(model_management, 'inspect_model', inspect)
    result = process_admin(upload(), tmp_path)
    assert result['status'] == 'ready'
    assert result['sha256'] == hashlib.sha256(b'fake-model').hexdigest()
    assert model_path(tmp_path).read_bytes() == b'fake-model'
    monkeypatch.setattr(model_admin, 'inspect_model', lambda content: shapes)
    assert process_admin({'operation': 'status'}, tmp_path) == result


def test_write_error_is_generic(tmp_path, monkeypatch):
    def fail(*args):
        raise PermissionError('private-path')
    monkeypatch.setattr(model_admin, 'register_model', fail)
    with pytest.raises(ValueError, match='書き込み権限') as caught:
        process_admin(upload(), tmp_path)
    assert 'private-path' not in str(caught.value)


def test_replace_failure_cleans_temporary_file(tmp_path, monkeypatch):
    target = model_path(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(b'existing-model')
    monkeypatch.setattr(model_management, 'inspect_model', lambda content: ((1, 3, 640, 640), (1, 5, 8400)))
    def fail(*args):
        raise OSError('disk error')
    monkeypatch.setattr(model_management.os, 'replace', fail)
    with pytest.raises(OSError):
        model_management.register_model(tmp_path, MODEL_FILENAME, b'new-model')
    assert target.read_bytes() == b'existing-model'
    assert list(target.parent.iterdir()) == [target]


def test_inspection_failure_creates_no_directory(tmp_path, monkeypatch):
    def fail(content):
        raise ModelRegistrationError('bad shape')
    monkeypatch.setattr(model_management, 'inspect_model', fail)
    with pytest.raises(ValueError):
        process_admin(upload(), tmp_path)
    assert not model_path(tmp_path).parent.exists()
