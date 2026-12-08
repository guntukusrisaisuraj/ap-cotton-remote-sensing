#!/usr/bin/env python3
"""
Task 12 — Pilot Grid-to-Raster Integration & Protected Baseline Verification
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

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
TASK11_GRID = V2_ROOT / "audits" / "task11_independent_boundary_and_grid_preparation_v1_20261115" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
TASK12_DIR = V2_ROOT / "audits" / "task12_grid_satellite_integration_v1_20261115"
TASK12_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"))
sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))
sys.path.insert(0, str(TASK12_DIR))

from validate_and_prepare_gt_v1 import KADAPA_V2_STACK_PATH, NELLORE_V2_STACK_PATH
import verify_protected
from grid_satellite_integrator import GridSatelliteIntegrator


def main() -> None:
    print("=" * 80)
    print("TASK 12: GRID-BASED SATELLITE PROCESSING INTEGRATION & PILOT VALIDATION")
    print("=" * 80)

    grid_gdf = gpd.read_file(TASK11_GRID, layer="ap_grid_10km_epsg6933")
    integrator = GridSatelliteIntegrator(expected_bands=74, grid_crs="EPSG:6933")
    dups = integrator.validate_unique_grid_ids(grid_gdf)
    print(f"[GRID] Loaded {len(grid_gdf)} cells (CRS={grid_gdf.crs}), duplicate_ids={len(dups)}")

    manifest_rows = []
    band_reports = {}

    for pilot_name, stack_path in [("KADAPA_T43PHS", KADAPA_V2_STACK_PATH), ("NELLORE_T44PKU", NELLORE_V2_STACK_PATH)]:
        with rasterio.open(stack_path) as src:
            r_poly_6933 = gpd.GeoSeries([box(*src.bounds)], crs=src.crs).to_crs("EPSG:6933").iloc[0]
            band_reports[pilot_name] = {
                "path": str(stack_path),
                "crs": str(src.crs),
                "width": src.width,
                "height": src.height,
                "band_count": src.count,
                "nodata": src.nodata,
                "dtype": str(src.dtypes[0]),
            }

        inter_cells = grid_gdf[grid_gdf.geometry.intersects(r_poly_6933)]
        print(f"[PILOT {pilot_name}] Intersects {len(inter_cells)} grid cell(s): {inter_cells['grid_cell_id'].tolist()}")

        for _, cell in inter_cells.iterrows():
            res = integrator.evaluate_cell_raster_intersection(
                grid_cell_id=str(cell["grid_cell_id"]),
                grid_geometry=cell.geometry,
                raster_path=stack_path,
            )
            row = asdict(res)
            row["pilot_name"] = pilot_name
            manifest_rows.append(row)

    pd.DataFrame(manifest_rows).to_csv(TASK12_DIR / "grid_to_raster_mapping_manifest.csv", index=False)
    (TASK12_DIR / "band_metadata_and_nodata_report.json").write_text(
        json.dumps(band_reports, indent=2), encoding="utf-8"
    )

    code, rep = verify_protected.verify_protected_manifest()
    (TASK12_DIR / "protected_baseline_sha256_report.json").write_text(
        json.dumps(rep, indent=2), encoding="utf-8"
    )
    print(f"[QA] Protected baseline SHA-256: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
