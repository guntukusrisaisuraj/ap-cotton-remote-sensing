"""M11 Scientific Validation package."""
from .validator import (
    REPRODUCIBLE_VALIDATION_CONFIG,
    evaluate_classification_metrics,
    get_scientific_validation_status,
    validate_spatial_independence,
    wilson_ci_95,
)

__all__ = [
    "REPRODUCIBLE_VALIDATION_CONFIG",
    "evaluate_classification_metrics",
    "get_scientific_validation_status",
    "validate_spatial_independence",
    "wilson_ci_95",
]
