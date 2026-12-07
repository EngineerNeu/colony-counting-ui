"""Bounded, memory-only JSON interface for the SvelteKit Node server."""
import base64
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

# Enforce decoder limits before OpenCV is imported.
os.environ['OPENCV_IO_MAX_IMAGE_PIXELS'] = str(8000 * 8000)
os.environ['OPENCV_IO_MAX_IMAGE_WIDTH'] = '8000'
os.environ['OPENCV_IO_MAX_IMAGE_HEIGHT'] = '8000'

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from inference import ColonyONNXDetector, annotate  # noqa: E402
from model_management import validate_model_io  # noqa: E402
from quality_checks import assess  # noqa: E402
from report import make_pdf  # noqa: E402

MAX_BYTES = 20 * 1024 * 1024
MODEL = Path(__file__).parent / 'models/onnx/yolo11n_aug_v1.onnx'
DECISIONS = ('参考値として記録', '判定を保留', '再撮影を予定')


def decode_image(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError('画像データが不正です。') from exc
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError('画像は1バイト以上20 MB以下にしてください。')
    try:
        with Image.open(BytesIO(raw)) as header:
            if header.format not in ('JPEG', 'PNG'):
                raise ValueError('JPEGまたはPNG画像を指定してください。')
            if max(header.size) > 8000:
                raise ValueError('画像の長辺は8000 px以下にしてください。')
            header.verify()
        # Keep the same OpenCV orientation handling as the original app.
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('画像を読み込めません。JPEG/PNGを確認してください。') from exc
    if image is None or max(image.shape[:2]) > 8000:
        raise ValueError('画像を読み込めないか、8000 pxを超えています。')
    return image


def process(payload, detector_factory=ColonyONNXDetector, model=MODEL):
    if not isinstance(payload, dict):
        raise ValueError('リクエストの形式が不正です。')
    metadata = {}
    for key, limit in [('sample_id', 100), ('operator', 100), ('notes', 2000)]:
        value = payload.get(key, '')
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f'{key}は{limit}文字以下で入力してください。')
        metadata[key] = value
    decision = payload.get('decision', DECISIONS[1])
    if decision not in DECISIONS:
        raise ValueError('結果の扱いを選んでください。')
    manual = payload.get('manual_count')
    if manual is not None and (type(manual) is not int or not 0 <= manual <= 1000000):
        raise ValueError('手動計数は0〜1000000の整数にしてください。')
    image = decode_image(payload.get('image', ''))
    if not model.is_file():
        raise ValueError('指定モデル yolo11n_aug_v1.onnx が未配置です。管理者に確認してください。')
    try:
        detector = detector_factory(model, conf=0.35, iou=0.45, imgsz=640)
        validate_model_io(detector.session.get_inputs(), detector.session.get_outputs())
        detection = detector.predict(image)
    except Exception as exc:
        raise ValueError('モデルの形式が不正、またはCPU推論に失敗しました。') from exc
    assessment = assess(detection.count)
    overlay = annotate(image, detection)
    overlay_mime = 'image/png'
    display_overlay = overlay
    if payload.get('compact_overlay'):
        scale = min(1, 1600 / max(overlay.shape[:2]))
        if scale < 1:
            display_overlay = cv2.resize(overlay, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        overlay_mime = 'image/jpeg'
        ok, png = cv2.imencode('.jpg', display_overlay, [cv2.IMWRITE_JPEG_QUALITY, 90])
    else:
        ok, png = cv2.imencode('.png', overlay)
    if not ok:
        raise ValueError('検出枠付き画像の生成に失敗しました。')
    result = {
        'count': detection.count, 'reasons': assessment.reasons,
        'overlay': base64.b64encode(png).decode(), 'overlay_mime': overlay_mime, 'decision': decision,
        'model': 'yolo11n_aug_v1', 'conf': 0.35, 'iou': 0.45,
        'manual_count': manual, **metadata,
    }
    if payload.get('report'):
        try:
            pdf = make_pdf(image, overlay, metadata['sample_id'], metadata['operator'],
                           metadata['notes'], detection.count, assessment.reasons,
                           decision, adjusted_count=manual)
            result['pdf'] = base64.b64encode(pdf).decode()
        except Exception:
            result['pdf_error'] = 'PDFを作成できませんでした。メモを短くして再実行してください。'
    return result


def count_for_report(payload, detector_factory=ColonyONNXDetector, model=MODEL):
    """Count the original full-resolution image; compact only the display overlay."""
    from clinical_report import image_bytes

    if payload.get('demoOnly') is not True:
        raise ValueError('架空データのみであることを確認してください。')
    original = payload.get('image')
    image_bytes(original)  # Same MIME/content/5 MiB/20 MP contract as the report.
    if not model.is_file():
        raise ValueError('指定モデル yolo11n_aug_v1.onnx が未配置です。ツール管理者画面で登録してください。')
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    result = process({'image': original.split(',', 1)[1], 'compact_overlay': True},
                     detector_factory=detector_factory, model=model)
    if digest != hashlib.sha256(model.read_bytes()).hexdigest():
        raise ValueError('処理中にモデルが変更されました。再計数してください。')
    return {'analysis': {
        'aiUsed': '使用', 'candidateCount': result['count'],
        'overlayImage': f"data:{result['overlay_mime']};base64,{result['overlay']}",
        'model': result['model'], 'checkpoint': f"{result['model']} / sha256:{digest}",
        'confidence': result['conf'], 'nms': result['iou'],
        'analyzedAt': datetime.now(timezone(timedelta(hours=9))).strftime('%Y-%m-%dT%H:%M'),
        'analysisSource': 'このアプリのCPU AI計数', 'inputSize': 640, 'maxDet': 1500,
    }, 'reasons': result['reasons']}


def main():
    try:
        raw = sys.stdin.buffer.read(29 * 1024 * 1024 + 1)
        if len(raw) > 29 * 1024 * 1024:
            raise ValueError('送信データが大きすぎます。')
        payload = json.loads(raw)
        if isinstance(payload, dict) and payload.get('kind') == 'clinical_report':
            from clinical_report import process_report
            result = process_report(payload)
        elif isinstance(payload, dict) and payload.get('kind') == 'clinical_count':
            result = count_for_report(payload)
        elif isinstance(payload, dict) and payload.get('kind') == 'model_admin':
            from model_admin import process_admin
            result = process_admin(payload)
        else:
            result = process(payload)
    except ValueError as exc:
        result = {'error': str(exc)}
    except Exception:
        result = {'error': '処理に失敗しました。実行環境を確認してください。'}
    sys.stdout.write(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()
