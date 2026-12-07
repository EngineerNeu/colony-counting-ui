"""Single-class YOLO11 ONNX detector. CPU-only, no Ultralytics runtime required."""
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Detection:
    boxes: np.ndarray  # Nx4 xyxy in original image pixels
    scores: np.ndarray  # N confidence scores

    @property
    def count(self) -> int:
        return len(self.scores)


def preprocess(bgr: np.ndarray, size: int = 640):
    if bgr is None or bgr.ndim != 3 or bgr.shape[2] != 3:
        raise ValueError("Expected a BGR image with 3 channels")
    h, w = bgr.shape[:2]
    if h < 1 or w < 1:
        raise ValueError("Image has invalid dimensions")
    ratio = min(size / h, size / w)
    nw, nh = round(w * ratio), round(h * ratio)
    dw, dh = size - nw, size - nh
    left, right = round(dw / 2 - .1), round(dw / 2 + .1)
    top, bottom = round(dh / 2 - .1), round(dh / 2 + .1)
    resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    padded = cv2.copyMakeBorder(resized, top, bottom, left, right,
                                cv2.BORDER_CONSTANT, value=(114, 114, 114))
    rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
    tensor = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
    return tensor, ratio, left, top


def nms_numpy(boxes: np.ndarray, scores: np.ndarray, threshold: float, max_det: int = 1500):
    if len(boxes) == 0:
        return np.empty(0, dtype=np.int64)
    order = np.argsort(-scores, kind="stable")
    area = np.maximum(boxes[:, 2] - boxes[:, 0], 0) * np.maximum(boxes[:, 3] - boxes[:, 1], 0)
    keep = []
    while len(order) and len(keep) < max_det:
        i = int(order[0])
        keep.append(i)
        other = order[1:]
        if not len(other):
            break
        tl = np.maximum(boxes[i, :2], boxes[other, :2])
        br = np.minimum(boxes[i, 2:], boxes[other, 2:])
        wh = np.maximum(br - tl, 0)
        inter = wh[:, 0] * wh[:, 1]
        iou = inter / np.maximum(area[i] + area[other] - inter, 1e-9)
        order = other[iou <= threshold]
    return np.asarray(keep, dtype=np.int64)


class ColonyONNXDetector:
    def __init__(self, model_path: str | Path, conf: float, iou: float, imgsz: int = 640):
        import onnxruntime as ort  # lazy import, tests work without runtime
        model_path = Path(model_path)
        if not model_path.is_file():
            raise FileNotFoundError(f"ONNX model missing: {model_path}")
        self.session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.conf, self.iou, self.imgsz = conf, iou, imgsz

    def predict(self, bgr: np.ndarray) -> Detection:
        h, w = bgr.shape[:2]
        tensor, ratio, left, top = preprocess(bgr, self.imgsz)
        raw = self.session.run(None, {self.input_name: tensor})[0]
        if raw.ndim != 3 or raw.shape[0] != 1 or raw.shape[1] != 5:
            raise ValueError(f"Unexpected ONNX output {raw.shape}; expected [1,5,N]")
        pred = raw[0].T
        pred = pred[pred[:, 4] > self.conf]
        if not len(pred):
            return Detection(np.empty((0, 4), dtype=np.float32), np.empty(0, dtype=np.float32))
        xywh = pred[:, :4]
        box = np.column_stack((xywh[:, 0] - xywh[:, 2] / 2,
                               xywh[:, 1] - xywh[:, 3] / 2,
                               xywh[:, 0] + xywh[:, 2] / 2,
                               xywh[:, 1] + xywh[:, 3] / 2))
        scores = pred[:, 4]
        chosen = nms_numpy(box, scores, self.iou)
        box = box[chosen].copy()
        scores = scores[chosen].copy()
        box[:, [0, 2]] = np.clip((box[:, [0, 2]] - left) / ratio, 0, w)
        box[:, [1, 3]] = np.clip((box[:, [1, 3]] - top) / ratio, 0, h)
        return Detection(box.astype(np.float32), scores.astype(np.float32))


def annotate(bgr: np.ndarray, detection: Detection) -> np.ndarray:
    out = bgr.copy()
    thickness = max(1, round(min(bgr.shape[:2]) / 1000))
    for x1, y1, x2, y2 in detection.boxes.astype(int):
        cv2.rectangle(out, (x1, y1), (x2, y2), (10, 80, 245), thickness)
    return out
