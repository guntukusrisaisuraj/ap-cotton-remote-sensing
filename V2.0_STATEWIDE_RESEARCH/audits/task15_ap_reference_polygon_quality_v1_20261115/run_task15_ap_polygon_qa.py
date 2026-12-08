#!/usr/bin/env python3
"""
Task 15 — Andhra Pradesh Reference Polygon Quality Assessment & Pilot Overlap Analysis
====================================================================================
Assesses the 549 AP-intersecting polygons from Zenodo 7315090 (`india_10k_fields.shp`).
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import box

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
INDIA_SHP = V2_ROOT / "datasets" / "external_pretraining" / "india_10k_fields_zenodo_7315090" / "india_10k_fields.shp"
AP_CAND_DIR = V2_ROOT / "datasets" / "ap_reference_candidates"
TASK11_GRID = V2_ROOT / "audits" / "task11_independent_boundary_and_grid_preparation_v1_20261115" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
TASK15_DIR = V2_ROOT / "audits" / "task15_ap_reference_polygon_quality_v1_20261115"

AP_CAND_DIR.mkdir(parents=True, exist_ok=True)
TASK15_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"))
sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))

from validate_and_prepare_gt_v1 import AP_STATE_BOUNDARY_PATH, KADAPA_V2_STACK_PATH, NELLORE_V2_STACK_PATH
import verify_protected


def main() -> None:
    print("=" * 80)
    print("TASK 15: AP 549 REFERENCE POLYGON QUALITY & PILOT OVERLAP ASSESSMENT")
    print("=" * 80)

    gdf = gpd.read_file(INDIA_SHP)
    gdf_4326 = gdf.to_crs("EPSG:4326") if gdf.crs else gdf.set_crs("EPSG:4326")
    state_union = gpd.read_file(AP_STATE_BOUNDARY_PATH).to_crs("EPSG:4326").geometry.union_all()

    ap_gdf = gdf_4326[gdf_4326.geometry.intersects(state_union)].copy().reset_index(drop=True)
    ap_gdf["candidate_id"] = [f"AP_Z7315090_{i+1:04d}" for i in range(len(ap_gdf))]
    ap_gdf.to_file(AP_CAND_DIR / "ap_549_reference_originals.gpkg", layer="ap_549_originals", driver="GPKG")

    ap_6933 = ap_gdf.to_crs("EPSG:6933")
    areas_ha = ap_6933.geometry.area / 1e4
    perims_m = ap_6933.geometry.length
    compactness = (4.0 * math.pi * ap_6933.geometry.area) / (perims_m ** 2).replace(0, np.nan)

    ap_6933["area_ha"] = areas_ha.round(4)
    ap_6933["perimeter_m"] = perims_m.round(2)
    ap_6933["polsby_popper"] = compactness.round(4)
    ap_6933.to_file(AP_CAND_DIR / "ap_549_reference_qc_epsg6933.gpkg", layer="ap_549_qc_6933", driver="GPKG")

    dup_geoms = int(ap_6933.geometry.duplicated().sum())
    empty_geoms = int(ap_6933.geometry.is_empty.sum())
    valid_geoms = int(ap_6933.geometry.is_valid.sum())

    # Grid distribution
    grid_gdf = gpd.read_file(TASK11_GRID, layer="ap_grid_10km_epsg6933")
    inter_grid = grid_gdf[grid_gdf.geometry.intersects(ap_6933.geometry.union_all())]

    # Pilot overlaps
    with rasterio.open(KADAPA_V2_STACK_PATH) as ksrc:
        k_poly_6933 = gpd.GeoSeries([box(*ksrc.bounds)], crs=ksrc.crs).to_crs("EPSG:6933").iloc[0]
    with rasterio.open(NELLORE_V2_STACK_PATH) as nsrc:
        n_poly_6933 = gpd.GeoSeries([box(*nsrc.bounds)], crs=nsrc.crs).to_crs("EPSG:6933").iloc[0]

    k_overlap = int(ap_6933.geometry.intersects(k_poly_6933).sum())
    n_overlap = int(ap_6933.geometry.intersects(n_poly_6933).sum())

    # Manual review queue CSV
    review_df = pd.DataFrame({
        "candidate_id": ap_6933["candidate_id"],
        "source_polygon_id": ap_6933.index,
        "area_ha": ap_6933["area_ha"],
        "image_date": "UNKNOWN_SPOT_ARCHIVE_PRE_2022",
        "source_imagery": "Airbus SPOT (1.5m) / Zenodo 7315090",
        "boundary_visible": "PENDING_REVIEW",
        "geometry_match": "PENDING_REVIEW",
        "field_status": "UNVERIFIED_EXTERNAL_CANDIDATE",
        "reviewer_decision": "PENDING",
        "review_notes": "",
    })
    review_df.to_csv(TASK15_DIR / "manual_review_queue.csv", index=False)

    qa_summary = {
        "total_ap_polygons": int(len(ap_6933)),
        "valid_geometries": valid_geoms,
        "empty_geometries": empty_geoms,
        "duplicate_geometries": dup_geoms,
        "area_ha_min": round(float(areas_ha.min()), 4),
        "area_ha_median": round(float(areas_ha.median()), 4),
        "area_ha_mean": round(float(areas_ha.mean()), 4),
        "area_ha_max": round(float(areas_ha.max()), 4),
        "very_small_lt_0_04ha_count": int((areas_ha < 0.04).sum()),
        "large_gt_20ha_count": int((areas_ha > 20.0).sum()),
        "intersecting_10km_grid_cells": int(len(inter_grid)),
        "kadapa_t43phs_overlap_count": k_overlap,
        "nellore_t44pku_overlap_count": n_overlap,
        "temporal_compatibility": "POTENTIALLY_COMPATIBLE_REQUIRES_MANUAL_QGIS_CHECK (SPOT pre-2022 vs 2024-2025 S2)",
    }
    (TASK15_DIR / "ap_549_polygon_quality_report.json").write_text(json.dumps(qa_summary, indent=2), encoding="utf-8")
    print(f"[QA] AP Polygons: {qa_summary['total_ap_polygons']} valid={valid_geoms}, grid_cells={len(inter_grid)}, Kadapa_overlap={k_overlap}, Nellore_overlap={n_overlap}")

    code, rep = verify_protected.verify_protected_manifest()
    (TASK15_DIR / "protected_baseline_sha256_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"[SHA256] Protected baseline: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
