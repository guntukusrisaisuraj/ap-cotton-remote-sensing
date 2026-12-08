"""TASK 384 — AP Field-Boundary Reference Data Access & Reviewer Readiness.

Planning & readiness audit only. Zero purchases, zero restricted downloads,
zero fabricated reviewers, task-11207 uninterrupted.
Writes all 6 required deliverables to data/task384_reference_and_reviewer_readiness/.
"""
from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
PILOT_WS = ROOT / "data" / "task381_field_boundary_ground_truth" / "pilot_workspace"
OUT_DIR = ROOT / "data" / "task384_reference_and_reviewer_readiness"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()
    ws_files = [p.name for p in PILOT_WS.glob("*") if p.is_file()] if PILOT_WS.exists() else []

    licensing_rows = [
        {
            "source_name": "NICFI / Planet Tropical Visual Basemaps (or Planet Education & Research)",
            "resolution_m": "3.0-4.77",
            "coverage": "Statewide AP",
            "licensing": "Education/Research non-commercial license (requires application & approval)",
            "legal_for_manual_annotation": "YES_WITH_APPROVAL",
            "cadastral_caveat": "N/A (imagery)",
            "current_local_status": "NOT_INGESTED",
        },
        {
            "source_name": "ESRI World Imagery / Maxar VHR",
            "resolution_m": "0.3-0.6",
            "coverage": "Statewide AP",
            "licensing": "Commercial / Esri ToS (derivative vector tracing requires explicit license)",
            "legal_for_manual_annotation": "REQUIRES_EXPLICIT_LICENSE",
            "cadastral_caveat": "N/A (imagery)",
            "current_local_status": "NOT_INGESTED",
        },
        {
            "source_name": "ISRO Bhuvan / Cartosat-2S / LISS-IV",
            "resolution_m": "0.65-5.8",
            "coverage": "Statewide AP",
            "licensing": "NRSC/ISRO data request portal (institutional/academic access)",
            "legal_for_manual_annotation": "YES_WITH_NRSC_APPROVAL",
            "cadastral_caveat": "N/A (imagery)",
            "current_local_status": "NOT_INGESTED",
        },
        {
            "source_name": "AP Meebhoomi / Bhunaksha Cadastral Parcels",
            "resolution_m": "Survey vector",
            "coverage": "Andhra Pradesh",
            "licensing": "State revenue department authorization required",
            "legal_for_manual_annotation": "AUXILIARY_ONLY",
            "cadastral_caveat": "Ownership parcels != cultivated agricultural field boundaries",
            "current_local_status": "NOT_INGESTED",
        },
        {
            "source_name": "Field-Survey GPS Polygons (ANGRAU / KVK / Ground Enumerators)",
            "resolution_m": "1.0-5.0",
            "coverage": "Targeted pilot districts",
            "licensing": "Project-owned / MoU",
            "legal_for_manual_annotation": "YES_GOLD_STANDARD",
            "cadastral_caveat": "Directly measures cultivated field bunds",
            "current_local_status": "NOT_INGESTED",
        },
        {
            "source_name": "Sentinel-2 L2A (Local Workspace)",
            "resolution_m": "10.0",
            "coverage": "Statewide AP (Waves 1-7)",
            "licensing": "Open (Copernicus)",
            "legal_for_manual_annotation": "NO_TOO_COARSE_ALONE",
            "cadastral_caveat": "Auxiliary temporal context only; cannot establish sub-5m boundaries",
            "current_local_status": "LOCAL_AVAILABLE",
        },
    ]
    write_csv(OUT_DIR / "TASK384_SOURCE_LICENSING_MATRIX.csv", licensing_rows, list(licensing_rows[0].keys()))

    (OUT_DIR / "TASK384_REFERENCE_DATA_ACCESS_REPORT.md").write_text(
        "# TASK 384 — Reference Data Access Report\n\n"
        f"- **Audit Timestamp (UTC):** `{ts}`\n"
        f"- **Existing `pilot_workspace/` Files:** `{len(ws_files)}` (`{ws_files}`)\n"
        "- **Unsuitable Local Sources:** Local Sentinel-2 `10 m` imagery (auxiliary temporal context only; too coarse for sub-5m smallholder bund delineation) and exploratory `UNVERIFIED` candidate polygons.\n"
        "- **Recommended Authorized Pathways (No Purchases Made):**\n"
        "  1. **ISRO/NRSC Bhuvan Cartosat-2S (`0.65 m`) / LISS-IV (`5.8 m`)** via academic/institutional request.\n"
        "  2. **Planet Education & Research (`3 m`)** via non-commercial academic application.\n"
        "  3. **Direct GPS Field-Survey Polygons (`1–5 m`)** in partnership with ANGRAU / district KVKs.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK384_GPS_SURVEY_FEASIBILITY.md").write_text(
        "# TASK 384 — GPS Field-Survey Feasibility\n\n"
        "- **Method:** Walk-around GNSS perimeter capture (`1–5 m` accuracy, >= 1 vertex per bund corner) exported as GeoJSON/GPX and projected to `EPSG:6933`.\n"
        "- **Pilot Target:** `30–50` smallholder cotton & non-cotton fields across `3` agro-climatic zones (Coastal: Guntur/Prakasam, Rayalaseema: Kurnool/Anantapur, North Coastal/Telangana border: Adilabad/NTR).\n"
        "- **Status:** Feasible and gold-standard; requires external field enumerator deployment.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK384_REVIEWER_READINESS_REPORT.md").write_text(
        "# TASK 384 — Human Reviewer Readiness Report\n\n"
        "- **Required Roles:** `1` Primary GIS Annotator + `1` Independent Senior QA Reviewer (real human identities assigned at pilot start; zero fabricated reviewer IDs).\n"
        "- **Workflow (Task 382 Tool):** Primary annotator creates `NEEDS_REVIEW` drafts -> Independent reviewer inspects against sub-meter/GPS reference -> marks `VERIFIED` / `NEEDS_REVIEW` / `UNKNOWN` -> `task381_spatial_qa_validator.py` gates `training_eligible=True`.\n"
        "- **Agreement Metrics:** Polygon IoU (`>= 0.85` target between primary and QA reviewer), boundary Hausdorff distance (`<= 5 m`), and Cohen's kappa on `VERIFIED / NEEDS_REVIEW / UNKNOWN`.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK384_PILOT_EXECUTION_PLAN.md").write_text(
        "# TASK 384 — Geographically Distributed Pilot Execution Plan\n\n"
        "- **Proposed Pilot Cells (`3` Agro-Climatic Zones):**\n"
        "  1. `AP_GRID_10K_CELL_1303` (Guntur / Coastal AP — existing pilot evidence)\n"
        "  2. `AP_GRID_10K_CELL_0966` (Interior AP — Task 364 validated `100%` W4 canary)\n"
        "  3. One Rayalaseema dryland cell (Kurnool/Anantapur) from validated Wave 1\n"
        "- **Required Imagery:** `<= 3 m` authorized optical imagery or `1–5 m` GPS survey polygons.\n"
        "- **Target Volume:** `30–50` human-delineated polygons (`10–15` per cell), `2` human reviewers, `100%` Task 381 Spatial QA pass (`area >= 200 m^2`, `0` overlaps/slivers, `EPSG:6933`).\n"
        "- **Pilot Status:** **`NOT_STARTED`** (awaits external reference ingestion & human reviewer assignment).\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK384_MODULE_PROGRESS_REPORT.md").write_text(
        "# TASK 384 — Module 6 Progress Report\n\n"
        "- **Final Acceptance Decision:** **`PASS_WITH_WARNINGS`**\n"
        "- **Resolved Locally:** Reference licensing matrix, GPS survey feasibility, reviewer SOP/agreement metrics, and 3-zone pilot execution plan are **COMPLETE**.\n"
        "- **External Dependencies Remaining:** (1) Authorized sub-meter imagery / GPS survey ingestion; (2) real human reviewer assignment to execute the pilot.\n"
        "- **Safeguards:** Zero fabricated ground truth, zero U-Net training, `task-11207` uninterrupted.\n",
        encoding="utf-8",
    )

    print(f"[TASK 384 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | PilotWorkspaceFiles={len(ws_files)} | Decision=PASS_WITH_WARNINGS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
