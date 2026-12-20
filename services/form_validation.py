
"""Check the assessment form and explain every problem in plain language.

The assessment service stops at the first invalid value. This module
checks every field independently first, so the user sees all problems
at once. Each problem says where it is, what is wrong, how to fix it,
and gives an example of a valid entry.

Two severities:
- ERROR blocks submission (the service would reject the value).
- CHECK does not block. It flags a likely unit mix-up to confirm.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

ERROR = "error"
CHECK = "check"

PATIENT_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{2,31}")
NEXT_DOSE_FORMAT = "%Y-%m-%d %H:%M"


@dataclass(frozen=True)
class FieldIssue:
    section: str
    field: str
    problem: str
    fix: str
    example: str = ""
    severity: str = ERROR


class FormValidationError(ValueError):
    """Raised when the form has blocking problems."""

    def __init__(self, issues: list[FieldIssue]):
        super().__init__(f"{len(issues)} form problem(s)")
        self.issues = issues


def _parse_number(text: Any) -> tuple[Decimal | None, str | None]:
    """Return (number, None) or (None, reason) for a text entry."""

    raw = "" if text is None else str(text).strip()

    if not raw:
        return None, "empty"

    if raw[0] in "<>":
        return None, "limit"

    if re.fullmatch(r"\d+,\d+", raw):
        return None, "comma"

    if re.search(r"[A-Za-zµμ/%]", raw):
        return None, "letters"

    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None, "invalid"

    if not value.is_finite():
        return None, "invalid"

    if value <= 0:
        return None, "not_positive"

    return value, None


_NUMBER_PROBLEMS = {
    "limit": (
        "A value starting with < or > is a measuring limit, not an exact "
        "result, so it cannot be calculated with.",
        "Enter an exact number only if a clinician confirms how to record it.",
    ),
    "comma": (
        "A comma was used as the decimal separator.",
        "Use a decimal point instead of a comma.",
    ),
    "letters": (
        "The value contains letters or a unit.",
        "Type only the number. Choose the unit from the unit list.",
    ),
    "invalid": (
        "This is not a valid number.",
        "Type a plain number, using a point for decimals.",
    ),
    "not_positive": (
        "The value must be greater than zero.",
        "Check the source and enter the positive result.",
    ),
}


def _number_issue(
    section, field, reason, example, *, required_missing=None, missing_fix=None
):
    if reason == "empty":
        return FieldIssue(
            section, field,
            required_missing or "This field is empty.",
            missing_fix or "Enter the value.",
            example,
        )

    problem, fix = _NUMBER_PROBLEMS[reason]
    return FieldIssue(section, field, problem, fix, example)


def collect_form_issues(values: dict[str, Any], now: datetime) -> list[FieldIssue]:
    """Check every form field and return all problems found.

    `values` holds the raw widget values (see app.py). Datetimes
    must be naive local times, comparable with `now`.
    """

    issues: list[FieldIssue] = []
    add = issues.append

    # ---------------- 1. Patient information ----------------
    section = "1. Patient Information"
    patient_id = (values.get("patient_id") or "").strip()

    if not patient_id:
        add(FieldIssue(
            section, "Fictional patient ID",
            "The patient ID is empty.",
            "Enter a made-up ID. Never use a real name or hospital number.",
            "DEMO-001",
        ))
    elif not PATIENT_ID_PATTERN.fullmatch(patient_id):
        reasons = []

        if " " in patient_id:
            reasons.append("it contains spaces")
        if len(patient_id) < 3:
            reasons.append("it is shorter than 3 characters")
        if len(patient_id) > 32:
            reasons.append("it is longer than 32 characters")
        if re.search(r"[^A-Za-z0-9_-]", patient_id.replace(" ", "")):
            reasons.append("it contains symbols other than - and _")
        if not patient_id[0].isalnum():
            reasons.append("it must start with a letter or number")

        add(FieldIssue(
            section, "Fictional patient ID",
            f'"{patient_id}" is not a valid ID: '
            + ("; ".join(reasons) or "it has an unsupported format") + ".",
            "Use 3–32 letters, numbers, hyphens or underscores.",
            "DEMO-001 or PT_042",
        ))

    age = values.get("age")

    if age is None or int(age) < 18:
        add(FieldIssue(
            section, "Age (years)",
            f"Age {age} is below 18. This prototype supports adults only.",
            "Enter the age of an adult patient (18 or older).",
            "65",
        ))

    if values.get("weight_enabled") and not (values.get("weight_kg") or 0) > 0:
        add(FieldIssue(
            section, "Weight (kg)",
            "Weight is switched on but set to 0 kg.",
            "Enter the weight, or untick 'Enter patient weight'.",
            "68.5",
        ))

    # ---------------- 2. Medication ----------------
    section = "2. Medication Information"
    dose_unit = values.get("dose_unit", "mg")
    dose, reason = _parse_number(values.get("dose_value"))

    if reason:
        add(_number_issue(
            section, "Current Digoxin dose", reason,
            "0.125 (with unit mg) or 125 (with unit mcg)",
            required_missing="The Digoxin dose is required.",
            missing_fix=(
                "Type the dose as a number and choose mg or mcg in "
                "the 'Dose unit' list."
            ),
        ))
    elif dose_unit == "mg" and dose > 1:
        add(FieldIssue(
            section, "Current Digoxin dose",
            f"{dose} mg is far larger than usual Digoxin tablet strengths "
            "(for example 0.0625–0.25 mg). The unit may be wrong.",
            "If the number is in micrograms, change the unit to mcg.",
            "125 mcg = 0.125 mg",
            CHECK,
        ))
    elif dose_unit == "mcg" and dose < 1:
        add(FieldIssue(
            section, "Current Digoxin dose",
            f"{dose} mcg is far smaller than usual Digoxin doses. "
            "The unit may be wrong.",
            "If the number is in milligrams, change the unit to mg.",
            "0.125 mg = 125 mcg",
            CHECK,
        ))

    # ---------------- 3. Dose and sample timing ----------------
    section = "3. Dose and Sample Timing"
    last_dose = values.get("last_dose_time")
    sample = values.get("sample_time")
    timing_example = "Last dose 18/12/2026 08:00, sample 18/12/2026 18:00"

    if last_dose and last_dose > now:
        add(FieldIssue(
            section, "Date and time of last dose",
            f"The last dose ({last_dose:%d/%m/%Y %H:%M}) is in the future.",
            "Enter when the last dose was actually taken.",
            timing_example,
        ))

    if sample and sample > now:
        add(FieldIssue(
            section, "Blood sample date and time",
            f"The blood sample time ({sample:%d/%m/%Y %H:%M}) is in the future.",
            "Enter when the blood was actually drawn.",
            timing_example,
        ))

    if last_dose and sample and sample < last_dose:
        add(FieldIssue(
            section, "Blood sample date and time",
            f"The blood sample ({sample:%d/%m/%Y %H:%M}) is before the last "
            f"dose ({last_dose:%d/%m/%Y %H:%M}). A sample must be taken after "
            "the dose it measures.",
            "Check both dates and times, including AM/PM and the day.",
            timing_example,
        ))

    if values.get("pre_dose_confirmed"):
        next_text = (values.get("next_dose_text") or "").strip()
        field = "Next scheduled dose date and time"

        if not next_text:
            add(FieldIssue(
                section, field,
                "The pre-dose box is ticked, but the next dose time is empty.",
                "Enter the next scheduled dose, or untick the pre-dose box.",
                "2026-12-20 08:00",
            ))
        else:
            try:
                next_dose = datetime.strptime(next_text, NEXT_DOSE_FORMAT)
            except ValueError:
                add(FieldIssue(
                    section, field,
                    f'"{next_text}" is not in the expected format.',
                    "Use year-month-day, then 24-hour time.",
                    "2026-12-20 08:00",
                ))
            else:
                if last_dose and next_dose <= last_dose:
                    add(FieldIssue(
                        section, field,
                        "The next dose is not after the last dose.",
                        "Enter the next dose that follows the last dose.",
                        "Last dose 2026-12-19 08:00, next dose 2026-12-20 08:00",
                    ))
                elif sample and sample > next_dose:
                    add(FieldIssue(
                        section, field,
                        "The blood sample was taken after the next dose, so it "
                        "cannot be a pre-dose sample.",
                        "Check the times, or untick the pre-dose box.",
                        "Sample 2026-12-20 07:45, next dose 2026-12-20 08:00",
                    ))

    # ---------------- 4. Laboratory information ----------------
    section = "4. Laboratory Information"
    concentration, reason = _parse_number(values.get("concentration"))

    if reason:
        add(_number_issue(
            section, "Measured Digoxin concentration", reason,
            "0.8 (with unit ng/mL)",
            required_missing=(
                "The Digoxin concentration is required. The assessment "
                "is built around this value."
            ),
            missing_fix=(
                "Type the result from the lab report and choose its unit, "
                "or use 'Fill from a laboratory report' above."
            ),
        ))

    optional_labs = [
        ("Potassium (mmol/L)", "potassium", "4.2"),
        ("Magnesium", "magnesium", "0.8 (mmol/L) or 1.9 (mg/dL)"),
        ("Serum creatinine", "creatinine", "1.1 (mg/dL) or 97 (µmol/L)"),
        ("Calcium", "calcium", "2.3 (mmol/L) or 9.2 (mg/dL)"),
    ]

    parsed_labs = {}

    for label, key, example in optional_labs:
        value, reason = _parse_number(values.get(key))

        if reason and reason != "empty":
            add(_number_issue(section, label, reason, example))
        elif value is not None:
            parsed_labs[key] = value

    unit_checks = [
        ("creatinine", "Serum creatinine", "creatinine_unit",
         "mg/dL", Decimal("20"), "µmol/L", Decimal("20")),
        ("calcium", "Calcium", "calcium_unit",
         "mmol/L", Decimal("5"), "mg/dL", Decimal("5")),
    ]

    for key, label, unit_key, small_unit, small_max, large_unit, large_min in unit_checks:
        value = parsed_labs.get(key)
        unit = values.get(unit_key)

        if value is None:
            continue

        if unit == small_unit and value > small_max:
            add(FieldIssue(
                section, label,
                f"{value} {small_unit} looks like a value in {large_unit}. "
                "A wrong unit changes every calculation that uses it.",
                f"If the report says {large_unit}, change the unit.",
                f"{value} {large_unit}",
                CHECK,
            ))
        elif unit == large_unit and value < large_min:
            add(FieldIssue(
                section, label,
                f"{value} {large_unit} looks like a value in {small_unit}.",
                f"If the report says {small_unit}, change the unit.",
                f"{value} {small_unit}",
                CHECK,
            ))

    # ---------------- 5. Clinical observations ----------------
    section = "5. Clinical Observations"

    if values.get("heart_rate_enabled") and not (values.get("heart_rate") or 0) > 0:
        add(FieldIssue(
            section, "Heart rate",
            "Heart rate is switched on but set to 0.",
            "Enter the measured heart rate, or untick 'Enter heart rate'.",
            "72",
        ))

    for key, label, limit, example in [
        ("blood_pressure", "Blood pressure", 100, "120/80 mmHg"),
        ("symptom_onset", "When did symptoms start?", 200, "2 days ago"),
    ]:
        text = (values.get(key) or "").strip()

        if len(text) > limit:
            add(FieldIssue(
                section, label,
                f"The entry is {len(text)} characters; the limit is {limit}.",
                "Shorten the text.",
                example,
            ))

    return issues


# Known service messages -> where and how to fix them.
_SERVICE_MESSAGES = [
    ("Sample collection cannot precede", "3. Dose and Sample Timing",
     "Blood sample date and time", "Make the sample time later than the last dose.",
     "Last dose 18/12/2026 08:00, sample 18/12/2026 18:00"),
    ("consistent timezone", "3. Dose and Sample Timing",
     "Dose and sample times", "Re-enter the dates and times, then submit again.", ""),
    ("Next scheduled dose", "3. Dose and Sample Timing",
     "Next scheduled dose date and time", "Use the format shown.", "2026-12-20 08:00"),
    ("Unable to calculate a valid CrCl", "1. Patient Information",
     "Weight, sex and creatinine", "Check age, weight and creatinine with its unit.",
     "Weight 68 kg, creatinine 1.1 mg/dL"),
    ("concentration unit", "4. Laboratory Information",
     "Concentration unit", "Choose ng/mL, µg/L or mcg/L.", "0.8 ng/mL"),
]


def explain_service_error(message: str) -> FieldIssue:
    """Turn an error raised by the assessment service into a FieldIssue."""

    for needle, section, field, fix, example in _SERVICE_MESSAGES:
        if needle.casefold() in message.casefold():
            return FieldIssue(section, field, message, fix, example)

    return FieldIssue(
        "Assessment",
        "Submitted information",
        message,
        "Correct the field named in the message and submit again.",
    )
