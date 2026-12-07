"""One-page Japanese colony-counting report generated with ReportLab."""
from datetime import datetime
from io import BytesIO

import cv2
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT = 32
RIGHT = PAGE_WIDTH - LEFT
WIDTH = RIGHT - LEFT
FONT = "HeiseiKakuGo-W5"

NAVY = colors.HexColor("#24364B")
GRID = colors.HexColor("#AAB5C0")
LABEL_BG = colors.HexColor("#E9EEF3")
ORANGE = colors.HexColor("#A45A00")
ORANGE_BG = colors.HexColor("#FFF4D9")
MUTED = colors.HexColor("#59636E")


def _register_font():
    if FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(FONT))


def _s(value, default="-"):
    if value is None:
        return default
    value = str(value).strip()
    return value if value else default


def _meta_value(fields, key):
    return _s(fields.get(key))


def _lines(text, max_width, size=8, max_lines=None):
    text = _s(text, "")
    if not text:
        return [""]
    result = []
    current = ""
    for char in text.replace("\r\n", "\n").replace("\r", "\n"):
        if char == "\n":
            result.append(current)
            current = ""
            continue
        candidate = current + char
        if current and pdfmetrics.stringWidth(candidate, FONT, size) > max_width:
            result.append(current)
            current = char
        else:
            current = candidate
    if current or not result:
        result.append(current)
    if max_lines is not None and len(result) > max_lines:
        result = result[:max_lines]
        last = result[-1]
        while last and pdfmetrics.stringWidth(last + "…", FONT, size) > max_width:
            last = last[:-1]
        result[-1] = last + "…"
    return result


def _text(pdf, x, y, value, size=8, color=colors.black):
    pdf.setFont(FONT, size)
    pdf.setFillColor(color)
    pdf.drawString(x, y, _s(value, ""))


def _section(pdf, title, top):
    height = 15
    pdf.setFillColor(NAVY)
    pdf.rect(LEFT, top - height, WIDTH, height, stroke=0, fill=1)
    _text(pdf, LEFT + 7, top - 10.5, title, 8.5, colors.white)
    return top - height - 3


def _single_row(pdf, top, label, value, table_width=WIDTH, height=15):
    label_width = 76
    x = LEFT
    bottom = top - height
    pdf.setStrokeColor(GRID)
    pdf.setLineWidth(0.45)
    pdf.setFillColor(LABEL_BG)
    pdf.rect(x, bottom, label_width, height, stroke=1, fill=1)
    pdf.setFillColor(colors.white)
    pdf.rect(x + label_width, bottom, table_width - label_width, height,
             stroke=1, fill=1)
    _text(pdf, x + 4, bottom + 4, label, 7.2, NAVY)
    value_lines = _lines(value, table_width - label_width - 8, size=7.2, max_lines=1)
    _text(pdf, x + label_width + 4, bottom + 4, value_lines[0], 7.2)
    return bottom


def _double_row(pdf, top, label1, value1, label2, value2, height=16):
    label_width = 71
    value_width = (WIDTH - 2 * label_width) / 2
    x = LEFT
    bottom = top - height
    cells = [
        (x, label_width, label1, True),
        (x + label_width, value_width, value1, False),
        (x + label_width + value_width, label_width, label2, True),
        (x + 2 * label_width + value_width, value_width, value2, False),
    ]
    pdf.setStrokeColor(GRID)
    pdf.setLineWidth(0.45)
    for cell_x, cell_width, value, is_label in cells:
        pdf.setFillColor(LABEL_BG if is_label else colors.white)
        pdf.rect(cell_x, bottom, cell_width, height, stroke=1, fill=1)
        lines = _lines(value, cell_width - 8, size=7.0, max_lines=2)
        line_height = 8
        first_y = bottom + (height + (len(lines) - 1) * line_height) / 2 - 2.5
        for i, line in enumerate(lines):
            _text(pdf, cell_x + 4, first_y - i * line_height, line, 7.0,
                  NAVY if is_label else colors.black)
    return bottom


def _image_panel(pdf, image_bgr, x, top, width, height, caption):
    bottom = top - height
    pdf.setFillColor(colors.HexColor("#F4F6F8"))
    pdf.setStrokeColor(GRID)
    pdf.setLineWidth(0.5)
    pdf.rect(x, bottom, width, height, stroke=1, fill=1)
    caption_height = 14
    _text(pdf, x + 4, bottom + 4, caption, 6.5, MUTED)
    if image_bgr is None or image_bgr.size == 0:
        _text(pdf, x + 8, bottom + height / 2, "画像なし", 8, MUTED)
        return

    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    image = ImageReader(Image.fromarray(rgb))
    image_width, image_height = rgb.shape[1], rgb.shape[0]
    available_width = width - 10
    available_height = height - caption_height - 8
    scale = min(available_width / image_width, available_height / image_height)
    draw_width = image_width * scale
    draw_height = image_height * scale
    image_x = x + (width - draw_width) / 2
    image_y = bottom + caption_height + 4 + (available_height - draw_height) / 2
    pdf.drawImage(image, image_x, image_y, draw_width, draw_height,
                  preserveAspectRatio=True, mask="auto")


def _notes_comments(memo, fields, ai_count, decision, adjusted_count):
    comments = []
    if memo and str(memo).strip():
        comments.append("作業メモ：" + " ".join(str(memo).split()))
    comments.append(f"AI参考値：{ai_count} 個 ／結果の扱い：{_s(decision)}")
    if adjusted_count is not None:
        comments.append(f"手動計数（別記録）：{adjusted_count} 個")
    extra = fields.get("comment")
    if extra:
        comments.append("追記：" + str(extra).strip())
    return comments


def make_pdf(
    image_bgr,
    annotated_bgr,
    sample_id,
    operator,
    notes,
    ai_count,
    reasons,
    decision,
    adjusted_count=None,
    fields=None,
):
    """Build a Japanese, one-page report in the supplied laboratory form style."""
    _register_font()
    fields = dict(fields or {})
    buf = BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4, pageCompression=1)
    pdf.setTitle("微生物検査報告書（参考）")
    pdf.setAuthor("Colony Counting Assistant")

    issued_at = datetime.now().strftime("%Y/%m/%d %H:%M")
    report_no = _s(fields.get("report_no"), f"CC-{datetime.now():%Y%m%d-%H%M%S}")
    received_no = _s(fields.get("received_no"), _s(sample_id))
    manual_count = adjusted_count is not None
    draft_count = adjusted_count if manual_count else ai_count
    count_type = "手動参考値" if manual_count else "AI参考値"
    cfu = _s(fields.get("cfu"))
    memo = notes or ""

    _text(pdf, LEFT, PAGE_HEIGHT - 34, "微生物検査報告書", 15, NAVY)
    _text(pdf, LEFT, PAGE_HEIGHT - 48, "コロニー計数支援システム ／ 参考出力", 7.5, MUTED)
    pdf.setStrokeColor(NAVY)
    pdf.setLineWidth(1.2)
    pdf.line(LEFT, PAGE_HEIGHT - 56, RIGHT, PAGE_HEIGHT - 56)
    _text(pdf, RIGHT - 144, PAGE_HEIGHT - 34, _s(fields.get("facility"), "検査支援用"),
          8, MUTED)

    top = PAGE_HEIGHT - 65
    top = _section(pdf, "報告書情報", top)
    top = _double_row(pdf, top, "報告書番号", report_no,
                      "受付番号", received_no)
    top = _double_row(pdf, top, "報告日時", _s(fields.get("issued_at"), issued_at),
                      "受付日時", _meta_value(fields, "received_at"))

    top = _section(pdf, "患者・検体情報", top - 3)
    top = _double_row(pdf, top, "患者ID", _meta_value(fields, "patient_id"),
                      "年齢", _meta_value(fields, "age"))
    top = _double_row(pdf, top, "性別", _meta_value(fields, "sex"),
                      "依頼科", _meta_value(fields, "department_request"))
    top = _double_row(pdf, top, "検体種別", _meta_value(fields, "specimen_type"),
                      "検査対象", _meta_value(fields, "specimen_target"), height=20)
    top = _double_row(pdf, top, "採取日時", _meta_value(fields, "collected_at"),
                      "検体受付日時", _meta_value(fields, "received_at"))
    top = _double_row(pdf, top, "臨床情報", _meta_value(fields, "clinical_info"),
                      "検査状況", _s(decision))

    top = _section(pdf, "検査条件", top - 3)
    top = _double_row(pdf, top, "検査項目", "画像によるコロニー計数（参考）",
                      "培地", _meta_value(fields, "medium"))
    top = _double_row(pdf, top, "培養温度", _meta_value(fields, "culture_temp"),
                      "培養雰囲気", _meta_value(fields, "atmosphere"))
    top = _double_row(pdf, top, "培養時間", _meta_value(fields, "duration"),
                      "培養開始日時", _meta_value(fields, "culture_started"))
    top = _double_row(pdf, top, "判読日時", _meta_value(fields, "observed_at"),
                      "平板番号", _meta_value(fields, "plate_id"))
    top = _double_row(pdf, top, "同一検体の平板数", _meta_value(fields, "plate_total"),
                      "設置場所", _meta_value(fields, "location"))
    top = _double_row(pdf, top, "接種方法", _meta_value(fields, "inoculation_method"),
                      "前処理", _meta_value(fields, "pretreatment"))
    top = _double_row(pdf, top, "希釈倍率", _meta_value(fields, "dilution"),
                      "接種量", _meta_value(fields, "inoculation_volume"))

    top = _section(pdf, "検査結果", top - 3)
    result_top = top
    table_width = WIDTH - 174
    results = [
        ("同定菌", _meta_value(fields, "organism")),
        ("グラム染色", _meta_value(fields, "gram")),
        ("コロニー数", f"{draft_count} 個（{count_type}）"),
        ("菌数", cfu),
        ("単位", "CFU/mL" if cfu != "-" else "-"),
        ("参考値", "はい（未確定）"),
        ("判定", "保留・要確認"),
        ("判定基準", "自動判定なし"),
        ("計数方法", "AI画像解析（確認待ち）"),
        ("画像ファイル", _s(fields.get("image_name"), _s(sample_id))),
        ("撮影背景", _meta_value(fields, "background")),
        ("同一平板の別画像", _meta_value(fields, "related_image")),
    ]
    for label, value in results:
        top = _single_row(pdf, top, label, value, table_width, height=13.5)
    table_bottom = top
    _image_panel(
        pdf, annotated_bgr, LEFT + table_width + 8, result_top,
        WIDTH - table_width - 8, result_top - table_bottom,
        f"AI検出枠（参考 {ai_count} 個）",
    )

    top = _section(pdf, "要確認事項", table_bottom - 7)
    flags = []
    if fields.get("mixed_morphology_note"):
        flags.append("形態の異なるコロニーの記載あり。混在の可能性を担当者が確認してください。")
    for reason in reasons or []:
        cleaned = _s(reason, "")
        if cleaned and cleaned not in flags:
            flags.append(cleaned)
    if _s(decision, "") in ("判定を保留", "再撮影を予定"):
        flags.append("結果の扱い：" + _s(decision, ""))
    if not flags:
        flags = ["AI推定の正確性は未検証です。検査担当者が原画像を確認してください。"]
    alert_height = 30
    pdf.setFillColor(ORANGE_BG)
    pdf.setStrokeColor(ORANGE)
    pdf.setLineWidth(0.8)
    pdf.rect(LEFT, top - alert_height, WIDTH, alert_height, stroke=1, fill=1)
    alert_line = " / ".join(flags)
    for i, line in enumerate(_lines(alert_line, WIDTH - 26, size=8.0, max_lines=2)):
        _text(pdf, LEFT + 12, top - 11 - i * 10,
              ("・" if i == 0 else "  ") + line, 8, ORANGE)
    top -= alert_height

    top = _section(pdf, "コメント", top - 6)
    comments = _notes_comments(
        memo, fields, ai_count, decision, adjusted_count,
    )
    comment_height = 40
    for i, message in enumerate(comments[:3]):
        line = _lines("・" + message, WIDTH - 20, size=8.0, max_lines=1)[0]
        _text(pdf, LEFT + 7, top - 11 - i * 12, line, 8.0)
    top -= comment_height

    top = _section(pdf, "確認", top - 2)
    top = _double_row(pdf, top, "検査担当者", _s(operator),
                      "確認者", _meta_value(fields, "reviewer"), height=16)

    fine_print = [
        "※本書はAI計数の参考報告であり、結果を確定した検査報告書ではありません。",
        "※菌種・グラム染色・検査条件は入力または確認済み情報の転記であり、画像からAIが同定したものではありません。",
        "※菌数は入力欄の参考値です。希釈率などからの換算・診断・安全性評価は行いません。",
        "※未記載項目は「-」と表示。入力メモの全文はこの紙面に転記していません。",
    ]
    for i, sentence in enumerate(fine_print):
        _text(pdf, LEFT, top - 11 - 10 * i, sentence, 7.1, MUTED)

    if top - 53 < 52:
        raise ValueError("PDF内容が1ページに収まりません。入力項目の長さを確認してください。")

    pdf.setStrokeColor(GRID)
    pdf.setLineWidth(0.6)
    pdf.line(LEFT, 34, RIGHT, 34)
    _text(pdf, LEFT, 23, "試作／参考出力。検査結果の正確性を保証しません。", 7.3, MUTED)
    pdf.setFont(FONT, 7.3)
    pdf.setFillColor(MUTED)
    pdf.drawRightString(RIGHT, 23, "1 / 1")

    pdf.showPage()
    pdf.save()
    return buf.getvalue()
