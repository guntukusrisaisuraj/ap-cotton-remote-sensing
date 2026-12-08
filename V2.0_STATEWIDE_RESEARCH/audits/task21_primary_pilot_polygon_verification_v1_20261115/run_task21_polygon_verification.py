"""Task 21: Primary Pilot Reference Polygon Alignment and Manual Verification.

AOI: AP_GRID_10K_R075_C073 ONLY.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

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
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from shapely.geometry import box

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
VIS_DIR = OUT_DIR / "seasonal_visualization_layers"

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
TASK20_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "controlled_acquisitions"
    / "task20_primary_pilot_R075_C073_20261115"
)

GRID_ID = "AP_GRID_10K_R075_C073"
TARGET_CRS = "EPSG:6933"
STACK_PATH = TASK20_DIR / f"{GRID_ID}_74band_feature_stack.tif"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

SEASONAL_WINDOWS = ["W1_JUN_JUL", "W2_AUG_SEP", "W3_OCT_NOV", "W4_DEC_JAN"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_task20_integrity() -> Dict[str, Any]:
    checksums_path = TASK20_DIR / "task20_sha256_checksums.json"
    gee_log_path = TASK20_DIR / "gee_task_execution_log.json"
    with checksums_path.open("r", encoding="utf-8") as f:
        checksums = json.load(f)
    with gee_log_path.open("r", encoding="utf-8") as f:
        gee_log = json.load(f)

    seasonal_ok = all((TASK20_DIR / f"{GRID_ID}_{w}_10m.tif").exists() for w in SEASONAL_WINDOWS)
    stack_ok = STACK_PATH.exists()

    with rasterio.open(STACK_PATH) as src:
        dims_ok = (src.height == 1000 and src.width == 1000)
        bands_ok = (src.count == 74)
        crs_ok = (str(src.crs) == TARGET_CRS)
        nodata_ok = (src.nodata == -9999.0)
        dtype_ok = (src.dtypes[0] == "float32")
        stack_bounds = list(src.bounds)

    sha_mismatches = []
    for fname, meta in checksums.items():
        p = TASK20_DIR / fname
        if not p.exists() or sha256_file(p) != meta["sha256"]:
            sha_mismatches.append(fname)

    gee_ids = {item["window"]: item.get("gee_task_id") for item in gee_log}
    all_gee_present = all(bool(gee_ids.get(w)) for w in SEASONAL_WINDOWS)

    passed = all([
        seasonal_ok, stack_ok, dims_ok, bands_ok, crs_ok,
        nodata_ok, dtype_ok, len(sha_mismatches) == 0, all_gee_present
    ])
    return {
        "status": "PASS" if passed else "FAIL",
        "grid_id": GRID_ID,
        "seasonal_outputs_present": seasonal_ok,
        "stack_exists": stack_ok,
        "dimensions_1000x1000": dims_ok,
        "band_count_74": bands_ok,
        "crs_epsg6933": crs_ok,
        "nodata_minus9999": nodata_ok,
        "dtype_float32": dtype_ok,
        "sha256_mismatches": sha_mismatches,
        "gee_task_ids": gee_ids,
        "stack_bounds_epsg6933": stack_bounds,
    }


def verify_protected_baseline() -> Dict[str, Any]:
    with BASELINE_REPORT.open("r", encoding="utf-8") as f:
        ref = json.load(f)
    entries = ref.get("files", [])
    matched = 0
    mismatched = []
    missing = []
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


def write_qgs_project(qgs_path: Path) -> None:
    qgs_xml = f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="AP_GRID_10K_R075_C073_Reference_Review" version="3.44.15">
  <title>AP_GRID_10K_R075_C073 Manual Reference Polygon Review</title>
  <projectCrs>
    <spatialrefsys>
      <authid>EPSG:6933</authid>
    </spatialrefsys>
  </projectCrs>
  <maplayers>
    <maplayer type="vector" geometry="Polygon">
      <layername>primary_pilot_reference_review</layername>
      <datasource>./primary_pilot_reference_review.gpkg|layername=reference_review</datasource>
      <provider>ogr</provider>
    </maplayer>
    <maplayer type="vector" geometry="Polygon">
      <layername>primary_pilot_overlay</layername>
      <datasource>./primary_pilot_overlay.gpkg|layername=original_15_polygons</datasource>
      <provider>ogr</provider>
    </maplayer>
    <maplayer type="raster">
      <layername>W3_OCT_NOV_RGB</layername>
      <datasource>./seasonal_visualization_layers/W3_OCT_NOV_RGB.tif</datasource>
      <provider>gdal</provider>
    </maplayer>
    <maplayer type="raster">
      <layername>W4_DEC_JAN_RGB</layername>
      <datasource>./seasonal_visualization_layers/W4_DEC_JAN_RGB.tif</datasource>
      <provider>gdal</provider>
    </maplayer>
    <maplayer type="raster">
      <layername>74band_feature_stack</layername>
      <datasource>../../controlled_acquisitions/task20_primary_pilot_R075_C073_20261115/AP_GRID_10K_R075_C073_74band_feature_stack.tif</datasource>
      <provider>gdal</provider>
    </maplayer>
  </maplayers>
</qgis>
"""
    qgs_path.write_text(qgs_xml, encoding="utf-8")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    VIS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Verify Task 20 integrity
    integrity = verify_task20_integrity()
    with (OUT_DIR / "task20_input_integrity_report.json").open("w", encoding="utf-8") as f:
        json.dump(integrity, f, indent=2)
    if integrity["status"] != "PASS":
        raise RuntimeError(f"Task 20 integrity check failed: {integrity}")

    # 2. Load the 15 original reference polygons for AP_GRID_10K_R075_C073
    gdf_grid = gpd.read_file(TASK18_GPKG, layer="intersecting_grid_cells")
    grid_geom = gdf_grid[gdf_grid["grid_cell_id"] == GRID_ID].to_crs(TARGET_CRS).geometry.iloc[0]
    gdf_all = gpd.read_file(TASK18_GPKG, layer="ap_549_polygons").to_crs(TARGET_CRS)
    gdf_15 = gdf_all[gdf_all.geometry.intersects(grid_geom)].copy()
    assert len(gdf_15) == 15, f"Expected 15 polygons for {GRID_ID}, got {len(gdf_15)}"
    gdf_15 = gdf_15.reset_index(drop=True)

    with rasterio.open(STACK_PATH) as src:
        r_bounds = box(*src.bounds)
        r_transform = src.transform
        r_shape = (src.height, src.width)
        band_names = list(src.descriptions)
        stack_data = src.read()

    # 3. Spatial alignment & geometry QA
    alignment_rows = []
    geom_qa = {
        "total_polygons": len(gdf_15),
        "valid_geometries": 0,
        "invalid_geometries": 0,
        "duplicate_geometries": int(gdf_15.geometry.duplicated().sum()),
        "very_small_polygons_lt_0_1ha": 0,
        "polygons_lt_10_pixels": 0,
    }

    for idx, row in gdf_15.iterrows():
        geom = row.geometry
        is_valid = bool(geom.is_valid)
        if is_valid:
            geom_qa["valid_geometries"] += 1
        else:
            geom_qa["invalid_geometries"] += 1

        area_ha = float(geom.area / 10000.0)
        perim_m = float(geom.length)
        inter_area_ha = float(geom.intersection(r_bounds).area / 10000.0)
        pct_inside = round(100.0 * inter_area_ha / area_ha, 2) if area_ha > 0 else 0.0
        dist_edge_m = float(r_bounds.exterior.distance(geom))

        mask = geometry_mask([geom], out_shape=r_shape, transform=r_transform, invert=True, all_touched=True)
        px_count = int(np.count_nonzero(mask))

        if area_ha < 0.10:
            geom_qa["very_small_polygons_lt_0_1ha"] += 1
        if px_count < 10:
            geom_qa["polygons_lt_10_pixels"] += 1

        poly_id = str(row.get("polygon_id", f"POLY_{idx+1:02d}"))
        alignment_rows.append({
            "polygon_id": poly_id,
            "grid_cell_id": GRID_ID,
            "area_ha": round(area_ha, 4),
            "perimeter_m": round(perim_m, 2),
            "raster_intersection_area_ha": round(inter_area_ha, 4),
            "pct_inside_raster": pct_inside,
            "intersecting_10m_pixels": px_count,
            "is_valid": is_valid,
            "boundary_truncated": pct_inside < 99.9,
            "distance_to_raster_edge_m": round(dist_edge_m, 2),
            "spatial_alignment_status": "SPATIALLY_ALIGNED" if (is_valid and pct_inside >= 99.9) else "ALIGNMENT_ISSUE",
            "suitable_for_10m_rasterization": px_count >= 10,
        })

    align_df = pd.DataFrame(alignment_rows)
    align_df.to_csv(OUT_DIR / "primary_15_polygon_spatial_alignment.csv", index=False)

    with (OUT_DIR / "polygon_geometry_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(geom_qa, f, indent=2)

    overlap_report = {
        "grid_id": GRID_ID,
        "total_polygons": len(align_df),
        "spatially_aligned_count": int((align_df["spatial_alignment_status"] == "SPATIALLY_ALIGNED").sum()),
        "suitable_for_10m_rasterization_count": int(align_df["suitable_for_10m_rasterization"].sum()),
        "min_pixels": int(align_df["intersecting_10m_pixels"].min()),
        "max_pixels": int(align_df["intersecting_10m_pixels"].max()),
        "mean_pixels": round(float(align_df["intersecting_10m_pixels"].mean()), 2),
    }
    with (OUT_DIR / "polygon_raster_overlap_report.json").open("w", encoding="utf-8") as f:
        json.dump(overlap_report, f, indent=2)

    # 4. Temporal consistency assessment (preliminary machine metrics only)
    temp_rows = []
    for idx, row in gdf_15.iterrows():
        poly_id = alignment_rows[idx]["polygon_id"]
        mask = geometry_mask([row.geometry], out_shape=r_shape, transform=r_transform, invert=True, all_touched=True)
        rec: Dict[str, Any] = {
            "polygon_id": poly_id,
            "preliminary_machine_status": "NEEDS_HIGH_RESOLUTION" if alignment_rows[idx]["intersecting_10m_pixels"] < 10 else "UNREVIEWED",
        }
        for w in SEASONAL_WINDOWS:
            ndvi_idx = band_names.index(f"{w}_NDVI")
            vals = stack_data[ndvi_idx][mask]
            valid_vals = vals[vals != -9999.0]
            rec[f"{w}_mean_ndvi"] = round(float(np.mean(valid_vals)), 4) if valid_vals.size > 0 else -9999.0
        temp_rows.append(rec)
    pd.DataFrame(temp_rows).to_csv(OUT_DIR / "polygon_temporal_consistency_assessment.csv", index=False)

    # 5. Seasonal visualization layers (RGB & NDVI)
    for w in SEASONAL_WINDOWS:
        b4 = stack_data[band_names.index(f"{w}_B4")]
        b3 = stack_data[band_names.index(f"{w}_B3")]
        b2 = stack_data[band_names.index(f"{w}_B2")]
        ndvi = stack_data[band_names.index(f"{w}_NDVI")]

        rgb_path = VIS_DIR / f"{w}_RGB.tif"
        with rasterio.open(
            rgb_path, "w", driver="GTiff", height=r_shape[0], width=r_shape[1],
            count=3, dtype="float32", crs=TARGET_CRS, transform=r_transform, nodata=-9999.0, compress="lzw"
        ) as dst:
            dst.write(np.stack([b4, b3, b2], axis=0))

        ndvi_path = VIS_DIR / f"{w}_NDVI.tif"
        with rasterio.open(
            ndvi_path, "w", driver="GTiff", height=r_shape[0], width=r_shape[1],
            count=1, dtype="float32", crs=TARGET_CRS, transform=r_transform, nodata=-9999.0, compress="lzw"
        ) as dst:
            dst.write(ndvi[np.newaxis, :, :])

    # 6. Overlay map PNG
    b4 = stack_data[band_names.index("W3_OCT_NOV_B4")]
    b3 = stack_data[band_names.index("W3_OCT_NOV_B3")]
    b2 = stack_data[band_names.index("W3_OCT_NOV_B2")]
    rgb = np.stack([b4, b3, b2], axis=-1)
    rgb = np.where(rgb == -9999.0, 0.0, rgb)
    rgb_vis = np.clip(rgb / 0.30, 0.0, 1.0)

    fig, ax = plt.subplots(figsize=(8, 8), dpi=150)
    extent = [r_bounds.bounds[0], r_bounds.bounds[2], r_bounds.bounds[1], r_bounds.bounds[3]]
    ax.imshow(rgb_vis, extent=extent, origin="upper")
    gdf_15.boundary.plot(ax=ax, color="yellow", linewidth=1.2)
    ax.set_title(f"{GRID_ID}: 15 Reference Polygons over W3_OCT_NOV Sentinel-2 RGB")
    ax.set_xlabel("Easting (m, EPSG:6933)")
    ax.set_ylabel("Northing (m, EPSG:6933)")
    plt.tight_layout()
    plt.savefig(OUT_DIR / "polygon_overlay_map.png", dpi=150)
    plt.close(fig)

    # 7. GeoPackages, CSV review template, and QGIS project
    gdf_15.to_file(OUT_DIR / "primary_pilot_overlay.gpkg", layer="original_15_polygons", driver="GPKG")

    review_gdf = gdf_15[["geometry"]].copy()
    review_gdf["polygon_id"] = [r["polygon_id"] for r in alignment_rows]
    review_gdf["source_polygon_id"] = [r["polygon_id"] for r in alignment_rows]
    review_gdf["pilot_grid_id"] = GRID_ID
    review_gdf["original_area_ha"] = [r["area_ha"] for r in alignment_rows]
    review_gdf["current_boundary_status"] = "UNREVIEWED"
    review_gdf["spatial_alignment_status"] = [r["spatial_alignment_status"] for r in alignment_rows]
    review_gdf["temporal_consistency"] = "UNREVIEWED"
    review_gdf["reviewer_decision"] = "UNREVIEWED"
    review_gdf["confidence"] = ""
    review_gdf["review_notes"] = ""
    review_gdf["review_date"] = ""
    review_gdf["reviewer_id"] = ""
    review_gdf["source_image_date"] = "2024-06-01_to_2025-01-31"

    review_gdf.to_file(OUT_DIR / "primary_pilot_reference_review.gpkg", layer="reference_review", driver="GPKG")
    review_gdf.drop(columns=["geometry"]).to_csv(OUT_DIR / "primary_pilot_review_template.csv", index=False)
    write_qgs_project(OUT_DIR / "primary_pilot_reference_review.qgs")

    # 8. Mask-generation readiness
    mask_readiness = {
        "grid_id": GRID_ID,
        "status": "BLOCKED_ZERO_ACCEPTED_REFERENCE_POLYGONS",
        "manually_accepted_count": 0,
        "manually_rejected_count": 0,
        "unreviewed_count": len(review_gdf),
        "suitable_for_10m_rasterization_count": overlap_report["suitable_for_10m_rasterization_count"],
        "requires_human_review": True,
    }
    with (OUT_DIR / "mask_generation_readiness.json").open("w", encoding="utf-8") as f:
        json.dump(mask_readiness, f, indent=2)

    # 9. QA & Protected Baseline
    baseline_check = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline_check, f, indent=2)

    qa_report = {
        "task20_integrity": integrity["status"],
        "polygons_inspected": len(gdf_15),
        "spatially_aligned": overlap_report["spatially_aligned_count"],
        "manually_accepted": 0,
        "mask_readiness_status": mask_readiness["status"],
        "qgis_project_created": (OUT_DIR / "primary_pilot_reference_review.qgs").exists(),
        "protected_baseline_status": baseline_check["status"],
    }
    with (OUT_DIR / "task21_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa_report, f, indent=2)

    # 10. Final Report MD
    report_md = f"""# TASK 21 FINAL REPORT — {GRID_ID}

- **Task 20 Input Integrity**: `{integrity['status']}`
- **Original Polygons Inspected**: `{len(gdf_15)}`
- **Spatially Aligned**: `{overlap_report['spatially_aligned_count']}`
- **Suitable for 10 m Rasterization (>=10 px)**: `{overlap_report['suitable_for_10m_rasterization_count']}`
- **Manually Accepted**: `0`
- **Unreviewed**: `{len(review_gdf)}`
- **Mask-Generation Readiness**: `{mask_readiness['status']}`
- **Protected Baseline SHA-256**: `{baseline_check['status']}` (`{baseline_check['matched']}/{baseline_check['total_protected']}`)
"""
    (OUT_DIR / "TASK21_FINAL_REPORT.md").write_text(report_md, encoding="utf-8")
    print("TASK21_DONE", json.dumps(qa_report))


if __name__ == "__main__":
    main()
