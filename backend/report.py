"""PDF report generation for saved audio analyses.

Builds a downloadable report from stored analysis data only.
No model inference is performed.
"""

from __future__ import annotations

from base64 import b64decode
from datetime import UTC, datetime
from io import BytesIO
import re
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


BRAND = "Raga Studio"
MUTED = colors.HexColor("#5a5568")
SOFT = colors.HexColor("#f4f1fb")


def _safe_filename(name: str, suffix: str = "pdf") -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "analysis")).strip("._")
    base = base[:80] or "analysis"
    return f"{base}-report.{suffix}"


def _format_utc(value: datetime | None) -> str:
    if value is None:
        return "n/a"
    timestamp = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")


def _fmt_seconds(value):
    if value is None:
        return "n/a"
    value = max(0.0, float(value))
    minutes = int(value // 60)
    seconds = value - minutes * 60
    if minutes:
        return f"{minutes}m {seconds:04.1f}s"
    return f"{seconds:.2f}s"


def _fmt_pct(score):
    if score is None:
        return "n/a"
    return f"{float(score) * 100:.1f}%"


def _fmt_ms(value):
    if value is None:
        return "n/a"
    return f"{float(value) / 1000:.2f} s ({float(value):.0f} ms)"


def _fig_to_image(fig, width_mm: float, height_mm: float):
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    image = Image(buf, width=width_mm * mm, height=height_mm * mm)
    image.hAlign = "LEFT"
    return image


def _waveform_plot(preview: dict):
    waveform = preview.get("waveform") or []
    if not waveform:
        return None
    start = float(preview.get("start_seconds") or 0.0)
    end = float(preview.get("end_seconds") or start)
    n = len(waveform)
    xs = [start] if n == 1 else [start + (end - start) * i / (n - 1) for i in range(n)]
    mins = [float(point[0]) for point in waveform]
    maxs = [float(point[1]) for point in waveform]
    fig, ax = plt.subplots(figsize=(7.2, 1.8))
    ax.fill_between(xs, mins, maxs, color="#7f6bd8", alpha=0.75, linewidth=0)
    ax.plot(xs, maxs, color="#5f4ab8", linewidth=0.6)
    ax.plot(xs, mins, color="#5f4ab8", linewidth=0.6)
    ax.set_xlim(start, max(start, end))
    ax.set_ylim(-1.05, 1.05)
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("Amplitude")
    ax.set_title("Waveform preview", fontsize=10)
    ax.grid(True, axis="x", alpha=0.2)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    fig.tight_layout()
    return _fig_to_image(fig, 170, 42)


def _spectrogram_image(preview: dict):
    payload = preview.get("mel_spectrogram_png_base64")
    if not payload:
        return None
    try:
        data = b64decode(payload)
    except Exception:
        return None
    image = Image(BytesIO(data), width=170 * mm, height=52 * mm)
    image.hAlign = "LEFT"
    return image


def _timeline_plot(activity: dict | None, duration: float):
    if not activity:
        return None
    timeline = activity.get("timeline") or []
    instruments = []
    for item in timeline:
        name = item.get("instrument")
        if name and name not in instruments:
            instruments.append(name)
    if not instruments:
        fig, ax = plt.subplots(figsize=(7.2, 1.4))
        ax.axis("off")
        ax.text(0.5, 0.55, "No supported instrument activity met the threshold.",
                ha="center", va="center", fontsize=10, color="#5a5568")
        ax.text(0.5, 0.2, "Timeline shows no detected supported-instrument intervals.",
                ha="center", va="center", fontsize=8, color="#777083")
        return _fig_to_image(fig, 170, 28)

    fig_height = max(1.6, 0.55 * len(instruments) + 0.8)
    fig, ax = plt.subplots(figsize=(7.2, fig_height))
    colors_map = ["#7f6bd8", "#49b9a8", "#d89a4a", "#d86b7a", "#5b8fd8"]
    for idx, instrument in enumerate(instruments):
        color = colors_map[idx % len(colors_map)]
        hits = [hit for hit in timeline if hit.get("instrument") == instrument]
        for hit in hits:
            start = float(hit.get("start_seconds", 0))
            end = float(hit.get("end_seconds", start))
            ax.broken_barh([(start, max(0.01, end - start))], (idx - 0.35, 0.7), facecolors=color)
        peak = max((float(hit.get("peak_score", 0)) for hit in hits), default=0)
        ax.text(max(duration, 0.1) * 1.01, idx, f"peak {_fmt_pct(peak)}", va="center", fontsize=7, color="#5a5568")
    ax.set_yticks(range(len(instruments)))
    ax.set_yticklabels([str(name).capitalize() for name in instruments])
    ax.set_xlabel("Time (seconds)")
    ax.set_xlim(0, max(duration, 0.1))
    ax.set_ylim(-0.8, len(instruments) - 0.2)
    ax.grid(True, axis="x", alpha=0.2)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.set_title("Instrument activity timeline (approximate windows)", fontsize=10)
    fig.tight_layout()
    return _fig_to_image(fig, 170, min(90, 14 * fig_height))


def _table(data, col_widths):
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SOFT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#2d2840")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fbfaff")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d9d3ea")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def build_analysis_report(analysis) -> tuple[bytes, str]:
    prediction = analysis.prediction
    if prediction is None:
        raise ValueError("Prediction is required before generating a report")

    preview = analysis.preview or {}
    activity = prediction.get("activity")
    generated = datetime.now(UTC)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm, title=f"{BRAND} Analysis Report", author=BRAND,
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="RagaTitle", parent=styles["Title"], fontSize=20, leading=24, textColor=colors.HexColor("#2d2840"), spaceAfter=2))
    styles.add(ParagraphStyle(name="RagaSub", parent=styles["Normal"], fontSize=10, leading=13, textColor=MUTED, spaceAfter=10))
    styles.add(ParagraphStyle(name="RagaSection", parent=styles["Heading2"], fontSize=12, leading=14, textColor=colors.HexColor("#3a3350"), spaceBefore=6, spaceAfter=6))
    styles.add(ParagraphStyle(name="RagaSmall", parent=styles["Normal"], fontSize=8.5, leading=10.5, textColor=MUTED))
    styles.add(ParagraphStyle(name="RagaBody", parent=styles["Normal"], fontSize=9.5, leading=12, spaceAfter=4))

    story = []
    story.append(Paragraph(BRAND, styles["RagaTitle"]))
    story.append(Paragraph("Instrument Analysis Report - generated from saved prediction data", styles["RagaSub"]))

    meta = [
        ["Analysis ID", str(analysis.id)],
        ["Generated (UTC)", _format_utc(generated)],
        ["Original filename", analysis.filename or "Unknown"],
        ["Audio format / duration", f"{(analysis.format or 'unknown').upper()} / {_fmt_seconds(analysis.duration_seconds)}"],
        ["Created (UTC)", _format_utc(analysis.created_at)],
        ["Prediction status", str(prediction.get("status", "unknown")).upper()],
    ]
    story.append(_table([[Paragraph("<b>Field</b>", styles["RagaBody"]), Paragraph("<b>Value</b>", styles["RagaBody"])]]
                        + [[Paragraph(k, styles["RagaBody"]), Paragraph(escape(str(v)), styles["RagaBody"])] for k, v in meta],
                        [52 * mm, 118 * mm]))
    story.append(Spacer(1, 4 * mm))

    instruments = prediction.get("instruments") or []
    # Storage retains the full vocabulary so later API requests can choose K.
    top_k = (prediction.get("top_k") or [])[:prediction.get("requested_top_k") or 5]
    dominant = (activity or {}).get("dominant_instrument")
    families = (activity or {}).get("families") or []

    story.append(Paragraph("Prediction summary", styles["RagaSection"]))
    if prediction.get("status") == "unknown" or not instruments:
        story.append(Paragraph(
            f"<b>Result:</b> Unknown / no supported instrument met the configured threshold ({_fmt_pct(prediction.get('threshold'))}). "
            "This is a model prediction outcome, not a measured accuracy score.", styles["RagaBody"]))
    else:
        names = ", ".join(f"{i.get('label', i.get('instrument', 'instrument'))} ({_fmt_pct(i.get('score'))})" for i in instruments)
        story.append(Paragraph(f"<b>Detected supported instruments:</b> {names}", styles["RagaBody"]))
    if dominant:
        story.append(Paragraph(
            f"<b>Dominant instrument:</b> {str(dominant.get('instrument', 'unknown')).capitalize()} "
            f"(peak model score {_fmt_pct(dominant.get('peak_score'))}, active {_fmt_seconds(dominant.get('active_seconds'))}, score-seconds {float(dominant.get('score_seconds', 0)):.2f}).",
            styles["RagaBody"]))
    else:
        story.append(Paragraph("<b>Dominant instrument:</b> None (no supported instrument activity above threshold).", styles["RagaBody"]))
    if families:
        fam = ", ".join(f"{f.get('family', 'family')} ({_fmt_seconds(f.get('active_seconds'))})" for f in families)
        story.append(Paragraph(f"<b>Instrument family summary:</b> {fam}", styles["RagaBody"]))
    else:
        story.append(Paragraph("<b>Instrument family summary:</b> No detected supported family activity.", styles["RagaBody"]))

    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("Top-K model predictions (model confidence scores)", styles["RagaSection"]))
    if top_k:
        rows = [["Rank", "Label", "Score"]]
        for idx, item in enumerate(top_k, start=1):
            rows.append([str(idx), str(item.get("label", "unknown")), _fmt_pct(item.get("score"))])
        story.append(_table(rows, [14 * mm, 120 * mm, 36 * mm]))
    else:
        story.append(Paragraph("No top-K predictions were saved for this analysis.", styles["RagaBody"]))

    story.append(Paragraph("Detected instrument scores (supported labels)", styles["RagaSection"]))
    if instruments:
        rows = [["Instrument", "Score"]]
        for item in instruments:
            rows.append([str(item.get("label", item.get("instrument", "unknown"))), _fmt_pct(item.get("score"))])
        story.append(_table(rows, [134 * mm, 36 * mm]))
    else:
        story.append(Paragraph("No supported instrument label met the detection threshold.", styles["RagaBody"]))

    story.append(Paragraph("Visual evidence", styles["RagaSection"]))
    wave = _waveform_plot(preview)
    if wave:
        story.append(wave)
        story.append(Spacer(1, 2 * mm))
    else:
        story.append(Paragraph("Waveform preview unavailable for this analysis.", styles["RagaBody"]))

    spec = _spectrogram_image(preview)
    if spec:
        story.append(KeepTogether([
            Paragraph("Mel-spectrogram (saved preview)", styles["RagaBody"]), spec,
        ]))
        story.append(Spacer(1, 2 * mm))
    else:
        story.append(Paragraph("Mel-spectrogram unavailable for this analysis.", styles["RagaBody"]))

    timeline_plot = _timeline_plot(activity, float(analysis.duration_seconds or 0.0))
    if timeline_plot:
        story.append(timeline_plot)
    story.append(Paragraph("Timeline timestamps are approximate. The model uses fixed analysis windows and may miss overlaps or quiet sources.", styles["RagaSmall"]))

    story.append(Paragraph("Model and processing", styles["RagaSection"]))
    model_rows = [
        ["Model", str(prediction.get("model", "n/a"))],
        ["Checkpoint revision", str(prediction.get("revision", "n/a"))],
        ["Prediction processing time", _fmt_ms(prediction.get("processing_ms"))],
        ["Model load / preprocess / forward", f"{_fmt_ms(prediction.get('model_load_ms'))} / {_fmt_ms(prediction.get('preprocess_ms'))} / {_fmt_ms(prediction.get('forward_ms'))}"],
        ["Analyzed audio", f"{_fmt_seconds(prediction.get('analyzed_seconds'))} ({prediction.get('scored_windows', 'n/a')} scored windows)"],
        ["Supported direct labels", ", ".join(prediction.get("supported_instruments") or []) or "n/a"],
    ]
    story.append(_table([[Paragraph("<b>Item</b>", styles["RagaBody"]), Paragraph("<b>Value</b>", styles["RagaBody"])]]
                        + [[Paragraph(k, styles["RagaBody"]), Paragraph(v, styles["RagaBody"])] for k, v in model_rows],
                        [52 * mm, 118 * mm]))

    story.append(Paragraph("Limitations", styles["RagaSection"]))
    for item in [
        "Only sitar, tabla, and violin have direct model labels in the current pretrained classifier.",
        "Scores shown are model confidence scores for this prediction; they are not measured instrument-recognition accuracy.",
        "Unknown means no supported instrument met the configured threshold; it does not prove absence of an instrument.",
        "Timeline windows are approximate and may be affected by background audio, overlap, or short/quiet events.",
        "This report is generated from saved analysis data and should be used for educational/demo purposes, not forensic claims.",
    ]:
        story.append(Paragraph(f"- {item}", styles["RagaBody"]))

    def draw_page(canvas, doc_obj):
        canvas.saveState()
        width, height = A4
        canvas.setStrokeColor(colors.HexColor("#d9d3ea"))
        canvas.line(18 * mm, height - 14 * mm, width - 18 * mm, height - 14 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, height - 11 * mm, f"{BRAND} | Analysis Report")
        canvas.drawRightString(width - 18 * mm, height - 11 * mm, str(analysis.id))
        canvas.line(18 * mm, 12 * mm, width - 18 * mm, 12 * mm)
        canvas.drawString(18 * mm, 8.5 * mm, f"Generated {generated.strftime('%Y-%m-%d %H:%M UTC')} | Scores are model confidence, not accuracy")
        canvas.drawRightString(width - 18 * mm, 8.5 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return buffer.getvalue(), _safe_filename(analysis.filename or "analysis")
