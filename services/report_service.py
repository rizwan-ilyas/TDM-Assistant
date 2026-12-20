
"""Deterministic report formatting for Digoxin assessments."""

from typing import Any


def display_value(
    value: Any,
    fallback: str = "Not provided",
) -> str:
    """Format optional values consistently for the report."""

    if value is None:
        return fallback

    if isinstance(value, str) and not value.strip():
        return fallback

    return str(value)


def display_pk_value(
    value: Any,
    unit: str,
    decimal_places: int = 2,
) -> str:
    """Format an optional pharmacokinetic value."""

    if value is None:
        return "Not calculated"

    try:
        return f"{float(value):.{decimal_places}f} {unit}"
    except (ValueError, TypeError):
        return "Not calculated"


def format_digoxin_report(
    assessment: dict[str, Any],
) -> str:
    """
    Create a plain-text report from a validated assessment.

    Missing optional fields are displayed as Not provided.
    PK calculations are presented as educational estimates.
    This report does not make clinical decisions.
    """

    symptoms = assessment.get("symptoms") or []

    symptoms_text = (
        ", ".join(str(symptom) for symptom in symptoms)
        if symptoms
        else "None reported"
    )

    # --------------------------------------------------
    # RENAL FUNCTION
    # --------------------------------------------------

    crcl_value = assessment.get("estimated_crcl_ml_min")
    crcl_status = assessment.get("crcl_status")
    crcl_formula = assessment.get("crcl_formula")
    crcl_message = assessment.get("crcl_message")

    crcl_display = display_pk_value(
        crcl_value,
        "mL/min",
    )

    # --------------------------------------------------
    # HEART FAILURE SEVERITY
    # --------------------------------------------------

    hf_severity = assessment.get("hf_severity_choice")

    if hf_severity is None:
        moderate_to_severe_hf = assessment.get(
            "moderate_to_severe_hf"
        )

        if moderate_to_severe_hf is True:
            hf_severity = "Moderate-to-severe heart failure reported"
        elif moderate_to_severe_hf is False:
            hf_severity = "No moderate-to-severe heart failure reported"
        else:
            hf_severity = "Not recorded / unknown"

    # --------------------------------------------------
    # DIGOXIN CLEARANCE
    # --------------------------------------------------

    clearance_ml_min = assessment.get(
        "digoxin_clearance_ml_min"
    )

    clearance_l_hour = assessment.get(
        "digoxin_clearance_l_hour"
    )

    non_renal_clearance = assessment.get(
        "non_renal_clearance_ml_min"
    )

    clearance_status = assessment.get("clearance_status")
    clearance_formula = assessment.get("clearance_formula")
    clearance_message = assessment.get("clearance_message")

    # --------------------------------------------------
    # VOLUME OF DISTRIBUTION
    # --------------------------------------------------

    volume_distribution = assessment.get(
        "volume_distribution_l"
    )

    vd_status = assessment.get("volume_distribution_status")
    vd_formula = assessment.get("volume_distribution_formula")
    vd_message = assessment.get("volume_distribution_message")

    # --------------------------------------------------
    # ELIMINATION RATE AND HALF-LIFE
    # --------------------------------------------------

    elimination_rate = assessment.get(
        "elimination_rate_constant_per_hour"
    )

    half_life = assessment.get("half_life_hours")

    pk_model_status = assessment.get("pk_model_status")
    pk_model_message = assessment.get("pk_model_message")

    # --------------------------------------------------
    # REPORT
    # --------------------------------------------------

    lines = [
        "TDM HELPER — DIGOXIN ASSESSMENT REPORT",
        "=" * 46,
        "EDUCATIONAL PROTOTYPE — FICTIONAL DATA ONLY",
        "Not an approved clinical prescribing system.",
        "",
        "1. PATIENT INFORMATION",
        f"Fictional patient ID: "
        f"{display_value(assessment.get('patient_id'))}",
        f"Age: {display_value(assessment.get('age_years'))} years",
        f"Weight: {display_value(assessment.get('weight_kg'))} kg",
        f"Sex for Cockcroft-Gault calculation: "
        f"{display_value(assessment.get('sex_for_cockcroft_gault'))}",
        f"Indication: {display_value(assessment.get('indication'))}",
        "",
        "2. MEDICATION INFORMATION",
        "Medication: Digoxin",
        f"Route: {display_value(assessment.get('route'))}",
        f"Entered dose: "
        f"{display_value(assessment.get('dose_input'))} "
        f"{display_value(assessment.get('dose_unit_input'), '')}",
        f"Normalized dose: "
        f"{display_value(assessment.get('dose_mg'))} mg",
        f"Frequency: {display_value(assessment.get('frequency'))}",
        f"Dosage form: {display_value(assessment.get('dosage_form'))}",
        f"Treatment start date: "
        f"{display_value(assessment.get('treatment_start_date'))}",
        f"Missed doses: "
        f"{display_value(assessment.get('missed_doses'))}",
        f"Recent dose change: "
        f"{display_value(assessment.get('recent_dose_change'))}",
        "",
        "3. SAMPLE AND TIMING INFORMATION",
        f"Entered concentration: "
        f"{display_value(assessment.get('concentration_input'))} "
        f"{display_value(assessment.get('concentration_unit_input'), '')}",
        f"Normalized concentration: "
        f"{display_value(assessment.get('concentration_ng_ml'))} ng/mL",
        f"Last dose: {display_value(assessment.get('last_dose_time'))}",
        f"Sample collected: {display_value(assessment.get('sample_time'))}",
        f"Next scheduled dose: "
        f"{display_value(assessment.get('next_dose_time'))}",
        f"Pre-dose sample reported: "
        f"{display_value(assessment.get('pre_dose_sample_reported'))}",
        f"Elapsed time since last dose: "
        f"{display_value(assessment.get('hours_since_last_dose'))} hours",
        f"Timing status: {display_value(assessment.get('timing_status'))}",
        f"Timing note: {display_value(assessment.get('timing_message'))}",
        "",
        "4. LABORATORY INFORMATION",
        f"Potassium: {display_value(assessment.get('potassium'))} "
        f"{display_value(assessment.get('potassium_unit'), '')}",
        f"Magnesium: {display_value(assessment.get('magnesium'))} "
        f"{display_value(assessment.get('magnesium_unit'), '')}",
        f"Serum creatinine: "
        f"{display_value(assessment.get('creatinine'))} "
        f"{display_value(assessment.get('creatinine_unit'), '')}",
        f"Calcium: {display_value(assessment.get('calcium'))} "
        f"{display_value(assessment.get('calcium_unit'), '')}",
        f"Laboratory collection date: "
        f"{display_value(assessment.get('lab_collection_date'))}",
        "",
        "5. RENAL FUNCTION ESTIMATE",
        f"Estimated creatinine clearance (CrCl): {crcl_display}",
        f"Calculation formula: {display_value(crcl_formula)}",
        f"Calculation status: {display_value(crcl_status)}",
        f"Calculation note: {display_value(crcl_message)}",
        "CrCl is an estimate, not a direct measurement of kidney function.",
        "Weight selection and clinical suitability require Pharmacy review.",
        "",
        "6. EDUCATIONAL PHARMACOKINETIC CALCULATIONS",
        "IMPORTANT: These equations are educational and pending",
        "independent Pharmacy and clinical review.",
        "They are not validated clinical dosing parameters.",
        "",
        "Heart failure severity input:",
        display_value(hf_severity, "Not recorded / unknown"),
        "",
        "6.1 DIGOXIN CLEARANCE",
        f"Digoxin clearance: "
        f"{display_pk_value(clearance_ml_min, 'mL/min')}",
        f"Digoxin clearance: "
        f"{display_pk_value(clearance_l_hour, 'L/hour')}",
        f"Non-renal clearance used: "
        f"{display_pk_value(non_renal_clearance, 'mL/min')}",
        f"Clearance formula: {display_value(clearance_formula)}",
        f"Clearance status: {display_value(clearance_status)}",
        f"Clearance note: {display_value(clearance_message)}",
        "",
        "6.2 VOLUME OF DISTRIBUTION",
        f"Volume of distribution: "
        f"{display_pk_value(volume_distribution, 'L')}",
        f"Vd formula: {display_value(vd_formula)}",
        f"Vd status: {display_value(vd_status)}",
        f"Vd note: {display_value(vd_message)}",
        "",
        "6.3 ELIMINATION RATE CONSTANT",
        f"Elimination rate constant (k): "
        f"{display_pk_value(elimination_rate, 'h^-1', 4)}",
        "",
        "6.4 ELIMINATION HALF-LIFE",
        f"Estimated half-life: "
        f"{display_pk_value(half_life, 'hours')}",
        "",
        f"Overall PK model status: {display_value(pk_model_status)}",
        f"Overall PK model note: {display_value(pk_model_message)}",
        "",
        "7. CLINICAL OBSERVATIONS",
        f"Heart rate: {display_value(assessment.get('heart_rate'))} "
        f"beats per minute",
        f"Blood pressure: "
        f"{display_value(assessment.get('blood_pressure'))}",
        f"ECG findings: "
        f"{display_value(assessment.get('ecg_findings'))}",
        f"Symptoms: {symptoms_text}",
        f"Symptom severity: "
        f"{display_value(assessment.get('symptom_severity'))}",
        f"Symptom onset: "
        f"{display_value(assessment.get('symptom_onset'))}",
        "",
        "8. MEDICAL HISTORY AND OTHER MEDICATIONS",
        f"Medical history: "
        f"{display_value(assessment.get('medical_history'))}",
        f"Other medications: "
        f"{display_value(assessment.get('other_medications'))}",
        "",
        "9. INTERPRETATION AND LIMITATIONS",
        "This report organizes recorded information and calculated estimates.",
        "No toxicity diagnosis was generated.",
        "CrCl is estimated using Cockcroft-Gault when required inputs are available.",
        "The additional Digoxin PK equations are educational and pending",
        "independent Pharmacy and clinical review.",
        "No automated drug-interaction check was performed.",
        "No patient-specific dose recommendation was generated.",
        "No automated treatment or prescribing decision was made.",
        "Any provisional concentration comparison is not approved",
        "for clinical use.",
        "The timing check does not establish clinical safety.",
        "Clinical review is required before treatment decisions.",
        "Clinical rules and interpretation are pending Pharmacy approval.",
        "",
        "SAFETY NOTICE",
        "This prototype is for fictional educational demonstrations only.",
        "Do not use these calculations or report to guide real patient treatment.",
        "Do not independently select, change, hold, or restart a Digoxin dose",
        "based on this report.",
        "",
        f"Assessment created (UTC): "
        f"{display_value(assessment.get('created_at_utc'))}",
    ]

    return "\n".join(lines)
