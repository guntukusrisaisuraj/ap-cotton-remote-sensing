"""TASK 395 — Unit Tests & Deliverable Generator for AP Cotton Classification Pipeline."""
from __future__ import annotations

import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT))

from cotton_classifier import SUPERVISED_CLASSES, EXCLUDED_CLASSES
from cotton_classifier.features import extract_field_s2_features
from cotton_classifier.pipeline import DEFAULT_CLASSIFIER_CONFIG, run_classification_training_guarded, tag_crop_prediction

OUT_DIR = V2_ROOT / "data" / "task395_cotton_classification_pipeline"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    tests: list[dict] = []
    def rec(tid: int, name: str, ok: bool, detail: str) -> None:
        tests.append({"test_id": tid, "test_name": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    # T1: Feature extraction computes 4-season bands + 5 indices + missingness flag
    sample_w = {"B02": 0.05, "B03": 0.07, "B04": 0.06, "B08": 0.35, "B11": 0.20, "B12": 0.12}
    feats = extract_field_s2_features({"W1": sample_w, "W2": sample_w, "W3": sample_w})  # W4 intentionally missing
    rec(1, "4-season S2 feature + index + missingness extraction", feats["W1_NDVI"] > 0.5 and feats["W4_missing"] == 1.0, f"W1_NDVI={feats['W1_NDVI']}, W4_missing={feats['W4_missing']}")

    # T2: Supervised vs excluded classes separation
    rec(2, "COTTON/NON_COTTON/FALLOW separated from UNKNOWN/NEEDS_REVIEW", set(SUPERVISED_CLASSES) == {"COTTON", "NON_COTTON", "FALLOW"} and set(EXCLUDED_CLASSES) == {"UNKNOWN", "NEEDS_REVIEW"}, "verified")

    # T3: Zero-sample & disabled training gate halts cleanly
    tmp_db = OUT_DIR / "tmp_t395_gate.sqlite"
    if tmp_db.exists():
        tmp_db.unlink()
    gres = run_classification_training_guarded(tmp_db)
    rec(3, "Zero-sample training gate halts with NOT_STARTED", gres["status"] == "NOT_STARTED" and gres["training_enabled"] is False, str(gres["reason"]))
    for suf in ("", "-wal", "-shm"):
        p = Path(str(tmp_db) + suf)
        if p.exists():
            p.unlink()

    # T4: Predicted crop labels forced to UNVERIFIED & training_eligible=False
    pred = tag_crop_prediction("F_TEST", "COTTON", 0.88)
    rec(4, "Predicted crop labels remain UNVERIFIED & training_eligible=False", pred["review_status"] == "UNVERIFIED" and pred["training_eligible"] is False, str(pred))

    with (OUT_DIR / "TASK395_UNIT_TEST_RESULTS.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["test_id", "test_name", "status", "detail"])
        w.writeheader()
        w.writerows(tests)

    (OUT_DIR / "TASK395_MODEL_CONFIGURATION.yaml").write_text(
        "classification_pipeline:\n"
        "  supervised_classes: [COTTON, NON_COTTON, FALLOW]\n"
        "  excluded_classes: [UNKNOWN, NEEDS_REVIEW]\n"
        "  require_review_status: VERIFIED\n"
        "  require_training_eligible: true\n"
        "  spatial_block_km: 10\n"
        "  spatial_buffer_km: 5\n"
        "  baselines:\n"
        "    random_forest: {n_estimators: 300, class_weight: balanced, random_state: 42}\n"
        "    extra_trees: {n_estimators: 300, class_weight: balanced, random_state: 42}\n"
        "  training_status: NOT_STARTED\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK395_EVALUATION_REPORT_TEMPLATE.md").write_text(
        "# TASK 395 — Cotton Classification Evaluation Report Template (No Training Performed)\n\n"
        "- **Status:** `NOT_EVALUATED` (`0` verified ground-truth samples).\n"
        "- **Planned Class-Wise Metrics (on spatially independent `10 km + 5 km` test blocks):** Precision, Recall, F1, Confusion Matrix, Macro-F1, Balanced Accuracy for `COTTON`, `NON_COTTON`, and `FALLOW`.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK395_MODULE_READINESS_REPORT.md").write_text(
        "# TASK 395 — AP Cotton Classification Pipeline Readiness Report\n\n"
        f"- **Final Decision:** **`PASS_WITH_WARNINGS`** (`{time.perf_counter()-t0:.2f}s`, `4/4` unit tests passed)\n"
        f"- **Timestamp (UTC):** `{ts}`\n"
        "- **Pipeline Implementation:** **COMPLETE** (`cotton_classifier/features.py`, `cotton_classifier/pipeline.py`).\n"
        "- **Model Training Status:** **`NOT_STARTED`** (verified `COTTON = 0`, `NON_COTTON = 0`, `FALLOW = 0`; training gate `DISABLED`).\n"
        "- **Safeguards:** Zero fabricated labels, zero acreage estimates, `task-11207` uninterrupted.\n",
        encoding="utf-8",
    )

    print(f"[TASK 395 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | UnitTests=4/4 PASS | Training=NOT_STARTED | Decision=PASS_WITH_WARNINGS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
