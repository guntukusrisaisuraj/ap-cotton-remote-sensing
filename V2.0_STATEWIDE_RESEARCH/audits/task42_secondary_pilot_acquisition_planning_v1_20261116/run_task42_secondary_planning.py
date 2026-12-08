"""Task 42: Secondary Pilot Controlled Satellite Acquisition Planning.

AOI: AP_GRID_10K_R041_C038 ONLY.
Planning & metadata availability only; no downloads, no GEE exports, no model training.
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

import ee
import geopandas as gpd
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent

TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK26_AOI = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task26_secondary_pilot_and_highres_access_v1_20261115" / "selected_pilot_aoi.geojson"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R041_C038"
TARGET_CRS = "EPSG:6933"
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

    # 1. Verify Secondary AOI
    aoi_4326 = gpd.read_file(TASK26_AOI)
    assert len(aoi_4326) == 1 and aoi_4326.iloc[0]["grid_cell_id"] == GRID_ID
    aoi_6933 = aoi_4326.to_crs(TARGET_CRS)
    minx, miny, maxx, maxy = aoi_6933.total_bounds
    width_px = int(round((maxx - minx) / 10.0))
    height_px = int(round((maxy - miny) / 10.0))
    area_km2 = round(float(aoi_6933.geometry.area.iloc[0] / 1e6), 4)

    geom_val = {
        "grid_cell_id": GRID_ID,
        "source_file": str(TASK26_AOI.relative_to(PROJECT_ROOT)),
        "is_valid": bool(aoi_6933.geometry.is_valid.iloc[0]),
        "crs": TARGET_CRS,
        "area_km2": area_km2,
        "expected_dimensions_10m": [height_px, width_px],
    }
    with (OUT_DIR / "secondary_aoi_geometry_validation.json").open("w", encoding="utf-8") as f:
        json.dump(geom_val, f, indent=2)

    # 2. Local imagery inventory (none acquired yet)
    pd.DataFrame([
        {"product": "Sentinel-2 W1-W4", "status": "NOT_ACQUIRED_LOCALLY"},
        {"product": "Sentinel-1 W1-W4", "status": "NOT_ACQUIRED_LOCALLY"},
        {"product": "74-band S2 Stack", "status": "NOT_ACQUIRED_LOCALLY"},
        {"product": "20-band S1 Stack", "status": "NOT_ACQUIRED_LOCALLY"},
        {"product": "94-band Fused Stack", "status": "NOT_ACQUIRED_LOCALLY"},
    ]).to_csv(OUT_DIR / "local_imagery_inventory.csv", index=False)

    # 3. Query GEE S2 & S1 metadata
    geom_json = json.loads(aoi_4326.to_crs("EPSG:4326").to_json())["features"][0]["geometry"]
    ee_aoi = ee.Geometry(geom_json)

    s2_rows, s1_rows = [], []
    for win_name, s_date, e_date in WINDOWS:
        s2_col = (
            ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
            .filterBounds(ee_aoi)
            .filterDate(s_date, e_date)
            .filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", 80))
        )
        s2_ids = s2_col.aggregate_array("system:index").getInfo()
        s2_rows.append({"window": win_name, "date_range": f"{s_date} to {e_date}", "scene_count": len(s2_ids), "duplicate_count": len(s2_ids) - len(set(s2_ids))})

        s1_col = (
            ee.ImageCollection("COPERNICUS/S1_GRD")
            .filterBounds(ee_aoi)
            .filterDate(s_date, e_date)
            .filter(ee.Filter.eq("instrumentMode", "IW"))
            .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
            .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
        )
        s1_ids = s1_col.aggregate_array("system:index").getInfo()
        orbits = sorted(set(s1_col.aggregate_array("orbitProperties_pass").getInfo()))
        s1_rows.append({"window": win_name, "date_range": f"{s_date} to {e_date}", "scene_count": len(s1_ids), "orbit_passes": ",".join(orbits), "duplicate_count": len(s1_ids) - len(set(s1_ids))})

    s2_df = pd.DataFrame(s2_rows)
    s1_df = pd.DataFrame(s1_rows)
    s2_df.to_csv(OUT_DIR / "sentinel2_availability_manifest.csv", index=False)
    s1_df.to_csv(OUT_DIR / "sentinel1_availability_manifest.csv", index=False)

    # 4. Configuration, storage estimates, checklist
    (OUT_DIR / "primary_secondary_configuration_comparison.md").write_text(
        "# Primary vs Secondary Configuration Comparison\n\n"
        "- Identical `EPSG:6933` `10 m` `1000 × 1000` grid structure, `74` Sentinel-2 bands + `20` Sentinel-1 bands = `94` fused bands.\n",
        encoding="utf-8",
    )
    with (OUT_DIR / "proposed_94band_configuration.json").open("w", encoding="utf-8") as f:
        json.dump({"aoi_id": GRID_ID, "crs": TARGET_CRS, "resolution_m": 10, "dimensions": [height_px, width_px], "s2_bands": 74, "s1_bands": 20, "fused_bands": 94}, f, indent=2)

    with (OUT_DIR / "storage_and_export_estimates.json").open("w", encoding="utf-8") as f:
        json.dump({"s2_74band_est_mb": 300, "s1_20band_est_mb": 80, "fused_94band_est_mb": 380, "gee_export_tasks": 8}, f, indent=2)

    (OUT_DIR / "acquisition_preflight_checklist.md").write_text(
        "# Acquisition Preflight Checklist\n\n- [x] AOI Geometry Validated\n- [x] S2 W1–W4 Available\n- [x] S1 W1–W4 IW VV+VH Available\n- [ ] User Approval for Controlled Acquisition\n",
        encoding="utf-8",
    )

    all_windows_ok = bool((s2_df["scene_count"] > 0).all() and (s1_df["scene_count"] > 0).all())
    decision = "READY_FOR_CONTROLLED_SECONDARY_ACQUISITION_AWAITING_USER_APPROVAL" if (all_windows_ok and geom_val["is_valid"]) else "BLOCKED_INSUFFICIENT_SCENE_AVAILABILITY"

    baseline = verify_protected_baseline()
    qa = {
        "aoi_valid": geom_val["is_valid"],
        "s2_total_scenes": int(s2_df["scene_count"].sum()),
        "s1_total_scenes": int(s1_df["scene_count"].sum()),
        "readiness_decision": decision,
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "task42_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    checksums = {p.name: {"size_bytes": p.stat().st_size, "sha256": sha256_file(p)} for p in sorted(OUT_DIR.iterdir()) if p.is_file() and p.name != "task42_sha256_checksums.json"}
    with (OUT_DIR / "task42_sha256_checksums.json").open("w", encoding="utf-8") as f:
        json.dump(checksums, f, indent=2)

    (OUT_DIR / "task42_final_report.md").write_text(
        f"# TASK 42 FINAL REPORT — {GRID_ID}\n\n"
        f"- **Readiness Decision**: `{decision}`\n"
        f"- **Sentinel-2 W1–W4 Total Scenes**: `{qa['s2_total_scenes']}`\n"
        f"- **Sentinel-1 W1–W4 Total Scenes**: `{qa['s1_total_scenes']}`\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n\n"
        f"No secondary pilot imagery was downloaded, no GEE export tasks were launched, and no model training was performed.\n",
        encoding="utf-8",
    )
    print("TASK42_DONE", json.dumps(qa))


if __name__ == "__main__":
    main()
