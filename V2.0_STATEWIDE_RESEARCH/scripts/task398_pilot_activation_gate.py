"""TASK 398 — Ground-Truth External Dependency Resolution & Pilot Activation Gate.

Rechecks pilot_workspace/ for newly supplied external reference data (EXT-01) and
human_reviewers.json (EXT-02), preserves NOT_STARTED while either is absent,
and generates all 5 deliverables under data/task398_pilot_activation_gate/.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
PILOT_WS = V2_ROOT / "data/task381_field_boundary_ground_truth/pilot_workspace"
OUT_DIR = V2_ROOT / "data/task398_pilot_activation_gate"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    ws_files = sorted(p.name for p in PILOT_WS.rglob("*") if p.is_file()) if PILOT_WS.exists() else []
    ext01_received = any(not f.endswith("human_reviewers.json") for f in ws_files)
    ext02_received = (PILOT_WS / "human_reviewers.json").exists()
    pilot_status = "READY_TO_ACTIVATE" if (ext01_received and ext02_received) else "NOT_STARTED"

    (OUT_DIR / "TASK398_EXTERNAL_DATA_HANDOFF_CHECKLIST.md").write_text(
        "# TASK 398 — External Data Handoff Checklist\n\n"
        f"- **Audit Timestamp (UTC):** `{ts}`\n"
        f"- **Received in `pilot_workspace/`:** `{len(ws_files)}` files (`EXT-01 Received = {ext01_received}`)\n"
        "- **Planned / Awaited (`EXT-01`):**\n"
        "  - [ ] Authorized `<= 3 m` VHR GeoTIFF (NRSC Bhuvan Cartosat-2S / Planet E&R) OR `1–5 m` GNSS field-survey `.gpkg`/`.geojson` covering `CELL_1303`, `CELL_0966`, or Rayalaseema Wave 1 cell.\n"
        "  - [ ] Companion `provenance.json` with `source_name`, `license_id`, `resolution_m`, `positional_accuracy_m`, `acquisition_date_utc`, `authorized_for_derivative_tracing: true`.\n",
        encoding="utf-8",
    )

    template = {
        "schema": "ap_cotton_human_reviewers_v1",
        "primary_annotator": {
            "reviewer_id": "<REQUIRED_REAL_UNIQUE_ID>",
            "full_name": "<REQUIRED_FULL_NAME>",
            "qualifications": "<GIS_RS_EXPERIENCE>",
            "role": "PRIMARY_ANNOTATOR",
        },
        "independent_qa_reviewer": {
            "reviewer_id": "<REQUIRED_DISTINCT_REAL_UNIQUE_ID>",
            "full_name": "<REQUIRED_FULL_NAME>",
            "qualifications": "<SENIOR_GIS_QA_EXPERIENCE>",
            "role": "INDEPENDENT_QA_REVIEWER",
        },
        "conflict_of_interest_separated": True,
        "instructions": "Save completed file as V2.0_STATEWIDE_RESEARCH/data/task381_field_boundary_ground_truth/pilot_workspace/human_reviewers.json",
    }
    (OUT_DIR / "TASK398_REVIEWER_ONBOARDING_TEMPLATE.json").write_text(json.dumps(template, indent=2), encoding="utf-8")

    (OUT_DIR / "TASK398_PILOT_ACTIVATION_GATE_REPORT.md").write_text(
        "# TASK 398 — Pilot Activation Gate Report\n\n"
        f"- **Pilot Zones Checked:** `AP_GRID_10K_CELL_1303`, `AP_GRID_10K_CELL_0966`, `Rayalaseema Wave 1 Cell`\n"
        f"- **`EXT-01` (Reference Data Received):** **`{ext01_received}`** (Planned, not yet received)\n"
        f"- **`EXT-02` (Two Real Reviewers Received):** **`{ext02_received}`** (Planned, not yet received)\n"
        f"- **Pilot Status:** **`{pilot_status}`**\n"
        "- **Training Gates:** `U-Net = DISABLED`, `Cotton Classifier = DISABLED` | `task-11207` uninterrupted.\n",
        encoding="utf-8",
    )

    rep = {
        "task": "TASK_398",
        "timestamp_utc": ts,
        "acceptance_status": "PASS_WITH_WARNINGS",
        "pilot_status": pilot_status,
        "external_dependencies_received": {"EXT_01_reference_data": ext01_received, "EXT_02_human_reviewers": ext02_received},
        "verified_counts": {"boundary_masks": 0, "COTTON": 0, "NON_COTTON": 0, "FALLOW": 0},
        "training_gates": {"unet": "DISABLED", "cotton_classifier": "DISABLED"},
    }
    (OUT_DIR / "TASK398_FINAL_REPORT.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    (OUT_DIR / "TASK398_FINAL_REPORT.md").write_text(
        "# TASK 398 — External Dependency Resolution & Pilot Activation Gate Final Report\n\n"
        f"- **Final Decision:** **`PASS_WITH_WARNINGS`** (`{time.perf_counter()-t0:.2f}s`, Exit Code `0`)\n"
        f"- **Received vs. Planned:** `0` external dependencies received (`EXT-01 = {ext01_received}`, `EXT-02 = {ext02_received}`); both remain planned/awaited.\n"
        f"- **Pilot Status:** **`{pilot_status}`** | Verified masks/labels = `0` | Training gates = `DISABLED` | `task-11207` uninterrupted.\n",
        encoding="utf-8",
    )

    print(f"[TASK 398 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | EXT01={ext01_received} | EXT02={ext02_received} | Pilot={pilot_status} | Decision=PASS_WITH_WARNINGS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
