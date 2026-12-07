import pytest

from quality_checks import assess


def test_zero_count_is_flagged_for_review():
    result = assess(0)

    assert result.count == 0
    assert result.reasons
    assert result.status == "要注意・参考値"


def test_positive_count_has_no_automatic_warning():
    result = assess(12)

    assert result.count == 12
    assert not result.reasons
    assert result.status == "参考値"


def test_negative_rejected():
    with pytest.raises(ValueError):
        assess(-1)
