"""End-to-end check of every sample report against hand-worked answers.

For each file in samples/lab_reports/ the expected values below were
written by hand from what the report says, and the expected decisions
were worked out from the rule register (docs/digoxin_rule_register.md),
not from the application code:

- Sampling: < 6 h too early (comparison blocked); 6 to < 8 h minimum
  interval met; 8 to 12 h preferred window; > 12 h outside window.
- Proposed HFrEF range: < 0.5 below; 0.5 to < 0.9 within;
  >= 0.9 at or above the upper boundary.
- CrCl (Cockcroft-Gault): (140 - age) x weight / (72 x SCr mg/dL),
  x 0.85 for female; SCr in umol/L is divided by 88.4.

Each sample runs two ways:
1. Service pipeline: read report -> fill form -> validate -> assess ->
   PDF report text.
2. The real Streamlit page (AppTest) with the same filled values.

Run directly to print a comparison table:
    .venv/bin/python tests/test_sample_reports_e2e.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pypdfium2 as pdfium  # noqa: E402
import pytest  # noqa: E402

from services.assessment_service import build_digoxin_assessment  # noqa: E402
from services.form_validation import ERROR, collect_form_issues  # noqa: E402
from services.lab_extraction_service import (  # noqa: E402
    LabExtractionError,
    extract_lab_report,
)
from services.result_report import build_result_report, render_pdf  # noqa: E402

SAMPLES = ROOT / "samples" / "lab_reports"
TODAY = date(2026, 12, 20)
NOW = datetime(2026, 12, 20, 12, 0)

# Fixed patient used for every scenario (fictional).
AGE, WEIGHT_KG, SEX = 67, 62.0, "Female"
AI_UNAVAILABLE = "AI interpretation is not available in this setup."
MICRO = "µ"


@dataclass
class Scenario:
    file: str
    # What the report says, as the form should receive it.
    labs: dict[str, tuple[str, str]]
    collected: datetime | None
    # How long before collection the fictional last dose was given.
    hours_after_dose: float | None = None
    not_filled: set[str] = field(default_factory=set)
    blocked_field: str | None = None  # expected blocking form problem
    vision_only: bool = False


SCENARIOS = [
    Scenario(
        "report_01_standard.pdf",
        {"digoxin": ("0.8", "ng/mL"), "potassium": ("3.4", "mmol/L"),
         "magnesium": ("0.7", "mmol/L"), "creatinine": ("1.2", "mg/dL"),
         "calcium": ("2.3", "mmol/L")},
        datetime(2026, 12, 18, 18, 30), hours_after_dose=10,
    ),
    Scenario(
        "report_02_alternative_units.pdf",
        {"digoxin": ("1.1", f"{MICRO}g/L"), "potassium": ("4.6", "mmol/L"),
         "magnesium": ("1.9", "mg/dL"), "creatinine": ("106", f"{MICRO}mol/L"),
         "calcium": ("9.2", "mg/dL")},
        datetime(2026, 12, 19, 7, 45), hours_after_dose=3,
    ),
    Scenario(
        "report_03_edge_cases.pdf",
        {"potassium": ("5.6", "mmol/L"), "creatinine": ("1.6", "mg/dL"),
         "calcium": ("2.15", "mmol/L")},
        datetime(2026, 12, 17, 9, 15),
        not_filled={"digoxin", "magnesium"},
        blocked_field="Measured Digoxin concentration",
    ),
    Scenario(
        "report_04_below_detection.pdf",
        {"potassium": ("4.1", "mmol/L"), "creatinine": ("0.9", "mg/dL")},
        datetime(2026, 12, 16, 8, 5),
        not_filled={"digoxin"},
        blocked_field="Measured Digoxin concentration",
    ),
    Scenario(
        "report_08_pk_panels.pdf",
        {"digoxin": ("1.3", "ng/mL"), "potassium": ("3.2", "mmol/L"),
         "magnesium": ("2.1", "mg/dL"), "creatinine": ("1.4", "mg/dL"),
         "calcium": ("9.4", "mg/dL")},
        datetime(2026, 12, 18, 18, 45), hours_after_dose=7,
    ),
    Scenario(
        "report_09_pk_hospital_si.pdf",
        {"digoxin": ("0.6", f"{MICRO}g/L"), "potassium": ("4.4", "mmol/L"),
         "magnesium": ("0.78", "mmol/L"), "creatinine": ("124", f"{MICRO}mol/L"),
         "calcium": ("2.31", "mmol/L")},
        datetime(2026, 12, 19, 7, 20), hours_after_dose=14,
    ),
    Scenario(
        "report_10_pk_collection_centre.pdf",
        {"digoxin": ("2.4", "ng/mL"), "potassium": ("5.4", "mmol/L"),
         "creatinine": ("1.9", "mg/dL")},
        datetime(2026, 12, 16, 11, 5), hours_after_dose=10,
    ),
] + [
    Scenario(name, {}, None, vision_only=True)
    for name in (
        "report_05_screenshot.png",
        "report_06_phone_photo.jpg",
        "report_07_scanned_no_text.pdf",
        "report_11_pk_phone_photo.jpg",
        "report_12_pk_whatsapp_forward.jpg",
    )
]

TIMING_LABEL = {
    "too_early": "Too Early",
    "minimum_interval_met": "Minimum Interval Met",
    "preferred_window": "Preferred Window",
    "outside_preferred_window": "Outside Preferred Window",
}

BAND_LABEL = {
    "below": "Below proposed reference range",
    "within": "Within proposed reference range",
    "above": "At or above proposed upper boundary",
    "blocked": "Comparison blocked: sample timing not eligible",
}


# --------------------------------------------------
# HAND-WORKED EXPECTATIONS (independent of app code)
# --------------------------------------------------

def expected_timing(hours: float) -> str:
    if hours < 6:
        return "too_early"
    if hours < 8:
        return "minimum_interval_met"
    if hours <= 12:
        return "preferred_window"
    return "outside_preferred_window"


def expected_band(concentration_ng_ml: float, timing: str) -> str:
    if timing == "too_early":
        return "blocked"
    if concentration_ng_ml < 0.5:
        return "below"
    if concentration_ng_ml < 0.9:
        return "within"
    return "above"


def expected_crcl(creatinine: str, unit: str) -> float:
    scr = float(creatinine)

    if unit != "mg/dL":
        scr /= 88.4

    crcl = (140 - AGE) * WEIGHT_KG / (72 * scr)
    return round(crcl * (0.85 if SEX == "Female" else 1), 2)


def expected_for(scenario: Scenario) -> dict:
    digoxin = float(scenario.labs["digoxin"][0])  # all units are 1:1 to ng/mL
    timing = expected_timing(scenario.hours_after_dose)
    creatinine, unit = scenario.labs["creatinine"]

    return {
        "concentration_ng_ml": digoxin,
        "timing": timing,
        "band": expected_band(digoxin, timing),
        "crcl": expected_crcl(creatinine, unit),
    }


# --------------------------------------------------
# PIPELINE UNDER TEST
# --------------------------------------------------

def form_values(updates: dict, last_dose: datetime) -> dict:
    sample = datetime.combine(updates["sample_date"], updates["sample_clock"])

    return {
        "patient_id": "DEMO-001",
        "age": AGE,
        "weight_enabled": True,
        "weight_kg": WEIGHT_KG,
        "dose_value": "0.125",
        "dose_unit": "mg",
        "last_dose_time": last_dose,
        "sample_time": sample,
        "pre_dose_confirmed": False,
        "next_dose_text": "",
        "concentration": updates.get("concentration", ""),
        "potassium": updates.get("potassium", ""),
        "magnesium": updates.get("magnesium", ""),
        "magnesium_unit": updates.get("magnesium_unit", "mmol/L"),
        "creatinine": updates.get("creatinine", ""),
        "creatinine_unit": updates.get("creatinine_unit", "mg/dL"),
        "calcium": updates.get("calcium", ""),
        "calcium_unit": updates.get("calcium_unit", "mmol/L"),
        "heart_rate_enabled": False,
        "heart_rate": 70.0,
        "blood_pressure": "",
        "symptom_onset": "",
    }


def run_pipeline(scenario: Scenario) -> dict:
    data = (SAMPLES / scenario.file).read_bytes()

    try:
        extraction = extract_lab_report(data, scenario.file, today=TODAY)
    except LabExtractionError as exc:
        return {"extraction_error": exc}

    updates = extraction.form_updates(TODAY)
    result = {"extraction": extraction, "updates": updates}

    if "sample_date" not in updates:
        # Report gave no usable sample time: use the report date at noon.
        updates.setdefault("sample_date", extraction.collection_date or TODAY)
        updates.setdefault("sample_clock", extraction.collection_time or time(12, 0))

    hours = scenario.hours_after_dose or 10
    sample = datetime.combine(updates["sample_date"], updates["sample_clock"])
    last_dose = sample - timedelta(hours=hours)
    values = form_values(updates, last_dose)

    issues = collect_form_issues(values, NOW)
    result["blocking"] = [i for i in issues if i.severity == ERROR]
    result["checks"] = [i for i in issues if i.severity != ERROR]

    if result["blocking"]:
        return result

    assessment = build_digoxin_assessment(
        patient_id=values["patient_id"],
        age=AGE,
        dose_mg="0.125",
        dose_input="0.125",
        dose_unit="mg",
        weight_kg=WEIGHT_KG,
        sex_for_cockcroft_gault=SEX,
        frequency="Once daily",
        concentration=values["concentration"],
        concentration_unit=updates["concentration_unit"],
        last_dose_time=last_dose,
        sample_time=sample,
        potassium=values["potassium"],
        magnesium=values["magnesium"],
        magnesium_unit=values["magnesium_unit"],
        creatinine=values["creatinine"],
        creatinine_unit=values["creatinine_unit"],
        calcium=values["calcium"],
        calcium_unit=values["calcium_unit"],
    )
    result["assessment"] = assessment

    document = build_result_report(assessment, None, AI_UNAVAILABLE, NOW)
    pdf = pdfium.PdfDocument(render_pdf(document))
    result["pdf_text"] = "\n".join(p.get_textpage().get_text_bounded() for p in pdf)
    return result


BAND_STATUS = {
    "below": "provisional_below_reference_target",
    "within": "provisional_within_reference_target",
    "above": "provisional_at_or_above_reference_upper_boundary",
    "blocked": "sampling_not_eligible",
}


# --------------------------------------------------
# TESTS
# --------------------------------------------------

@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.file)
def test_sample_pipeline_matches_expected(scenario):
    result = run_pipeline(scenario)

    if scenario.vision_only:
        error = result["extraction_error"]
        assert error.not_configured
        assert "api" not in str(error).casefold()
        return

    extraction = result["extraction"]

    # 1. Extraction: every value and unit matches the report.
    for analyte, (value, unit) in scenario.labs.items():
        item = extraction.values[analyte]
        assert (item.value, item.unit) == (value, unit), analyte

    assert set(extraction.values) == set(scenario.labs)
    assert scenario.not_filled <= set(extraction.issues)
    assert datetime.combine(extraction.collection_date, extraction.collection_time) == scenario.collected

    # 2. Form validation.
    if scenario.blocked_field:
        assert [i.field for i in result["blocking"]] == [scenario.blocked_field]
        return

    assert result["blocking"] == []
    assert result["checks"] == []  # no false unit-mix-up warnings

    # 3. Assessment decisions vs the hand-worked answers.
    expected = expected_for(scenario)
    a = result["assessment"]

    assert float(a["concentration_ng_ml"]) == expected["concentration_ng_ml"]
    assert a["timing_status"] == expected["timing"]
    assert a["clinical_interpretation"] == BAND_STATUS[expected["band"]]
    assert a["estimated_crcl_ml_min"] == pytest.approx(expected["crcl"], abs=0.01)

    # 4. The PDF states the same results.
    text = result["pdf_text"]
    assert f"{a['concentration_ng_ml']} ng/mL" in text
    assert BAND_LABEL[expected["band"]] in text
    assert f"{expected['crcl']:.2f} mL/min" in text
    assert AI_UNAVAILABLE in text


@pytest.mark.parametrize(
    "scenario",
    [s for s in SCENARIOS if s.hours_after_dose],
    ids=lambda s: s.file,
)
def test_sample_through_real_app_page(scenario, monkeypatch):
    """Same data through the real Streamlit page, as the upload would fill it."""

    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("TDM_DEVELOPER_MODE", "0")
    extraction = extract_lab_report(
        (SAMPLES / scenario.file).read_bytes(), scenario.file, today=TODAY
    )
    updates = extraction.form_updates(TODAY)
    expected = expected_for(scenario)
    last_dose = scenario.collected - timedelta(hours=scenario.hours_after_dose)

    app = AppTest.from_file("../app.py", default_timeout=30)
    app.secrets["GROQ_API_KEY"] = ""
    app.run()
    app.session_state["pending_lab_prefill"] = updates  # what the upload does
    app.sidebar.radio[0].set_value("Patient Assessment").run()

    app.text_input(key="patient_id").input("DEMO-001")
    app.text_input(key="dose_value").input("0.125")
    app.number_input(key="patient_age").set_value(AGE)
    # Ticking a box unlocks its field on the next rerun, as in the browser.
    app.checkbox(key="weight_enabled").check()
    app.checkbox(key="sex_enabled").check().run()
    app.number_input(key="weight_kg").set_value(WEIGHT_KG)
    app.selectbox(key="sex_for_cockcroft_gault").set_value(SEX)
    app.date_input(key="last_dose_date").set_value(last_dose.date())
    app.time_input(key="last_dose_clock").set_value(last_dose.time())
    app.button(key="submit_assessment").click().run()

    assert not app.exception
    metrics = {m.label: m.value for m in app.metric}

    assert metrics["Normalized concentration"] == f"{expected['concentration_ng_ml']} ng/mL"
    assert metrics["Timing status"] == TIMING_LABEL[expected["timing"]]
    assert metrics["Estimated CrCl"] == f"{expected['crcl']:.2f} mL/min"
    assert app.session_state["latest_assessment"]["clinical_interpretation"] == (
        BAND_STATUS[expected["band"]]
    )


# --------------------------------------------------
# COMPARISON TABLE
# --------------------------------------------------

def comparison_rows() -> list[list[str]]:
    rows = []

    for scenario in SCENARIOS:
        result = run_pipeline(scenario)

        if scenario.vision_only:
            error = result.get("extraction_error")
            ok = bool(error and error.not_configured)
            rows.append([scenario.file, "AI vision (not set up here)",
                         "Plain 'cannot be read in this setup' message",
                         "same" if ok else str(error), "PASS" if ok else "FAIL"])
            continue

        extraction = result["extraction"]
        got_labs = {k: (v.value, v.unit) for k, v in extraction.values.items()}
        labs_ok = got_labs == scenario.labs
        rows.append([scenario.file, "Values + units filled",
                     f"{len(scenario.labs)} values", f"{len(got_labs)} values, "
                     + ("all match" if labs_ok else f"got {got_labs}"),
                     "PASS" if labs_ok else "FAIL"])

        if scenario.blocked_field:
            got = [i.field for i in result["blocking"]]
            ok = got == [scenario.blocked_field]
            rows.append(["", "Form blocks submission", scenario.blocked_field,
                         ", ".join(got) or "not blocked", "PASS" if ok else "FAIL"])
            continue

        expected = expected_for(scenario)
        a = result["assessment"]
        for label, want, got in [
            ("Normalized concentration", f"{expected['concentration_ng_ml']} ng/mL",
             f"{float(a['concentration_ng_ml'])} ng/mL"),
            (f"Timing ({scenario.hours_after_dose:g} h after dose)", expected["timing"],
             a["timing_status"]),
            ("Range comparison", BAND_STATUS[expected["band"]],
             a["clinical_interpretation"]),
            ("Estimated CrCl", f"{expected['crcl']:.2f}",
             f"{a['estimated_crcl_ml_min']:.2f}"),
        ]:
            rows.append(["", label, want, got, "PASS" if want == got else "FAIL"])

    return rows


if __name__ == "__main__":
    print("| Sample | Check | Expected (hand-worked) | Actual (app) | Result |")
    print("|---|---|---|---|---|")
    for row in comparison_rows():
        print("| " + " | ".join(row) + " |")
