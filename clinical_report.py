"""Memory-only research/education report validation and paginated PDF output."""

import base64
import json
import math
import re
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from PIL import ImageOps
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    HRFlowable,
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from report import FONT, _register_font

INK = colors.HexColor("#203A4B")
ACCENT = colors.HexColor("#176F76")
RULE = colors.HexColor("#DBE5E9")
MUTED = colors.HexColor("#637785")
TINT = colors.HexColor("#F0F7F7")

SCHEMA = json.loads((Path(__file__).parent / "src/lib/reports/fields.json").read_text())
STATES = {
    "draft": "下書き",
    "review_pending": "確認待ち",
    "reviewed": "検査者確認済み",
    "approved_demo": "デモ承認済み",
}
DISCLAIMER = "研究・教育用／臨床診断には使用不可"
AI_NOTICE = (
    "本報告書のコロニー候補数の算出にはAI画像解析を使用しました。"
    "誤検出・見逃しの可能性があるため、検査者による確認状況と確認後計数を併せて参照してください。"
)
INTEGER_KEYS = {
    "age",
    "candidateCount",
    "addedCount",
    "excludedCount",
    "confirmedCount",
    "estimatedCount",
}
REQUIRED = {
    "institution": ["hospital", "requestId", "reportId"],
    "patient": ["patientId", "name"],
    "specimen": ["specimenId", "kind"],
    "review": ["author"],
}


def filled(value):
    return value is not None and str(value).strip() not in ("", "未入力")


def image_bytes(value):
    if not isinstance(value, str) or not value.startswith(
        ("data:image/png;base64,", "data:image/jpeg;base64,")
    ):
        raise ValueError("画像はPNG/JPEG形式で指定してください。")
    prefix, encoded = value.split(",", 1)
    try:
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > 5 * 1024 * 1024:
            raise ValueError()
        with PILImage.open(BytesIO(raw)) as im:
            expected = "PNG" if "image/png;" in prefix else "JPEG"
            if (
                im.format != expected
                or max(im.size) > 8000
                or im.width * im.height > 20_000_000
            ):
                raise ValueError()
            im.verify()
        # Decode fully and re-encode: discard metadata and reject broken pixel data.
        with PILImage.open(BytesIO(raw)) as im:
            im.load()
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1600, 1600))
            output = BytesIO()
            im.save(output, format="PNG")
            return output.getvalue()
    except Exception as exc:
        raise ValueError(
            "画像を読み込めません。PNG/JPEG、5 MiB以下、長辺8000 px・2000万画素以下にしてください。"
        ) from exc


def validate_report(data):
    if (
        not isinstance(data, dict)
        or data.get("version") != "1.0"
        or data.get("demoOnly") is not True
    ):
        raise ValueError(
            "架空データのみを入力したことを確認してください（帳票version: 1.0）。"
        )
    if data.get("status") not in STATES:
        raise ValueError("報告状態が不正です。")
    allowed = {
        "version",
        "demoOnly",
        "status",
        "institution",
        "patient",
        "specimen",
        "findings",
        "review",
        "cultures",
        "plates",
        "morphologies",
    }
    if set(data) - allowed:
        raise ValueError("未対応の報告書項目があります。")
    rows = []
    for key in ["institution", "patient", "specimen", "findings", "review"]:
        rows.append((key, data.get(key)))
    for key, group in [
        ("cultures", "culture"),
        ("plates", "plate"),
        ("morphologies", "morphology"),
    ]:
        items = data.get(key)
        if (
            not isinstance(items, list)
            or len(items) > 10
            or (key != "morphologies" and not items)
        ):
            raise ValueError(
                "培養条件・プレートは1〜10行、形態所見は0〜10行で指定してください。"
            )
        rows.extend((group, row) for row in items)
    images = {}
    for group, row in rows:
        if not isinstance(row, dict):
            raise ValueError("入力行の形式が不正です。")
        fields = SCHEMA[group]["fields"]
        keys = {f["key"] for f in fields}
        if group == "plate":
            keys |= {"originalImage", "overlayImage"}
        if set(row) - keys:
            raise ValueError("未対応の入力項目があります。")
        for f in fields:
            v = row.get(f["key"])
            if v is None or v == "":
                continue
            if f["type"] == "number":
                if (
                    type(v) not in (int, float)
                    or not math.isfinite(v)
                    or not f["min"] <= v <= f["max"]
                ):
                    raise ValueError(f"{f['label']}の数値範囲が不正です。")
                if f["key"] in INTEGER_KEYS and int(v) != v:
                    raise ValueError(f"{f['label']}は非負の整数にしてください。")
            elif not isinstance(v, str) or len(v) > f["maxLength"]:
                raise ValueError(f"{f['label']}の文字数・形式が不正です。")
            elif f["type"] == "select" and v not in f["options"]:
                raise ValueError(f"{f['label']}の選択肢が不正です。")
            elif f["type"] in ("datetime-local", "date"):
                try:
                    pattern = (
                        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}"
                        if f["type"] == "datetime-local"
                        else r"\d{4}-\d{2}-\d{2}"
                    )
                    if not re.fullmatch(pattern, v):
                        raise ValueError()
                    datetime.strptime(
                        v,
                        "%Y-%m-%dT%H:%M"
                        if f["type"] == "datetime-local"
                        else "%Y-%m-%d",
                    )
                except ValueError as exc:
                    raise ValueError(f"{f['label']}の日時が不正です。") from exc
        if group == "plate":
            for key in ["originalImage", "overlayImage"]:
                if row.get(key):
                    images[(id(row), key)] = image_bytes(row[key])

    def ordered(start, end):
        if filled(start) and filled(end) and start > end:
            raise ValueError("日時の前後関係を確認してください。")

    institution, patient, specimen, review = (
        data[k] for k in ["institution", "patient", "specimen", "review"]
    )
    ordered(institution.get("requestedAt"), institution.get("reportedAt"))
    ordered(specimen.get("collectedAt"), specimen.get("receivedAt"))
    ordered(review.get("reviewedAt"), review.get("approvedAt"))
    if (
        filled(patient.get("birthDate"))
        and patient["birthDate"] > datetime.now().date().isoformat()
    ):
        raise ValueError("生年月日は未来の日付にできません。")
    for row in data["cultures"]:
        ordered(row.get("startedAt"), row.get("endedAt"))
        ordered(specimen.get("receivedAt"), row.get("startedAt"))
    culture_ids = [r.get("cultureId") for r in data["cultures"]]
    plate_ids = [r.get("plateId") for r in data["plates"]]
    for ids in [culture_ids, plate_ids]:
        present = [v for v in ids if filled(v)]
        if len(present) != len(set(present)):
            raise ValueError("培養条件ID・プレートIDは重複させないでください。")
    issues = []
    for group, keys in REQUIRED.items():
        for key in keys:
            if not filled(data[group].get(key)):
                label = next(
                    f["label"] for f in SCHEMA[group]["fields"] if f["key"] == key
                )
                issues.append(label + "：未入力")
    for i, row in enumerate(data["cultures"]):
        if not filled(row.get("cultureId")) or not filled(row.get("medium")):
            issues.append(f"培養条件 {i + 1}：ID・培地が未入力")
    for i, row in enumerate(data["plates"]):
        if filled(row.get("cultureId")) and row["cultureId"] not in culture_ids:
            raise ValueError("プレートに対応する培養条件IDがありません。")
        if not filled(row.get("plateId")) or not filled(row.get("cultureId")):
            issues.append(f"プレート {i + 1}：ID・対応培養条件が未入力")
        ordered(row.get("capturedAt"), row.get("analyzedAt"))
        candidate = row.get("candidateCount")
        if row.get("aiUsed") == "使用":
            if not filled(candidate):
                issues.append(f"プレート {i + 1}：AI候補数が未入力")
            elif (
                candidate
                + (row.get("addedCount") or 0)
                - (row.get("excludedCount") or 0)
                < 0
            ):
                raise ValueError("追加・除外後の候補数が負になっています。")
        elif filled(candidate):
            raise ValueError("自動検出候補数を入力する場合はAI使用を選択してください。")
        if row.get("reviewStatus") == "確認済み":
            if not all(
                filled(review.get(k)) for k in ["reviewer", "reviewedAt"]
            ) or not filled(row.get("confirmedCount")):
                raise ValueError(
                    "計数の確認済みには確認後計数・計数確認者・確認日時が必要です。"
                )
        else:
            issues.append(f"プレート {i + 1}：計数未確認")
        for key in ["visibility", "blur", "merged", "artifacts", "difficult"]:
            if not filled(row.get(key)) or row.get(key) == "未確認":
                issues.append(f"プレート {i + 1}：画像品質未確認")
                break
    for row in data["morphologies"]:
        if filled(row.get("plateId")) and row["plateId"] not in plate_ids:
            raise ValueError("形態所見に対応するプレートIDがありません。")
    findings = data["findings"]
    for prefix in ["gram", "identification", "susceptibility"]:
        status, result = (
            findings.get(prefix + "Status"),
            findings.get(prefix + "Result"),
        )
        if status != "実施済み" and filled(result):
            raise ValueError("検査結果を入力する場合は実施済みを選択してください。")
        if status == "実施済み" and not filled(result):
            issues.append("実施済み検査の結果が未入力")
    if data["status"] in ("reviewed", "approved_demo"):
        if issues or not all(filled(review.get(k)) for k in ["reviewer", "reviewedAt"]):
            raise ValueError(
                "確認済みにする前に必須項目・全プレート計数・画像品質・確認者と日時を確認してください。"
            )
    if data["status"] == "approved_demo" and not all(
        filled(review.get(k)) for k in ["approver", "approvedAt"]
    ):
        raise ValueError("デモ承認済みには承認者・承認日時が必要です。")
    return issues, images


def make_clinical_pdf(data):
    issues, images = validate_report(data)
    _register_font()
    body = ParagraphStyle(
        "ReportBody",
        fontName=FONT,
        fontSize=7.5,
        leading=10,
        wordWrap="CJK",
        textColor=INK,
    )
    heading = ParagraphStyle(
        "ReportHeading",
        parent=body,
        fontSize=10,
        leading=14,
        spaceBefore=6,
        spaceAfter=3,
        textColor=ACCENT,
        keepWithNext=True,
    )
    title = ParagraphStyle(
        "ReportTitle", parent=body, fontSize=20, leading=25, spaceAfter=6
    )

    def p(value, style=body):
        text = str(value) if filled(value) else "未入力"
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    label_style = ParagraphStyle("FieldLabel", parent=body, fontSize=7, textColor=MUTED)
    metric_style = ParagraphStyle(
        "Metric", parent=body, fontSize=19, leading=24, textColor=ACCENT
    )
    small_metric = ParagraphStyle(
        "MetricPending", parent=body, fontSize=11, leading=17, textColor=INK
    )
    story = []
    section_number = 0

    def section(name):
        nonlocal section_number
        section_number += 1
        story.append(p(f"{section_number:02d}  /  {name}", heading))

    def table(pairs):
        # One field per cell; splitInRow prevents long Japanese notes from overflowing.
        cells = []
        spans = []
        pending = []

        def flush():
            if pending:
                cells.append(pending[:] + [Paragraph("", body)] * (4 - len(pending)))
                pending.clear()

        for label, value in pairs:
            if len(str(value or "")) > 100 or "\n" in str(value or ""):
                flush()
                index = len(cells)
                cells.append([p(label, label_style), p(value), "", ""])
                spans.extend(
                    [
                        ("SPAN", (1, index), (3, index)),
                        ("BACKGROUND", (1, index), (3, index), "white"),
                    ]
                )
            else:
                pending.extend([p(label, label_style), p(value)])
                if len(pending) == 4:
                    flush()
        flush()
        t = Table(cells, colWidths=[80, 181, 80, 182], splitByRow=1, splitInRow=1)
        t.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.35, RULE),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        t.setStyle(TableStyle(spans))
        story.append(t)

    def group(name, row, keys=None):
        table(
            [
                (f["label"], row.get(f["key"]))
                for f in SCHEMA[name]["fields"]
                if keys is None or f["key"] in keys
            ]
        )

    institution = data["institution"]
    story.extend(
        [
            p(institution.get("hospital"), heading),
            p("細菌培養検査報告書", title),
            p("CULTURE  /  OBSERVATION RECORD     ·     EDUCATION DEMO", label_style),
            Spacer(1, 4),
            HRFlowable(width="100%", thickness=3, color=ACCENT, spaceAfter=8),
        ]
    )
    table(
        [
            ("報告書番号", institution.get("reportId")),
            ("報告日時", institution.get("reportedAt")),
            ("状態", STATES[data["status"]]),
            ("用途", "研究・教育用デモ／実在施設の確定報告ではありません"),
        ]
    )
    if data["status"] in ("draft", "review_pending"):
        story.append(p("未確認／研究・教育用"))
    for name in ["institution", "patient", "specimen"]:
        section(SCHEMA[name]["title"])
        group(
            name,
            data[name],
            [
                f["key"]
                for f in SCHEMA[name]["fields"]
                if name != "institution"
                or f["key"] not in ("hospital", "reportId", "reportedAt")
            ],
        )
    section("培養条件")
    for row in data["cultures"]:
        group("culture", row)
        story.append(Spacer(1, 4))
    section("コロニー計数結果")
    for row in data["plates"]:
        final = (
            row.get("confirmedCount")
            if row.get("reviewStatus") == "確認済み"
            else "未確認（確定値なし）"
        )
        candidate = (
            row.get("candidateCount") if row.get("aiUsed") == "使用" else "AI未使用"
        )
        metrics = Table(
            [
                [
                    p("自動検出候補数", label_style),
                    p("確認後計数", label_style),
                    p("画像／プレートID", label_style),
                ],
                [
                    p(
                        candidate,
                        metric_style
                        if isinstance(candidate, (int, float))
                        else small_metric,
                    ),
                    p(
                        final,
                        metric_style
                        if isinstance(final, (int, float))
                        else small_metric,
                    ),
                    p(row.get("plateId"), small_metric),
                ],
            ],
            colWidths=[174, 174, 175],
        )
        metrics.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), TINT),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, 0), 5),
                    ("BOTTOMPADDING", (0, 1), (-1, 1), 5),
                ]
            )
        )
        story.append(metrics)
        table(
            [
                ("追加数", row.get("addedCount")),
                ("除外数", row.get("excludedCount")),
                ("確認状況", row.get("reviewStatus")),
                ("結果の扱い", row.get("decision")),
                ("コメント", row.get("comment")),
            ]
        )
        if row.get("aiUsed") == "使用" and row.get("candidateCount") == 0:
            story.append(p("候補数0はコロニー不在を意味しません。"))
    section("形態所見（人が入力）")
    for row in data["morphologies"]:
        group("morphology", row)
    if not data["morphologies"]:
        story.append(p("未入力"))
    section("微生物検査所見（人が入力）")
    group("findings", data["findings"])
    story.append(
        p(
            "菌種・病原性・薬剤感受性・感染症・陽性／陰性をAIから推測しません。CFU/mLへの自動換算・臨床判定は行いません。"
        )
    )
    story.append(PageBreak())
    section("画像・画像品質")
    for i, row in enumerate(data["plates"]):
        section(f"プレート {i + 1}")
        group(
            "plate",
            row,
            [
                "plateId",
                "cultureId",
                "capturedAt",
                "analyzedAt",
                "visibility",
                "blur",
                "merged",
                "artifacts",
                "difficult",
            ],
        )
        panels = []
        for key in ("originalImage", "overlayImage"):
            raw = images.get((id(row), key))
            if raw:
                im = Image(BytesIO(raw))
                scale = min(242 / im.imageWidth, 180 / im.imageHeight)
                im.drawWidth = im.imageWidth * scale
                im.drawHeight = im.imageHeight * scale
                panels.append(im)
            else:
                panels.append(p("画像なし"))
        image_table = Table(
            [
                [p("原画像", label_style), p("検出枠付き画像", label_style)],
                panels,
            ],
            colWidths=[261.5, 261.5],
            splitByRow=0,
        )
        image_table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (-1, 0), TINT),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(Spacer(1, 6))
        story.append(image_table)
    section("検査者確認・デモ承認")
    group("review", data["review"])
    generated = datetime.now().astimezone().isoformat(timespec="seconds")
    table(
        [
            ("デザイン版", "CULTURE NOTE 2.0"),
            ("帳票バージョン", data["version"]),
            ("生成日時", generated),
            ("報告書ID", institution.get("reportId")),
            ("用途", DISCLAIMER),
        ]
    )
    out = BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=30,
        bottomMargin=48,
        title="細菌培養検査報告書（研究・教育用デモ）",
        author="Education Demo",
    )

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.line(36, 36, A4[0] - 36, 36)
        canvas.setFont(FONT, 8)
        canvas.setFillColor(INK)
        canvas.drawString(36, 23, DISCLAIMER)
        canvas.drawRightString(A4[0] - 36, 23, f"CULTURE NOTE   /   {doc.page:02d}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue(), issues


def process_report(payload):
    data = payload.get("data")
    if payload.get("operation") == "validate":
        issues, _ = validate_report(data)
        return {"data": data, "issues": issues}
    pdf, issues = make_clinical_pdf(data)
    return {"pdf": base64.b64encode(pdf).decode(), "issues": issues}
