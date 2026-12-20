
"""Versioned Digoxin clinical reference rules.

All clinical rules remain disabled until an authorized
clinical review has been recorded.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class ConcentrationRule:
    name: str
    indication: str
    lower_ng_ml: Decimal
    upper_exclusive_ng_ml: Decimal
    source: str
    source_url: str
    publication_year: int
    approval_status: str
    approved_by: str | None = None
    approved_on: date | None = None


HFrEF_REFERENCE_RULE = ConcentrationRule(
    name="HFrEF Digoxin concentration target",
    indication="HFrEF",
    lower_ng_ml=Decimal("0.5"),
    upper_exclusive_ng_ml=Decimal("0.9"),
    source="2022 AHA/ACC/HFSA Heart Failure Guideline, Table 14",
    source_url=(
        "https://professional.heart.org/en/-/media/"
        "832EA0F4E73948848612F228F7FA2D35.pdf"
    ),
    publication_year=2022,
    approval_status="draft",
)


@dataclass(frozen=True)
class ConcentrationAssessment:
    status: str
    concentration_ng_ml: Decimal
    message: str
    source: str


def assess_hfref_concentration(
    concentration_ng_ml: Decimal,
    indication: str,
    sample_status: str,
    rule: ConcentrationRule = HFrEF_REFERENCE_RULE,
    pre_dose_verification_confirmed: bool = False,
) -> ConcentrationAssessment:
    """
    Compare a concentration against the proposed HFrEF target.

    The result is disabled until the clinical rule has been
    approved by the responsible Pharmacy reviewer.
    """

    try:
        value = Decimal(str(concentration_ng_ml))
    except (TypeError, ValueError):
        raise ValueError(
            "Enter a valid numerical concentration."
        ) from None

    if not value.is_finite() or value < 0:
        raise ValueError(
            "Concentration must be finite and non-negative."
        )

    if not isinstance(indication, str):
        raise ValueError("A clinical indication is required.")

    if indication.strip().casefold() != "hfref":
        return ConcentrationAssessment(
            status="unsupported_indication",
            concentration_ng_ml=value,
            message=(
                "This module currently supports HFrEF only."
            ),
            source=rule.source,
        )

    if sample_status == "too_early":
        return ConcentrationAssessment(
            status="sampling_not_eligible",
            concentration_ng_ml=value,
            message=(
                "Routine concentration interpretation is blocked "
                "because the sample was collected too early."
            ),
            source=rule.source,
        )

    if sample_status == "pre_dose_pending_verification":
        if not pre_dose_verification_confirmed:
            return ConcentrationAssessment(
                status="pre_dose_verification_required",
                concentration_ng_ml=value,
                message=(
                    "Verify pre-dose sampling with the "
                    "responsible healthcare professional."
                ),
                source=rule.source,
            )

    elif sample_status not in {
        "minimum_interval_met",
        "preferred_window",
        "outside_preferred_window",
    }:
        return ConcentrationAssessment(
            status="sampling_not_eligible",
            concentration_ng_ml=value,
            message="The sample timing status is unsupported.",
            source=rule.source,
        )

    if (
        rule.approval_status != "approved"
        or not rule.approved_by
        or not rule.approved_on
    ):
        return ConcentrationAssessment(
            status="pending_clinical_approval",
            concentration_ng_ml=value,
            message=(
                "This clinical reference rule has not yet "
                "received Pharmacy approval. No concentration "
                "classification is enabled."
            ),
            source=rule.source,
        )

    if value < rule.lower_ng_ml:
        status = "below_reference_target"
        message = (
            "The concentration is below the proposed HFrEF "
            "reference target. This does not independently "
            "establish inadequate treatment."
        )

    elif value < rule.upper_exclusive_ng_ml:
        status = "within_reference_target"
        message = (
            "The concentration is within the HFrEF reference "
            "target. This does not rule out toxicity or "
            "establish that treatment is safe."
        )

    else:
        status = "at_or_above_reference_upper_boundary"
        message = (
            "The concentration is at or above the HFrEF "
            "reference upper boundary. Clinical review is required. "
            "This is not a diagnosis of toxicity."
        )

    return ConcentrationAssessment(
        status=status,
        concentration_ng_ml=value,
        message=message,
        source=rule.source,
    )

def assess_hfref_concentration_provisional(
    concentration_ng_ml: Decimal,
    indication: str,
    sample_status: str,
    rule: ConcentrationRule = HFrEF_REFERENCE_RULE,
    pre_dose_verification_confirmed: bool = False,
) -> ConcentrationAssessment:
    """
    Demonstration-only comparison against the draft HFrEF range.

    This function does not grant clinical approval.
    """

    try:
        value = Decimal(str(concentration_ng_ml))
    except (TypeError, ValueError):
        raise ValueError(
            "Enter a valid numerical concentration."
        ) from None

    if not value.is_finite() or value < 0:
        raise ValueError(
            "Concentration must be finite and non-negative."
        )

    if indication.strip().casefold() != "hfref":
        return ConcentrationAssessment(
            status="unsupported_indication",
            concentration_ng_ml=value,
            message="This demonstration supports HFrEF only.",
            source=rule.source,
        )

    if sample_status == "too_early":
        return ConcentrationAssessment(
            status="sampling_not_eligible",
            concentration_ng_ml=value,
            message=(
                "Comparison is blocked because the sample "
                "was collected less than 6 hours after the dose."
            ),
            source=rule.source,
        )

    if sample_status == "pre_dose_pending_verification":
        if not pre_dose_verification_confirmed:
            return ConcentrationAssessment(
                status="pre_dose_verification_required",
                concentration_ng_ml=value,
                message=(
                    "Pre-dose timing requires confirmation "
                    "by a responsible healthcare professional."
                ),
                source=rule.source,
            )

    elif sample_status not in {
        "minimum_interval_met",
        "preferred_window",
        "outside_preferred_window",
    }:
        return ConcentrationAssessment(
            status="sampling_not_eligible",
            concentration_ng_ml=value,
            message="The sample timing status is unsupported.",
            source=rule.source,
        )

    if value < rule.lower_ng_ml:
        status = "provisional_below_reference_target"
        message = (
            "The concentration is below the proposed "
            "HFrEF reference range. This does not independently "
            "establish inadequate treatment."
        )

    elif value < rule.upper_exclusive_ng_ml:
        status = "provisional_within_reference_target"
        message = (
            "The concentration is within the proposed "
            "HFrEF reference range. This does not rule out "
            "toxicity or establish that treatment is safe."
        )

    else:
        status = "provisional_at_or_above_reference_upper_boundary"
        message = (
            "The concentration is at or above the proposed "
            "HFrEF reference upper boundary. Clinical review "
            "is required. This is not a diagnosis of toxicity."
        )

    return ConcentrationAssessment(
        status=status,
        concentration_ng_ml=value,
        message=message,
        source=rule.source,
    )