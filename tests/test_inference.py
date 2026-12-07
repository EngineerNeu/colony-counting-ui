import numpy as np

from inference import nms_numpy, preprocess


def test_preprocess_square_and_color():
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    img[0, 0] = [255, 0, 0]  # BGR blue
    tensor, ratio, left, top = preprocess(img)
    assert tensor.shape == (1, 3, 640, 640)
    assert np.isclose(tensor[0, 2, 0, 0], 1.0)
    assert ratio == 6.4 and left == top == 0


def test_preprocess_rectangle():
    tensor, ratio, left, top = preprocess(np.zeros((100, 200, 3), dtype=np.uint8))
    assert tensor.shape == (1, 3, 640, 640)
    assert ratio == 3.2 and left == 0 and top == 160


def test_nms_empty_and_overlap():
    assert len(nms_numpy(np.empty((0, 4)), np.empty(0), .5)) == 0
    boxes = np.array([[0, 0, 10, 10], [1, 1, 9, 9], [30, 30, 40, 40]], dtype=float)
    scores = np.array([.9, .8, .7])
    assert list(nms_numpy(boxes, scores, .5)) == [0, 2]
