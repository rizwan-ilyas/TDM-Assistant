
"""Formatted end-of-assessment report as PDF or HTML.

One document model is built from the validated assessment, then
rendered by two renderers so the PDF and the HTML always match.

The report shows:
- the key results at a glance,
- the decision rules that were applied (sampling windows and the
  provisional HFrEF reference range), with the applied rule marked,
- the renal-function estimate with its formula and inputs,
- the recorded laboratory and clinical context,
- the AI-assisted interpretation, formatted from its Markdown,
- the limitations of the prototype.
"""

from __future__ import annotations

import html
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from calculations.digoxin import (
    MINIMUM_INTERVAL_HOURS,
    PREFERRED_WINDOW_END_HOURS,
    PREFERRED_WINDOW_START_HOURS,
)
from calculations.digoxin_rules import HFrEF_REFERENCE_RULE

# --------------------------------------------------
# DOCUMENT MODEL
# --------------------------------------------------


@dataclass
class KeyValues:
    rows: list[tuple[str, str]]


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]
    highlight: int | None = None  # index of the row that applied


@dataclass
class Callout:
    level: str  # info, success, warning, danger
    text: str


@dataclass
class Paragraph:
    text: str


@dataclass
class BulletList:
    items: list[str]


@dataclass
class Markdown:
    text: str


@dataclass
class Section:
    title: str
    blocks: list[Any] = field(default_factory=list)


@dataclass
class ReportDocument:
    title: str
    subtitle: str
    meta: list[tuple[str, str]]
    sections: list[Section]


TIMING_LABELS = {
    "too_early": "Too early: interpretation blocked",
    "minimum_interval_met": "Minimum interval met, outside preferred window",
    "preferred_window": "Within preferred post-dose window",
    "outside_preferred_window": "Later than preferred window",
    "pre_dose_pending_verification": "Reported pre-dose sample",
}

COMPARISON_LABELS = {
    "provisional_below_reference_target": "Below proposed reference range",
    "provisional_within_reference_target": "Within proposed reference range",
    "provisional_at_or_above_reference_upper_boundary": "At or above proposed upper boundary",
    "sampling_not_eligible": "Comparison blocked: sample timing not eligible",
    "pre_dose_verification_required": "Comparison blocked: pre-dose verification required",
    "unsupported_indication": "Comparison blocked: unsupported indication",
}

COMPARISON_ROW = {
    "provisional_below_reference_target": 0,
    "provisional_within_reference_target": 1,
    "provisional_at_or_above_reference_upper_boundary": 2,
}

TIMING_ROW = {
    "too_early": 0,
    "minimum_interval_met": 1,
    "preferred_window": 2,
    "outside_preferred_window": 3,
    "pre_dose_pending_verification": 4,
}


def _text(value: Any, empty: str = "Not recorded") -> str:
    if value is None:
        return empty

    if isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value) or empty

    text = str(value).strip()
    return text or empty


def _with_unit(value: Any, unit: Any) -> str:
    if value in (None, ""):
        return "Not recorded"

    return f"{value} {unit or ''}".strip()


def _datetime_text(value: Any) -> str:
    if not value:
        return "Not recorded"

    try:
        return datetime.fromisoformat(str(value)).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return str(value)


def _dose_text(a: dict[str, Any]) -> str:
    entered = f"{_text(a.get('dose_input'))} {_text(a.get('dose_unit_input'), '')}".strip()

    if a.get("dose_unit_input") == "mcg":
        return f"{entered} (= {_text(a.get('dose_mg'))} mg)"

    return entered


def build_result_report(
    assessment: dict[str, Any],
    ai_interpretation: str | None = None,
    ai_error: str | None = None,
    generated_at: datetime | None = None,
) -> ReportDocument:
    """Build the report document from a validated assessment."""

    a = assessment
    generated_at = generated_at or datetime.now()
    rule = HFrEF_REFERENCE_RULE
    lower = rule.lower_ng_ml
    upper = rule.upper_exclusive_ng_ml

    timing_status = a.get("timing_status", "")
    comparison = a.get("clinical_interpretation", "")
    crcl = a.get("estimated_crcl_ml_min")

    # ---------------- Summary ----------------
    comparison_level = {
        "provisional_within_reference_target": "success",
        "provisional_below_reference_target": "warning",
        "provisional_at_or_above_reference_upper_boundary": "danger",
    }.get(comparison, "warning")

    summary = Section("Summary", [
        Table(
            ["Result", "Value"],
            [
                ["Digoxin concentration (normalized)", f"{_text(a.get('concentration_ng_ml'))} ng/mL"],
                ["Hours from last dose to sample", _text(a.get("hours_since_last_dose"))],
                ["Sample timing", TIMING_LABELS.get(timing_status, _text(timing_status))],
                ["Concentration comparison (provisional)", COMPARISON_LABELS.get(comparison, _text(comparison))],
                ["Estimated CrCl (Cockcroft-Gault)",
                 f"{float(crcl):.2f} mL/min" if crcl is not None else "Not calculated"],
                ["AI-assisted interpretation",
                 "Included below" if ai_interpretation else "Not available"],
            ],
        ),
        Callout(comparison_level, _text(a.get("clinical_interpretation_message"), "")),
        Callout(
            "info",
            "No dose recommendation is generated. These results support "
            "review by a qualified pharmacist or clinician; they are not a "
            "diagnosis or a treatment decision.",
        ),
    ])

    # ---------------- Patient and medication ----------------
    patient = Section("Patient and Medication", [
        KeyValues([
            ("Fictional patient ID", _text(a.get("patient_id"))),
            ("Age", f"{_text(a.get('age_years'))} years"),
            ("Weight", _with_unit(a.get("weight_kg"), "kg")),
            ("Sex used for CrCl", _text(a.get("sex_for_cockcroft_gault"))),
            ("Indication", _text(a.get("indication"))),
            ("Route", _text(a.get("route"))),
            ("Recorded dose", _dose_text(a)),
            ("Frequency", _text(a.get("frequency"))),
            ("Dosage form", _text(a.get("dosage_form"))),
            ("Treatment start date", _datetime_text(a.get("treatment_start_date"))),
            ("Missed doses", _text(a.get("missed_doses"))),
            ("Recent dose change", _text(a.get("recent_dose_change"))),
        ]),
    ])

    # ---------------- Sample timing ----------------
    timing_rows = [
        ["Too early", f"Less than {MINIMUM_INTERVAL_HOURS} h after the dose",
         "Interpretation blocked"],
        ["Minimum interval met",
         f"{MINIMUM_INTERVAL_HOURS} h to under {PREFERRED_WINDOW_START_HOURS} h",
         "Comparison allowed; outside preferred window"],
        ["Preferred window",
         f"{PREFERRED_WINDOW_START_HOURS} h to {PREFERRED_WINDOW_END_HOURS} h",
         "Comparison allowed"],
        ["Later than preferred", f"More than {PREFERRED_WINDOW_END_HOURS} h",
         "Comparison allowed; check the dosing schedule"],
        ["Reported pre-dose", "Taken just before the next scheduled dose",
         "Allowed only after clinician verification"],
    ]

    timing_kv = [
        ("Last dose", _datetime_text(a.get("last_dose_time"))),
        ("Blood sample collected", _datetime_text(a.get("sample_time"))),
        ("Elapsed time", f"{_text(a.get('hours_since_last_dose'))} hours"),
    ]

    if a.get("pre_dose_sample_reported"):
        timing_kv.append(("Next scheduled dose", _datetime_text(a.get("next_dose_time"))))

    timing_level = {
        "too_early": "danger",
        "preferred_window": "success",
    }.get(timing_status, "warning")

    timing = Section("Sample Timing", [
        KeyValues(timing_kv),
        Paragraph("Decision rules applied (the highlighted row matched this sample):"),
        Table(["Rule", "Condition", "Effect"], timing_rows, TIMING_ROW.get(timing_status)),
        Callout(timing_level, _text(a.get("timing_message"), "")),
    ])

    # ---------------- Concentration comparison ----------------
    range_rows = [
        ["Below proposed range", f"Under {lower} ng/mL",
         "Does not by itself establish inadequate treatment"],
        ["Within proposed range", f"{lower} to under {upper} ng/mL",
         "Does not rule out toxicity or establish safety"],
        ["At or above upper boundary", f"{upper} ng/mL or more",
         "Clinical review required; not a toxicity diagnosis"],
    ]

    concentration_blocks = [
        KeyValues([
            ("Entered result",
             _with_unit(a.get("concentration_input"), a.get("concentration_unit_input"))),
            ("Normalized result", f"{_text(a.get('concentration_ng_ml'))} ng/mL"),
            ("Unit conversion", "ng/mL, µg/L and mcg/L are equivalent (factor 1)"),
            ("Reference rule", rule.name),
            ("Source", rule.source),
            ("Approval status",
             f"{rule.approval_status.title()} - {_text(a.get('clinical_interpretation_approval'))}"),
        ]),
        Paragraph("Proposed HFrEF reference range (the highlighted row matched this result):"),
        Table(["Band", "Range", "Meaning"], range_rows, COMPARISON_ROW.get(comparison)),
    ]

    if comparison not in COMPARISON_ROW:
        concentration_blocks.append(Callout(
            "warning",
            "No band applied: " + _text(a.get("clinical_interpretation_message"), ""),
        ))

    concentration_blocks.append(Callout(
        "warning",
        "This comparison is provisional and educational. The rule is "
        "pending Pharmacy approval and has not been validated for "
        "automated decision-making.",
    ))

    concentration = Section("Concentration Comparison", concentration_blocks)

    # ---------------- Renal function ----------------
    renal = Section("Estimated Renal Function", [
        KeyValues([
            ("Age used", f"{_text(a.get('age_years'))} years"),
            ("Weight used", _with_unit(a.get("weight_kg"), "kg")),
            ("Sex factor", _text(a.get("sex_for_cockcroft_gault"))),
            ("Serum creatinine entered", _with_unit(a.get("creatinine"), a.get("creatinine_unit"))),
            ("Creatinine used (mg/dL)", _text(a.get("creatinine_mg_dl_for_crcl"))),
            ("Formula", _text(a.get("crcl_formula"), "Cockcroft-Gault")),
            ("Estimated CrCl",
             f"{float(crcl):.2f} mL/min" if crcl is not None else "Not calculated"),
            ("Status", _text(a.get("crcl_status"))),
        ]),
        Paragraph(
            "CrCl = (140 - age) x weight (kg) / (72 x serum creatinine in "
            "mg/dL), multiplied by 0.85 for female. Creatinine in µmol/L "
            "is divided by 88.4 first."
        ),
        Callout("info", _text(a.get("crcl_message"), "")),
    ])

    # ---------------- Labs and clinical context ----------------
    lab_date = _datetime_text(a.get("lab_collection_date"))
    context = Section("Laboratory and Clinical Context", [
        Table(
            ["Test", "Result", "Unit"],
            [
                ["Potassium", _text(a.get("potassium")), a.get("potassium_unit") or ""],
                ["Magnesium", _text(a.get("magnesium")), a.get("magnesium_unit") or ""],
                ["Serum creatinine", _text(a.get("creatinine")), a.get("creatinine_unit") or ""],
                ["Calcium", _text(a.get("calcium")), a.get("calcium_unit") or ""],
            ],
        ),
        Paragraph(
            f"Laboratory collection date: {lab_date}. These values are "
            "recorded, not interpreted: no reference ranges are applied."
        ),
        KeyValues([
            ("Heart rate", _with_unit(a.get("heart_rate"), "beats/min")),
            ("Blood pressure", _text(a.get("blood_pressure"))),
            ("ECG findings", _text(a.get("ecg_findings"))),
            ("Symptoms", _text(a.get("symptoms"), "None reported")),
            ("Symptom severity", _text(a.get("symptom_severity"))),
            ("Symptom onset", _text(a.get("symptom_onset"))),
            ("Medical history", _text(a.get("medical_history"))),
            ("Other medications", _text(a.get("other_medications"))),
        ]),
    ])

    # ---------------- AI interpretation ----------------
    ai_blocks: list[Any] = [Callout(
        "warning",
        "AI-generated educational explanation. It is not a diagnosis, "
        "toxicity confirmation, treatment order or dose recommendation.",
    )]

    if ai_interpretation:
        ai_blocks.append(Markdown(ai_interpretation))
    elif ai_error:
        ai_blocks.append(Callout("info", ai_error))
    else:
        ai_blocks.append(Paragraph("No AI interpretation is available for this assessment."))

    ai = Section("AI-Assisted Interpretation", ai_blocks)

    # ---------------- Limitations ----------------
    limitations = Section("Limitations", [BulletList([
        "Educational hackathon prototype. Use fictional data only.",
        "Clinical rules are drafts pending Pharmacy approval.",
        "No toxicity diagnosis or patient-safety decision is made.",
        "No dose recommendation is generated.",
        "Estimated CrCl is not a measured kidney function.",
        "Laboratory context values are recorded without interpretation.",
        "Qualified clinical review is required before any treatment decision.",
    ])])

    return ReportDocument(
        title="TDM Helper - Digoxin Assessment Report",
        subtitle="Educational prototype - fictional data only - not a prescribing system",
        meta=[
            ("Patient ID", _text(a.get("patient_id"))),
            ("Assessment created (UTC)", _datetime_text(a.get("created_at_utc"))),
            ("Report generated", generated_at.strftime("%d/%m/%Y %H:%M")),
        ],
        sections=[summary, patient, timing, concentration, renal, context, ai, limitations],
    )


# --------------------------------------------------
# MARKDOWN (AI output) -> simple blocks
# --------------------------------------------------

def parse_markdown(text: str) -> list[tuple[str, Any]]:
    """Parse the Markdown subset the AI produces.

    Returns (kind, data) with kind in heading, paragraph, bullets,
    numbers, table, rule.
    """

    blocks: list[tuple[str, Any]] = []
    lines = text.replace("\r\n", "\n").split("\n")
    index = 0

    while index < len(lines):
        line = lines[index].rstrip()
        stripped = line.strip()

        if not stripped:
            index += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)

        if heading:
            blocks.append(("heading", (len(heading.group(1)), heading.group(2).strip())))
            index += 1
            continue

        if re.fullmatch(r"[-*_]{3,}", stripped):
            blocks.append(("rule", None))
            index += 1
            continue

        if stripped.startswith("|"):
            rows = []

            while index < len(lines) and lines[index].strip().startswith("|"):
                cells = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]

                if not all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell):
                    rows.append(cells)

                index += 1

            if rows:
                blocks.append(("table", rows))
            continue

        for kind, pattern in (("bullets", r"^[-*+]\s+(.*)$"), ("numbers", r"^\d+[.)]\s+(.*)$")):
            if re.match(pattern, stripped):
                items = []

                while index < len(lines):
                    match = re.match(pattern, lines[index].strip())

                    if match:
                        items.append(match.group(1))
                    elif lines[index].strip() and items and lines[index].startswith("  "):
                        items[-1] += " " + lines[index].strip()
                    else:
                        break

                    index += 1

                blocks.append((kind, items))
                break
        else:
            paragraph = [stripped]
            index += 1

            while index < len(lines):
                nxt = lines[index].strip()

                if not nxt or re.match(r"^(#{1,6}\s|[-*+]\s|\d+[.)]\s|\|)", nxt):
                    break

                paragraph.append(nxt)
                index += 1

            blocks.append(("paragraph", " ".join(paragraph)))

    return blocks


def _inline_markup(text: str) -> str:
    """Escape text, then convert **bold**, *italic* and `code`."""

    escaped = html.escape(text, quote=False)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])", r"<i>\1</i>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped


# --------------------------------------------------
# HTML RENDERER
# --------------------------------------------------

_HTML_STYLE = """
:root { --teal:#0F766E; --ink:#102A43; --muted:#52606D; --line:#D9E2EC; }
* { box-sizing: border-box; }
body { margin:0; background:#F0F4F8; color:var(--ink);
       font: 14px/1.55 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
.page { max-width: 900px; margin: 24px auto; background:#fff; padding: 36px 44px;
        border-radius: 10px; box-shadow: 0 2px 10px rgba(16,42,67,.08); }
header { border-bottom: 3px solid var(--teal); padding-bottom: 14px; margin-bottom: 8px; }
h1 { margin:0; font-size: 24px; color: var(--teal); }
.subtitle { margin: 4px 0 12px; color: var(--muted); font-size: 13px; }
.meta { display:flex; flex-wrap:wrap; gap: 6px 28px; font-size: 13px; }
.meta b { color: var(--muted); font-weight:600; }
h2 { font-size: 18px; margin: 28px 0 10px; padding-bottom: 4px;
     border-bottom: 1px solid var(--line); }
h3, h4 { font-size: 15px; margin: 18px 0 6px; }
table { width:100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 13px; }
th, td { text-align:left; padding: 7px 10px; border: 1px solid var(--line); vertical-align: top; }
th { background: #E6F2F1; }
tr.applied td { background: #FFF6D6; font-weight: 600; }
tr.applied td:first-child::before { content: "\\25B6  "; color: var(--teal); }
table.kv th { width: 34%; background: #F7FAFC; font-weight: 600; }
.callout { border-left: 5px solid; border-radius: 6px; padding: 10px 14px; margin: 10px 0; }
.callout.info { background:#EAF4FB; border-color:#2B7BB9; }
.callout.success { background:#E9F7EF; border-color:#2E8B57; }
.callout.warning { background:#FFF8E6; border-color:#D69E2E; }
.callout.danger { background:#FDECEC; border-color:#C53030; }
.ai { background:#FBFCFE; border:1px solid var(--line); border-radius: 8px; padding: 6px 18px; }
code { background:#EEF2F6; padding: 1px 4px; border-radius: 3px; }
footer { margin-top: 28px; color: var(--muted); font-size: 12px; text-align:center; }
@media print {
  body { background:#fff; }
  .page { box-shadow:none; margin:0; max-width:none; padding: 0; }
  h2 { break-after: avoid; } table, .callout { break-inside: avoid; }
}
"""


def _markdown_html(text: str) -> str:
    parts = []

    for kind, data in parse_markdown(text):
        if kind == "heading":
            level = min(max(data[0] + 1, 3), 4)
            parts.append(f"<h{level}>{_inline_markup(data[1])}</h{level}>")
        elif kind == "paragraph":
            parts.append(f"<p>{_inline_markup(data)}</p>")
        elif kind in ("bullets", "numbers"):
            tag = "ul" if kind == "bullets" else "ol"
            items = "".join(f"<li>{_inline_markup(item)}</li>" for item in data)
            parts.append(f"<{tag}>{items}</{tag}>")
        elif kind == "table":
            head, *body = data
            rows = "".join(
                "<tr>" + "".join(f"<td>{_inline_markup(c)}</td>" for c in row) + "</tr>"
                for row in body
            )
            parts.append(
                "<table><tr>" + "".join(f"<th>{_inline_markup(c)}</th>" for c in head)
                + f"</tr>{rows}</table>"
            )
        elif kind == "rule":
            parts.append("<hr>")

    return "\n".join(parts)


def render_html(document: ReportDocument) -> str:
    """Render a self-contained, print-friendly HTML page."""

    esc = lambda value: html.escape(str(value))  # noqa: E731
    body = []

    for section in document.sections:
        body.append(f"<section><h2>{esc(section.title)}</h2>")

        for block in section.blocks:
            if isinstance(block, KeyValues):
                rows = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in block.rows)
                body.append(f'<table class="kv">{rows}</table>')
            elif isinstance(block, Table):
                head = "".join(f"<th>{esc(cell)}</th>" for cell in block.header)
                rows = "".join(
                    ('<tr class="applied">' if i == block.highlight else "<tr>")
                    + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>"
                    for i, row in enumerate(block.rows)
                )
                body.append(f"<table><tr>{head}</tr>{rows}</table>")
            elif isinstance(block, Callout):
                if block.text:
                    body.append(f'<div class="callout {block.level}">{esc(block.text)}</div>')
            elif isinstance(block, Paragraph):
                body.append(f"<p>{esc(block.text)}</p>")
            elif isinstance(block, BulletList):
                items = "".join(f"<li>{esc(item)}</li>" for item in block.items)
                body.append(f"<ul>{items}</ul>")
            elif isinstance(block, Markdown):
                body.append(f'<div class="ai">{_markdown_html(block.text)}</div>')

        body.append("</section>")

    meta = "".join(f"<span><b>{esc(k)}:</b> {esc(v)}</span>" for k, v in document.meta)

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(document.title)}</title><style>{_HTML_STYLE}</style></head>
<body><div class="page">
<header><h1>{esc(document.title)}</h1>
<p class="subtitle">{esc(document.subtitle)}</p><div class="meta">{meta}</div></header>
{''.join(body)}
<footer>{esc(document.subtitle)}</footer>
</div></body></html>"""


# --------------------------------------------------
# PDF RENDERER
# --------------------------------------------------

# The built-in PDF fonts cover Windows-1252 only. Map common symbols
# the AI may produce; anything else becomes "?".
_PDF_REPLACEMENTS = {
    "≥": ">=", "≤": "<=", "→": "->", "←": "<-",
    "−": "-", "‑": "-", " ": " ", " ": " ",
    "μ": "µ", "✓": "v", "✔": "v", "✗": "x",
    "▶": ">", "≈": "~",
}


def _pdf_safe(text: str) -> str:
    for char, replacement in _PDF_REPLACEMENTS.items():
        text = text.replace(char, replacement)

    return text.encode("cp1252", errors="replace").decode("cp1252")


def render_pdf(document: ReportDocument) -> bytes:
    """Render the report as an A4 PDF."""

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        HRFlowable,
        KeepTogether,
        ListFlowable,
        ListItem,
        SimpleDocTemplate,
        Spacer,
    )
    from reportlab.platypus import Paragraph as P
    from reportlab.platypus import Table as T
    from reportlab.platypus import TableStyle

    teal = colors.HexColor("#0F766E")
    ink = colors.HexColor("#102A43")
    line = colors.HexColor("#D9E2EC")
    callout_colors = {
        "info": ("#EAF4FB", "#2B7BB9"),
        "success": ("#E9F7EF", "#2E8B57"),
        "warning": ("#FFF8E6", "#D69E2E"),
        "danger": ("#FDECEC", "#C53030"),
    }

    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica",
                          fontSize=9.5, leading=13, textColor=ink, alignment=TA_LEFT)
    cell = ParagraphStyle("cell", parent=body, fontSize=9, leading=11.5)
    cell_bold = ParagraphStyle("cellbold", parent=cell, fontName="Helvetica-Bold")
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=17,
                        leading=21, textColor=teal)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=13,
                        leading=16, textColor=ink, spaceBefore=10, spaceAfter=5)
    h3 = ParagraphStyle("h3", parent=body, fontName="Helvetica-Bold", fontSize=11,
                        leading=14, spaceBefore=6, spaceAfter=3)
    small = ParagraphStyle("small", parent=body, fontSize=8.5, textColor=colors.HexColor("#52606D"))

    def para(text, style=body, markup=False):
        safe = _pdf_safe(text)
        content = _inline_markup(safe) if markup else html.escape(safe, quote=False)
        content = content.replace("<code>", '<font face="Courier">').replace("</code>", "</font>")
        return P(content, style)

    width = A4[0] - 36 * mm

    def grid(rows, col_widths, header=True, highlight=None, kv=False):
        table = T(rows, colWidths=col_widths, repeatRows=1 if header else 0)
        style = [
            ("GRID", (0, 0), (-1, -1), 0.5, line),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]

        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6F2F1")))

        if kv:
            style.append(("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F7FAFC")))

        if highlight is not None:
            row = highlight + (1 if header else 0)
            style.append(("BACKGROUND", (0, row), (-1, row), colors.HexColor("#FFF6D6")))
            style.append(("LINEBEFORE", (0, row), (0, row), 3, teal))

        table.setStyle(TableStyle(style))
        return table

    def callout(level, text):
        fill, edge = callout_colors.get(level, callout_colors["info"])
        box = T([[para(text)]], colWidths=[width])
        box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(fill)),
            ("LINEBEFORE", (0, 0), (0, -1), 4, colors.HexColor(edge)),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return box

    def bullets(items, numbered=False, markup=False):
        return ListFlowable(
            [ListItem(para(item, body, markup), leftIndent=12) for item in items],
            bulletType="1" if numbered else "bullet",
            bulletFormat="%s." if numbered else None,
            start=None if numbered else "•",
            leftIndent=12,
            bulletFontSize=8 if not numbered else 9,
        )

    def markdown_flowables(text):
        flows = []

        for kind, data in parse_markdown(text):
            if kind == "heading":
                flows.append(para(data[1], h3, markup=True))
            elif kind == "paragraph":
                flows.append(para(data, body, markup=True))
            elif kind in ("bullets", "numbers"):
                flows.append(bullets(data, numbered=kind == "numbers", markup=True))
            elif kind == "table":
                cols = max(len(row) for row in data)
                rows = [
                    [para(c, cell_bold if r == 0 else cell, True) for c in row]
                    + [""] * (cols - len(row))
                    for r, row in enumerate(data)
                ]
                flows.append(grid(rows, [width / cols] * cols))
            elif kind == "rule":
                flows.append(HRFlowable(width="100%", color=line, thickness=0.6))

            flows.append(Spacer(1, 3))

        return flows

    story = [
        para(document.title, h1),
        para(document.subtitle, small),
        Spacer(1, 4),
        # Meta labels are bold, so build these cells with markup.
        grid(
            [[P(f"<b>{html.escape(_pdf_safe(k))}:</b> {html.escape(_pdf_safe(v))}", cell)
              for k, v in document.meta]],
            [width / len(document.meta)] * len(document.meta),
            header=False,
        ),
        HRFlowable(width="100%", color=teal, thickness=1.5, spaceBefore=6, spaceAfter=4),
    ]

    for section in document.sections:
        flows = [para(section.title, h2)]

        for block in section.blocks:
            if isinstance(block, KeyValues):
                rows = [[para(k, cell_bold), para(v, cell)] for k, v in block.rows]
                flows.append(grid(rows, [width * 0.34, width * 0.66], header=False, kv=True))
            elif isinstance(block, Table):
                cols = len(block.header)
                rows = [[para(c, cell_bold) for c in block.header]]
                rows += [[para(c, cell) for c in row] for row in block.rows]
                table = grid(rows, [width / cols] * cols, highlight=block.highlight)

                # Rule tables are short: keep each one whole, together
                # with the sentence that introduces it.
                if len(flows) >= 2 and isinstance(flows[-2], P) and flows[-2] is not flows[0]:
                    intro, gap = flows.pop(-2), flows.pop()
                    flows.append(KeepTogether([intro, gap, table]))
                else:
                    flows.append(KeepTogether([table]))
            elif isinstance(block, Callout):
                if block.text:
                    flows.append(callout(block.level, block.text))
            elif isinstance(block, Paragraph):
                flows.append(para(block.text))
            elif isinstance(block, BulletList):
                flows.append(bullets(block.items))
            elif isinstance(block, Markdown):
                flows.extend(markdown_flowables(block.text))

            flows.append(Spacer(1, 5))

        # Keep each heading with its first block, without nesting
        # one KeepTogether inside another.
        first = flows[1] if len(flows) > 1 else None
        first_items = list(first._content) if isinstance(first, KeepTogether) else [first]
        story.append(KeepTogether([flows[0], *[f for f in first_items if f is not None]]))
        story.extend(flows[2:])

    def decorate(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#52606D"))
        canvas.drawString(18 * mm, 10 * mm, _pdf_safe(document.subtitle))
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buffer = io.BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=_pdf_safe(document.title),
        author="TDM Helper (educational prototype)",
    ).build(story, onFirstPage=decorate, onLaterPages=decorate)

    return buffer.getvalue()
