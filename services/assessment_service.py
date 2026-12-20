
"""Build a validated, non-prescriptive Digoxin assessment."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from models.assessment_data import (
    PatientInfo,
    DigoxinMedication,
    SampleInfo,
    LabResult,
    ClinicalObservations,
    MedicationRecord,
    DigoxinAssessmentData,
)

from calculations.digoxin import assess_sample_timing
from calculations.digoxin_rules import (
    assess_hfref_concentration_provisional,
)
from calculations.pharmacokinetics import (
    calculate_creatinine_clearance,
    calculate_digoxin_clearance,
    calculate_digoxin_volume_distribution,
    calculate_elimination_rate_constant,
    calculate_half_life,
)
from utils.units import convert_digoxin_concentration_to_ng_ml
from utils.validation import validate_adult_age


ALLOWED_FREQUENCIES = {
    "Once daily",
    "Twice daily",
    "Other / not recorded",
}

ALLOWED_SYMPTOMS = {
    "Nausea or vomiting",
    "Loss of appetite",
    "Confusion",
    "Visual disturbance",
    "Unusual weakness",
    "Reported rhythm abnormality",
}

ALLOWED_DOSE_UNITS = {"mg", "mcg"}
ALLOWED_SEX_VALUES = {"Male", "Female"}

ALLOWED_MAGNESIUM_UNITS = {"mmol/L", "mg/dL"}
ALLOWED_CREATININE_UNITS = {"mg/dL", "µmol/L"}
ALLOWED_CALCIUM_UNITS = {"mmol/L", "mg/dL"}

CREATININE_UMOL_PER_MG_DL = Decimal("88.4")


def positive_decimal(value: Any, field_name: str) -> Decimal:
    """Convert a value to a finite positive decimal."""

    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a valid number.")

    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError(f"Enter a valid {field_name}.") from None

    if not parsed.is_finite() or parsed <= 0:
        raise ValueError(
            f"{field_name} must be greater than zero."
        )

    return parsed


def optional_positive_decimal(
    value: Any,
    field_name: str,
) -> str | None:
    """Validate an optional positive laboratory value."""

    if value is None or (
        isinstance(value, str) and not value.strip()
    ):
        return None

    return str(positive_decimal(value, field_name))


def optional_datetime(
    value: datetime | date | None,
    field_name: str,
) -> datetime | None:
    """Validate and normalize an optional date or datetime."""

    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())

    raise ValueError(f"Enter a valid {field_name}.")


def optional_non_negative_integer(
    value: Any,
    field_name: str,
) -> int | None:
    """Validate an optional non-negative integer."""

    if value is None:
        return None

    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a whole number.")

    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError(f"Enter a valid {field_name}.") from None

    if (
        not parsed.is_finite()
        or parsed < 0
        or parsed != parsed.to_integral_value()
    ):
        raise ValueError(
            f"{field_name} must be a non-negative whole number."
        )

    return int(parsed)


def optional_text(
    value: Any,
    field_name: str,
    max_length: int = 2000,
) -> str | None:
    """Validate optional text fields."""

    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be text.")

    cleaned = value.strip()

    if len(cleaned) > max_length:
        raise ValueError(
            f"{field_name} must be {max_length} characters or fewer."
        )

    return cleaned or None


def convert_creatinine_to_mg_dl(
    creatinine_value: Decimal,
    creatinine_unit: str,
) -> Decimal:
    """Convert serum creatinine to mg/dL."""

    if creatinine_unit == "mg/dL":
        return creatinine_value

    if creatinine_unit == "µmol/L":
        return creatinine_value / CREATININE_UMOL_PER_MG_DL

    raise ValueError("Unsupported creatinine unit.")


def calculate_assessment_crcl(
    *,
    age_years: int | float,
    weight_kg: Decimal | None,
    sex: str | None,
    creatinine_value: Decimal | None,
    creatinine_unit: str,
) -> dict[str, Any]:
    """Calculate estimated CrCl when all required inputs exist."""

    if (
        weight_kg is None
        or sex is None
        or creatinine_value is None
    ):
        return {
            "estimated_crcl_ml_min": None,
            "creatinine_mg_dl_for_crcl": None,
            "crcl_formula": "Cockcroft-Gault",
            "crcl_status": "Not calculated",
            "crcl_message": (
                "CrCl requires patient age, weight, sex factor, "
                "and serum creatinine."
            ),
        }

    creatinine_mg_dl = convert_creatinine_to_mg_dl(
        creatinine_value,
        creatinine_unit,
    )

    result = calculate_creatinine_clearance(
        age_years=float(age_years),
        weight_kg=float(weight_kg),
        serum_creatinine_mg_dl=float(creatinine_mg_dl),
        sex_factor=sex.lower(),
    )

    return {
        "estimated_crcl_ml_min": result.value_ml_min,
        "creatinine_mg_dl_for_crcl": str(creatinine_mg_dl),
        "crcl_formula": result.formula_used,
        "crcl_status": "Calculated - estimated value",
        "crcl_message": (
            "Estimated using Cockcroft-Gault. Weight selection, "
            "patient suitability, and clinical interpretation "
            "require Pharmacy review."
        ),
    }


def calculate_assessment_pk(
    *,
    crcl_ml_min: float | None,
    weight_kg: Decimal | None,
    moderate_to_severe_hf: bool | None,
) -> dict[str, Any]:
    """
    Calculate available Digoxin PK model parameters.

    Vd requires CrCl and weight.
    Clearance requires CrCl and an explicitly reported HF severity.
    k and half-life require both clearance and Vd.

    These are educational model calculations pending review.
    """

    result = {
        "moderate_to_severe_hf": moderate_to_severe_hf,

        "digoxin_clearance_ml_min": None,
        "digoxin_clearance_l_hour": None,
        "non_renal_clearance_ml_min": None,
        "clearance_formula": (
            "CL = (1.303 x CrCl) + CLnr"
        ),
        "clearance_status": "Not calculated",
        "clearance_message": None,

        "volume_distribution_l": None,
        "volume_distribution_formula": (
            "Vd = [226 + (298 x CrCl)/(29.1 + CrCl)] "
            "x (Weight/70)"
        ),
        "volume_distribution_status": "Not calculated",
        "volume_distribution_message": None,

        "elimination_rate_constant_per_hour": None,
        "half_life_hours": None,
        "pk_model_status": "Incomplete",
        "pk_model_message": None,
    }

    if crcl_ml_min is None:
        result["clearance_message"] = (
            "Clearance requires an estimated CrCl."
        )
        result["volume_distribution_message"] = (
            "Volume of distribution requires an estimated CrCl."
        )
        result["pk_model_message"] = (
            "PK calculations require an estimated CrCl."
        )
        return result

    # Vd can be calculated independently of HF severity.
    if weight_kg is not None:
        vd_result = calculate_digoxin_volume_distribution(
            crcl_ml_min=crcl_ml_min,
            weight_kg=float(weight_kg),
        )

        result["volume_distribution_l"] = (
            vd_result.volume_distribution_l
        )
        result["volume_distribution_status"] = (
            "Calculated - educational model pending review"
        )
        result["volume_distribution_message"] = (
            "Calculated using the supplied educational Vd equation. "
            "Clinical applicability requires independent review."
        )
    else:
        result["volume_distribution_message"] = (
            "Volume of distribution requires patient weight."
        )

    # Do not guess the non-renal clearance selection.
    if moderate_to_severe_hf is None:
        result["clearance_message"] = (
            "Clearance was not calculated because HF severity "
            "was not explicitly provided. The model requires "
            "a choice between its two non-renal clearance values."
        )
    else:
        clearance_result = calculate_digoxin_clearance(
            crcl_ml_min=crcl_ml_min,
            moderate_to_severe_hf=moderate_to_severe_hf,
        )

        result["digoxin_clearance_ml_min"] = (
            clearance_result.clearance_ml_min
        )
        result["digoxin_clearance_l_hour"] = (
            clearance_result.clearance_l_hour
        )
        result["non_renal_clearance_ml_min"] = (
            clearance_result.non_renal_clearance_ml_min
        )
        result["clearance_status"] = (
            "Calculated - educational model pending review"
        )
        result["clearance_message"] = (
            "Calculated using the supplied educational clearance "
            "equation. Clinical applicability requires independent review."
        )

    # k and half-life need both CL and Vd.
    if (
        result["digoxin_clearance_l_hour"] is not None
        and result["volume_distribution_l"] is not None
    ):
        k = calculate_elimination_rate_constant(
            clearance_l_per_hour=(
                result["digoxin_clearance_l_hour"]
            ),
            volume_distribution_l=(
                result["volume_distribution_l"]
            ),
        )

        half_life = calculate_half_life(k)

        result["elimination_rate_constant_per_hour"] = k
        result["half_life_hours"] = half_life
        result["pk_model_status"] = (
            "Calculated - educational model pending review"
        )
        result["pk_model_message"] = (
            "Clearance, volume of distribution, elimination rate "
            "constant and half-life were calculated using the "
            "supplied educational equations. These outputs are "
            "not independently validated clinical predictions."
        )
    else:
        missing = []

        if result["digoxin_clearance_l_hour"] is None:
            missing.append("Digoxin clearance")

        if result["volume_distribution_l"] is None:
            missing.append("volume of distribution")

        result["pk_model_status"] = "Partially calculated"
        result["pk_model_message"] = (
            "Elimination rate constant and half-life were not "
            "calculated because the following inputs/results "
            "are unavailable: " + ", ".join(missing) + "."
        )

    return result


def build_digoxin_assessment(
    *,
    patient_id: str,
    age: int | float | str,
    dose_mg: Any,
    frequency: str,
    concentration: Any,
    concentration_unit: str,
    last_dose_time: datetime,
    sample_time: datetime,
    pre_dose_confirmed: bool = False,
    next_dose_time: datetime | None = None,
    potassium: Any = None,
    magnesium: Any = None,
    magnesium_unit: str = "mmol/L",
    creatinine: Any = None,
    creatinine_unit: str = "mg/dL",
    calcium: Any = None,
    calcium_unit: str = "mmol/L",
    symptoms: Iterable[str] | None = None,
    other_medications: str = "",
    dose_input: Any = None,
    dose_unit: str = "mg",
    weight_kg: Any = None,
    sex_for_cockcroft_gault: str | None = None,
    dosage_form: str | None = None,
    treatment_start_date: date | datetime | None = None,
    missed_doses: Any = None,
    recent_dose_change: str | None = None,
    lab_collection_date: date | datetime | None = None,
    heart_rate: Any = None,
    blood_pressure: str | None = None,
    ecg_findings: str | None = None,
    symptom_severity: str | None = None,
    symptom_onset: str | None = None,
    medical_history: str | None = None,
    moderate_to_severe_hf: bool | None = None,
) -> dict[str, Any]:
    """Validate and prepare a non-prescriptive Digoxin assessment."""

    # PATIENT INFORMATION

    if not isinstance(patient_id, str):
        raise ValueError("Enter a fictional patient ID.")

    patient_id = patient_id.strip()

    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_-]{2,31}",
        patient_id,
    ):
        raise ValueError(
            "Use a fictional ID of 3-32 letters, "
            "numbers, hyphens or underscores."
        )

    validated_age = validate_adult_age(age)

    if weight_kg is None or (
        isinstance(weight_kg, str) and not weight_kg.strip()
    ):
        validated_weight = None
    else:
        validated_weight = positive_decimal(
            weight_kg,
            "Patient weight",
        )

    if sex_for_cockcroft_gault in ("", None):
        validated_sex = None
    elif sex_for_cockcroft_gault in ALLOWED_SEX_VALUES:
        validated_sex = sex_for_cockcroft_gault
    else:
        raise ValueError("Select a supported sex value.")

    if moderate_to_severe_hf is not None and not isinstance(
        moderate_to_severe_hf, bool
    ):
        raise ValueError(
            "HF severity must be True, False, or None."
        )

    # MEDICATION INFORMATION

    if dose_unit not in ALLOWED_DOSE_UNITS:
        raise ValueError("Select a supported dose unit.")

    dose_value = positive_decimal(dose_mg, "Digoxin dose")

    if dose_input is None:
        original_dose = dose_value
    else:
        original_dose = positive_decimal(
            dose_input,
            "Digoxin dose",
        )

    if dose_unit == "mg":
        expected_dose_mg = original_dose
    else:
        expected_dose_mg = original_dose / Decimal("1000")

    if expected_dose_mg != dose_value:
        raise ValueError(
            "The original dose and normalized dose do not match."
        )

    if frequency not in ALLOWED_FREQUENCIES:
        raise ValueError("Select a supported dosing frequency.")

    validated_dosage_form = optional_text(
        dosage_form,
        "Dosage form",
        100,
    )

    validated_treatment_start = optional_datetime(
        treatment_start_date,
        "treatment start date",
    )

    validated_missed_doses = optional_non_negative_integer(
        missed_doses,
        "Missed doses",
    )

    validated_dose_change = optional_text(
        recent_dose_change,
        "Recent dose change",
        200,
    )

    # SAMPLE TIMING

    concentration_value = positive_decimal(
        concentration,
        "Digoxin concentration",
    )

    if not isinstance(pre_dose_confirmed, bool):
        raise ValueError(
            "Pre-dose confirmation must be yes or no."
        )

    if not isinstance(last_dose_time, datetime):
        raise ValueError(
            "Enter a valid last-dose date and time."
        )

    if not isinstance(sample_time, datetime):
        raise ValueError(
            "Enter a valid sample date and time."
        )

    if (
        next_dose_time is not None
        and not isinstance(next_dose_time, datetime)
    ):
        raise ValueError(
            "Enter a valid next-dose date and time."
        )

    timing = assess_sample_timing(
        last_dose_time=last_dose_time,
        sample_time=sample_time,
        sample_is_pre_dose=pre_dose_confirmed,
        next_dose_time=next_dose_time,
    )

    normalized_concentration = (
        convert_digoxin_concentration_to_ng_ml(
            concentration_value,
            concentration_unit,
        )
    )

    # PROVISIONAL CONCENTRATION COMPARISON

    concentration_assessment = (
        assess_hfref_concentration_provisional(
            concentration_ng_ml=normalized_concentration,
            indication="HFrEF",
            sample_status=timing.status,
            pre_dose_verification_confirmed=pre_dose_confirmed,
        )
    )

    # LABORATORY INFORMATION

    if magnesium_unit not in ALLOWED_MAGNESIUM_UNITS:
        raise ValueError("Select a supported magnesium unit.")

    if creatinine_unit not in ALLOWED_CREATININE_UNITS:
        raise ValueError("Select a supported creatinine unit.")

    if calcium_unit not in ALLOWED_CALCIUM_UNITS:
        raise ValueError("Select a supported calcium unit.")

    potassium_value = optional_positive_decimal(
        potassium,
        "potassium",
    )

    magnesium_value = optional_positive_decimal(
        magnesium,
        "magnesium",
    )

    creatinine_value = (
        positive_decimal(creatinine, "serum creatinine")
        if creatinine is not None
        and not (
            isinstance(creatinine, str)
            and not creatinine.strip()
        )
        else None
    )

    calcium_value = optional_positive_decimal(
        calcium,
        "calcium",
    )

    validated_lab_date = optional_datetime(
        lab_collection_date,
        "laboratory collection date",
    )

    # ESTIMATED CREATININE CLEARANCE

    crcl_assessment = calculate_assessment_crcl(
        age_years=validated_age,
        weight_kg=validated_weight,
        sex=validated_sex,
        creatinine_value=creatinine_value,
        creatinine_unit=creatinine_unit,
    )

    # DIGOXIN PHARMACOKINETIC MODEL

    pk_assessment = calculate_assessment_pk(
        crcl_ml_min=crcl_assessment[
            "estimated_crcl_ml_min"
        ],
        weight_kg=validated_weight,
        moderate_to_severe_hf=moderate_to_severe_hf,
    )

    # CLINICAL OBSERVATIONS

    selected_symptoms = list(symptoms or [])

    if len(selected_symptoms) != len(set(selected_symptoms)):
        raise ValueError("Duplicate symptoms are not allowed.")

    if set(selected_symptoms) - ALLOWED_SYMPTOMS:
        raise ValueError(
            "One or more symptom selections are unsupported."
        )

    if heart_rate is None or (
        isinstance(heart_rate, str) and not heart_rate.strip()
    ):
        validated_heart_rate = None
    else:
        validated_heart_rate = positive_decimal(
            heart_rate,
            "Heart rate",
        )

        if validated_heart_rate > Decimal("300"):
            raise ValueError(
                "Heart rate must not exceed 300 beats per minute."
            )

    validated_blood_pressure = optional_text(
        blood_pressure,
        "Blood pressure",
        100,
    )

    validated_ecg = optional_text(
        ecg_findings,
        "ECG findings",
        1000,
    )

    validated_symptom_severity = optional_text(
        symptom_severity,
        "Symptom severity",
        100,
    )

    validated_symptom_onset = optional_text(
        symptom_onset,
        "Symptom onset",
        200,
    )

    # MEDICAL HISTORY AND OTHER MEDICATIONS

    if not isinstance(other_medications, str):
        raise ValueError(
            "Medication information must be text."
        )

    validated_other_medications = optional_text(
        other_medications,
        "Medication information",
        2000,
    )

    validated_medical_history = optional_text(
        medical_history,
        "Medical history",
        2000,
    )

    # RETURN VALIDATED ASSESSMENT

    return {
        "patient_id": patient_id,
        "age_years": validated_age,
        "weight_kg": (
            str(validated_weight)
            if validated_weight is not None
            else None
        ),
        "sex_for_cockcroft_gault": validated_sex,

        "indication": (
            "Heart failure with reduced ejection fraction (HFrEF)"
        ),
        "route": "Oral",

        "dose_mg": str(dose_value),
        "dose_input": str(original_dose),
        "dose_unit_input": dose_unit,
        "frequency": frequency,
        "dosage_form": validated_dosage_form,
        "treatment_start_date": (
            validated_treatment_start.isoformat(sep=" ")
            if validated_treatment_start
            else None
        ),
        "missed_doses": validated_missed_doses,
        "recent_dose_change": validated_dose_change,

        "concentration_input": str(concentration_value),
        "concentration_unit_input": concentration_unit,
        "concentration_ng_ml": str(normalized_concentration),

        "last_dose_time": last_dose_time.isoformat(sep=" "),
        "sample_time": sample_time.isoformat(sep=" "),
        "next_dose_time": (
            next_dose_time.isoformat(sep=" ")
            if next_dose_time
            else None
        ),

        "hours_since_last_dose": timing.hours_since_last_dose,
        "timing_status": timing.status,
        "timing_message": timing.message,
        "minimum_interval_met": timing.minimum_interval_met,
        "within_preferred_window": timing.within_preferred_window,
        "pre_dose_sample_reported": timing.pre_dose_sample_reported,

        "potassium": potassium_value,
        "potassium_unit": "mmol/L",

        "magnesium": magnesium_value,
        "magnesium_unit": magnesium_unit,

        "creatinine": (
            str(creatinine_value)
            if creatinine_value is not None
            else None
        ),
        "creatinine_unit": creatinine_unit,

        "calcium": calcium_value,
        "calcium_unit": calcium_unit,

        "lab_collection_date": (
            validated_lab_date.isoformat(sep=" ")
            if validated_lab_date
            else None
        ),

        **crcl_assessment,
        **pk_assessment,

        "heart_rate": (
            str(validated_heart_rate)
            if validated_heart_rate is not None
            else None
        ),
        "blood_pressure": validated_blood_pressure,
        "ecg_findings": validated_ecg,
        "symptoms": selected_symptoms,
        "symptom_severity": validated_symptom_severity,
        "symptom_onset": validated_symptom_onset,

        "other_medications": validated_other_medications or "",
        "medical_history": validated_medical_history,

        "clinical_interpretation": concentration_assessment.status,
        "clinical_interpretation_message": (
            concentration_assessment.message
        ),
        "clinical_interpretation_source": (
            concentration_assessment.source
        ),
        "clinical_interpretation_approval": (
            "Pending Pharmacy approval"
        ),

        "dose_recommendation": "Not provided.",

        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
    }


def build_structured_assessment(
    assessment: dict[str, Any],
) -> DigoxinAssessmentData:
    """Convert a validated assessment dictionary into structured data."""

    patient = PatientInfo(
        patient_id=assessment["patient_id"],
        age=assessment["age_years"],
        weight_kg=(
            float(assessment["weight_kg"])
            if assessment.get("weight_kg") is not None
            else None
        ),
        sex_for_cockcroft_gault=assessment.get(
            "sex_for_cockcroft_gault"
        ),
        indication=assessment["indication"],
    )

    medication = DigoxinMedication(
        dose=float(
            assessment.get("dose_input", assessment["dose_mg"])
        ),
        dose_unit=assessment.get("dose_unit_input", "mg"),
        frequency=assessment["frequency"],
        route=assessment.get("route", "Oral"),
        dosage_form=assessment.get("dosage_form"),
        treatment_start_date=(
            datetime.fromisoformat(
                assessment["treatment_start_date"]
            )
            if assessment.get("treatment_start_date")
            else None
        ),
        last_dose_time=datetime.fromisoformat(
            assessment["last_dose_time"]
        ),
        missed_doses=assessment.get("missed_doses"),
        recent_dose_change=assessment.get(
            "recent_dose_change"
        ),
    )

    sample = SampleInfo(
        concentration=float(assessment["concentration_input"]),
        concentration_unit=assessment["concentration_unit_input"],
        sample_time=datetime.fromisoformat(
            assessment["sample_time"]
        ),
        pre_dose_confirmed=assessment[
            "pre_dose_sample_reported"
        ],
        next_scheduled_dose_time=(
            datetime.fromisoformat(assessment["next_dose_time"])
            if assessment.get("next_dose_time")
            else None
        ),
    )

    laboratory_results = []

    lab_date = (
        datetime.fromisoformat(assessment["lab_collection_date"])
        if assessment.get("lab_collection_date")
        else None
    )

    for name in (
        "potassium",
        "magnesium",
        "creatinine",
        "calcium",
    ):
        value = assessment.get(name)

        if value is not None:
            laboratory_results.append(
                LabResult(
                    test_name=name,
                    value=float(value),
                    unit=assessment[f"{name}_unit"],
                    collected_at=lab_date,
                )
            )

    observations = ClinicalObservations(
        heart_rate=(
            float(assessment["heart_rate"])
            if assessment.get("heart_rate") is not None
            else None
        ),
        blood_pressure=assessment.get("blood_pressure"),
        ecg_findings=assessment.get("ecg_findings"),
        symptoms=list(assessment.get("symptoms") or []),
        symptom_severity=assessment.get("symptom_severity"),
        symptom_onset=assessment.get("symptom_onset"),
    )

    other_medications = []

    medication_notes = assessment.get("other_medications") or ""

    if medication_notes.strip():
        other_medications.append(
            MedicationRecord(name=medication_notes.strip())
        )

    return DigoxinAssessmentData(
        patient=patient,
        medication=medication,
        sample=sample,
        laboratory_results=laboratory_results,
        clinical_observations=observations,
        other_medications=other_medications,
        medical_history=assessment.get("medical_history"),

        estimated_crcl_ml_min=(
            float(assessment["estimated_crcl_ml_min"])
            if assessment.get("estimated_crcl_ml_min") is not None
            else None
        ),
        crcl_formula=assessment.get("crcl_formula"),
        crcl_status=assessment.get("crcl_status"),
        crcl_message=assessment.get("crcl_message"),

        moderate_to_severe_hf=assessment.get(
            "moderate_to_severe_hf"
        ),

        digoxin_clearance_ml_min=assessment.get(
            "digoxin_clearance_ml_min"
        ),
        digoxin_clearance_l_hour=assessment.get(
            "digoxin_clearance_l_hour"
        ),
        non_renal_clearance_ml_min=assessment.get(
            "non_renal_clearance_ml_min"
        ),
        clearance_formula=assessment.get("clearance_formula"),
        clearance_status=assessment.get("clearance_status"),
        clearance_message=assessment.get("clearance_message"),

        volume_distribution_l=assessment.get(
            "volume_distribution_l"
        ),
        volume_distribution_formula=assessment.get(
            "volume_distribution_formula"
        ),
        volume_distribution_status=assessment.get(
            "volume_distribution_status"
        ),
        volume_distribution_message=assessment.get(
            "volume_distribution_message"
        ),

        elimination_rate_constant_per_hour=assessment.get(
            "elimination_rate_constant_per_hour"
        ),
        half_life_hours=assessment.get("half_life_hours"),
        pk_model_status=assessment.get("pk_model_status"),
        pk_model_message=assessment.get("pk_model_message"),
    )
