
"""Tests for Digoxin assessment records."""

from datetime import datetime, timedelta

import pytest

from services.assessment_service import build_digoxin_assessment


BASE = {
    "patient_id": "DEMO-001",
    "age": 65,
    "dose_mg": "0.125",
    "frequency": "Once daily",
    "concentration": "0.7",
    "concentration_unit": "ng/mL",
    "last_dose_time": datetime(2026, 12, 18, 8, 0),
    "sample_time": datetime(2026, 12, 18, 18, 0),
}


def build(**overrides):
    values = {**BASE, **overrides}
    return build_digoxin_assessment(**values)


def test_build_valid_assessment():
    result = build()

    assert result["patient_id"] == "DEMO-001"
    assert result["concentration_ng_ml"] == "0.7"
    assert result["hours_since_last_dose"] == 10
    assert result["timing_status"] == "preferred_window"


def test_reject_invalid_patient_id():
    with pytest.raises(ValueError):
        build(patient_id="Patient Name")


def test_reject_underage_patient():
    with pytest.raises(ValueError):
        build(age=17)


def test_reject_zero_dose():
    with pytest.raises(ValueError):
        build(dose_mg="0")


def test_reject_zero_concentration():
    with pytest.raises(ValueError):
        build(concentration="0")


def test_reject_bad_frequency():
    with pytest.raises(ValueError):
        build(frequency="Every few hours")


def test_too_early_sample_is_flagged():
    result = build(
        sample_time=BASE["last_dose_time"]
        + timedelta(hours=3)
    )

    assert result["timing_status"] == "too_early"
    assert result["minimum_interval_met"] is False


def test_optional_lab_values_are_recorded():
    result = build(
        potassium="3.8",
        magnesium="0.82",
        creatinine="1.1",
    )

    assert result["potassium"] == "3.8"
    assert result["magnesium"] == "0.82"
    assert result["creatinine"] == "1.1"


def test_negative_optional_lab_is_rejected():
    with pytest.raises(ValueError):
        build(potassium="-1")


def test_unknown_symptom_is_rejected():
    with pytest.raises(ValueError):
        build(symptoms=["Unknown symptom"])
