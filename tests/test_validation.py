import numpy as np
import pytest

from validation import (
    contains_reserved_test_group,
    count_box_matches,
    parse_yolo_labels,
    summarize_counts,
)


def test_parse_yolo_labels_converts_normalized_center_boxes_to_pixels():
    boxes = parse_yolo_labels("0 0.5 0.5 0.25 0.5\n", (100, 200, 3))

    np.testing.assert_allclose(boxes, [[75, 25, 125, 75]])


def test_parse_yolo_labels_accepts_empty_files_as_zero_count():
    boxes = parse_yolo_labels("\n", (100, 200, 3))

    assert boxes.shape == (0, 4)


@pytest.mark.parametrize(
    "label",
    [
        "0 0.5 0.5 0.2",
        "1 0.5 0.5 0.2 0.2",
        "0 1.2 0.5 0.2 0.2",
        "0 0.5 0.5 -0.2 0.2",
        "0 nan 0.5 0.2 0.2",
    ],
)
def test_parse_yolo_labels_rejects_invalid_rows(label):
    with pytest.raises(ValueError):
        parse_yolo_labels(label, (100, 200, 3))


def test_box_matching_is_one_to_one_at_iou_threshold():
    truth = np.array([[0, 0, 10, 10], [20, 20, 30, 30]], dtype=float)
    predictions = np.array(
        [[0, 0, 10, 10], [0, 0, 10, 10], [40, 40, 50, 50]], dtype=float
    )

    metrics = count_box_matches(predictions, truth)

    assert (metrics.true_positives, metrics.false_positives, metrics.false_negatives) == (
        1,
        2,
        1,
    )
    assert metrics.precision == pytest.approx(1 / 3)
    assert metrics.recall == pytest.approx(1 / 2)
    assert metrics.f1 == pytest.approx(0.4)


def test_count_summary_reports_mae_rmse_and_exact_match_rate():
    metrics = summarize_counts([10, 0, 7], [8, 0, 10])

    assert metrics.image_count == 3
    assert metrics.mae == pytest.approx(5 / 3)
    assert metrics.rmse == pytest.approx((13 / 3) ** 0.5)
    assert metrics.exact_match_rate == pytest.approx(1 / 3)


def test_count_summary_rejects_mismatched_inputs():
    with pytest.raises(ValueError):
        summarize_counts([1, 2], [1])


@pytest.mark.parametrize("group", ["sp01", "SP09", "plate-sp17-01", "labels/sp19/a.txt"])
def test_reserved_original_test_groups_are_identified(group):
    assert contains_reserved_test_group([group])


@pytest.mark.parametrize("name", ["sp22", "asp01", "sp010", "plate01"])
def test_other_names_are_not_treated_as_reserved_groups(name):
    assert not contains_reserved_test_group([name])
