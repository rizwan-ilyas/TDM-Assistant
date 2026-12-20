
import pytest

from calculations.pharmacokinetics import (
    calculate_creatinine_clearance,
    calculate_elimination_rate_constant,
    calculate_half_life,
    calculate_pharmacokinetic_parameters,
    calculate_average_steady_state_concentration,
    calculate_loading_dose,
)


def test_creatinine_clearance_male():
    result = calculate_creatinine_clearance(
        age_years=45,
        weight_kg=70,
        serum_creatinine_mg_dl=1.0,
        sex_factor="male",
    )

    assert result.value_ml_min == 92.36
    assert result.formula_used == "Cockcroft-Gault"


def test_creatinine_clearance_female():
    result = calculate_creatinine_clearance(
        age_years=45,
        weight_kg=70,
        serum_creatinine_mg_dl=1.0,
        sex_factor="female",
    )

    assert result.value_ml_min == 78.51


def test_elimination_rate_constant():
    result = calculate_elimination_rate_constant(
        clearance_l_per_hour=5,
        volume_distribution_l=500,
    )

    assert result == 0.01


def test_half_life():
    result = calculate_half_life(0.01)

    assert result == 69.3


def test_combined_pharmacokinetic_parameters():
    result = calculate_pharmacokinetic_parameters(
        clearance_l_per_hour=5,
        volume_distribution_l=500,
    )

    assert result.elimination_rate_constant_per_hour == 0.01
    assert result.half_life_hours == 69.3


def test_average_steady_state_concentration():
    result = calculate_average_steady_state_concentration(
        dose_mg=0.25,
        bioavailability=0.7,
        dosing_interval_hours=24,
        clearance_l_per_hour=5,
    )

    assert result.concentration_mg_l == 0.001458
    assert result.concentration_ng_ml == 1.4583


def test_loading_dose():
    result = calculate_loading_dose(
        target_concentration_ng_ml=1.0,
        volume_distribution_l=500,
        bioavailability=0.7,
    )

    assert result == 0.7143


def test_invalid_creatinine_clearance_input():
    with pytest.raises(ValueError):
        calculate_creatinine_clearance(
            age_years=45,
            weight_kg=70,
            serum_creatinine_mg_dl=0,
            sex_factor="male",
        )


def test_invalid_bioavailability():
    with pytest.raises(ValueError):
        calculate_average_steady_state_concentration(
            dose_mg=0.25,
            bioavailability=1.5,
            dosing_interval_hours=24,
            clearance_l_per_hour=5,
        )


def test_invalid_half_life_input():
    with pytest.raises(ValueError):
        calculate_half_life(0)
