"""Exploratory triage rules, not calibrated quality or safety guarantees."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CountAssessment:
    count: int
    reasons: tuple[str, ...]
    status: str


def assess(count: int) -> CountAssessment:
    if count < 0:
        raise ValueError("Count must be nonnegative")
    reasons = ()
    if count == 0:
        reasons = (
            "モデルが0個と判定しました。コロニー不在を意味するものではありません。画像を確認し、必要に応じて再撮影してください。",
        )
    status = "要注意・参考値" if reasons else "参考値"
    return CountAssessment(count, reasons, status)
