
"""Pharmacokinetic calculations for the Digoxin TDM Helper.

Educational prototype only. Uses fictional data.

Important:
- This module performs mathematical calculations.
- It does not independently establish clinical suitability.
- Digoxin-specific clearance and volume-of-distribution equations
  are implemented as supplied educational model equations.
- Model equations, assumptions and applicability require
  independent clinical/pharmacy review before clinical use.
- No patient-specific dose recommendation is generated here.
"""

from dataclasses import dataclass
import math
from typing import Optional


@dataclass(frozen=True)
class CrClResult:
    """Stores a Cockcroft-Gault creatinine clearance result."""

    value_ml_min: float
    formula_used: str


@dataclass(frozen=True)
class PharmacokineticResult:
    """Stores derived pharmacokinetic values."""

    elimination_rate_constant_per_hour: float
    half_life_hours: float


@dataclass(frozen=True)
class SteadyStateResult:
    """Stores a calculated average steady-state concentration."""

    concentration_mg_l: float
    concentration_ng_ml: float


@dataclass(frozen=True)
class DigoxinClearanceResult:
    """Stores the supplied Digoxin clearance model results."""

    crcl_ml_min: float
    non_renal_clearance_ml_min: float
    clearance_ml_min: float
    clearance_l_hour: float
    formula_used: str
    model_status: str


@dataclass(frozen=True)
class DigoxinVolumeDistributionResult:
    """Stores the supplied Digoxin volume-of-distribution result."""

    crcl_ml_min: float
    weight_kg: float
    volume_distribution_l: float
    formula_used: str
    model_status: str


@dataclass(frozen=True)
class DigoxinPKModelResult:
    """Stores integrated Digoxin pharmacokinetic calculations."""

    crcl_ml_min: float
    clearance_ml_min: float
    clearance_l_hour: float
    non_renal_clearance_ml_min: float
    volume_distribution_l: float
    elimination_rate_constant_per_hour: float
    half_life_hours: float
    clearance_formula: str
    volume_distribution_formula: str
    model_status: str


def _validate_positive(value: float, field_name: str) -> None:
    """Ensure a numerical input is positive and finite."""

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
    ):
        raise ValueError(f"{field_name} must be numeric.")

    if not math.isfinite(value) or value <= 0:
        raise ValueError(
            f"{field_name} must be greater than zero."
        )


def _validate_non_negative(
    value: float,
    field_name: str,
) -> None:
    """Ensure a numerical input is non-negative and finite."""

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
    ):
        raise ValueError(f"{field_name} must be numeric.")

    if not math.isfinite(value) or value < 0:
        raise ValueError(
            f"{field_name} cannot be negative."
        )


def calculate_creatinine_clearance(
    age_years: float,
    weight_kg: float,
    serum_creatinine_mg_dl: float,
    sex_factor: Optional[str] = None,
) -> CrClResult:
    """Calculate estimated creatinine clearance using Cockcroft-Gault.

    Inputs:
        age_years: Age in years.
        weight_kg: Weight in kilograms.
        serum_creatinine_mg_dl: Serum creatinine in mg/dL.
        sex_factor: 'female' applies the traditional 0.85 factor.
                    'male' applies no additional factor.

    Note:
        Weight selection and applicability require clinical review.
        This is an estimate, not measured renal function.
    """

    _validate_positive(age_years, "Age")
    _validate_positive(weight_kg, "Weight")
    _validate_positive(
        serum_creatinine_mg_dl,
        "Serum creatinine",
    )

    if age_years > 120:
        raise ValueError(
            "Age is outside the supported range."
        )

    if sex_factor not in ("male", "female"):
        raise ValueError(
            "Sex factor must be 'male' or 'female'."
        )

    result = (
        (140 - age_years)
        * weight_kg
        / (72 * serum_creatinine_mg_dl)
    )

    if sex_factor == "female":
        result *= 0.85

    if result <= 0 or not math.isfinite(result):
        raise ValueError(
            "Unable to calculate a valid CrCl value."
        )

    return CrClResult(
        value_ml_min=round(result, 2),
        formula_used="Cockcroft-Gault",
    )


def calculate_digoxin_clearance(
    crcl_ml_min: float,
    moderate_to_severe_hf: bool = False,
) -> DigoxinClearanceResult:
    """Calculate Digoxin clearance using the supplied model.

    Supplied equation:

        CL = (1.303 x CrCl) + CLnr

    Non-renal clearance:
        40 mL/min without moderate-to-severe heart failure.
        20 mL/min with moderate-to-severe heart failure.

    Inputs:
        CrCl: mL/min.
        moderate_to_severe_hf: Whether moderate-to-severe HF
                               is reported in the assessment.

    Outputs:
        Clearance in mL/min and L/hour.

    This is an educational model implementation, not a
    clinically approved individual clearance prediction.
    """

    _validate_positive(crcl_ml_min, "CrCl")

    if not isinstance(moderate_to_severe_hf, bool):
        raise ValueError(
            "moderate_to_severe_hf must be True or False."
        )

    if moderate_to_severe_hf:
        non_renal_clearance = 20.0
    else:
        non_renal_clearance = 40.0

    clearance_ml_min = (
        1.303 * crcl_ml_min
    ) + non_renal_clearance

    # Convert mL/min to L/hour:
    # mL/min x 60 / 1000 = L/hour.
    clearance_l_hour = clearance_ml_min * 0.06

    return DigoxinClearanceResult(
        crcl_ml_min=round(crcl_ml_min, 2),
        non_renal_clearance_ml_min=non_renal_clearance,
        clearance_ml_min=round(clearance_ml_min, 4),
        clearance_l_hour=round(clearance_l_hour, 6),
        formula_used="CL = (1.303 x CrCl) + CLnr",
        model_status="educational_model_pending_review",
    )


def calculate_digoxin_volume_distribution(
    crcl_ml_min: float,
    weight_kg: float,
) -> DigoxinVolumeDistributionResult:
    """Calculate Digoxin volume of distribution using the supplied model.

    Supplied equation:

        Vd = [226 + (298 x CrCl)/(29.1 + CrCl)]
             x (Weight / 70)

    Inputs:
        CrCl: mL/min.
        Weight: kg.

    Output:
        Volume of distribution in litres.

    This is an educational model implementation, not a
    clinically approved individual Vd prediction.
    """

    _validate_positive(crcl_ml_min, "CrCl")
    _validate_positive(weight_kg, "Weight")

    vd_l = (
        226
        + (
            298 * crcl_ml_min
            / (29.1 + crcl_ml_min)
        )
    ) * (weight_kg / 70)

    return DigoxinVolumeDistributionResult(
        crcl_ml_min=round(crcl_ml_min, 2),
        weight_kg=round(weight_kg, 2),
        volume_distribution_l=round(vd_l, 4),
        formula_used=(
            "Vd = [226 + (298 x CrCl)/(29.1 + CrCl)] "
            "x (Weight/70)"
        ),
        model_status="educational_model_pending_review",
    )


def calculate_elimination_rate_constant(
    clearance_l_per_hour: float,
    volume_distribution_l: float,
) -> float:
    """Calculate elimination rate constant.

    Formula:
        k = CL / Vd

    Units:
        Clearance: L/hour
        Volume of distribution: L
        Result: 1/hour
    """

    _validate_positive(
        clearance_l_per_hour,
        "Clearance",
    )

    _validate_positive(
        volume_distribution_l,
        "Volume of distribution",
    )

    return round(
        clearance_l_per_hour / volume_distribution_l,
        6,
    )


def calculate_half_life(
    elimination_rate_constant_per_hour: float,
) -> float:
    """Calculate elimination half-life.

    Formula:
        Half-life = 0.693 / k

    Result:
        Hours
    """

    _validate_positive(
        elimination_rate_constant_per_hour,
        "Elimination rate constant",
    )

    return round(
        0.693 / elimination_rate_constant_per_hour,
        2,
    )


def calculate_pharmacokinetic_parameters(
    clearance_l_per_hour: float,
    volume_distribution_l: float,
) -> PharmacokineticResult:
    """Calculate elimination rate constant and half-life."""

    k = calculate_elimination_rate_constant(
        clearance_l_per_hour,
        volume_distribution_l,
    )

    half_life = calculate_half_life(k)

    return PharmacokineticResult(
        elimination_rate_constant_per_hour=k,
        half_life_hours=half_life,
    )


def calculate_digoxin_pk_from_crcl(
    crcl_ml_min: float,
    weight_kg: float,
    moderate_to_severe_hf: bool = False,
) -> DigoxinPKModelResult:
    """Calculate integrated Digoxin PK values from CrCl and weight.

    Workflow:
        1. Calculate Digoxin clearance.
        2. Calculate volume of distribution.
        3. Calculate elimination rate constant.
        4. Calculate elimination half-life.

    This function uses the supplied educational model equations.
    It does not produce a dose recommendation.
    """

    clearance_result = calculate_digoxin_clearance(
        crcl_ml_min=crcl_ml_min,
        moderate_to_severe_hf=moderate_to_severe_hf,
    )

    vd_result = calculate_digoxin_volume_distribution(
        crcl_ml_min=crcl_ml_min,
        weight_kg=weight_kg,
    )

    pk_result = calculate_pharmacokinetic_parameters(
        clearance_l_per_hour=(
            clearance_result.clearance_l_hour
        ),
        volume_distribution_l=(
            vd_result.volume_distribution_l
        ),
    )

    return DigoxinPKModelResult(
        crcl_ml_min=round(crcl_ml_min, 2),
        clearance_ml_min=(
            clearance_result.clearance_ml_min
        ),
        clearance_l_hour=(
            clearance_result.clearance_l_hour
        ),
        non_renal_clearance_ml_min=(
            clearance_result.non_renal_clearance_ml_min
        ),
        volume_distribution_l=(
            vd_result.volume_distribution_l
        ),
        elimination_rate_constant_per_hour=(
            pk_result.elimination_rate_constant_per_hour
        ),
        half_life_hours=pk_result.half_life_hours,
        clearance_formula=(
            clearance_result.formula_used
        ),
        volume_distribution_formula=(
            vd_result.formula_used
        ),
        model_status="educational_model_pending_review",
    )


def calculate_average_steady_state_concentration(
    dose_mg: float,
    bioavailability: float,
    dosing_interval_hours: float,
    clearance_l_per_hour: float,
) -> SteadyStateResult:
    """Calculate theoretical average steady-state concentration.

    Formula:
        Css average = (F x Dose) / (CL x dosing interval)

    Inputs:
        Dose: mg per administration.
        F: Bioavailability as a fraction between 0 and 1.
        Dosing interval: hours.
        Clearance: L/hour.

    Output:
        Concentration in mg/L and ng/mL.

    Simplified mathematical model only. Assumes constant clearance,
    linear pharmacokinetics and an appropriate steady-state dosing
    situation. Does not predict an individual measured concentration.
    """

    _validate_positive(dose_mg, "Dose")
    _validate_positive(
        dosing_interval_hours,
        "Dosing interval",
    )
    _validate_positive(
        clearance_l_per_hour,
        "Clearance",
    )

    if (
        isinstance(bioavailability, bool)
        or not isinstance(bioavailability, (int, float))
    ):
        raise ValueError(
            "Bioavailability must be numeric."
        )

    if (
        not math.isfinite(bioavailability)
        or bioavailability <= 0
        or bioavailability > 1
    ):
        raise ValueError(
            "Bioavailability must be greater than 0 "
            "and at most 1."
        )

    concentration_mg_l = (
        bioavailability * dose_mg
    ) / (
        clearance_l_per_hour * dosing_interval_hours
    )

    concentration_ng_ml = concentration_mg_l * 1000

    return SteadyStateResult(
        concentration_mg_l=round(
            concentration_mg_l,
            6,
        ),
        concentration_ng_ml=round(
            concentration_ng_ml,
            4,
        ),
    )


def calculate_loading_dose(
    target_concentration_ng_ml: float,
    volume_distribution_l: float,
    bioavailability: float,
) -> float:
    """Calculate a theoretical loading-dose equation.

    Formula:
        Loading dose = (Vd x target concentration) / F

    Inputs:
        Target concentration: ng/mL.
        Volume of distribution: L.
        Bioavailability: fraction between 0 and 1.

    Output:
        Theoretical dose in mg.

    Mathematical calculation only. Not a clinical
    loading-dose recommendation.
    """

    _validate_positive(
        target_concentration_ng_ml,
        "Target concentration",
    )

    _validate_positive(
        volume_distribution_l,
        "Volume of distribution",
    )

    if (
        isinstance(bioavailability, bool)
        or not isinstance(bioavailability, (int, float))
    ):
        raise ValueError(
            "Bioavailability must be numeric."
        )

    if (
        not math.isfinite(bioavailability)
        or bioavailability <= 0
        or bioavailability > 1
    ):
        raise ValueError(
            "Bioavailability must be greater than 0 "
            "and at most 1."
        )

    # Convert ng/mL to mg/L.
    target_concentration_mg_l = (
        target_concentration_ng_ml / 1000
    )

    dose_mg = (
        volume_distribution_l
        * target_concentration_mg_l
    ) / bioavailability

    return round(dose_mg, 4)
