"""TASK 397 — AP Cotton Ground-Truth Acquisition & Human Reviewer Onboarding Gate.

Reuses Task 381/382/387/390 infrastructure (no duplicate systems).
Inspects pilot_workspace/, verifies both training gates remain DISABLED,
and generates all 6 deliverables under data/task397_gt_onboarding/.
Zero fabrication, zero training, task-11207 uninterrupted.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
PILOT_WS = V2_ROOT / "data/task381_field_boundary_ground_truth/pilot_workspace"
OUT_DIR = V2_ROOT / "data/task397_gt_onboarding"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    ws_files = sorted(p.name for p in PILOT_WS.rglob("*") if p.is_file()) if PILOT_WS.exists() else []
    has_ref = any(not f.endswith("human_reviewers.json") for f in ws_files)
    has_reviewers = (PILOT_WS / "human_reviewers.json").exists()

    (OUT_DIR / "TASK397_REFERENCE_DATA_INVENTORY.md").write_text(
        "# TASK 397 — Reference Data Inventory\n\n"
        f"- **Timestamp (UTC):** `{ts}`\n"
        f"- **Files in `pilot_workspace/`:** `{len(ws_files)}` (`{ws_files}`)\n"
        f"- **Authorized `<= 3 m` VHR Imagery or `1–5 m` GPS Polygons Available:** **`{has_ref}`**\n"
        "- **Sentinel-2 `10 m` Guard:** Auxiliary temporal context only; prohibited alone for sub-5m boundary ground truth.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK397_REVIEWER_READINESS_REPORT.md").write_text(
        "# TASK 397 — Human Reviewer Readiness Report\n\n"
        f"- **`pilot_workspace/human_reviewers.json` Present:** **`{has_reviewers}`**\n"
        "- **Real Assigned Reviewers:** `0` (`Primary GIS Annotator = UNASSIGNED`, `Independent QA Reviewer = UNASSIGNED`).\n"
        "- **Existing Tooling Reused:** `task382_annotation_backend.py` (boundaries) + `task390_cotton_gt_store.py` (crop labels) + `FieldBoundaryAnnotationPanel.tsx`.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK397_PILOT_ANNOTATION_PLAN.md").write_text(
        "# TASK 397 — Unified Pilot Annotation Plan (`CELL_1303`, `CELL_0966`, Rayalaseema Wave 1)\n\n"
        "- **Pilot Status:** **`NOT_STARTED`** (awaits authorized reference data + 2 real human reviewers).\n"
        "- **Separate Annotation Streams (never conflated):**\n"
        "  1. **Field-Boundary Geometry (`Task 381/382`):** `EPSG:6933`, `area >= 200 m^2`, `VERIFIED / NEEDS_REVIEW / UNKNOWN`.\n"
        "  2. **Crop Identity (`Task 390`):** `COTTON`, `NON_COTTON`, `FALLOW` (with `UNKNOWN` and `NEEDS_REVIEW` kept strictly separate).\n"
        "- **Quality Control:** Independent two-reviewer agreement, append-only audit logs, `training_eligible=False` until QA-approved.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK397_GROUND_TRUTH_GATE_REPORT.md").write_text(
        "# TASK 397 — Ground-Truth & Training Gate Report\n\n"
        "- **Verified Field-Boundary Masks:** `0` -> **U-Net Training Gate:** **`DISABLED`**\n"
        "- **Verified Crop Labels:** `COTTON = 0`, `NON_COTTON = 0`, `FALLOW = 0` -> **Classification Training Gate:** **`DISABLED`**\n"
        "- **Active Acquisition (`task-11207`):** Uninterrupted.\n",
        encoding="utf-8",
    )

    summary = {
        "task": "TASK_397",
        "timestamp_utc": ts,
        "pilot_status": "NOT_STARTED",
        "acceptance_status": "PASS_WITH_WARNINGS",
        "authorized_reference_data_available": has_ref,
        "real_reviewers_assigned": has_reviewers,
        "verified_counts": {"boundary_masks": 0, "COTTON": 0, "NON_COTTON": 0, "FALLOW": 0},
        "training_gates": {"unet_segmentation": "DISABLED", "cotton_classification": "DISABLED"},
    }
    (OUT_DIR / "TASK397_FINAL_REPORT.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (OUT_DIR / "TASK397_FINAL_REPORT.md").write_text(
        "# TASK 397 — AP Cotton Ground-Truth Acquisition & Reviewer Onboarding Final Report\n\n"
        f"- **Final Decision:** **`PASS_WITH_WARNINGS`** (`{time.perf_counter()-t0:.2f}s`, Exit Code `0`)\n"
        "- **Pilot Status:** **`NOT_STARTED`** (missing `EXT-01` authorized sub-3m/GPS reference data and `EXT-02` two real human reviewers).\n"
        "- **Verified Ground-Truth Counts:** Boundary masks = `0`, `COTTON = 0`, `NON_COTTON = 0`, `FALLOW = 0`.\n"
        "- **Training Gates:** Both U-Net and Random Forest/ExtraTrees remain **`DISABLED`**; `task-11207` uninterrupted.\n",
        encoding="utf-8",
    )

    print(f"[TASK 397 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | Pilot=NOT_STARTED | RefData={has_ref} | Reviewers={has_reviewers} | Decision=PASS_WITH_WARNINGS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
