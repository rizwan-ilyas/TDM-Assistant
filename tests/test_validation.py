
"""Tests for patient input validation."""

import pytest

from utils.validation import validate_adult_age


def test_valid_adult_age():
    assert validate_adult_age(25) == 25


def test_valid_adult_age_boundary():
    assert validate_adult_age(18) == 18


def test_underage_patient_rejected():
    with pytest.raises(ValueError):
        validate_adult_age(17)


def test_fractional_age_rejected():
    with pytest.raises(ValueError):
        validate_adult_age(25.5)


def test_invalid_age_rejected():
    with pytest.raises(ValueError):
        validate_adult_age("unknown")
