
"""Digoxin sampling-time calculations."""

from dataclasses import dataclass
from datetime import datetime

# Sampling-time rules (see docs/digoxin_rule_register.md).
MINIMUM_INTERVAL_HOURS = 6
PREFERRED_WINDOW_START_HOURS = 8
PREFERRED_WINDOW_END_HOURS = 12


@dataclass(frozen=True)
class SampleTimingAssessment:
    """Stores the result of sample timing validation."""

    hours_since_last_dose: float
    status: str
    minimum_interval_met: bool
    within_preferred_window: bool
    pre_dose_sample_reported: bool
    requires_clinical_verification: bool
    message: str


def _check_timezone_consistency(*times: datetime) -> None:
    """Ensure all datetimes use consistent timezone information."""

    awareness = [
        value.utcoffset() is not None
        for value in times
    ]

    if len(set(awareness)) > 1:
        raise ValueError(
            "All date/time values must use consistent timezone information."
        )


def calculate_elapsed_hours(
    last_dose_time: datetime,
    sample_time: datetime,
) -> float:
    """Calculate elapsed time between a dose and sample."""

    if not isinstance(last_dose_time, datetime):
        raise ValueError("Last dose time must be a datetime.")

    if not isinstance(sample_time, datetime):
        raise ValueError("Sample time must be a datetime.")

    _check_timezone_consistency(
        last_dose_time,
        sample_time,
    )

    elapsed_seconds = (
        sample_time - last_dose_time
    ).total_seconds()

    if elapsed_seconds < 0:
        raise ValueError(
            "Sample collection cannot precede the last dose."
        )

    return elapsed_seconds / 3600


def assess_sample_timing(
    last_dose_time: datetime,
    sample_time: datetime,
    sample_is_pre_dose: bool = False,
    next_dose_time: datetime | None = None,
) -> SampleTimingAssessment:
    """
    Assess Digoxin concentration sample timing.

    Minimum interval:
        At least 6 hours after the last dose.

    Preferred post-dose window:
        8 to 12 hours.

    Alternative:
        A reported pre-dose sample requires verification
        against the next scheduled dose.

    This function does not diagnose toxicity or safety.
    """

    elapsed = calculate_elapsed_hours(
        last_dose_time,
        sample_time,
    )

    if sample_is_pre_dose:

        if next_dose_time is None:
            raise ValueError(
                "Next scheduled dose time is required "
                "for pre-dose verification."
            )

        if not isinstance(next_dose_time, datetime):
            raise ValueError(
                "Next scheduled dose must be a valid datetime."
            )

        _check_timezone_consistency(
            last_dose_time,
            sample_time,
            next_dose_time,
        )

        if next_dose_time <= last_dose_time:
            raise ValueError(
                "Next scheduled dose must follow the last dose."
            )

        if sample_time > next_dose_time:
            raise ValueError(
                "Sample collection occurred after "
                "the next scheduled dose."
            )

        return SampleTimingAssessment(
            hours_since_last_dose=round(elapsed, 2),
            status="pre_dose_pending_verification",
            minimum_interval_met=False,
            within_preferred_window=False,
            pre_dose_sample_reported=True,
            requires_clinical_verification=True,
            message=(
                "A pre-dose sample was reported. Verify that "
                "collection occurred immediately before the "
                "scheduled dose. Clinical verification is required."
            ),
        )

    if elapsed < MINIMUM_INTERVAL_HOURS:
        return SampleTimingAssessment(
            hours_since_last_dose=round(elapsed, 2),
            status="too_early",
            minimum_interval_met=False,
            within_preferred_window=False,
            pre_dose_sample_reported=False,
            requires_clinical_verification=True,
            message=(
                "Less than 6 hours have elapsed. "
                "Routine concentration interpretation is blocked."
            ),
        )

    if elapsed < PREFERRED_WINDOW_START_HOURS:
        return SampleTimingAssessment(
            hours_since_last_dose=round(elapsed, 2),
            status="minimum_interval_met",
            minimum_interval_met=True,
            within_preferred_window=False,
            pre_dose_sample_reported=False,
            requires_clinical_verification=False,
            message=(
                "The minimum 6-hour interval is met, "
                "but the preferred 8-12-hour window is not."
            ),
        )

    if elapsed <= PREFERRED_WINDOW_END_HOURS:
        return SampleTimingAssessment(
            hours_since_last_dose=round(elapsed, 2),
            status="preferred_window",
            minimum_interval_met=True,
            within_preferred_window=True,
            pre_dose_sample_reported=False,
            requires_clinical_verification=False,
            message=(
                "The sample is within the preferred "
                "8-12-hour post-dose window."
            ),
        )

    return SampleTimingAssessment(
        hours_since_last_dose=round(elapsed, 2),
        status="outside_preferred_window",
        minimum_interval_met=True,
        within_preferred_window=False,
        pre_dose_sample_reported=False,
        requires_clinical_verification=True,
        message=(
            "The minimum interval is met, but the sample "
            "is outside the preferred window. Verify the "
            "dosing schedule and interpret with caution."
        ),
    )
