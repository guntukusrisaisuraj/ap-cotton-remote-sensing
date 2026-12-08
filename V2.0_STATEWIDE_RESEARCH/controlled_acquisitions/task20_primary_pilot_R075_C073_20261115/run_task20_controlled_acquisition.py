"""Task 20: Approved Controlled Sentinel-2 Acquisition and 74-Band Pilot Generation.

AOI: AP_GRID_10K_R075_C073 ONLY.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import os
import sys

if sys.platform == "win32":
    os.environ.setdefault("PROJ_DATA", r"C:\Program Files\QGIS 3.44.15\share\proj")
    os.environ.setdefault("GDAL_DATA", r"C:\Program Files\QGIS 3.44.15\apps\gdal\share\gdal")
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin") if "Path" in dir() else None

import ee
import geopandas as gpd
import numpy as np
import rasterio
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from processing.features.multitemporal_feature_builder import (
    BANDS_10M,
    BANDS_20M,
    NODATA_FLOAT,
    ReflectanceScalingConfig,
    apply_explicit_reflectance_scaling,
    compute_temporal_phenology_features,
    compute_window_spectral_indices,
    verify_raster_alignment,
)

OUT_DIR = Path(__file__).resolve().parent
TASK19_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task19_primary_pilot_acquisition_planning_v1_20261115"
)
AOI_GEOJSON = TASK19_DIR / "primary_pilot_aoi.geojson"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R075_C073"
GEE_CRS = "EPSG:32645"
TARGET_CRS = "EPSG:6933"
PIXEL_SIZE_M = 10
SPECTRAL_BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
SCL_RETAIN_CLASSES = [4, 5]  # Vegetation, Not-vegetated / Bare soils

SEASONAL_WINDOWS = [
    ("W1_JUN_JUL", "2024-06-01", "2024-08-01"),
    ("W2_AUG_SEP", "2024-08-01", "2024-10-01"),
    ("W3_OCT_NOV", "2024-10-01", "2024-12-01"),
    ("W4_DEC_JAN", "2024-12-01", "2025-02-01"),
]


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
    mismatched = []
    missing = []
    for item in entries:
        p = PROJECT_ROOT / item["path"]
        if not p.exists():
            missing.append(item["path"])
            continue
        actual = sha256_file(p)
        if actual == item["sha256"]:
            matched += 1
        else:
            mismatched.append({"path": item["path"], "expected": item["sha256"], "actual": actual})
    return {
        "total_protected": len(entries),
        "matched": matched,
        "mismatched_count": len(mismatched),
        "missing_count": len(missing),
        "mismatched": mismatched,
        "missing": missing,
        "status": "PASS" if matched == len(entries) and not mismatched and not missing else "FAIL",
    }


def mask_s2_scl(image: ee.Image) -> ee.Image:
    scl = image.select("SCL")
    mask = scl.eq(4).Or(scl.eq(5))
    return image.select(SPECTRAL_BANDS).updateMask(mask)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ee.Initialize()

    # 1. Load exact AOI geometry
    aoi_gdf = gpd.read_file(AOI_GEOJSON)
    assert len(aoi_gdf) == 1, f"Expected 1 AOI feature, got {len(aoi_gdf)}"
    row = aoi_gdf.iloc[0]
    assert row["grid_cell_id"] == GRID_ID, f"Unexpected grid_cell_id: {row['grid_cell_id']}"

    aoi_4326 = aoi_gdf.to_crs("EPSG:4326")
    geom_json = json.loads(aoi_4326.to_json())["features"][0]["geometry"]
    ee_aoi = ee.Geometry(geom_json)

    aoi_6933 = aoi_gdf.to_crs(TARGET_CRS)
    minx, miny, maxx, maxy = aoi_6933.total_bounds
    width_px = int(round((maxx - minx) / PIXEL_SIZE_M))
    height_px = int(round((maxy - miny) / PIXEL_SIZE_M))

    gee_tasks_log: List[Dict[str, Any]] = []
    scene_inventory: List[Dict[str, Any]] = []
    cloud_reports: Dict[str, Any] = {}
    seasonal_tifs: Dict[str, Path] = {}

    for win_name, start_date, end_date in SEASONAL_WINDOWS:
        col = (
            ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
            .filterBounds(ee_aoi)
            .filterDate(start_date, end_date)
            .filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", 80))
        )
        scene_ids = col.aggregate_array("system:index").getInfo()
        scene_dates = col.aggregate_array("GENERATION_TIME").getInfo()
        cloud_pcts = col.aggregate_array("CLOUDY_PIXEL_PERCENTAGE").getInfo()

        for sid, cpct in zip(scene_ids, cloud_pcts):
            scene_inventory.append({
                "window": win_name,
                "scene_id": sid,
                "cloudy_pixel_percentage": cpct,
            })

        if len(scene_ids) == 0:
            raise RuntimeError(f"Insufficient valid coverage in {win_name}: 0 scenes found.")

        composite = (
            col.map(mask_s2_scl)
            .median()
            .clip(ee_aoi)
            .unmask(0)
            .toUint16()
        )

        # Submit GEE Export.image.toDrive task for auditability
        export_desc = f"task20_{GRID_ID}_{win_name}_10m"
        task = ee.batch.Export.image.toDrive(
            image=composite,
            description=export_desc,
            folder="ap_cotton_task20_R075_C073",
            fileNamePrefix=export_desc,
            region=ee_aoi,
            scale=PIXEL_SIZE_M,
            crs=GEE_CRS,
            maxPixels=1e9,
            fileFormat="GeoTIFF",
        )
        task.start()
        task_status = task.status()

        gee_tasks_log.append({
            "window": win_name,
            "aoi_id": GRID_ID,
            "date_range": f"{start_date} to {end_date}",
            "selected_scene_count": len(scene_ids),
            "output_bands": SPECTRAL_BANDS,
            "crs": TARGET_CRS,
            "pixel_size_m": PIXEL_SIZE_M,
            "expected_dimensions": [height_px, width_px],
            "gee_task_id": task_status.get("id"),
            "gee_state": task_status.get("state"),
            "description": export_desc,
        })

        # Download clipped GeoTIFF directly via getDownloadURL for immediate local 74-band processing
        raw_tif = OUT_DIR / f"{GRID_ID}_{win_name}_10m_utm45n.tif"
        out_tif = OUT_DIR / f"{GRID_ID}_{win_name}_10m.tif"
        if not out_tif.exists():
            url = composite.getDownloadURL({
                "name": export_desc,
                "region": ee_aoi,
                "scale": PIXEL_SIZE_M,
                "crs": GEE_CRS,
                "format": "GEO_TIFF",
            })
            resp = requests.get(url, timeout=180)
            resp.raise_for_status()
            with raw_tif.open("wb") as f:
                f.write(resp.content)
            # Reproject to exact EPSG:6933 10m grid (1000x1000)
            from rasterio.transform import from_bounds
            from rasterio.warp import Resampling, reproject
            dst_transform = from_bounds(minx, miny, maxx, maxy, width_px, height_px)
            with rasterio.open(raw_tif) as src:
                dst_profile = src.profile.copy()
                dst_profile.update(
                    crs=TARGET_CRS,
                    transform=dst_transform,
                    width=width_px,
                    height=height_px,
                    compress="lzw",
                )
                with rasterio.open(out_tif, "w", **dst_profile) as dst:
                    for b_idx in range(1, src.count + 1):
                        reproject(
                            source=rasterio.band(src, b_idx),
                            destination=rasterio.band(dst, b_idx),
                            src_transform=src.transform,
                            src_crs=src.crs,
                            dst_transform=dst_transform,
                            dst_crs=TARGET_CRS,
                            resampling=Resampling.nearest,
                        )
            raw_tif.unlink(missing_ok=True)

        # Compute valid pixel percentage from downloaded raster
        with rasterio.open(out_tif) as src:
            arr = src.read(1)
            valid_px = int(np.count_nonzero(arr > 0))
            total_px = int(arr.size)
            valid_pct = round(100.0 * valid_px / total_px, 2) if total_px > 0 else 0.0
            cloud_reports[win_name] = {
                "scene_count": len(scene_ids),
                "total_pixels": total_px,
                "valid_pixels": valid_px,
                "valid_pixel_percentage": valid_pct,
                "shape": [src.height, src.width],
                "crs": str(src.crs),
            }
        seasonal_tifs[win_name] = out_tif

    # 2. Build 74-band feature stack using validated V2 feature builder functions
    stack_path = OUT_DIR / f"{GRID_ID}_74band_feature_stack.tif"
    scaling_cfg = ReflectanceScalingConfig(
        source_reflectance_scale=10000.0,
        scale_factor=0.0001,
        output_reflectance_scale=1.0,
        input_is_unscaled_dn=True,
    )
    alignment = verify_raster_alignment(list(seasonal_tifs.values()))

    all_bands_data: List[np.ndarray] = []
    all_band_names: List[str] = []
    window_indices: Dict[str, Dict[str, np.ndarray]] = {}
    window_bands: Dict[str, Dict[str, np.ndarray]] = {}

    ref_profile = None
    for win_name, _, _ in SEASONAL_WINDOWS:
        tif_path = seasonal_tifs[win_name]
        with rasterio.open(tif_path) as src:
            if ref_profile is None:
                ref_profile = src.profile.copy()
            raw_dn = src.read().astype(np.float32)  # shape: (10, H, W)
        band_dict: Dict[str, np.ndarray] = {}
        for i, bname in enumerate(SPECTRAL_BANDS):
            scaled = apply_explicit_reflectance_scaling(
                raw_dn[i], scaling_cfg=scaling_cfg
            )
            band_dict[bname] = scaled
            all_bands_data.append(scaled)
            all_band_names.append(f"{win_name}_{bname}")
        window_bands[win_name] = band_dict

        indices_dict = compute_window_spectral_indices(band_dict, nodata=NODATA_FLOAT)
        window_indices[win_name] = indices_dict
        for idx_name in ("NDVI", "EVI", "NDRE", "NDWI", "SAVI"):
            all_bands_data.append(indices_dict[idx_name])
            all_band_names.append(f"{win_name}_{idx_name}")

    temporal_dict, temporal_names = compute_temporal_phenology_features(
        window_indices=window_indices,
        window_bands=window_bands,
        nodata=NODATA_FLOAT,
    )
    for tname in temporal_names:
        all_bands_data.append(temporal_dict[tname].astype(np.float32))
        all_band_names.append(tname)

    stack_arr = np.stack(all_bands_data, axis=0).astype(np.float32)
    ref_profile.update(
        count=stack_arr.shape[0],
        dtype="float32",
        nodata=NODATA_FLOAT,
        compress="lzw",
    )
    with rasterio.open(stack_path, "w", **ref_profile) as dst:
        dst.write(stack_arr)
        for idx, bname in enumerate(all_band_names, start=1):
            dst.set_band_description(idx, bname)

    # 3. QA Verification (14 checks)
    with rasterio.open(stack_path) as src:
        band_count = src.count
        band_names = list(src.descriptions)
        stack_crs = str(src.crs)
        stack_res = src.res
        stack_nodata = src.nodata
        stack_shape = [src.height, src.width]
        stack_dtype = src.dtypes[0]
        empty_bands = []
        for idx in range(1, band_count + 1):
            b = src.read(idx)
            if np.all(b == NODATA_FLOAT):
                empty_bands.append(band_names[idx - 1] or f"band_{idx}")

    qa_report = {
        "grid_id": GRID_ID,
        "seasonal_outputs_present": len(seasonal_tifs) == 4,
        "band_count": band_count,
        "band_count_ok": band_count == 74,
        "band_names": band_names,
        "crs": stack_crs,
        "crs_ok": stack_crs == TARGET_CRS,
        "resolution_m": list(stack_res),
        "resolution_ok": list(stack_res) == [10.0, 10.0],
        "nodata": stack_nodata,
        "nodata_ok": stack_nodata == NODATA_FLOAT,
        "dtype": stack_dtype,
        "shape": stack_shape,
        "empty_bands": empty_bands,
        "empty_bands_ok": len(empty_bands) == 0,
        "cloud_and_valid_pixels": cloud_reports,
    }

    # 4. Protected Baseline SHA-256 verification
    baseline_check = verify_protected_baseline()

    # 5. Save all metadata & reports
    with (OUT_DIR / "gee_task_execution_log.json").open("w", encoding="utf-8") as f:
        json.dump(gee_tasks_log, f, indent=2)
    with (OUT_DIR / "source_scene_inventory.json").open("w", encoding="utf-8") as f:
        json.dump(scene_inventory, f, indent=2)
    with (OUT_DIR / "cloud_and_valid_pixel_report.json").open("w", encoding="utf-8") as f:
        json.dump(cloud_reports, f, indent=2)
    with (OUT_DIR / "task20_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa_report, f, indent=2)
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline_check, f, indent=2)

    # Checksums of Task 20 outputs
    checksums = {}
    for p in sorted(OUT_DIR.iterdir()):
        if p.is_file() and p.name != "task20_sha256_checksums.json":
            checksums[p.name] = {
                "size_bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            }
    with (OUT_DIR / "task20_sha256_checksums.json").open("w", encoding="utf-8") as f:
        json.dump(checksums, f, indent=2)

    print("TASK20_DONE", json.dumps({
        "band_count": band_count,
        "shape": stack_shape,
        "baseline_status": baseline_check["status"],
        "baseline_matched": f"{baseline_check['matched']}/{baseline_check['total_protected']}",
        "empty_bands": len(empty_bands),
    }))


if __name__ == "__main__":
    main()
