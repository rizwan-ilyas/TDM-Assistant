
"""Tests for the deterministic assessment report."""

from datetime import datetime

from services.assessment_service import build_digoxin_assessment
from services.report_service import format_digoxin_report


def test_report_contains_values_and_limitations():

    assessment = build_digoxin_assessment(
        patient_id="DEMO-002",
        age=72,
        dose_mg="0.125",
        frequency="Once daily",
        concentration="0.65",
        concentration_unit="µg/L",
        last_dose_time=datetime(2026, 12, 18, 8, 0),
        sample_time=datetime(2026, 12, 18, 18, 0),
    )

    report = format_digoxin_report(assessment)

    assert "DEMO-002" in report
    assert "0.65 ng/mL" in report
    assert "pending Pharmacy approval" in report
    assert "No toxicity diagnosis" in report
