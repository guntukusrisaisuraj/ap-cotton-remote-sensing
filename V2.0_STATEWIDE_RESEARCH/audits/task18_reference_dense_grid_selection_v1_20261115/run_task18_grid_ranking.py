#!/usr/bin/env python3
"""
Task 18 — AP Reference-Dense Grid Selection & Alternative Pilot Feasibility
===========================================================================
Ranks the 109 EPSG:6933 10 km x 10 km grid cells intersecting the 549 AP polygons
from Zenodo 7315090, selects Top 10, Top 3, and 1 Primary Alternative Pilot cell.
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
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
TASK11_GRID = V2_ROOT / "audits" / "task11_independent_boundary_and_grid_preparation_v1_20261115" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
AP_549_GPKG = V2_ROOT / "datasets" / "ap_reference_candidates" / "ap_549_reference_qc_epsg6933.gpkg"
TASK18_DIR = V2_ROOT / "audits" / "task18_reference_dense_grid_selection_v1_20261115"
TASK18_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))
import verify_protected


def main() -> None:
    print("=" * 80)
    print("TASK 18: AP REFERENCE-DENSE GRID SELECTION & ALTERNATIVE PILOT FEASIBILITY")
    print("=" * 80)

    grid_gdf = gpd.read_file(TASK11_GRID, layer="ap_grid_10km_epsg6933")
    ap_gdf = gpd.read_file(AP_549_GPKG, layer="ap_549_qc_6933")

    rows: List[Dict[str, Any]] = []
    inter_cell_ids = []

    for _, cell in grid_gdf.iterrows():
        c_geom = cell.geometry
        inter = ap_gdf[ap_gdf.geometry.intersects(c_geom)]
        if len(inter) == 0:
            continue

        inter_cell_ids.append(cell["grid_cell_id"])
        contained = int(inter.geometry.within(c_geom).sum())
        partial = int(len(inter) - contained)
        areas_ha = inter["area_ha"].astype(float)
        total_ha = float(areas_ha.sum())
        cov_pct = round(100.0 * total_ha / 10000.0, 4)
        density = round(len(inter) / 100.0, 4)

        rows.append({
            "grid_cell_id": str(cell["grid_cell_id"]),
            "intersecting_s2_tiles": str(cell["intersecting_s2_tiles"]),
            "intersecting_polygon_count": int(len(inter)),
            "completely_contained_count": contained,
            "partial_intersecting_count": partial,
            "total_ref_area_ha": round(total_ha, 4),
            "median_area_ha": round(float(areas_ha.median()), 4),
            "mean_area_ha": round(float(areas_ha.mean()), 4),
            "max_area_ha": round(float(areas_ha.max()), 4),
            "cell_coverage_pct": cov_pct,
            "polygon_density_per_km2": density,
        })

    rank_df = pd.DataFrame(rows).sort_values(
        by=["intersecting_polygon_count", "completely_contained_count", "total_ref_area_ha"],
        ascending=[False, False, False],
    ).reset_index(drop=True)
    rank_df["rank"] = rank_df.index + 1

    rank_df.to_csv(TASK18_DIR / "grid_reference_density_all_109_cells.csv", index=False)
    top10 = rank_df.head(10)
    top10.to_csv(TASK18_DIR / "top_10_candidate_grid_cells.csv", index=False)

    top3 = rank_df.head(3).to_dict(orient="records")
    primary = top3[0]

    # Save GeoPackage
    gpkg_out = TASK18_DIR / "ap_549_grid_intersection.gpkg"
    grid_gdf[grid_gdf["grid_cell_id"].isin(inter_cell_ids)].to_file(gpkg_out, layer="intersecting_grid_cells", driver="GPKG")
    ap_gdf.to_file(gpkg_out, layer="ap_549_polygons", driver="GPKG")

    # Primary pilot configuration
    p_cell = grid_gdf[grid_gdf["grid_cell_id"] == primary["grid_cell_id"]].iloc[0]
    minx, miny, maxx, maxy = p_cell.geometry.bounds
    pilot_cfg = {
        "primary_pilot_grid_id": primary["grid_cell_id"],
        "crs": "EPSG:6933",
        "bounds_epsg6933": [minx, miny, maxx, maxy],
        "intersecting_s2_tiles": primary["intersecting_s2_tiles"],
        "reference_polygon_count": primary["intersecting_polygon_count"],
        "completely_contained_count": primary["completely_contained_count"],
        "expected_feature_stack": "74-band Sentinel-2 L2A (W1-W4, 10m)",
        "patch_size_px": 256,
        "patch_overlap_px": 32,
        "status": "READY_FOR_CONTROLLED_DATA_ACQUISITION_AWAITING_APPROVAL",
    }
    (TASK18_DIR / "primary_pilot_configuration.json").write_text(json.dumps(pilot_cfg, indent=2), encoding="utf-8")

    print(f"[RANK] Intersecting cells: {len(rank_df)}")
    print(f"[TOP 1] Primary Pilot: {primary['grid_cell_id']} (polygons={primary['intersecting_polygon_count']}, contained={primary['completely_contained_count']}, area_ha={primary['total_ref_area_ha']}, tiles={primary['intersecting_s2_tiles']})")

    code, rep = verify_protected.verify_protected_manifest()
    (TASK18_DIR / "protected_baseline_sha256_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"[SHA256] Protected baseline: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
