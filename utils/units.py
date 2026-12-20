"""Unit conversion helpers for the Digoxin module."""

from decimal import Decimal, InvalidOperation


def convert_digoxin_concentration_to_ng_ml(
    value: int | float | str | Decimal,
    unit: str,
) -> Decimal:
    """
    Convert a Digoxin concentration to ng/mL.

    Supported units:
        ng/mL
        µg/L
        mcg/L

    Negative and non-finite values are rejected.
    """

    if isinstance(value, bool):
        raise ValueError("Concentration must be a number.")

    try:
        concentration = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Enter a valid numerical concentration.") from None

    if not concentration.is_finite():
        raise ValueError("Concentration must be a finite number.")

    if concentration < 0:
        raise ValueError("Concentration cannot be negative.")

    if not isinstance(unit, str):
        raise ValueError("A valid concentration unit is required.")

    normalized_unit = (
        unit.strip()
        .casefold()
        .replace("μ", "u")
        .replace("µ", "u")
        .replace(" ", "")
    )

    supported_units = {
        "ng/ml": Decimal("1"),
        "ug/l": Decimal("1"),
        "mcg/l": Decimal("1"),
    }

    if normalized_unit not in supported_units:
        raise ValueError(
            f"Unsupported concentration unit: {unit}"
        )

    return concentration * supported_units[normalized_unit]