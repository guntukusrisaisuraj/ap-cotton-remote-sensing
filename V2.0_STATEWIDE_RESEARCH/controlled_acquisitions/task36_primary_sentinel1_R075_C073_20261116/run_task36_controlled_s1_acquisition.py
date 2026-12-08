"""Task 36: Controlled Sentinel-1 Acquisition and Multi-Temporal SAR Feature Generation.

AOI: AP_GRID_10K_R075_C073 ONLY.
"""
from __future__ import annotations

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

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from processing.features.sentinel1_feature_builder import NODATA_FLOAT, compute_sar_features

OUT_DIR = Path(__file__).resolve().parent
TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK20_STACK = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task20_primary_pilot_R075_C073_20261115" / "AP_GRID_10K_R075_C073_74band_feature_stack.tif"
AOI_GEOJSON = TASK19_DIR / "primary_pilot_aoi.geojson"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R075_C073"
GEE_CRS = "EPSG:32645"
TARGET_CRS = "EPSG:6933"
PIXEL_SIZE_M = 10

WINDOWS = [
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
    matched = sum(1 for item in entries if (PROJECT_ROOT / item["path"]).exists() and sha256_file(PROJECT_ROOT / item["path"]) == item["sha256"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "status": "PASS" if matched == len(entries) else "FAIL",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ee.Initialize()

    aoi_gdf = gpd.read_file(AOI_GEOJSON)
    assert len(aoi_gdf) == 1 and aoi_gdf.iloc[0]["grid_cell_id"] == GRID_ID
    geom_json = json.loads(aoi_gdf.to_crs("EPSG:4326").to_json())["features"][0]["geometry"]
    ee_aoi = ee.Geometry(geom_json)

    with rasterio.open(TASK20_STACK) as s2_src:
        s2_bounds = s2_src.bounds
        s2_transform = s2_src.transform
        s2_height, s2_width = s2_src.height, s2_src.width
        s2_data = s2_src.read()
        s2_descriptions = list(s2_src.descriptions)

    manifest_rows, scene_rows, gee_log = [], [], []
    seasonal_tifs: Dict[str, Path] = {}

    for win_name, s_date, e_date in WINDOWS:
        col = (
            ee.ImageCollection("COPERNICUS/S1_GRD")
            .filterBounds(ee_aoi)
            .filterDate(s_date, e_date)
            .filter(ee.Filter.eq("instrumentMode", "IW"))
            .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
            .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
            .select(["VV", "VH"])
        )
        scene_ids = col.aggregate_array("system:index").getInfo()
        if not scene_ids:
            raise RuntimeError(f"No Sentinel-1 IW VV+VH scenes found for {win_name}")
        for sid in scene_ids:
            scene_rows.append({"aoi_id": GRID_ID, "window": win_name, "scene_id": sid})

        composite = col.median().clip(ee_aoi).unmask(NODATA_FLOAT).toFloat()
        export_desc = f"task36_{GRID_ID}_S1_{win_name}_VV_VH_10m"
        task = ee.batch.Export.image.toDrive(
            image=composite,
            description=export_desc,
            folder="ap_cotton_task36_S1_R075_C073",
            fileNamePrefix=export_desc,
            region=ee_aoi,
            scale=PIXEL_SIZE_M,
            crs=GEE_CRS,
            maxPixels=1e9,
            fileFormat="GeoTIFF",
        )
        task.start()
        t_stat = task.status()
        gee_log.append({
            "window": win_name,
            "scene_count": len(scene_ids),
            "gee_task_id": t_stat.get("id"),
            "gee_state": t_stat.get("state"),
        })

        raw_tif = OUT_DIR / f"{GRID_ID}_S1_{win_name}_utm45n.tif"
        out_tif = OUT_DIR / f"{GRID_ID}_S1_{win_name}_VV_VH_EPSG6933_10m.tif"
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
            raw_tif.write_bytes(resp.content)
            with rasterio.open(raw_tif) as src:
                dst_profile = src.profile.copy()
                dst_profile.update(
                    crs=TARGET_CRS,
                    transform=s2_transform,
                    width=s2_width,
                    height=s2_height,
                    nodata=NODATA_FLOAT,
                    compress="lzw",
                )
                with rasterio.open(out_tif, "w", **dst_profile) as dst:
                    for b_i in range(1, src.count + 1):
                        reproject(
                            source=rasterio.band(src, b_i),
                            destination=rasterio.band(dst, b_i),
                            src_transform=src.transform,
                            src_crs=src.crs,
                            dst_transform=s2_transform,
                            dst_crs=TARGET_CRS,
                            src_nodata=NODATA_FLOAT,
                            dst_nodata=NODATA_FLOAT,
                            resampling=Resampling.bilinear,
                        )
            raw_tif.unlink(missing_ok=True)

        with rasterio.open(out_tif) as src:
            vv = src.read(1)
            valid_px = int(np.count_nonzero(vv != NODATA_FLOAT))
            valid_pct = round(100.0 * valid_px / vv.size, 2)
        manifest_rows.append({
            "aoi_id": GRID_ID,
            "window": win_name,
            "scene_count": len(scene_ids),
            "valid_pixel_percentage": valid_pct,
            "file": out_tif.name,
        })
        seasonal_tifs[win_name] = out_tif

    pd.DataFrame(manifest_rows).to_csv(OUT_DIR / "sentinel1_acquisition_manifest.csv", index=False)
    pd.DataFrame(scene_rows).to_csv(OUT_DIR / "sentinel1_scene_inventory.csv", index=False)
    with (OUT_DIR / "gee_s1_export_log.json").open("w", encoding="utf-8") as f:
        json.dump(gee_log, f, indent=2)

    # Build 20-band SAR stack (4 features x 4 windows + 4 temporal change bands)
    sar_bands, sar_names = [], []
    vv_by_w, vh_by_w = {}, {}
    for win_name, _, _ in WINDOWS:
        with rasterio.open(seasonal_tifs[win_name]) as src:
            vv_db = src.read(1)
            vh_db = src.read(2)
        vv_by_w[win_name] = vv_db
        vh_by_w[win_name] = vh_db
        feats = compute_sar_features(vv_db, vh_db, nodata=NODATA_FLOAT)
        for fname, farr in feats.items():
            sar_bands.append(farr)
            sar_names.append(f"{win_name}_{fname}")

    for label, w_later, w_early, src_dict in [
        ("S1_W4_MINUS_W1_VV_DB", "W4_DEC_JAN", "W1_JUN_JUL", vv_by_w),
        ("S1_W4_MINUS_W1_VH_DB", "W4_DEC_JAN", "W1_JUN_JUL", vh_by_w),
        ("S1_W3_MINUS_W1_VV_DB", "W3_OCT_NOV", "W1_JUN_JUL", vv_by_w),
        ("S1_W3_MINUS_W1_VH_DB", "W3_OCT_NOV", "W1_JUN_JUL", vh_by_w),
    ]:
        a, b = src_dict[w_later], src_dict[w_early]
        diff = np.where((a != NODATA_FLOAT) & (b != NODATA_FLOAT), a - b, NODATA_FLOAT).astype(np.float32)
        sar_bands.append(diff)
        sar_names.append(label)

    sar_stack = np.stack(sar_bands, axis=0).astype(np.float32)
    sar_path = OUT_DIR / f"{GRID_ID}_S1_20band_SAR_stack_EPSG6933_10m.tif"
    with rasterio.open(
        sar_path, "w", driver="GTiff", height=s2_height, width=s2_width, count=sar_stack.shape[0],
        dtype="float32", crs=TARGET_CRS, transform=s2_transform, nodata=NODATA_FLOAT, compress="lzw"
    ) as dst:
        dst.write(sar_stack)
        for i, bn in enumerate(sar_names, start=1):
            dst.set_band_description(i, bn)

    # Fused 94-band S1+S2 stack
    fused_stack = np.concatenate([s2_data, sar_stack], axis=0).astype(np.float32)
    fused_names = s2_descriptions + sar_names
    fused_path = OUT_DIR / f"{GRID_ID}_S1_S2_94band_fused_stack_EPSG6933_10m.tif"
    with rasterio.open(
        fused_path, "w", driver="GTiff", height=s2_height, width=s2_width, count=fused_stack.shape[0],
        dtype="float32", crs=TARGET_CRS, transform=s2_transform, nodata=NODATA_FLOAT, compress="lzw"
    ) as dst:
        dst.write(fused_stack)
        for i, bn in enumerate(fused_names, start=1):
            dst.set_band_description(i, bn)

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "aoi_id": GRID_ID,
        "sar_band_count": int(sar_stack.shape[0]),
        "fused_band_count": int(fused_stack.shape[0]),
        "dimensions": [s2_height, s2_width],
        "crs": TARGET_CRS,
        "manifest": manifest_rows,
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "task36_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    checksums = {p.name: {"size_bytes": p.stat().st_size, "sha256": sha256_file(p)} for p in sorted(OUT_DIR.iterdir()) if p.is_file() and p.name != "task36_sha256_checksums.json"}
    with (OUT_DIR / "task36_sha256_checksums.json").open("w", encoding="utf-8") as f:
        json.dump(checksums, f, indent=2)

    (OUT_DIR / "task36_final_report.md").write_text(
        f"# TASK 36 FINAL REPORT — {GRID_ID}\n\n"
        f"- **SAR Stack**: `{sar_path.name}` (`20` bands, `1000×1000`, `EPSG:6933`)\n"
        f"- **Fused S1+S2 Stack**: `{fused_path.name}` (`94` bands, `1000×1000`, `EPSG:6933`)\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK36_DONE", json.dumps({"sar_bands": sar_stack.shape[0], "fused_bands": fused_stack.shape[0], "baseline_status": baseline["status"]}))


if __name__ == "__main__":
    main()
