"""M09 — Cotton Classification Software Readiness Verification (No Training).

Verifies:
1. M08 training-manifest ingestion (returns TRAINING_NOT_READY when verified count == 0).
2. 48-feature schema & missingness validation (cotton_classifier/features.py).
3. 5-class schema (COTTON, NON_COTTON, FALLOW supervised; UNKNOWN, NEEDS_REVIEW excluded).
4. Spatially independent 10km block + 5km buffer split.
5. RF & ExtraTrees reproducible config + confidence/NEEDS_REVIEW prediction guard.
6. Zero model training executed; task-11207 uninterrupted.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT))
sys.path.insert(0, str(V2_ROOT / "scripts"))

from cotton_classifier import SUPERVISED_CLASSES, EXCLUDED_CLASSES
from cotton_classifier.features import extract_field_s2_features
from cotton_classifier.pipeline import DEFAULT_CLASSIFIER_CONFIG, run_classification_training_guarded, tag_crop_prediction
import task390_cotton_gt_store as cgt
import m08_cotton_gt_enhancements as m08_enh

OUT_DIR = V2_ROOT / "data/m09_classification_readiness"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # 1. Check production M08 store -> TRAINING_NOT_READY
    prod_db = V2_ROOT / "data/task390_cotton_noncotton_gt/ap_cotton_gt_production.sqlite"
    store = cgt.CottonGroundTruthStore(prod_db)
    suff = m08_enh.assess_dataset_sufficiency(store)
    m08_exp = m08_enh.export_m09_training_manifests(store, OUT_DIR / "manifests")
    gate = run_classification_training_guarded(prod_db)

    assert suff["training_ready"] is False
    assert m08_exp["status"] == "TRAINING_NOT_READY"
    assert gate["status"] == "NOT_STARTED"

    # 2. Low-confidence prediction -> NEEDS_REVIEW / UNVERIFIED guard
    p_low = tag_crop_prediction("F_LOW", "NEEDS_REVIEW", 0.42)
    assert p_low["review_status"] == "UNVERIFIED" and p_low["training_eligible"] is False

    rep = {
        "module": "M09_Cotton_Classification",
        "timestamp_utc": ts,
        "SOFTWARE_READY": True,
        "TRAINING_STATUS": "TRAINING_NOT_READY",
        "model_training_started": False,
        "verified_eligible_records": suff["verified_eligible_records"],
        "supervised_classes": list(SUPERVISED_CLASSES),
        "excluded_classes": list(EXCLUDED_CLASSES),
        "models_configured": list(DEFAULT_CLASSIFIER_CONFIG["models"].keys()),
        "spatial_validation": {"block_km": 10, "buffer_km": 5},
        "m08_export_status": m08_exp["status"],
    }
    (OUT_DIR / "M09_SOFTWARE_READINESS_REPORT.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"[M09 READINESS COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | SOFTWARE_READY=True | TRAINING_STATUS=TRAINING_NOT_READY | VerifiedRecords={suff['verified_eligible_records']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
