from services.assessment_service import build_structured_assessment


def make_assessment(**overrides):
    """Create a standard assessment dictionary for tests."""

    assessment = {
        "patient_id": "TEST-001",
        "age_years": 45,
        "indication": "HFrEF",
        "route": "Oral",
        "dose_mg": "0.25",
        "frequency": "Once daily",
        "concentration_input": "1.2",
        "concentration_unit_input": "ng/mL",
        "concentration_ng_ml": "1.2",
        "last_dose_time": "2026-12-20 08:00:00",
        "sample_time": "2026-12-20 20:00:00",
        "pre_dose_sample_reported": True,
        "symptoms": ["Nausea"],
        "other_medications": "Medication A",
        "potassium": 4.2,
        "potassium_unit": "mmol/L",
        "magnesium": 2.0,
        "magnesium_unit": "mg/dL",
        "creatinine": 1.0,
        "creatinine_unit": "mg/dL",
        "calcium": None,
        "calcium_unit": "mg/dL",
    }

    assessment.update(overrides)
    return assessment


def test_build_structured_assessment():
    assessment = make_assessment()

    result = build_structured_assessment(assessment)

    assert result.patient.patient_id == "TEST-001"
    assert result.patient.age == 45

    assert result.medication.dose == 0.25
    assert result.medication.dose_unit == "mg"

    assert result.sample.concentration == 1.2
    assert result.sample.pre_dose_confirmed is True

    assert len(result.laboratory_results) == 3
    assert result.clinical_observations.symptoms == ["Nausea"]
    assert len(result.other_medications) == 1


def test_missing_lab_values_are_not_added():
    assessment = make_assessment(
        patient_id="TEST-002",
        age_years=50,
        dose_mg="0.125",
        concentration_input="0.8",
        concentration_ng_ml="0.8",
        symptoms=[],
        other_medications="",
        potassium=None,
        magnesium=None,
        creatinine=None,
        calcium=None,
    )

    result = build_structured_assessment(assessment)

    assert result.laboratory_results == []
    assert result.other_medications == []


def test_structured_assessment_preserves_weight_and_sex():
    assessment = make_assessment(
        weight_kg="70",
        sex_for_cockcroft_gault="Female",
    )

    result = build_structured_assessment(assessment)

    assert result.patient.weight_kg == 70
    assert result.patient.sex_for_cockcroft_gault == "Female"


def test_structured_assessment_preserves_original_mcg_dose():
    assessment = make_assessment(
        dose_mg="0.125",
        dose_input="125",
        dose_unit_input="mcg",
    )

    result = build_structured_assessment(assessment)

    assert result.medication.dose == 125
    assert result.medication.dose_unit == "mcg"


def test_structured_assessment_supports_old_dictionaries():
    """Older dictionaries without the new optional fields still work."""

    assessment = make_assessment()

    assessment.pop("weight_kg", None)
    assessment.pop("sex_for_cockcroft_gault", None)

    result = build_structured_assessment(assessment)

    assert result.patient.weight_kg is None
    assert result.patient.sex_for_cockcroft_gault is None
    assert result.medication.dose == 0.25
    assert result.medication.dose_unit == "mg"