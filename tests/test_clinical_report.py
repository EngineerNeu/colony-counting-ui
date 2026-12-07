"""Only fictional records and generated images; no original dataset is used."""

import base64
from copy import deepcopy
from io import BytesIO

import pytest
from PIL import Image
from pypdf import PdfReader

from clinical_report import (
    AI_NOTICE,
    DISCLAIMER,
    SCHEMA,
    image_bytes,
    make_clinical_pdf,
    validate_report,
)


def row(group):
    return {f["key"]: f.get("options", [""])[0] for f in SCHEMA[group]["fields"]}


def demo():
    data = dict(version="1.0", demoOnly=True, status="draft")
    for group in ["institution", "patient", "specimen", "findings", "review"]:
        data[group] = row(group)
    data["institution"].update(
        hospital="架空病院（デモ）",
        reportId="DEMO-001",
        requestId="REQ-DEMO",
        department="架空診療科",
        physician="架空医師",
    )
    data["patient"].update(patientId="DEMO-P", name="架空 太郎")
    data["specimen"].update(specimenId="DEMO-S", kind="その他")
    data["review"]["author"] = "架空作成者"
    data["cultures"] = [dict(row("culture"), cultureId="C1", medium="模擬培地")]
    data["plates"] = [
        dict(
            row("plate"),
            plateId="P1",
            cultureId="C1",
            aiUsed="使用",
            candidateCount=12,
            addedCount=1,
            excludedCount=2,
            confirmedCount=11,
        )
    ]
    data["morphologies"] = []
    return data


def approved():
    data = demo()
    data["status"] = "approved_demo"
    data["review"].update(
        reviewer="架空確認者",
        reviewedAt="2026-12-02T09:00",
        approver="架空承認者",
        approvedAt="2026-12-02T10:00",
    )
    data["plates"][0].update(
        reviewStatus="確認済み",
        visibility="良好",
        blur="なし",
        merged="なし",
        artifacts="なし",
        difficult="なし",
    )
    return data


def text(pdf):
    return "".join(
        page.extract_text() for page in PdfReader(BytesIO(pdf)).pages
    ).replace("\n", "")


def test_draft_pdf_separates_candidate_and_unconfirmed_and_all_pages_a4():
    pdf, issues = make_clinical_pdf(demo())
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) >= 2
    assert issues
    output = text(pdf)
    for expected in [
        "架空病院",
        "架空診療科",
        "架空医師",
        "DEMO-P",
        "DEMO-S",
        "模擬培地",
        "自動検出候補数",
        "未確認（確定値なし）",
        "未実施",
        "帳票バージョン",
    ]:
        assert expected in output
    for omitted in ["未入力・未確認事項", "モデル・解析条件・トレーサビリティ", "AI使用時の注意書き", AI_NOTICE]:
        assert omitted not in output
    for page in reader.pages:
        assert DISCLAIMER in page.extract_text()
        assert float(page.mediabox.width) == pytest.approx(595.28, abs=0.1)
        assert float(page.mediabox.height) == pytest.approx(841.89, abs=0.1)


def test_approved_demo_keeps_disclaimer_and_confirmed_count():
    pdf, issues = make_clinical_pdf(approved())
    assert issues == []
    assert "デモ承認済み" in text(pdf)
    assert "自動検出候補数確認後計数画像／プレートID1211P1" in text(pdf).replace(" ", "")
    assert "CULTURE NOTE 2.0" in text(pdf)
    assert DISCLAIMER in text(pdf)


@pytest.mark.parametrize(
    "group,key,value",
    [
        ("institution", "priority", "bad"),
        ("patient", "age", -1),
        ("patient", "age", True),
        ("patient", "age", 1.5),
        ("patient", "birthDate", "2026-02-30"),
        ("patient", "birthDate", "2999-01-01"),
        ("institution", "requestedAt", "bad"),
        ("review", "author", "x" * 121),
        ("findings", "other", "x" * 2001),
        ("patient", "age", float("inf")),
    ],
)
def test_invalid_fields(group, key, value):
    data = demo()
    data[group][key] = value
    with pytest.raises(ValueError):
        validate_report(data)


@pytest.mark.parametrize(
    "key,value",
    [
        ("candidateCount", -1),
        ("candidateCount", 1.2),
        ("confidence", 1.1),
        ("excludedCount", 99),
        ("cultureId", "../missing"),
    ],
)
def test_invalid_plate(key, value):
    data = demo()
    data["plates"][0][key] = value
    with pytest.raises(ValueError):
        validate_report(data)


@pytest.mark.parametrize("state", ["reviewed", "approved_demo"])
def test_incomplete_state_rejected(state):
    data = demo()
    data["status"] = state
    with pytest.raises(ValueError):
        validate_report(data)


@pytest.mark.parametrize("key", ["reviewer", "reviewedAt", "approver", "approvedAt"])
def test_required_signoff(key):
    data = approved()
    data["review"][key] = ""
    with pytest.raises(ValueError):
        validate_report(data)


def test_dates_and_result_status_consistency():
    data = demo()
    data["specimen"].update(
        collectedAt="2026-12-03T10:00", receivedAt="2026-12-01T10:00"
    )
    with pytest.raises(ValueError):
        validate_report(data)
    data = demo()
    data["findings"]["identificationResult"] = "架空結果"
    with pytest.raises(ValueError):
        validate_report(data)
    data = demo()
    data["demoOnly"] = False
    with pytest.raises(ValueError):
        validate_report(data)
    data = demo()
    data["plates"] *= 11
    with pytest.raises(ValueError):
        validate_report(data)
    data = demo()
    data["plates"].append(deepcopy(data["plates"][0]))
    with pytest.raises(ValueError):
        validate_report(data)


def test_no_ai_and_zero_warning():
    data = demo()
    data["plates"][0].update(aiUsed="未使用", candidateCount="")
    assert AI_NOTICE not in text(make_clinical_pdf(data)[0])
    data["plates"][0].update(aiUsed="使用", candidateCount=0, excludedCount=0)
    assert "候補数0はコロニー不在を意味しません" in text(make_clinical_pdf(data)[0])


def synthetic_image(fmt="PNG", size=(64, 48)):
    buf = BytesIO()
    Image.new("RGB", size, "white" if fmt == "PNG" else "gray").save(buf, format=fmt)
    mime = "jpeg" if fmt == "JPEG" else fmt.lower()
    return f"data:image/{mime};base64," + base64.b64encode(buf.getvalue()).decode()


@pytest.mark.parametrize(
    "value",
    [
        "data:image/png;base64,AAAA",
        "javascript:alert(1)",
        "data:image/svg+xml;base64,AAAA",
        synthetic_image("GIF"),
        synthetic_image().replace("image/png", "image/jpeg"),
        synthetic_image(size=(8001, 1)),
    ],
)
def test_bad_images(value):
    with pytest.raises(ValueError):
        image_bytes(value)


def test_long_japanese_notes_and_images_no_truncation():
    data = demo()
    data["findings"]["other"] = "長い日本語の所見。" * 199 + "全文末尾マーカー"
    data["plates"][0]["originalImage"] = synthetic_image()
    data["plates"][0]["overlayImage"] = synthetic_image("JPEG")
    data["morphologies"] = [
        dict(
            row("morphology"), plateId="P1", color="白色（架空）", notes="<タグ>&の記録"
        )
    ]
    pdf, _ = make_clinical_pdf(data)
    assert "全文末尾マーカー" in text(pdf)
    assert "<タグ>&の記録" in text(pdf)
    assert sum(len(p.images) for p in PdfReader(BytesIO(pdf)).pages) >= 2


def test_pdf_original_honors_exif_orientation_like_cpu_decoder():
    raw = BytesIO()
    im = Image.new('RGB', (80, 40), 'white')
    exif = Image.Exif()
    exif[274] = 6
    im.save(raw, format='JPEG', exif=exif)
    encoded = base64.b64encode(raw.getvalue()).decode()
    data_url = 'data:image/jpeg;base64,' + encoded
    from web_bridge import decode_image
    original = Image.open(BytesIO(image_bytes(data_url)))
    decoded = decode_image(encoded)
    assert original.size == (decoded.shape[1], decoded.shape[0]) == (40, 80)
