"""Tests for whole-form validation messages."""

from datetime import datetime

import pytest

from services.form_validation import (
    CHECK,
    ERROR,
    collect_form_issues,
    explain_service_error,
)

NOW = datetime(2026, 12, 20, 12, 0)

VALID = {
    "patient_id": "DEMO-001",
    "age": 65,
    "weight_enabled": False,
    "weight_kg": 60.0,
    "dose_value": "0.125",
    "dose_unit": "mg",
    "last_dose_time": datetime(2026, 12, 19, 8, 0),
    "sample_time": datetime(2026, 12, 19, 18, 0),
    "pre_dose_confirmed": False,
    "next_dose_text": "",
    "concentration": "0.8",
    "potassium": "",
    "magnesium": "",
    "magnesium_unit": "mmol/L",
    "creatinine": "",
    "creatinine_unit": "mg/dL",
    "calcium": "",
    "calcium_unit": "mmol/L",
    "heart_rate_enabled": False,
    "heart_rate": 70.0,
    "blood_pressure": "",
    "symptom_onset": "",
}


def issues_for(**changes):
    return collect_form_issues({**VALID, **changes}, NOW)


def test_valid_form_has_no_issues():
    assert issues_for() == []


def test_all_problems_are_reported_together():
    issues = issues_for(patient_id="", dose_value="", concentration="")

    fields = {issue.field for issue in issues}
    assert fields == {
        "Fictional patient ID",
        "Current Digoxin dose",
        "Measured Digoxin concentration",
    }
    assert all(issue.severity == ERROR for issue in issues)


def test_every_error_has_fix_and_example():
    issues = issues_for(patient_id="", age=12, dose_value="abc", concentration="0,8")

    for issue in issues:
        assert issue.problem and issue.fix and issue.example


@pytest.mark.parametrize(
    "patient_id, expected",
    [("Ali Khan", "spaces"), ("AB", "shorter than 3"), ("DEMO#1", "symbols")],
)
def test_patient_id_problem_is_specific(patient_id, expected):
    (issue,) = issues_for(patient_id=patient_id)
    assert expected in issue.problem


@pytest.mark.parametrize(
    "text, expected",
    [
        ("0,8", "comma"),
        ("0.8 ng/mL", "letters or a unit"),
        ("<0.2", "measuring limit"),
        ("0", "greater than zero"),
    ],
)
def test_concentration_number_problems(text, expected):
    (issue,) = issues_for(concentration=text)
    assert issue.field == "Measured Digoxin concentration"
    assert expected in issue.problem


def test_sample_before_dose_explains_with_times():
    (issue,) = issues_for(sample_time=datetime(2026, 12, 19, 6, 0))
    assert "before the last dose" in issue.problem
    assert "19/12/2026 06:00" in issue.problem


def test_future_sample_time_is_an_error():
    (issue,) = issues_for(sample_time=datetime(2026, 12, 20, 15, 0))
    assert "future" in issue.problem


def test_pre_dose_needs_next_dose_in_right_format():
    (missing,) = issues_for(pre_dose_confirmed=True)
    (bad,) = issues_for(pre_dose_confirmed=True, next_dose_text="20/12/2026 8am")

    assert "empty" in missing.problem
    assert "expected format" in bad.problem
    assert bad.example == "2026-12-20 08:00"


def test_optional_lab_left_blank_is_fine_but_bad_value_is_not():
    assert issues_for(potassium="") == []
    (issue,) = issues_for(potassium="high")
    assert issue.field == "Potassium (mmol/L)"


def test_likely_unit_mixups_are_non_blocking_checks():
    issues = issues_for(dose_value="125", creatinine="124", creatinine_unit="mg/dL")

    assert {issue.severity for issue in issues} == {CHECK}
    assert any("mcg" in issue.fix for issue in issues)
    assert any("µmol/L" in issue.problem for issue in issues)


def test_service_error_is_mapped_to_a_field():
    issue = explain_service_error("Sample collection cannot precede the last dose.")
    assert issue.field == "Blood sample date and time"
    assert issue.example

    fallback = explain_service_error("Something unexpected.")
    assert fallback.problem == "Something unexpected."
