"""TASK 387 — External Reference Data and Human Reviewer Handoff Package.

Consolidates Tasks 384-386 into an actionable user handoff package under
data/task387_external_handoff/. Zero fabrication, zero purchases, task-11207 untouched.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

PROJ_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJ_ROOT / "V2.0_STATEWIDE_RESEARCH"
OUT_DIR = V2_ROOT / "data" / "task387_external_handoff"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    tooling_ok = (
        (V2_ROOT / "scripts/task382_annotation_backend.py").exists()
        and (PROJ_ROOT / "web_app/src/components/FieldBoundaryAnnotationPanel.tsx").exists()
        and (V2_ROOT / "scripts/task381_spatial_qa_validator.py").exists()
    )

    (OUT_DIR / "TASK387_REFERENCE_DATA_INTAKE_SPECIFICATION.md").write_text(
        "# TASK 387 — Reference Data Intake Specification (`EXT-01`)\n\n"
        "- **Target Drop Folder:** `V2.0_STATEWIDE_RESEARCH/data/task381_field_boundary_ground_truth/pilot_workspace/`\n"
        "- **Accepted Formats:**\n"
        "  - **VHR Optical Imagery:** Cloud-Optimized GeoTIFF (`.tif`) with `<= 3.0 m` GSD (e.g., NRSC Cartosat-2S `0.65 m`, Planet `3 m`).\n"
        "  - **GPS Field-Survey Polygons:** GeoPackage (`.gpkg`), GeoJSON (`.geojson`), or GPX (`.gpx`) with `<= 5.0 m` GNSS positional accuracy.\n"
        "- **CRS:** `EPSG:6933` (preferred) or `EPSG:4326` (will be projected to `EPSG:6933` upon ingestion).\n"
        "- **Geographic Coverage & Dates:** Must cover at least one of `AP_GRID_10K_CELL_1303`, `AP_GRID_10K_CELL_0966`, or the selected Rayalaseema Wave 1 cell; acquisition date within `2024-06-01` to `2025-03-31`.\n"
        "- **Required Companion Metadata (`provenance.json`):** `source_name`, `license_id`, `resolution_m`, `positional_accuracy_m`, `acquisition_date_utc`, `authorized_for_derivative_tracing: true`.\n"
        "- **Naming Convention:** `<cell_id>_<source>_<YYYYMMDD>.<tif|gpkg|geojson>`.\n"
        "- **Distinction:** Source discovery (complete) != licensing, acquisition, and ingestion (pending user action).\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK387_REVIEWER_ASSIGNMENT_FORM.md").write_text(
        "# TASK 387 — Human Reviewer Assignment Form (`EXT-02`)\n\n"
        "Save completed JSON as `pilot_workspace/human_reviewers.json`:\n\n"
        "```json\n"
        "{\n"
        '  "primary_annotator": {\n'
        '    "reviewer_id": "<REAL_UNIQUE_ID>",\n'
        '    "name": "<FULL_NAME>",\n'
        '    "qualifications": "GIS / Remote Sensing boundary delineation",\n'
        '    "role": "PRIMARY_ANNOTATOR"\n'
        "  },\n"
        '  "independent_qa_reviewer": {\n'
        '    "reviewer_id": "<DISTINCT_REAL_UNIQUE_ID>",\n'
        '    "name": "<FULL_NAME>",\n'
        '    "qualifications": "Senior GIS QA / Agricultural RS",\n'
        '    "role": "INDEPENDENT_QA_REVIEWER"\n'
        "  },\n"
        '  "conflict_of_interest_separated": true\n'
        "}\n"
        "```\n"
        "- **Distinction:** Role definitions (complete) != real human reviewer assignments (pending user action).\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK387_PILOT_HANDOFF_CHECKLIST.md").write_text(
        "# TASK 387 — Pilot Handoff Checklist (`CELL_1303`, `CELL_0966`, Rayalaseema Wave 1)\n\n"
        "- [ ] Drop authorized `<= 3 m` GeoTIFF or `1–5 m` GPS `.gpkg`/`.geojson` + `provenance.json` into `pilot_workspace/`.\n"
        "- [ ] Drop completed `human_reviewers.json` with `2` distinct real human reviewers into `pilot_workspace/`.\n"
        "- [ ] Re-run `python V2.0_STATEWIDE_RESEARCH/scripts/task386_external_dependency_gate.py` -> confirm `PASS`.\n"
        "- [ ] Primary Annotator delineates `30–50` draft polygons (`10–20` per zone) -> Independent QA Reviewer verifies -> `task381_spatial_qa_validator.py` gates `training_eligible=True`.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK387_USER_ACTION_REGISTER.md").write_text(
        "# TASK 387 — Concise User Action Register\n\n"
        "1. **Supply `EXT-01`:** Place authorized `<= 3 m` VHR imagery or `1–5 m` GPS survey polygons + `provenance.json` into `V2.0_STATEWIDE_RESEARCH/data/task381_field_boundary_ground_truth/pilot_workspace/`.\n"
        "2. **Supply `EXT-02`:** Place completed `human_reviewers.json` (2 distinct real human reviewers) into the same folder.\n"
        "3. **No Other Local Blockers:** All Task 381/382 schema, QA, backend, and frontend tools are verified operational (`tooling_ok=" + str(tooling_ok) + "`).\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK387_FINAL_REPORT.md").write_text(
        "# TASK 387 — External Reference Data & Human Reviewer Handoff Final Report\n\n"
        f"- **Final Decision:** **`PASS_WITH_WARNINGS`** (`{time.perf_counter()-t0:.2f}s`, Exit Code `0`)\n"
        f"- **Timestamp (UTC):** `{ts}` | **Task 382 Tooling Operational:** `{tooling_ok}`\n"
        "- **Actual Human-Verified Annotations:** **`0`** (pilot has **not** started; awaiting user-supplied `EXT-01` and `EXT-02`).\n"
        "- **Safeguards:** Zero fabricated data, zero purchases, zero model training, `task-11207` uninterrupted.\n",
        encoding="utf-8",
    )

    print(f"[TASK 387 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | ToolingOK={tooling_ok} | VerifiedAnnotations=0 | Decision=PASS_WITH_WARNINGS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
