"""Fixed-checkpoint web administration; never return uploaded paths or runtime details."""
import base64
import hashlib
from dataclasses import asdict
from pathlib import Path

from model_management import (
    MAX_MODEL_BYTES,
    MODEL_FILENAME,
    ModelRegistrationError,
    inspect_model,
    model_path,
    register_model,
)

MODEL_DIR = Path(__file__).parent / 'models'


def process_admin(payload, model_dir=MODEL_DIR):
    operation = payload.get('operation')
    if operation == 'status':
        target = model_path(model_dir)
        if not target.exists():
            return {'status': 'missing'}
        try:
            size = target.stat().st_size
            if not 0 < size <= MAX_MODEL_BYTES:
                return {'status': 'invalid'}
            content = target.read_bytes()
            input_shape, output_shape = inspect_model(content)
            return {'status': 'ready', 'size_bytes': len(content),
                    'sha256': hashlib.sha256(content).hexdigest(),
                    'input_shape': input_shape, 'output_shape': output_shape}
        except Exception:
            return {'status': 'invalid'}
    if operation != 'register':
        raise ValueError('管理操作が不正です。')
    if payload.get('filename') != MODEL_FILENAME or payload.get('confirmed') is not True:
        raise ValueError('指定チェックポイント yolo11n_aug_v1 の由来とファイル名を確認してください。')
    try:
        encoded = payload.get('content')
        if not isinstance(encoded, str) or len(encoded) > ((MAX_MODEL_BYTES + 2) // 3) * 4:
            raise ValueError()
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError('モデルデータが不正、または20 MiBを超えています。') from exc
    try:
        result = register_model(model_dir, MODEL_FILENAME, content)
    except ModelRegistrationError as exc:
        raise ValueError(str(exc)) from exc
    except OSError as exc:
        raise ValueError('モデルを保存できません。保存先の書き込み権限と空き容量を確認してください。') from exc
    except Exception as exc:
        raise ValueError('モデルの検証・登録に失敗しました。') from exc
    return {'status': 'ready', **asdict(result)}
