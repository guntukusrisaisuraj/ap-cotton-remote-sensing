"""Task 29: Primary Pilot Field-Boundary Reference Verification and Annotation Workflow.

AOI: AP_GRID_10K_R075_C073 ONLY.
NOTE: No human-review decisions are fabricated; all 15 polygons remain UNREVIEWED.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import zipfile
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

TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK22_GPKG = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task22_manual_qgis_review_support_v1_20261115" / "task22_editable_review.gpkg"
TASK23_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task23_automated_polygon_screening_v1_20261115"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R075_C073"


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
    matched = sum(1 for item in entries if (PROJECT_ROOT / item["path"]).exists() and sha256_file(PROJECT_ROOT / item["path"]) == item["sha256"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "status": "PASS" if matched == len(entries) else "FAIL",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    gdf = gpd.read_file(TASK22_GPKG, layer="reference_review")
    screen_df = pd.read_csv(TASK23_DIR / "automated_screening_results.csv")
    merged = gdf.merge(screen_df[["polygon_id", "quality_score", "screening_category"]], on="polygon_id")

    # 1. Review inventory & checklist
    inv_df = merged.drop(columns=["geometry"]).copy()
    inv_df["evidence_source"] = ""
    inv_df["evidence_date"] = ""
    inv_df["boundary_correction_status"] = "NONE"
    inv_df.to_csv(OUT_DIR / "task29_review_inventory.csv", index=False)

    checklist_df = pd.DataFrame({
        "polygon_id": inv_df["polygon_id"],
        "automated_screening_category": inv_df["screening_category"],
        "automated_quality_score": inv_df["quality_score"],
        "human_reviewer_decision": "UNREVIEWED",
        "reviewer_id": "",
        "review_date": "",
        "evidence_source": "",
        "confidence": "",
        "reason": "",
    })
    checklist_df.to_csv(OUT_DIR / "task29_manual_review_checklist.csv", index=False)

    # 2. Evidence schema
    schema = {
        "allowed_decisions": ["ACCEPTED", "REJECTED", "UNCERTAIN", "NEEDS_HIGH_RESOLUTION"],
        "required_fields": [
            "polygon_id", "human_reviewer_decision", "reviewer_id", "review_date",
            "evidence_source", "evidence_date", "confidence", "reason", "boundary_correction_status"
        ],
    }
    with (OUT_DIR / "task29_review_evidence_schema.json").open("w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2)

    # 3. GeoPackage with 5 separate layers
    gpkg_path = OUT_DIR / "task29_reference_review.gpkg"
    merged.to_file(gpkg_path, layer="source_polygons_preserved", driver="GPKG")
    empty_gdf = merged.iloc[0:0].copy()
    for layer_name in (
        "accepted_reference_polygons",
        "rejected_reference_polygons",
        "uncertain_polygons",
        "corrected_field_boundaries",
    ):
        empty_gdf.to_file(gpkg_path, layer=layer_name, driver="GPKG")

    # 4. QGIS .qgz project
    qgs_xml = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="AP_GRID_10K_R075_C073_Task29_Review" version="3.44.15">
  <title>AP_GRID_10K_R075_C073 Task 29 Manual Reference Verification</title>
  <projectCrs><spatialrefsys><authid>EPSG:6933</authid></spatialrefsys></projectCrs>
  <maplayers>
    <maplayer type="vector" geometry="Polygon">
      <layername>source_polygons_preserved</layername>
      <datasource>./task29_reference_review.gpkg|layername=source_polygons_preserved</datasource>
      <provider>ogr</provider>
    </maplayer>
    <maplayer type="vector" geometry="Polygon">
      <layername>accepted_reference_polygons</layername>
      <datasource>./task29_reference_review.gpkg|layername=accepted_reference_polygons</datasource>
      <provider>ogr</provider>
    </maplayer>
  </maplayers>
</qgis>
"""
    qgz_path = OUT_DIR / "task29_qgis_review_project.qgz"
    with zipfile.ZipFile(qgz_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("task29_qgis_review_project.qgs", qgs_xml)

    # 5. Quality & Mask Readiness Reports
    quality_report = {
        "grid_id": GRID_ID,
        "total_polygons": len(merged),
        "unique_polygon_ids": int(merged["polygon_id"].nunique()),
        "valid_geometries": int(merged.geometry.is_valid.sum()),
        "duplicate_geometries": int(merged.geometry.duplicated().sum()),
        "crs": str(merged.crs),
        "accepted_count": 0,
        "rejected_count": 0,
        "uncertain_count": 0,
        "unreviewed_count": len(merged),
    }
    with (OUT_DIR / "task29_reference_quality_report.json").open("w", encoding="utf-8") as f:
        json.dump(quality_report, f, indent=2)

    mask_readiness = {
        "grid_id": GRID_ID,
        "status": "BLOCKED_ZERO_ACCEPTED_REFERENCE_POLYGONS",
        "accepted_count": 0,
        "unreviewed_count": len(merged),
    }
    with (OUT_DIR / "task29_mask_readiness_report.json").open("w", encoding="utf-8") as f:
        json.dump(mask_readiness, f, indent=2)

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    (OUT_DIR / "task29_final_report.md").write_text(
        f"# TASK 29 FINAL REPORT — {GRID_ID}\n\n"
        f"- **Accepted**: `0` | **Rejected**: `0` | **Uncertain**: `0` | **Unreviewed**: `{len(merged)}`\n"
        f"- **Mask Readiness**: `{mask_readiness['status']}`\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK29_DONE", json.dumps({
        "accepted": 0,
        "rejected": 0,
        "uncertain": 0,
        "unreviewed": len(merged),
        "mask_readiness": mask_readiness["status"],
        "baseline_status": baseline["status"],
    }))


if __name__ == "__main__":
    main()
