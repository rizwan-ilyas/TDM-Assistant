
"""Tests for Digoxin concentration assessment."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from calculations.digoxin_rules import (
    HFrEF_REFERENCE_RULE,
    assess_hfref_concentration,
)


APPROVED_RULE = replace(
    HFrEF_REFERENCE_RULE,
    approval_status="approved",
    approved_by="Test Pharmacy Reviewer",
    approved_on=date(2026, 12, 19),
)


def assess(value, rule=APPROVED_RULE):
    return assess_hfref_concentration(
        concentration_ng_ml=Decimal(str(value)),
        indication="HFrEF",
        sample_status="preferred_window",
        rule=rule,
    )


def test_rule_starts_disabled():
    result = assess(
        "0.7",
        rule=HFrEF_REFERENCE_RULE,
    )

    assert result.status == "pending_clinical_approval"


def test_below_reference_target():
    result = assess("0.49")

    assert result.status == "below_reference_target"


def test_lower_boundary_is_included():
    result = assess("0.5")

    assert result.status == "within_reference_target"


def test_inside_reference_target():
    result = assess("0.7")

    assert result.status == "within_reference_target"


def test_just_below_upper_boundary():
    result = assess("0.899")

    assert result.status == "within_reference_target"


def test_upper_boundary_is_excluded():
    result = assess("0.9")

    assert result.status == "at_or_above_reference_upper_boundary"


def test_above_reference_target():
    result = assess("1.2")

    assert result.status == "at_or_above_reference_upper_boundary"


def test_unsupported_indication():
    result = assess_hfref_concentration(
        Decimal("0.7"),
        "Atrial Fibrillation",
        "preferred_window",
        APPROVED_RULE,
    )

    assert result.status == "unsupported_indication"


def test_early_sample_blocks_assessment():
    result = assess_hfref_concentration(
        Decimal("0.7"),
        "HFrEF",
        "too_early",
        APPROVED_RULE,
    )

    assert result.status == "sampling_not_eligible"


def test_pre_dose_requires_verification():
    result = assess_hfref_concentration(
        Decimal("0.7"),
        "HFrEF",
        "pre_dose_pending_verification",
        APPROVED_RULE,
    )

    assert result.status == "pre_dose_verification_required"


def test_pre_dose_can_be_reviewed_after_verification():
    result = assess_hfref_concentration(
        Decimal("0.7"),
        "HFrEF",
        "pre_dose_pending_verification",
        APPROVED_RULE,
        pre_dose_verification_confirmed=True,
    )

    assert result.status == "within_reference_target"


@pytest.mark.parametrize("value", ["-1", "NaN", "Infinity"])
def test_invalid_concentrations_rejected(value):
    with pytest.raises(ValueError):
        assess(value)
