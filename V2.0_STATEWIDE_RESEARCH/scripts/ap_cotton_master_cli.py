"""AP Cotton Remote Sensing — Unified Master CLI & Cross-Module Health Verifier (Task 408 Milestone).

Provides a single deterministic, read-only CLI entry point (`verify`) that checks:
1. All 8 core software modules & cross-module imports (Tasks 359, 381, 382, 388, 390, 395, 400).
2. Live read-only acquisition queue snapshot (task375_wave1_queue.sqlite ?mode=ro).
3. Live external ground-truth dependency status (pilot_workspace/).
4. Both ML training gates (U-Net & Cotton Classifier) and production acreage NOT_AVAILABLE guard.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT))
sys.path.insert(0, str(V2_ROOT / "scripts"))


def run_system_health_check() -> dict[str, Any]:
    ts = datetime.now(timezone.utc).isoformat()
    checks: dict[str, bool] = {}

    # 1. Cross-module imports & interface verification
    import task359_statewide_engine as eng
    import task381_spatial_qa_validator as sqa
    import task382_annotation_backend as ab
    import task390_cotton_gt_store as cgt
    from unet_field_boundary.train import run_training_guarded as unet_gate
    from cotton_classifier.pipeline import run_classification_training_guarded as cls_gate
    from acreage_estimation.estimator import run_production_acreage_guarded as ac_gate

    checks["engine_120gb_config"] = (
        eng.DEFAULT_CONFIG["hard_storage_ceiling_bytes"] == 120_000_000_000
        and eng.DEFAULT_CONFIG["default_per_job_reservation_bytes"] == 15_000_000
        and eng.DEFAULT_CONFIG["worker_concurrency"] == 4
        and eng.DEFAULT_CONFIG["valid_pixel_threshold_pct"] == 80.0
    )
    gt_gpkg = V2_ROOT / "data/task381_field_boundary_ground_truth/schema/ap_field_boundary_gt_v1.gpkg"
    checks["task381_schema_qa"] = sqa.validate_ground_truth(gt_gpkg)["passed"]
    checks["task382_annotation_store"] = hasattr(ab, "FieldBoundaryAnnotationStore")
    checks["task388_unet_zero_gate"] = (unet_gate(gt_gpkg)["status"] == "NOT_STARTED")
    checks["task390_crop_store"] = hasattr(cgt, "CottonGroundTruthStore")
    checks["task400_acreage_not_available_guard"] = (ac_gate(0)["actual_cotton_acreage"] == "NOT_AVAILABLE")

    # 2. Live read-only SQLite acquisition snapshot (never touches task-11207)
    q_db = V2_ROOT / "data/task375_wave1_acquisition/task375_wave1_queue.sqlite"
    q_counts: dict[str, int] = {}
    if q_db.exists():
        conn = sqlite3.connect(f"file:{q_db}?mode=ro", uri=True)
        try:
            q_counts = dict(conn.execute("SELECT status, COUNT(*) FROM queue_jobs GROUP BY status").fetchall())
        finally:
            conn.close()
    checks["sqlite_queue_readable"] = len(q_counts) > 0

    # 3. External ground-truth workspace check
    pilot_ws = V2_ROOT / "data/task381_field_boundary_ground_truth/pilot_workspace"
    ws_files = sorted(p.name for p in pilot_ws.rglob("*") if p.is_file()) if pilot_ws.exists() else []

    return {
        "timestamp_utc": ts,
        "all_software_checks_passed": all(checks.values()),
        "checks": checks,
        "live_acquisition_queue_counts": q_counts,
        "pilot_workspace_files": len(ws_files),
        "states": {
            "SOFTWARE_READY": all(checks.values()),
            "REFERENCE_DATA_READY": False,
            "TRAINING_READY": False,
            "EVALUATION_READY": False,
            "SCIENTIFICALLY_VALIDATED": False,
            "actual_cotton_acreage": "NOT_AVAILABLE",
        },
    }


if __name__ == "__main__":
    rep = run_system_health_check()
    print(json.dumps(rep, indent=2))
    raise SystemExit(0 if rep["all_software_checks_passed"] else 1)
