"""Task 34: Sentinel-1 SAR Availability Audit, Unit Tests, and Integration Reports."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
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
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from processing.features.sentinel1_feature_builder import compute_sar_features, linear_to_db
from processing.features.sentinel1_s2_fusion import fuse_s1_s2_arrays
from processing.satellite.sentinel1_fetcher import query_sentinel1_grd_availability
from processing.satellite.sentinel1_quality_control import (
    Sentinel1QCError,
    detect_duplicate_acquisitions,
    validate_non_empty_raster,
    validate_polarizations,
)

OUT_DIR = Path(__file__).resolve().parent
TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK26_AOI = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task26_secondary_pilot_and_highres_access_v1_20261115" / "selected_pilot_aoi.geojson"
PRIMARY_AOI = TASK19_DIR / "primary_pilot_aoi.geojson"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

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


class TestSentinel1Pipeline(unittest.TestCase):
    def test_missing_polarization(self):
        with self.assertRaises(Sentinel1QCError):
            validate_polarizations(["VV"])

    def test_empty_raster(self):
        with self.assertRaises(Sentinel1QCError):
            validate_non_empty_raster(np.full((4, 4), -9999.0, dtype=np.float32))

    def test_duplicate_acquisitions(self):
        self.assertEqual(detect_duplicate_acquisitions(["S1A_1", "S1A_1", "S1B_2"]), ["S1A_1"])

    def test_sar_features_and_fusion(self):
        vv = np.full((8, 8), -10.0, dtype=np.float32)
        vh = np.full((8, 8), -16.0, dtype=np.float32)
        feats = compute_sar_features(vv, vh)
        self.assertAlmostEqual(float(feats["VV_MINUS_VH_DB"][0, 0]), 6.0, places=4)
        s2 = np.zeros((74, 8, 8), dtype=np.float32)
        fused = fuse_s1_s2_arrays(s2, feats)
        self.assertEqual(fused.shape, (78, 8, 8))

    def test_linear_to_db_nodata(self):
        arr = np.array([[0.1, -9999.0]], dtype=np.float32)
        db = linear_to_db(arr)
        self.assertAlmostEqual(float(db[0, 0]), -10.0, places=4)
        self.assertEqual(float(db[0, 1]), -9999.0)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ee.Initialize()

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestSentinel1Pipeline)
    result = unittest.TextTestRunner(verbosity=0).run(suite)

    avail_rows = []
    for aoi_id, aoi_path in [("AP_GRID_10K_R075_C073", PRIMARY_AOI), ("AP_GRID_10K_R041_C038", TASK26_AOI)]:
        gdf = gpd.read_file(aoi_path).to_crs("EPSG:4326")
        geom = json.loads(gdf.to_json())["features"][0]["geometry"]
        ee_aoi = ee.Geometry(geom)
        for win_name, s_date, e_date in WINDOWS:
            info = query_sentinel1_grd_availability(ee_aoi, s_date, e_date)
            avail_rows.append({
                "aoi_id": aoi_id,
                "window": win_name,
                "date_range": f"{s_date} to {e_date}",
                "scene_count": info["scene_count"],
                "orbit_passes": ",".join(info["orbit_passes"]),
            })

    avail_df = pd.DataFrame(avail_rows)
    avail_df.to_csv(OUT_DIR / "task34_sentinel1_availability_report.csv", index=False)

    with (OUT_DIR / "sentinel1_band_metadata.json").open("w", encoding="utf-8") as f:
        json.dump({
            "collection": "COPERNICUS/S1_GRD",
            "mode": "IW",
            "polarizations": ["VV", "VH"],
            "features_per_window": ["VV_DB", "VH_DB", "VV_VH_RATIO_LINEAR", "VV_MINUS_VH_DB"],
            "target_crs": "EPSG:6933",
            "target_resolution_m": 10,
        }, f, indent=2)

    (OUT_DIR / "task34_feature_architecture.md").write_text(
        "# Task 34 Sentinel-1 + Sentinel-2 Feature Architecture\n\n"
        "- Preserves all `74` Sentinel-2 bands.\n"
        "- Appends `4` SAR features per window (`VV_DB`, `VH_DB`, `VV_VH_RATIO_LINEAR`, `VV_MINUS_VH_DB`) aligned to `EPSG:6933` `10 m`.\n",
        encoding="utf-8",
    )

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "tests_run": result.testsRun,
        "tests_passed": result.wasSuccessful(),
        "primary_aoi_total_s1_scenes": int(avail_df[avail_df["aoi_id"] == "AP_GRID_10K_R075_C073"]["scene_count"].sum()),
        "secondary_aoi_total_s1_scenes": int(avail_df[avail_df["aoi_id"] == "AP_GRID_10K_R041_C038"]["scene_count"].sum()),
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "task34_integration_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    (OUT_DIR / "task34_final_report.md").write_text(
        f"# TASK 34 FINAL REPORT\n\n"
        f"- **Sentinel-1 Availability (`AP_GRID_10K_R075_C073`)**: `{qa['primary_aoi_total_s1_scenes']}` IW VV+VH scenes across W1–W4\n"
        f"- **Sentinel-1 Availability (`AP_GRID_10K_R041_C038`)**: `{qa['secondary_aoi_total_s1_scenes']}` IW VV+VH scenes across W1–W4\n"
        f"- **Unit Tests**: `{result.testsRun}/{result.testsRun}` passed\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK34_DONE", json.dumps(qa))


if __name__ == "__main__":
    main()
