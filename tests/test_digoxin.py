
"""Tests for Digoxin unit and timing calculations."""

from datetime import datetime, timedelta

import pytest

from calculations.digoxin import (
    calculate_elapsed_hours,
    assess_sample_timing,
)
from utils.units import convert_digoxin_concentration_to_ng_ml


def test_ng_ml_conversion():
    result = convert_digoxin_concentration_to_ng_ml(
        "1.25", "ng/mL"
    )
    assert result == 1.25


def test_microgram_per_litre_conversion():
    result = convert_digoxin_concentration_to_ng_ml(
        "1.25", "µg/L"
    )
    assert result == 1.25


def test_mcg_per_litre_conversion():
    result = convert_digoxin_concentration_to_ng_ml(
        "1.25", "mcg/L"
    )
    assert result == 1.25


def test_unsupported_unit():
    with pytest.raises(ValueError):
        convert_digoxin_concentration_to_ng_ml(
            "1.25", "mg/L"
        )


def test_negative_concentration():
    with pytest.raises(ValueError):
        convert_digoxin_concentration_to_ng_ml(
            "-1", "ng/mL"
        )


def test_non_finite_concentration():
    with pytest.raises(ValueError):
        convert_digoxin_concentration_to_ng_ml(
            "nan", "ng/mL"
        )


def test_elapsed_hours():
    last_dose = datetime(2026, 12, 19, 8, 0)
    sample = datetime(2026, 12, 19, 16, 0)

    assert calculate_elapsed_hours(last_dose, sample) == 8


def test_sample_before_last_dose():
    last_dose = datetime(2026, 12, 19, 10, 0)
    sample = datetime(2026, 12, 19, 8, 0)

    with pytest.raises(ValueError):
        calculate_elapsed_hours(last_dose, sample)


def test_mixed_timezone_information():
    from datetime import timezone

    last_dose = datetime(2026, 12, 19, 8, 0)
    sample = datetime(
        2026, 12, 19, 16, 0, tzinfo=timezone.utc
    )

    with pytest.raises(ValueError):
        calculate_elapsed_hours(last_dose, sample)


def test_sample_too_early():
    last_dose = datetime(2026, 12, 19, 8, 0)
    sample = last_dose + timedelta(hours=4)

    result = assess_sample_timing(last_dose, sample)

    assert result.status == "too_early"
    assert result.minimum_interval_met is False


def test_minimum_interval_met():
    last_dose = datetime(2026, 12, 19, 8, 0)
    sample = last_dose + timedelta(hours=7)

    result = assess_sample_timing(last_dose, sample)

    assert result.status == "minimum_interval_met"
    assert result.minimum_interval_met is True
    assert result.within_preferred_window is False


@pytest.mark.parametrize("hours", [8, 10, 12])
def test_preferred_sampling_window(hours):
    last_dose = datetime(2026, 12, 19, 8, 0)
    sample = last_dose + timedelta(hours=hours)

    result = assess_sample_timing(last_dose, sample)

    assert result.status == "preferred_window"
    assert result.within_preferred_window is True


def test_outside_preferred_window():
    last_dose = datetime(2026, 12, 19, 8, 0)
    sample = last_dose + timedelta(hours=15)

    result = assess_sample_timing(last_dose, sample)

    assert result.status == "outside_preferred_window"



def test_pre_dose_sample_route():
    last_dose = datetime(2026, 12, 18, 8, 0)
    next_dose = datetime(2026, 12, 19, 8, 0)
    sample = datetime(2026, 12, 19, 7, 55)

    result = assess_sample_timing(
        last_dose,
        sample,
        sample_is_pre_dose=True,
        next_dose_time=next_dose,
    )

    assert result.status == "pre_dose_pending_verification"
    assert result.pre_dose_sample_reported is True
    assert result.requires_clinical_verification is True
    assert result.within_preferred_window is False
