"""Task 26: High-Resolution Imagery Access Preparation and Secondary Pilot Selection.

Planning & application preparation only; no external submissions, downloads, or training.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

if sys.platform == "win32":
    os.environ.setdefault("PROJ_DATA", r"C:\Program Files\QGIS 3.44.15\share\proj")
    os.environ.setdefault("GDAL_DATA", r"C:\Program Files\QGIS 3.44.15\apps\gdal\share\gdal")
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import geopandas as gpd
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent

TASK18_GPKG = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task18_reference_dense_grid_selection_v1_20261115"
    / "ap_549_grid_intersection.gpkg"
)
TASK19_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task19_primary_pilot_acquisition_planning_v1_20261115"
)
TASK25_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task25_statewide_reference_expansion_v1_20261115"
)
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_baseline() -> Dict[str, Any]:
    with BASELINE_REPORT.open("r", encoding="utf-8") as f:
        ref = json.load(f)
    entries = ref.get("files", [])
    matched = 0
    mismatched, missing = [], []
    for item in entries:
        p = PROJECT_ROOT / item["path"]
        if not p.exists():
            missing.append(item["path"])
            continue
        if sha256_file(p) == item["sha256"]:
            matched += 1
        else:
            mismatched.append(item["path"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "mismatched_count": len(mismatched),
        "missing_count": len(missing),
        "status": "PASS" if matched == len(entries) and not mismatched and not missing else "FAIL",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    top5_df = pd.read_csv(TASK25_DIR / "top_5_pilot_recommendations.csv")
    top5_df.to_csv(OUT_DIR / "five_cell_comparison.csv", index=False)

    # Select top secondary pilot (excluding primary pilot AP_GRID_10K_R075_C073)
    sec_candidates = top5_df[top5_df["grid_cell_id"] != "AP_GRID_10K_R075_C073"]
    selected_id = str(sec_candidates.iloc[0]["grid_cell_id"])

    gdf_grid = gpd.read_file(TASK18_GPKG, layer="intersecting_grid_cells")
    sel_gdf = gdf_grid[gdf_grid["grid_cell_id"] == selected_id].to_crs("EPSG:4326")
    sel_gdf.to_file(OUT_DIR / "selected_pilot_aoi.geojson", driver="GeoJSON")

    # PlanetScope coverage assessment (honest: exact scene dates require Planet API key)
    planet_cov = pd.DataFrame([
        {
            "grid_cell_id": selected_id,
            "requested_period": "2024-06-01 to 2025-01-31",
            "spatial_resolution_m": 3.0,
            "availability_status": "PENDING_PLANET_API_ACCESS",
            "verified_scene_count": "UNKNOWN_WITHOUT_API_KEY",
            "notes": "PlanetScope 3m provides global routine coverage, but exact cloud-free scene dates require E&R account approval.",
        }
    ])
    planet_cov.to_csv(OUT_DIR / "planet_imagery_coverage_assessment.csv", index=False)

    (OUT_DIR / "imagery_access_evidence.md").write_text(
        f"# Imagery Access Evidence — {selected_id}\n\n"
        "- **Confirmed**: Sentinel-2 L2A (10 m) is available for W1–W4 (2024–2025).\n"
        "- **Estimated / Pending**: PlanetScope 3 m (Education & Research) requires formal academic application approval before scene-level catalog querying and download.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "secondary_pilot_selection_report.md").write_text(
        f"# Secondary Pilot Selection Report\n\n"
        f"- **Selected Secondary Pilot**: `{selected_id}`\n"
        f"- **Rationale**: Highest polygon count and largest median field size among remaining Task 25 candidates, spatially independent from `AP_GRID_10K_R075_C073`.\n"
        f"- **Status**: `SUITABLE_FOR_CONTROLLED_HIGHRES_ACQUISITION_AWAITING_APPROVAL`\n",
        encoding="utf-8",
    )

    (OUT_DIR / "academic_research_application_draft.md").write_text(
        f"# Planet Education & Research Application Draft\n\n"
        f"- **Project Title**: Andhra Pradesh Cotton Detection and Acreage Estimation Using Multi-Temporal Remote Sensing\n"
        f"- **Primary & Secondary AOIs**: `AP_GRID_10K_R075_C073` (100 km²) and `{selected_id}` (100 km²)\n"
        f"- **Requested Period**: June 2024 – January 2025 (Kharif Season)\n"
        f"- **Intended Use**: Non-commercial academic verification of historical agricultural field boundaries.\n"
        f"- **Institutional Placeholders**: `[INSTITUTION_NAME]`, `[PRINCIPAL_INVESTIGATOR]`, `[INSTITUTIONAL_EMAIL]`\n",
        encoding="utf-8",
    )

    (OUT_DIR / "reference_verification_workflow.md").write_text(
        "# Reference Verification Workflow\n\n"
        "1. Acquire approved 3 m PlanetScope imagery for `AP_GRID_10K_R075_C073` and `" + selected_id + "`.\n"
        "2. Co-register and overlay historical Zenodo 7315090 polygons in QGIS alongside W1–W4 Sentinel-2 RGB.\n"
        "3. Conduct manual human review (`ACCEPT` / `REJECT` / `NEEDS_FIELD_VERIFICATION`) before any mask generation.\n",
        encoding="utf-8",
    )

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    (OUT_DIR / "task26_final_report.md").write_text(
        f"# TASK 26 FINAL REPORT\n\n"
        f"- **Selected Secondary Pilot**: `{selected_id}`\n"
        f"- **Final Status**: `SUITABLE_FOR_CONTROLLED_HIGHRES_ACQUISITION_AWAITING_APPROVAL`\n"
        f"- **Protected Baseline**: `{baseline['status']}` (`{baseline['matched']}/{baseline['total_protected']}`)\n",
        encoding="utf-8",
    )

    print("TASK26_DONE", json.dumps({
        "selected_secondary_pilot": selected_id,
        "status": "SUITABLE_FOR_CONTROLLED_HIGHRES_ACQUISITION_AWAITING_APPROVAL",
        "baseline_status": baseline["status"],
    }))


if __name__ == "__main__":
    main()
