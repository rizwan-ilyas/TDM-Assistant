"""Tests for the formatted PDF/HTML assessment report."""

from datetime import datetime

import pypdfium2 as pdfium
import pytest

from services.assessment_service import build_digoxin_assessment
from services.result_report import (
    Callout,
    Markdown,
    Table,
    build_result_report,
    parse_markdown,
    render_html,
    render_pdf,
)

GENERATED = datetime(2026, 12, 20, 12, 0)

AI_TEXT = """## 1. Assessment Overview
The **concentration** is 1.3 ng/mL (>= 8 h, ≥ shown as symbol).
- Timing: *preferred window*
| Test | Result |
|---|---|
| Potassium | 3.2 mmol/L |
1. Clinical review is required.
"""


def make_assessment(concentration="1.3", hours=10):
    return build_digoxin_assessment(
        patient_id="DEMO-001",
        age=67,
        dose_mg="0.125",
        frequency="Once daily",
        concentration=concentration,
        concentration_unit="ng/mL",
        last_dose_time=datetime(2026, 12, 18, 8, 0),
        sample_time=datetime(2026, 12, 18, 8 + hours, 0),
        creatinine="1.4",
        creatinine_unit="mg/dL",
        weight_kg="62",
        sex_for_cockcroft_gault="Female",
    )


def section(document, title):
    return next(s for s in document.sections if s.title == title)


def first(blocks, kind):
    return next(block for block in blocks if isinstance(block, kind))


def pdf_text(pdf_bytes):
    pdf = pdfium.PdfDocument(pdf_bytes)
    return "\n".join(page.get_textpage().get_text_bounded() for page in pdf)


@pytest.mark.parametrize(
    "concentration, expected_row",
    [("0.3", 0), ("0.7", 1), ("1.3", 2)],
)
def test_applied_reference_band_is_highlighted(concentration, expected_row):
    document = build_result_report(make_assessment(concentration), generated_at=GENERATED)
    table = first(section(document, "Concentration Comparison").blocks, Table)

    assert table.highlight == expected_row
    assert "0.5 to under 0.9 ng/mL" in table.rows[1][1]


def test_blocked_comparison_has_no_band_and_explains_why():
    document = build_result_report(make_assessment(hours=3), generated_at=GENERATED)
    blocks = section(document, "Concentration Comparison").blocks

    assert first(blocks, Table).highlight is None
    assert any(
        isinstance(b, Callout) and b.text.startswith("No band applied") for b in blocks
    )


def test_applied_timing_rule_is_highlighted():
    document = build_result_report(make_assessment(hours=10), generated_at=GENERATED)
    table = first(section(document, "Sample Timing").blocks, Table)

    assert table.highlight == 2
    assert table.rows[2][1] == "8 h to 12 h"


def test_ai_text_is_included_or_reason_given():
    with_ai = build_result_report(make_assessment(), AI_TEXT, generated_at=GENERATED)
    failed = build_result_report(
        make_assessment(), None, "AI interpretation is not available in this setup.", GENERATED
    )

    assert first(section(with_ai, "AI-Assisted Interpretation").blocks, Markdown)
    assert any(
        "not available in this setup" in b.text
        for b in section(failed, "AI-Assisted Interpretation").blocks
        if isinstance(b, Callout)
    )


def test_pdf_contains_results_rules_and_ai_text():
    document = build_result_report(make_assessment(), AI_TEXT, generated_at=GENERATED)
    pdf = render_pdf(document)

    assert pdf.startswith(b"%PDF")
    text = pdf_text(pdf)

    for expected in [
        "DEMO-001",
        "1.3 ng/mL",
        "At or above proposed upper boundary",
        "0.5 to under 0.9 ng/mL",
        "8 h to 12 h",
        "Cockcroft-Gault",
        "Assessment Overview",
        "Clinical review is required",
    ]:
        assert expected in text, expected


def test_html_escapes_ai_and_user_text():
    assessment = make_assessment()
    assessment["other_medications"] = "<script>alert(1)</script>"
    html = render_html(
        build_result_report(assessment, "**Bold** <img src=x onerror=1>", generated_at=GENERATED)
    )

    assert "<script>" not in html
    assert "<img" not in html
    assert "<b>Bold</b>" in html
    assert 'class="applied"' in html


def test_markdown_parser_reads_ai_structure():
    kinds = [kind for kind, _ in parse_markdown(AI_TEXT)]
    assert kinds == ["heading", "paragraph", "bullets", "table", "numbers"]

    table = dict(parse_markdown(AI_TEXT))["table"]
    assert table == [["Test", "Result"], ["Potassium", "3.2 mmol/L"]]
