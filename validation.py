"""Ground-truth parsing and dataset-level colony-count validation metrics."""
import math
import re
from dataclasses import dataclass

import numpy as np

IOU_THRESHOLD = 0.5
RESERVED_TEST_GROUP = re.compile(
    r"(^|[/_.-])sp(?:01|09|17|19)(?=$|[/_.-])", re.IGNORECASE
)


def contains_reserved_test_group(paths: list[str]) -> bool:
    return any(
        RESERVED_TEST_GROUP.search(path.replace("\\", "/")) for path in paths
    )


@dataclass(frozen=True)
class BoxMetrics:
    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self) -> float:
        denominator = self.true_positives + self.false_positives
        return self.true_positives / denominator if denominator else 0.0

    @property
    def recall(self) -> float:
        denominator = self.true_positives + self.false_negatives
        return self.true_positives / denominator if denominator else 0.0

    @property
    def f1(self) -> float:
        denominator = self.precision + self.recall
        return 2 * self.precision * self.recall / denominator if denominator else 0.0


@dataclass(frozen=True)
class CountMetrics:
    image_count: int
    mae: float
    rmse: float
    exact_match_rate: float


def parse_yolo_labels(label_text: str, image_shape: tuple[int, ...]) -> np.ndarray:
    """Parse normalized class-center-x/y-width/height labels to image-pixel xyxy."""
    if len(image_shape) < 2:
        raise ValueError("画像サイズが不正です。")
    image_height, image_width = image_shape[:2]
    if image_height < 1 or image_width < 1:
        raise ValueError("画像サイズが不正です。")

    boxes = []
    for line_number, line in enumerate(label_text.splitlines(), start=1):
        fields = line.split()
        if not fields:
            continue
        if len(fields) != 5:
            raise ValueError(f"{line_number}行目は class x y width height の5項目が必要です。")
        try:
            class_id = int(fields[0])
            center_x, center_y, width, height = map(float, fields[1:])
        except ValueError as exc:
            raise ValueError(f"{line_number}行目のラベル形式が不正です。") from exc
        if class_id != 0:
            raise ValueError(f"{line_number}行目に未対応のクラスID {class_id} があります。")
        values = (center_x, center_y, width, height)
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f"{line_number}行目に有限でない座標があります。")
        if not all(0 <= value <= 1 for value in values) or width <= 0 or height <= 0:
            raise ValueError(f"{line_number}行目の正規化座標は範囲外です。")

        x1 = (center_x - width / 2) * image_width
        y1 = (center_y - height / 2) * image_height
        x2 = (center_x + width / 2) * image_width
        y2 = (center_y + height / 2) * image_height
        boxes.append(
            (
                np.clip(x1, 0, image_width),
                np.clip(y1, 0, image_height),
                np.clip(x2, 0, image_width),
                np.clip(y2, 0, image_height),
            )
        )
    return np.asarray(boxes, dtype=np.float32).reshape(-1, 4)


def count_box_matches(
    predicted_boxes: np.ndarray,
    ground_truth_boxes: np.ndarray,
    iou_threshold: float = IOU_THRESHOLD,
) -> BoxMetrics:
    """Greedily match each detection and label at most once by IoU."""
    if not 0 <= iou_threshold <= 1:
        raise ValueError("IoU閾値は0から1の範囲で指定してください。")
    predicted = np.asarray(predicted_boxes, dtype=np.float64).reshape(-1, 4)
    ground_truth = np.asarray(ground_truth_boxes, dtype=np.float64).reshape(-1, 4)
    if not np.isfinite(predicted).all() or not np.isfinite(ground_truth).all():
        raise ValueError("ボックス座標に有限でない値があります。")

    if not len(predicted) or not len(ground_truth):
        true_positives = 0
    else:
        top_left = np.maximum(predicted[:, None, :2], ground_truth[None, :, :2])
        bottom_right = np.minimum(predicted[:, None, 2:], ground_truth[None, :, 2:])
        intersection_size = np.maximum(bottom_right - top_left, 0)
        intersection = intersection_size[:, :, 0] * intersection_size[:, :, 1]
        predicted_size = np.maximum(predicted[:, 2:] - predicted[:, :2], 0)
        ground_truth_size = np.maximum(ground_truth[:, 2:] - ground_truth[:, :2], 0)
        predicted_area = predicted_size[:, 0] * predicted_size[:, 1]
        ground_truth_area = ground_truth_size[:, 0] * ground_truth_size[:, 1]
        union = predicted_area[:, None] + ground_truth_area[None, :] - intersection
        ious = intersection / np.maximum(union, 1e-12)

        candidates = [
            (float(ious[pred_index, truth_index]), pred_index, truth_index)
            for pred_index, truth_index in zip(*np.where(ious >= iou_threshold))
        ]
        candidates.sort(reverse=True)
        matched_predictions = set()
        matched_truth = set()
        for _, pred_index, truth_index in candidates:
            if pred_index in matched_predictions or truth_index in matched_truth:
                continue
            matched_predictions.add(pred_index)
            matched_truth.add(truth_index)
        true_positives = len(matched_predictions)

    return BoxMetrics(
        true_positives=true_positives,
        false_positives=len(predicted) - true_positives,
        false_negatives=len(ground_truth) - true_positives,
    )


def summarize_counts(
    ground_truth_counts: list[int], predicted_counts: list[int]
) -> CountMetrics:
    if not ground_truth_counts or len(ground_truth_counts) != len(predicted_counts):
        raise ValueError("正解数と推定数は1件以上、同じ件数が必要です。")
    if any(count < 0 for count in ground_truth_counts + predicted_counts):
        raise ValueError("コロニー数は0以上である必要があります。")
    errors = np.asarray(predicted_counts, dtype=np.float64) - np.asarray(
        ground_truth_counts, dtype=np.float64
    )
    return CountMetrics(
        image_count=len(errors),
        mae=float(np.mean(np.abs(errors))),
        rmse=float(np.sqrt(np.mean(errors**2))),
        exact_match_rate=float(np.mean(errors == 0)),
    )
