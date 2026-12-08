"""Spatial-block validation, Random Forest / ExtraTrees baselines, and mandatory training gate."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
if str(V2_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(V2_ROOT / "scripts"))

import task390_cotton_gt_store as cgt
from . import SUPERVISED_CLASSES

DEFAULT_CLASSIFIER_CONFIG = {
    "supervised_classes": list(SUPERVISED_CLASSES),
    "excluded_classes": ["UNKNOWN", "NEEDS_REVIEW"],
    "spatial_block_km": 10,
    "spatial_buffer_km": 5,
    "models": {
        "random_forest": {"n_estimators": 300, "class_weight": "balanced", "random_state": 42},
        "extra_trees": {"n_estimators": 300, "class_weight": "balanced", "random_state": 42},
    },
    "training_status": "NOT_STARTED",
}


def load_eligible_verified_records(gt_db_path: Path) -> list[dict[str, Any]]:
    """Read ONLY review_status=='VERIFIED' AND training_eligible==1 records for supervised training."""
    store = cgt.CottonGroundTruthStore(gt_db_path)
    return [
        r for r in store.list_records(review_status="VERIFIED")
        if r["training_eligible"] == 1 and r["crop_label"] in SUPERVISED_CLASSES
    ]


def run_classification_training_guarded(gt_db_path: Path) -> dict[str, Any]:
    """Refuses to start training when Task 390 training gate is disabled or samples == 0."""
    store = cgt.CottonGroundTruthStore(gt_db_path)
    gate = store.check_training_gate()
    if not gate["training_enabled"]:
        return {
            "status": "NOT_STARTED",
            "training_enabled": False,
            "verified_cotton": gate["verified_cotton"],
            "verified_non_cotton": gate["verified_non_cotton"],
            "verified_fallow": gate["verified_fallow"],
            "reason": gate["reason"],
        }
    raise RuntimeError("Model training requires explicit user authorization and independent spatial test set.")


def tag_crop_prediction(field_id: str, predicted_class: str, prob: float) -> dict[str, Any]:
    """All predicted crop labels MUST remain UNVERIFIED and training_eligible=False."""
    return {
        "field_id": field_id,
        "predicted_crop_label": predicted_class,
        "probability": round(float(prob), 4),
        "review_status": "UNVERIFIED",
        "training_eligible": False,
    }
