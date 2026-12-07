import base64
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from inference import Detection
from web_bridge import decode_image, process


def encoded(width=32, height=24):
    ok, data = cv2.imencode('.png', np.zeros((height, width, 3), np.uint8))
    assert ok
    return base64.b64encode(data).decode()


def test_decode_and_reject_corruption():
    assert decode_image(encoded()).shape == (24, 32, 3)
    for value in ['', 'not-base64', base64.b64encode(b'not an image').decode()]:
        with pytest.raises(ValueError):
            decode_image(value)


def test_reject_large_dimensions():
    with pytest.raises(ValueError, match='8000'):
        decode_image(encoded(8001, 1))


def test_missing_model(tmp_path):
    with pytest.raises(ValueError, match='未配置'):
        process({'image': encoded()}, model=tmp_path / 'absent.onnx')


@pytest.mark.parametrize('extra', [{'decision': 'certified'}, {'notes': 'あ' * 2001},
                                   {'manual_count': -1}, {'manual_count': True}])
def test_invalid_metadata(extra):
    with pytest.raises(ValueError):
        process({'image': encoded(), **extra})


class FakeDetector:
    def __init__(self, path, conf, iou, imgsz):
        assert (conf, iou, imgsz) == (0.35, 0.45, 640)
        self.session = SimpleNamespace(
            get_inputs=lambda: [SimpleNamespace(type='tensor(float)', shape=[1, 3, 640, 640])],
            get_outputs=lambda: [SimpleNamespace(type='tensor(float)', shape=[1, 5, 8400])])

    def predict(self, image):
        return Detection(np.empty((0, 4), np.float32), np.empty(0, np.float32))


def test_zero_warning_and_pdf(tmp_path):
    model = tmp_path / 'placeholder'
    model.touch()
    result = process({'image': encoded(), 'report': True, 'notes': '合成画像の試験',
                      'manual_count': 3}, detector_factory=FakeDetector, model=model)
    assert result['count'] == 0
    assert '不在を意味' in result['reasons'][0]
    assert result['manual_count'] == 3
    assert result['decision'] == '判定を保留'
    assert base64.b64decode(result['pdf']).startswith(b'%PDF-')
    assert decode_image(result['overlay']).shape == (24, 32, 3)


def test_invalid_model_is_explicit(tmp_path):
    model = tmp_path / 'placeholder'
    model.touch()

    def fail(*args, **kwargs):
        raise RuntimeError('sensitive internal path')

    with pytest.raises(ValueError, match='モデルの形式') as error:
        process({'image': encoded()}, detector_factory=fail, model=model)
    assert 'sensitive' not in str(error.value)


def test_jpeg_supported():
    ok, data = cv2.imencode('.jpg', np.zeros((24, 32, 3), np.uint8))
    assert ok
    assert decode_image(base64.b64encode(data).decode()).shape == (24, 32, 3)


def test_encoded_byte_limit(monkeypatch):
    monkeypatch.setattr('web_bridge.MAX_BYTES', 8)
    with pytest.raises(ValueError, match='20 MB'):
        decode_image(encoded())


def test_report_count_uses_full_image_and_fixed_settings(tmp_path):
    from web_bridge import count_for_report
    model = tmp_path / 'placeholder'
    model.write_bytes(b'fake-model')
    class FullImageDetector(FakeDetector):
        def predict(self, image):
            assert image.shape == (1700, 1800, 3)
            return super().predict(image)
    result = count_for_report({'image':'data:image/png;base64,' + encoded(1800, 1700),
                               'demoOnly':True}, detector_factory=FullImageDetector, model=model)
    analysis = result['analysis']
    assert analysis['candidateCount'] == 0
    assert analysis['aiUsed'] == '使用'
    assert (analysis['confidence'], analysis['nms'], analysis['inputSize'], analysis['maxDet']) == (0.35, 0.45, 640, 1500)
    assert analysis['analysisSource'] == 'このアプリのCPU AI計数'
    assert 'sha256:' in analysis['checkpoint']
    overlay = decode_image(analysis['overlayImage'].split(',',1)[1])
    assert max(overlay.shape[:2]) == 1600
    assert '不在を意味' in result['reasons'][0]
    assert 'confirmedCount' not in analysis


@pytest.mark.parametrize('payload', [
    {'demoOnly':False,'image':'data:image/png;base64,'},
    {'demoOnly':True,'image':'data:image/png;base64,AAAA'},
    {'demoOnly':True,'image':'data:image/jpeg;base64,' + encoded()},
])
def test_report_count_rejects_unconfirmed_or_invalid_image(payload):
    from web_bridge import count_for_report
    with pytest.raises(ValueError):
        count_for_report(payload)


def test_report_count_missing_or_changed_model(tmp_path):
    from web_bridge import count_for_report
    model = tmp_path / 'placeholder'
    payload = {'image':'data:image/png;base64,' + encoded(), 'demoOnly':True}
    with pytest.raises(ValueError, match='未配置'):
        count_for_report(payload, model=model)
    model.write_bytes(b'first')
    class ChangingDetector(FakeDetector):
        def predict(self, image):
            model.write_bytes(b'changed')
            return super().predict(image)
    with pytest.raises(ValueError, match='変更'):
        count_for_report(payload,detector_factory=ChangingDetector,model=model)
