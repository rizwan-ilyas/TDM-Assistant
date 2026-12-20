
"""Patient input validation helpers."""

from decimal import Decimal, InvalidOperation


def validate_adult_age(age: int | float | str) -> int:
    """Validate age for the adult-only prototype."""

    if isinstance(age, bool):
        raise ValueError("Age must be a valid number.")

    try:
        age_value = Decimal(str(age).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Enter a valid patient age.") from None

    if not age_value.is_finite():
        raise ValueError("Age must be a finite number.")

    if age_value != age_value.to_integral_value():
        raise ValueError("Age must be a whole number.")

    if age_value < 18:
        raise ValueError(
            "Patients below 18 are outside the supported population."
        )

    return int(age_value)
