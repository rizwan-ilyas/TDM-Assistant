"""Tests for reading laboratory values from PDFs and pictures."""

import io
import json
from datetime import date, time
from types import SimpleNamespace

import pytest
from PIL import Image

from services.lab_extraction_service import (
    FILLED,
    NEEDS_MANUAL_ENTRY,
    NOT_IN_REPORT,
    LabExtractionError,
    extract_lab_report,
    normalize_extraction,
    parse_lab_text,
)

TODAY = date(2026, 12, 20)

REPORT_LINES = [
    "City Diagnostic Lab - FICTIONAL REPORT",
    "Patient: DEMO-001",
    "Sample collected: 18/12/2026 18:30",
    "Test            Result    Unit     Reference",
    "Serum Digoxin   0.8       ng/mL    0.5 - 2.0",
    "Potassium       3.4 L     mmol/L   3.5 - 5.1",
    "Magnesium       0.7       mmol/L   0.7 - 1.0",
    "Creatinine      1.2       mg/dL    0.6 - 1.3",
    "Creatinine clearance 55   mL/min",
    "Calcium         2.3       mmol/L   2.2 - 2.6",
]


def make_text_pdf(lines):
    """Build a small PDF with a real text layer."""

    stream_lines = ["BT", "/F1 11 Tf", "14 TL", "40 800 Td"]

    for line in lines:
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_lines.append(f"({escaped}) Tj T*")

    stream_lines.append("ET")
    stream = "\n".join(stream_lines).encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n"
        + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = []

    for number, body in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")

    xref = output.tell()
    output.write(f"xref\n0 {len(objects) + 1}\n".encode())
    output.write(b"0000000000 65535 f \n")

    for offset in offsets:
        output.write(f"{offset:010d} 00000 n \n".encode())

    output.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n".encode()
    )

    return output.getvalue()


def make_png():
    buffer = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(buffer, format="PNG")
    return buffer.getvalue()


class FakeGroqClient:
    """Stands in for the Groq client and records the request."""

    def __init__(self, reply):
        self.reply = reply
        self.requests = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        message = SimpleNamespace(content=self.reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


# --------------------------------------------------
# TEXT PARSER
# --------------------------------------------------

def test_parse_text_reads_all_supported_values():
    raw = parse_lab_text("\n".join(REPORT_LINES))
    result = normalize_extraction(raw, "test", TODAY)

    assert {k: v.value for k, v in result.values.items()} == {
        "digoxin": "0.8",
        "potassium": "3.4",
        "magnesium": "0.7",
        "creatinine": "1.2",
        "calcium": "2.3",
    }
    assert result.values["digoxin"].unit == "ng/mL"
    assert result.collection_date == date(2026, 12, 18)
    assert result.collection_time == time(18, 30)


def test_creatinine_clearance_line_is_not_used_as_creatinine():
    raw = parse_lab_text("Creatinine clearance 55 mL/min\nCreatinine 98 umol/L")
    result = normalize_extraction(raw, "test", TODAY)

    assert result.values["creatinine"].value == "98"
    assert result.values["creatinine"].unit == "µmol/L"


def test_digoxin_dose_line_is_not_used_as_concentration():
    raw = parse_lab_text("Digoxin 0.125 mg once daily\nDigoxin level 1.1 mcg/L")
    result = normalize_extraction(raw, "test", TODAY)

    assert result.values["digoxin"].value == "1.1"
    assert result.values["digoxin"].unit == "mcg/L"


def test_unsupported_unit_is_dropped_with_warning():
    raw = parse_lab_text("Digoxin 1.0 nmol/L")
    result = normalize_extraction(raw, "test", TODAY)

    assert "digoxin" not in result.values
    assert "nmol/L" in result.issues["digoxin"].problem


def test_value_below_detection_limit_is_not_filled():
    raw = parse_lab_text("Digoxin <0.2 ng/mL")
    result = normalize_extraction(raw, "test", TODAY)

    assert "digoxin" not in result.values
    assert "<0.2" in result.issues["digoxin"].problem


def test_potassium_meq_is_mapped_to_mmol():
    raw = parse_lab_text("K+: 4.1 mEq/L")
    result = normalize_extraction(raw, "test", TODAY)

    assert result.values["potassium"].value == "4.1"
    assert result.values["potassium"].unit == "mmol/L"


def test_future_collection_date_is_ignored():
    raw = parse_lab_text("Collected 01/01/2027\nDigoxin 0.8 ng/mL")
    result = normalize_extraction(raw, "test", TODAY)

    assert result.collection_date is None
    assert "future" in result.issues["collection"].problem


def test_form_updates_use_form_keys():
    raw = parse_lab_text("\n".join(REPORT_LINES))
    updates = normalize_extraction(raw, "test", TODAY).form_updates(TODAY)

    assert updates["concentration"] == "0.8"
    assert updates["concentration_unit"] == "ng/mL"
    assert updates["creatinine_unit"] == "mg/dL"
    assert updates["lab_date_enabled"] is True
    assert updates["sample_date"] == date(2026, 12, 18)
    assert updates["sample_clock"] == time(18, 30)


# --------------------------------------------------
# FILE HANDLING
# --------------------------------------------------

def test_text_pdf_is_read_locally_without_api_key():
    pdf = make_text_pdf(REPORT_LINES)

    result = extract_lab_report(pdf, "report.pdf", today=TODAY)

    assert result.method == "PDF text (read locally)"
    assert result.values["digoxin"].value == "0.8"
    assert result.values["calcium"].value == "2.3"


def test_picture_without_api_key_gives_user_message_and_developer_detail():
    with pytest.raises(LabExtractionError) as caught:
        extract_lab_report(make_png(), "report.png", today=TODAY)

    error = caught.value
    user_text = str(error).casefold()

    assert error.not_configured
    assert "api" not in user_text and "secrets" not in user_text
    assert "type the values into the form" in user_text
    assert "GROQ_API_KEY" in error.developer_detail


def test_vision_failure_hides_technical_detail_from_user():
    class BrokenClient(FakeGroqClient):
        def _create(self, **kwargs):
            raise RuntimeError("401 invalid_api_key")

    with pytest.raises(LabExtractionError) as caught:
        extract_lab_report(
            make_png(), "report.png", client=BrokenClient(""), today=TODAY
        )

    assert "401" not in str(caught.value)
    assert "invalid_api_key" in caught.value.developer_detail


def test_picture_uses_vision_model_and_validates_reply():
    reply = json.dumps({
        "digoxin": {"value": "0.9", "unit": "μg/L"},
        "potassium": {"value": "4.0", "unit": "mmol/L"},
        "magnesium": {"value": None, "unit": None},
        "creatinine": {"value": "-1", "unit": "mg/dL"},
        "calcium": {"value": "9.2", "unit": "mg/dL"},
        "collection_date": "2026-12-19",
        "collection_time": "07:45",
    })
    client = FakeGroqClient("```json\n" + reply + "\n```")

    result = extract_lab_report(
        make_png(), "report.jpg", client=client, today=TODAY
    )

    assert result.method == "Picture (AI vision)"
    assert result.values["digoxin"].unit == "µg/L"
    assert "magnesium" not in result.values
    assert "creatinine" not in result.values
    assert result.collection_time == time(7, 45)

    content = client.requests[0]["messages"][0]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_unreadable_ai_reply_raises_error():
    client = FakeGroqClient("Sorry, I cannot read this.")

    with pytest.raises(LabExtractionError):
        extract_lab_report(make_png(), "report.png", client=client, today=TODAY)


@pytest.mark.parametrize(
    "data, name",
    [(b"", "a.pdf"), (b"abc", "a.docx"), (b"not a pdf", "a.pdf"), (b"nope", "a.png")],
)
def test_bad_files_are_rejected(data, name):
    with pytest.raises(LabExtractionError):
        extract_lab_report(data, name, today=TODAY)


# --------------------------------------------------
# PAKISTANI-STYLE LAYOUTS
# --------------------------------------------------

PK_REPORT = "\n".join([
    "Registered On: 18-Dec-2026 05:10 PM",
    "Collected On : 18-Dec-2026 06:45 PM",
    "Reported On  : 18-Dec-2026 09:30 PM",
    "SERUM DIGOXIN LEVEL",
    "Test Name               Result   Normal Range    Unit",
    "Digoxin                 2.4 H    0.8 - 2.0       ng/mL",
    "Urine Potassium         38                       mmol/L",
    "Sodium                  131 L    135 - 145       mEq/L",
    "Potassium               5.4 H    3.5 - 5.1       mEq/L",
    "eGFR                    38       > 60            mL/min/1.73m2",
    "Serum Creatinine        124 H    45 - 90         umol/L",
])


def test_unit_printed_after_reference_range_is_found():
    result = normalize_extraction(parse_lab_text(PK_REPORT), "test", TODAY)

    assert result.values["digoxin"].value == "2.4"
    assert result.values["digoxin"].unit == "ng/mL"
    assert result.values["creatinine"].value == "124"
    assert result.values["creatinine"].unit == "µmol/L"


def test_serum_value_is_used_not_urine_value():
    result = normalize_extraction(parse_lab_text(PK_REPORT), "test", TODAY)

    assert result.values["potassium"].value == "5.4"
    assert result.values["potassium"].unit == "mmol/L"


def test_collected_on_time_with_pm_is_used():
    result = normalize_extraction(parse_lab_text(PK_REPORT), "test", TODAY)

    assert result.collection_date == date(2026, 12, 18)
    assert result.collection_time == time(18, 45)


def test_value_without_any_unit_is_not_filled():
    raw = parse_lab_text("Creatinine 124 H 45 - 90")
    result = normalize_extraction(raw, "test", TODAY)

    assert "creatinine" not in result.values
    assert "No unit" in result.issues["creatinine"].problem


# --------------------------------------------------
# PER-FIELD STATUS
# --------------------------------------------------

def test_every_field_gets_a_status_with_an_action():
    raw = parse_lab_text(
        "Collected On: 18-Dec-2026\n"
        "Digoxin 1.4 nmol/L\n"
        "Potassium 4.2 mmol/L\n"
    )
    result = normalize_extraction(raw, "test", TODAY)
    rows = {row.field: row for row in result.field_statuses()}

    assert rows["Digoxin concentration"].status == NEEDS_MANUAL_ENTRY
    assert rows["Digoxin concentration"].value == "1.4 nmol/L"
    assert rows["Potassium"].status == FILLED
    assert rows["Calcium"].status == NOT_IN_REPORT
    assert "Optional" in rows["Calcium"].detail
    assert rows["Sample collection date and time"].status == NEEDS_MANUAL_ENTRY
    assert "no collection time" in rows["Sample collection date and time"].detail
    assert all(row.action for row in rows.values())
    assert result.digoxin_missing


def test_missing_digoxin_is_marked_required():
    result = normalize_extraction(parse_lab_text("Potassium 4.2 mmol/L"), "test", TODAY)
    digoxin = result.field_statuses()[0]

    assert digoxin.status == NOT_IN_REPORT
    assert "Required" in digoxin.detail
