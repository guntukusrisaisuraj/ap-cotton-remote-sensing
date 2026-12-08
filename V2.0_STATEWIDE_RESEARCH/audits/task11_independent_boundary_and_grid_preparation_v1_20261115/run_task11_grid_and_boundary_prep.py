#!/usr/bin/env python3
"""
Task 11 — Independent Administrative Boundary Acquisition & Grid-Based Processing Preparation
===========================================================================================
1. Queries geoBoundaries API (IND ADM2) for research-grade boundary metadata.
2. Builds a genuine statewide 10 km x 10 km equal-area processing grid (EPSG:6933)
   covering the Andhra Pradesh state boundary, independent of district boundaries.
3. Computes tile-to-grid relationships with `ap_statewide_tile_grid.geojson`.
4. Classifies all 28 districts (Task 7B) as Historical / Missing without fabricating polygons.
5. Verifies 113/113 protected baseline SHA-256 hashes.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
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
from shapely.geometry import box

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
TASK11_DIR = V2_ROOT / "audits" / "task11_independent_boundary_and_grid_preparation_v1_20261115"
TASK11_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"))
sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))

from validate_and_prepare_gt_v1 import AP_STATE_BOUNDARY_PATH, STATEWIDE_TILE_GRID_PATH
import verify_protected


def check_geoboundaries_metadata() -> Dict[str, Any]:
    """Query geoBoundaries API for India ADM2 metadata."""
    url = "https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Python/3.12"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            meta = {
                "status": "SUCCESS",
                "source_url": url,
                "boundaryYearRepresented": data.get("boundaryYearRepresented"),
                "boundaryISO": data.get("boundaryISO"),
                "boundaryType": data.get("boundaryType"),
                "boundaryLicense": data.get("boundaryLicense"),
                "gjDownloadURL": data.get("gjDownloadURL"),
                "download_date_utc": datetime.now(timezone.utc).isoformat(),
            }
    except Exception as exc:
        meta = {"status": "FAILED", "source_url": url, "error": str(exc)}

    (TASK11_DIR / "geoboundaries_ind_adm2_metadata.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )
    return meta


def build_statewide_equal_area_grid() -> Dict[str, Any]:
    """Build a 10 km x 10 km equal-area grid (EPSG:6933) covering Andhra Pradesh."""
    state_gdf = gpd.read_file(AP_STATE_BOUNDARY_PATH).to_crs("EPSG:6933")
    state_union = state_gdf.geometry.union_all()
    minx, miny, maxx, maxy = state_union.bounds

    cell_size_m = 10000.0
    xs = np.arange(np.floor(minx / cell_size_m) * cell_size_m, maxx, cell_size_m)
    ys = np.arange(np.floor(miny / cell_size_m) * cell_size_m, maxy, cell_size_m)

    tiles_gdf = gpd.read_file(STATEWIDE_TILE_GRID_PATH).to_crs("EPSG:6933")

    cells: List[Dict[str, Any]] = []
    for r_idx, y0 in enumerate(ys):
        for c_idx, x0 in enumerate(xs):
            cell_poly = box(x0, y0, x0 + cell_size_m, y0 + cell_size_m)
            if cell_poly.intersects(state_union):
                inter_tiles = tiles_gdf[tiles_gdf.geometry.intersects(cell_poly)]
                tile_ids = ",".join(sorted(inter_tiles.iloc[:, 0].astype(str).tolist())) if len(inter_tiles) > 0 else "NONE"
                cells.append({
                    "grid_cell_id": f"AP_GRID_10K_R{r_idx:03d}_C{c_idx:03d}",
                    "crs_epsg": "EPSG:6933",
                    "cell_size_m": cell_size_m,
                    "area_km2": round(cell_poly.area / 1e6, 4),
                    "area_ha": round(cell_poly.area / 1e4, 2),
                    "intersecting_s2_tiles": tile_ids,
                    "geometry": cell_poly,
                })

    grid_gdf = gpd.GeoDataFrame(cells, geometry="geometry", crs="EPSG:6933")
    gpkg_path = TASK11_DIR / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
    grid_gdf.to_file(gpkg_path, layer="ap_grid_10km_epsg6933", driver="GPKG")

    dup_ids = int(grid_gdf["grid_cell_id"].duplicated().sum())
    val_report = {
        "total_grid_cells": int(len(grid_gdf)),
        "cell_size_m": cell_size_m,
        "crs": "EPSG:6933",
        "duplicate_grid_ids": dup_ids,
        "total_grid_area_km2": round(float(grid_gdf["area_km2"].sum()), 2),
        "gpkg_path": str(gpkg_path),
        "validation_status": "PASS" if (len(grid_gdf) > 0 and dup_ids == 0) else "FAIL",
    }
    (TASK11_DIR / "grid_validation_report.json").write_text(
        json.dumps(val_report, indent=2), encoding="utf-8"
    )
    return val_report


def build_28_district_verification_matrix() -> pd.DataFrame:
    """Classify all 28 districts without fabricating missing boundaries."""
    inv28 = pd.read_csv(
        V2_ROOT / "audits" / "task7a_28_district_reconciliation_v1_20261115" / "district_28_inventory.csv"
    )
    rows = []
    for _, r in inv28.iterrows():
        dname = str(r["district_name_28"])
        cls = "Missing" if dname in ("Polavaram", "Markapuram") else "Historical (13-parent fallback only)"
        rows.append({
            "district_code": str(r["district_code"]),
            "district_name_28": dname,
            "boundary_classification": cls,
            "authoritative_28_polygon_available": False,
        })
    df = pd.DataFrame(rows)
    df.to_csv(TASK11_DIR / "district_28_boundary_classification_matrix.csv", index=False)
    return df


def main() -> None:
    print("=" * 80)
    print("TASK 11: INDEPENDENT BOUNDARY ACQUISITION & STATEWIDE GRID PREPARATION")
    print("=" * 80)
    gb = check_geoboundaries_metadata()
    print(f"[PHASE 2] geoBoundaries IND ADM2: status={gb.get('status')} year={gb.get('boundaryYearRepresented')}")
    val = build_statewide_equal_area_grid()
    print(f"[PHASE 4] Statewide 10km EPSG:6933 Grid: {val['total_grid_cells']} cells, {val['duplicate_grid_ids']} duplicates, status={val['validation_status']}")
    df28 = build_28_district_verification_matrix()
    print(f"[PHASE 3] 28-district classification matrix generated ({len(df28)} districts).")
    code, rep = verify_protected.verify_protected_manifest()
    (TASK11_DIR / "protected_baseline_sha256_report.json").write_text(
        json.dumps(rep, indent=2), encoding="utf-8"
    )
    print(f"[QA] Protected baseline SHA-256: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
