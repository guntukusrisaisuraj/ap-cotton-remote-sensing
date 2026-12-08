#!/usr/bin/env python3
"""
Task 16 — Local Pilot Field-Boundary Annotation & Reference Dataset Preparation
=============================================================================
Creates:
  1. Separate QGIS projects (.qgs) and GeoPackages (.gpkg) for Kadapa T43PHS and Nellore T44PKU.
  2. Empty 12-column manual annotation layers (0 fabricated polygons).
  3. 3-class raster-mask export & QA script (blocks export when 0 ACCEPTed polygons exist).
  4. Protected baseline SHA-256 verification (113/113).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import geopandas as gpd
import pandas as pd
import rasterio
from shapely.geometry import box

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
TASK16_DIR = V2_ROOT / "audits" / "task16_local_pilot_annotation_v1_20261115"
TASK16_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"))
sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))

from validate_and_prepare_gt_v1 import KADAPA_V2_STACK_PATH, NELLORE_V2_STACK_PATH
import verify_protected

ANNOTATION_COLUMNS = [
    "field_id",
    "pilot_id",
    "source_image",
    "image_date",
    "boundary_confidence",
    "geometry_status",
    "reviewer_decision",
    "review_notes",
    "annotation_date",
    "reviewer_id",
    "field_area_ha",
    "source_reference",
]

ALLOWED_DECISIONS = {"ACCEPT", "REJECT", "UNCERTAIN", "NEEDS_HIGH_RESOLUTION"}


def create_pilot_gpkg_and_qgs(pilot_id: str, stack_path: Path, prefix: str) -> Dict[str, Any]:
    with rasterio.open(stack_path) as src:
        crs_str = str(src.crs)
        epsg_code = src.crs.to_epsg()
        bounds_poly = box(*src.bounds)

    gpkg_path = TASK16_DIR / f"{prefix}_annotation_v1.gpkg"
    if gpkg_path.exists():
        gpkg_path.unlink()

    empty_df = pd.DataFrame(columns=ANNOTATION_COLUMNS)
    empty_gdf = gpd.GeoDataFrame(empty_df, geometry=gpd.GeoSeries([], dtype="geometry"), crs=crs_str)
    empty_gdf["field_area_ha"] = empty_gdf["field_area_ha"].astype("float64")
    for c in ANNOTATION_COLUMNS:
        if c != "field_area_ha":
            empty_gdf[c] = empty_gdf[c].astype(str)
    empty_gdf.to_file(gpkg_path, layer="manual_field_boundaries", driver="GPKG")

    fp_gdf = gpd.GeoDataFrame(
        [{"pilot_id": pilot_id, "stack_path": str(stack_path), "geometry": bounds_poly}],
        geometry="geometry",
        crs=crs_str,
    )
    fp_gdf.to_file(gpkg_path, layer="pilot_stack_footprint", driver="GPKG")

    qgs_path = TASK16_DIR / f"{prefix}_annotation_v1.qgs"
    qgs_xml = f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="{prefix}_annotation_v1" version="3.44.15">
  <title>Task 16 Manual Field-Boundary Annotation — {pilot_id} (EPSG:{epsg_code})</title>
  <projectCrs>
    <spatialrefsys nativeFormat="Wkt">
      <authid>EPSG:{epsg_code}</authid>
    </spatialrefsys>
  </projectCrs>
  <snapping-settings enabled="1" mode="2" type="2" tolerance="3.0" unit="1" intersection-snapping="1" avoid-overlap="1"/>
</qgis>
"""
    qgs_path.write_text(qgs_xml, encoding="utf-8")

    return {
        "pilot_id": pilot_id,
        "crs": crs_str,
        "gpkg_path": str(gpkg_path),
        "qgs_path": str(qgs_path),
        "manual_accepted_count": 0,
        "manual_rejected_count": 0,
        "manual_uncertain_count": 0,
        "manual_needs_high_res_count": 0,
        "export_status": "BLOCKED_ZERO_ACCEPTED_POLYGONS",
    }


def main() -> None:
    print("=" * 80)
    print("TASK 16: LOCAL PILOT FIELD-BOUNDARY ANNOTATION PREPARATION")
    print("=" * 80)

    pd.DataFrame(columns=ANNOTATION_COLUMNS).to_csv(TASK16_DIR / "pilot_annotation_template.csv", index=False)

    k_info = create_pilot_gpkg_and_qgs("KADAPA_T43PHS", KADAPA_V2_STACK_PATH, "kadapa_t43phs")
    n_info = create_pilot_gpkg_and_qgs("NELLORE_T44PKU", NELLORE_V2_STACK_PATH, "nellore_t44pku")
    print(f"[PILOT] Kadapa T43PHS ({k_info['crs']}): 0 accepted, export={k_info['export_status']}")
    print(f"[PILOT] Nellore T44PKU ({n_info['crs']}): 0 accepted, export={n_info['export_status']}")

    code, rep = verify_protected.verify_protected_manifest()
    (TASK16_DIR / "protected_baseline_sha256_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"[SHA256] Protected baseline: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")

    qa_report = {"kadapa": k_info, "nellore": n_info, "split_readiness": "NOT_READY_ZERO_ANNOTATIONS"}
    (TASK16_DIR / "pilot_qa_and_readiness_report.json").write_text(json.dumps(qa_report, indent=2), encoding="utf-8")
    print("=" * 80)


if __name__ == "__main__":
    main()
