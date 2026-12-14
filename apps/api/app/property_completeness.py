from collections.abc import Mapping
from typing import Any


CREATION_FIELDS = ("name", "brand", "property_type", "city", "surface_m2")
ACTIVATION_FIELDS = (
    *CREATION_FIELDS,
    "address",
    "postal_code",
    "country",
    "status",
    "ownership_mode",
    "construction_year",
    "estimated_value",
)


def _is_present(field: str, value: Any) -> bool:
    if value is None:
        return False
    if field == "surface_m2":
        return isinstance(value, (int, float)) and value > 0
    if field in {"construction_year", "estimated_value"}:
        return True
    return bool(str(value).strip())


def _stage(fields: tuple[str, ...], values: Mapping[str, Any]) -> dict[str, Any]:
    missing_fields = [field for field in fields if not _is_present(field, values.get(field))]
    completed = len(fields) - len(missing_fields)
    return {
        "status": "complete" if not missing_fields else "incomplete",
        "complete": not missing_fields,
        "score": round(completed / len(fields) * 100, 2),
        "missing_fields": missing_fields,
    }


def compute_property_completeness(property_or_values: Any) -> dict[str, Any]:
    """Return a stable, JSON-friendly creation and activation checklist."""
    if isinstance(property_or_values, Mapping):
        values = property_or_values
    else:
        values = {
            field: getattr(property_or_values, field, None)
            for field in ACTIVATION_FIELDS
        }

    creation = _stage(CREATION_FIELDS, values)
    activation = _stage(ACTIVATION_FIELDS, values)
    return {
        "score": activation["score"],
        "missing_fields": activation["missing_fields"],
        "stages": {
            "creation": creation,
            "activation": activation,
        },
    }
