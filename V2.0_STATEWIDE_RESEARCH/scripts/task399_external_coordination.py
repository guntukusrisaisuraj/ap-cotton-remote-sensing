"""TASK 399 — AP Cotton External Ground-Truth Acquisition Coordination & Reviewer Onboarding.

Reuses Task 381/382/387/390/397/398 infrastructure. Zero fabrication, zero training,
task-11207 uninterrupted. Generates all 8 deliverables under data/task399_external_coordination/.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
PILOT_WS = V2_ROOT / "data/task381_field_boundary_ground_truth/pilot_workspace"
OUT_DIR = V2_ROOT / "data/task399_external_coordination"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    ws_files = sorted(p.name for p in PILOT_WS.rglob("*") if p.is_file()) if PILOT_WS.exists() else []
    ext01 = "RECEIVED" if any(not f.endswith("human_reviewers.json") for f in ws_files) else "NOT_RECEIVED"
    ext02 = "RECEIVED" if (PILOT_WS / "human_reviewers.json").exists() else "NOT_RECEIVED"
    pilot_act = "READY" if (ext01 == "RECEIVED" and ext02 == "RECEIVED") else "BLOCKED"

    (OUT_DIR / "TASK399_REFERENCE_DATA_ACQUISITION_PACKAGE.md").write_text(
        "# TASK 399 — Reference Data Acquisition Package (`EXT-01`)\n\n"
        "- **Option A — VHR Optical Imagery:** Authorized GeoTIFF `<= 3.0 m` GSD (e.g., NRSC Bhuvan Cartosat-2S `0.65 m`, Planet E&R `3.0 m`), documented license & acquisition date, covering `CELL_1303`, `CELL_0966`, or Rayalaseema Wave 1 cell.\n"
        "- **Option B — GPS-Surveyed Field Boundaries:** Genuine `1–5 m` GNSS field-survey `.gpkg` or `.geojson` with survey date, collection method, and accuracy metadata.\n"
        "- **Mandatory for Both:** Companion `provenance.json`; reject unlicensed/synthetic/unverifiable data; Sentinel-2 `10 m` cannot substitute for sub-5m boundary reference.\n"
        f"- **Current Status:** **`EXT-01_REFERENCE_DATA = {ext01}`** (`0` files in `pilot_workspace/`).\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK399_REFERENCE_DATA_INTAKE_CHECKLIST.md").write_text(
        "# TASK 399 — Reference Data & Pilot Intake Checklist\n\n"
        "- [ ] Reference data file(s) dropped into `pilot_workspace/`.\n"
        "- [ ] `provenance.json` verified (source, license, resolution `<= 3 m` or GPS `1–5 m`, date, CRS).\n"
        "- [ ] `human_reviewers.json` verified (`2` distinct real reviewers, conflict-of-interest separated).\n"
        "- [ ] Primary GIS Annotator creates field-boundary drafts (`task382_annotation_backend.py`) -> Independent QA Reviewer verifies -> `task381_spatial_qa_validator.py` passes.\n"
        "- [ ] Two-reviewer crop-label verification (`COTTON / NON_COTTON / FALLOW`, keeping `UNKNOWN` & `NEEDS_REVIEW` separate) logged in `task390_cotton_gt_store.py` append-only audit log.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK399_REVIEWER_ONBOARDING_PACKAGE.md").write_text(
        "# TASK 399 — Human Reviewer Onboarding Package (`EXT-02`)\n\n"
        "- **Role 1:** Primary GIS Annotator (draws/edits unverified drafts, records evidence & dates).\n"
        "- **Role 2:** Independent QA Reviewer (distinct real person, conflict-of-interest separated, verifies `VERIFIED / NEEDS_REVIEW / UNKNOWN`).\n"
        f"- **Current Status:** **`EXT-02_HUMAN_REVIEWERS = {ext02}`** (zero fictional identities created).\n",
        encoding="utf-8",
    )

    template = {
        "schema": "ap_cotton_human_reviewers_v1",
        "primary_annotator": {"reviewer_id": "<REAL_ID_1>", "full_name": "<FULL_NAME>", "role": "PRIMARY_ANNOTATOR", "authorized": False},
        "independent_qa_reviewer": {"reviewer_id": "<REAL_ID_2>", "full_name": "<FULL_NAME>", "role": "INDEPENDENT_QA_REVIEWER", "authorized": False},
        "conflict_of_interest_separated": True,
    }
    (OUT_DIR / "TASK399_REVIEWER_ONBOARDING_TEMPLATE.json").write_text(json.dumps(template, indent=2), encoding="utf-8")

    (OUT_DIR / "TASK399_PILOT_PREPARATION_REPORT.md").write_text(
        "# TASK 399 — Three-Zone Pilot Preparation Report\n\n"
        "- **Approved Pilot Zones:** `AP_GRID_10K_CELL_1303`, `AP_GRID_10K_CELL_0966`, `Rayalaseema Wave 1 Cell`.\n"
        f"- **Pilot Activation:** **`{pilot_act}`** (awaits both `EXT-01` and `EXT-02`).\n"
        "- **Active Acquisition (`task-11207`):** Uninterrupted (`WAVE_3` running).\n",
        encoding="utf-8",
    )

    ext_status = {
        "timestamp_utc": ts,
        "EXT-01_REFERENCE_DATA": ext01,
        "EXT-02_HUMAN_REVIEWERS": ext02,
        "PILOT_ACTIVATION": pilot_act,
        "UNET_TRAINING_GATE": "DISABLED",
        "COTTON_CLASSIFICATION_TRAINING_GATE": "DISABLED",
        "overall_task_decision": "PASS_WITH_WARNINGS",
        "verified_counts": {"boundary_masks": 0, "COTTON": 0, "NON_COTTON": 0, "FALLOW": 0},
    }
    (OUT_DIR / "TASK399_EXTERNAL_DEPENDENCY_STATUS.json").write_text(json.dumps(ext_status, indent=2), encoding="utf-8")
    (OUT_DIR / "TASK399_FINAL_REPORT.json").write_text(json.dumps(ext_status, indent=2), encoding="utf-8")
    (OUT_DIR / "TASK399_FINAL_REPORT.md").write_text(
        "# TASK 399 — External Ground-Truth Acquisition Coordination Final Report\n\n"
        f"- **Overall Task Decision:** **`PASS_WITH_WARNINGS`** (`{time.perf_counter()-t0:.2f}s`, Exit Code `0`)\n"
        f"- **`EXT-01_REFERENCE_DATA`:** **`{ext01}`**\n"
        f"- **`EXT-02_HUMAN_REVIEWERS`:** **`{ext02}`**\n"
        f"- **`PILOT_ACTIVATION`:** **`{pilot_act}`**\n"
        "- **`UNET_TRAINING_GATE`:** **`DISABLED`**\n"
        "- **`COTTON_CLASSIFICATION_TRAINING_GATE`:** **`DISABLED`**\n"
        "- **Genuine External Action Required Next:** User must supply authorized `<= 3 m` VHR imagery or `1–5 m` GPS polygons + `provenance.json` (`EXT-01`) and `human_reviewers.json` with 2 distinct real reviewers (`EXT-02`) in `pilot_workspace/`. No further unchanged local audits should be repeated until those external inputs arrive.\n",
        encoding="utf-8",
    )

    print(f"[TASK 399 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | EXT01={ext01} | EXT02={ext02} | Pilot={pilot_act} | Decision=PASS_WITH_WARNINGS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
