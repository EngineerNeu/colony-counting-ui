import numpy as np

from report import make_pdf


def test_make_pdf_generates_single_page_report():
    image = np.zeros((128, 160, 3), dtype=np.uint8)

    pdf = make_pdf(
        image_bgr=image,
        annotated_bgr=image,
        sample_id="SAMPLE-001",
        operator="担当者",
        notes="撮影状態を確認",
        ai_count=12,
        reasons=[],
        decision="判定を保留",
    )

    assert pdf.startswith(b"%PDF-")
    assert b"/Count 1" in pdf


def test_make_pdf_accepts_optional_report_fields_and_manual_count():
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    fields = {
        "patient_id": "P-001",
        "specimen_type": "培養検体",
        "medium": "標準寒天培地",
        "culture_temp": "35℃",
    }

    pdf = make_pdf(
        image_bgr=image,
        annotated_bgr=image,
        sample_id="SAMPLE-002",
        operator="担当者",
        notes="確認用メモ",
        ai_count=8,
        reasons=[],
        decision="参考値として記録",
        adjusted_count=7,
        fields=fields,
    )

    assert pdf.startswith(b"%PDF-")
    assert b"/Count 1" in pdf
