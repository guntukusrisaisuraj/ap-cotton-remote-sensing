"""M11 Scientific Validation Framework for AP Cotton Remote Sensing.

Strictly separates software unit/integration verification from scientific validation.
Never fabricates scientific accuracy metrics; reports SCIENTIFICALLY_VALIDATED=False
whenever genuine spatially independent validation data is unavailable.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

REPRODUCIBLE_VALIDATION_CONFIG = {
    "protocol_version": "TASK406_M11_V1",
    "crs": "EPSG:6933",
    "spatial_block_km": 10.0,
    "separation_buffer_km": 5.0,
    "min_ci_sample_size": 10,
    "confidence_level": 0.95,
    "segmentation_classes": {0: "Background", 1: "Field_Interior", 2: "Field_Boundary"},
    "classification_classes": ["COTTON", "NON_COTTON", "FALLOW"],
}


def validate_spatial_independence(
    train_blocks: list[str],
    val_blocks: list[str],
    test_blocks: list[str],
    train_fields: list[str],
    val_fields: list[str],
    test_fields: list[str],
    buffer_km: float = 5.0,
) -> dict[str, Any]:
    """Verify zero block-level and field-level leakage across train/val/test splits."""
    tb, vb, eb = set(train_blocks), set(val_blocks), set(test_blocks)
    tf, vf, ef = set(train_fields), set(val_fields), set(test_fields)
    block_leak = sorted((tb & vb) | (tb & eb) | (vb & eb))
    field_leak = sorted((tf & vf) | (tf & ef) | (vf & ef))
    buffer_ok = buffer_km >= 5.0
    return {
        "spatially_independent": (len(block_leak) == 0 and len(field_leak) == 0 and buffer_ok),
        "block_leakage": block_leak,
        "field_leakage": field_leak,
        "buffer_km": buffer_km,
        "buffer_compliant": buffer_ok,
    }


def wilson_ci_95(successes: int, total: int) -> dict[str, Any]:
    """Compute 95% Wilson score confidence interval when total >= 10."""
    if total < 10:
        return {"justified": False, "lower": None, "upper": None, "reason": f"n={total} < 10"}
    z = 1.959963984540054
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return {
        "justified": True,
        "lower": round(max(0.0, center - half), 4),
        "upper": round(min(1.0, center + half), 4),
    }


def evaluate_classification_metrics(
    y_true: list[str],
    y_pred: list[str],
    classes: list[str] | None = None,
) -> dict[str, Any]:
    """Compute confusion matrix, per-class precision/recall/F1, class imbalance, and 95% CI."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have identical length")
    cls_list = classes or REPRODUCIBLE_VALIDATION_CONFIG["classification_classes"]
    idx = {c: i for i, c in enumerate(cls_list)}
    n = len(cls_list)
    cm = np.zeros((n, n), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        if t in idx and p in idx:
            cm[idx[t], idx[p]] += 1

    total = int(cm.sum())
    per_class = {}
    class_counts = {}
    for c, i in idx.items():
        tp = int(cm[i, i])
        fp = int(cm[:, i].sum() - tp)
        fn = int(cm[i, :].sum() - tp)
        support = tp + fn
        class_counts[c] = support
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        f1 = (2 * prec * rec) / max(prec + rec, 1e-12) if (prec + rec) > 0 else 0.0
        per_class[c] = {
            "support": support,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }

    nonzero = [v for v in class_counts.values() if v > 0]
    imbalance_ratio = round(max(nonzero) / min(nonzero), 4) if len(nonzero) >= 2 else None
    correct = int(np.trace(cm))
    overall_acc = round(correct / max(total, 1), 4)

    return {
        "evaluated_samples": total,
        "classes": cls_list,
        "confusion_matrix": cm.tolist(),
        "per_class": per_class,
        "overall_accuracy": overall_acc,
        "overall_accuracy_ci95": wilson_ci_95(correct, total),
        "class_imbalance": {
            "class_counts": class_counts,
            "max_to_min_ratio": imbalance_ratio,
        },
    }


def get_scientific_validation_status(verified_eval_samples: int = 0) -> dict[str, Any]:
    """Return authoritative M11 scientific validation status, distinguishing software tests from scientific validation."""
    validated = verified_eval_samples > 0
    return {
        "SCIENTIFICALLY_VALIDATED": validated,
        "software_framework_ready": True,
        "verified_independent_eval_samples": verified_eval_samples,
        "config": REPRODUCIBLE_VALIDATION_CONFIG,
        "provenance_requirement": "Requires independently verified 2-reviewer field boundaries (M06) and crop labels (M08) with 10 km spatial blocks and 5 km buffer.",
        "notice": "Software verification tests confirm mathematical/code correctness only — NOT scientific model accuracy.",
    }


def compute_area_estimation_error(
    estimated_acres: dict[str, float],
    reference_acres: dict[str, float],
) -> dict[str, Any]:
    """Compute MAE, RMSE, and relative bias (%) when independent field-level reference acreage exists."""
    common = sorted(set(estimated_acres.keys()) & set(reference_acres.keys()))
    if not common:
        return {
            "justified": False,
            "units_compared": 0,
            "mae_acres": None,
            "rmse_acres": None,
            "relative_bias_pct": None,
            "notice": "No independent reference acreage units available; never substitute district statistics for field-level ground truth.",
        }
    est = np.array([float(estimated_acres[k]) for k in common], dtype=np.float64)
    ref = np.array([float(reference_acres[k]) for k in common], dtype=np.float64)
    err = est - ref
    mae = float(np.abs(err).mean())
    rmse = float(np.sqrt((err ** 2).mean()))
    rel_bias = float((err.sum() / max(ref.sum(), 1e-12)) * 100.0)
    return {
        "justified": True,
        "units_compared": len(common),
        "mae_acres": round(mae, 4),
        "rmse_acres": round(rmse, 4),
        "relative_bias_pct": round(rel_bias, 4),
    }
