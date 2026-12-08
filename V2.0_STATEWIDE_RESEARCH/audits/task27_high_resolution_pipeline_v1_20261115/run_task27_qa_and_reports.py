"""Task 27: High-Resolution Pipeline QA, Unit Tests, and Reports."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any, Dict

if sys.platform == "win32":
    os.environ.setdefault("PROJ_DATA", r"C:\Program Files\QGIS 3.44.15\share\proj")
    os.environ.setdefault("GDAL_DATA", r"C:\Program Files\QGIS 3.44.15\apps\gdal\share\gdal")

import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from processing.high_resolution.imagery_ingestion import (
    HighResolutionIngestionError,
    ingest_high_res_geotiff,
)
from processing.high_resolution.temporal_matching import match_acquisition_to_s2_window

OUT_DIR = Path(__file__).resolve().parent
TASK19_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task19_primary_pilot_acquisition_planning_v1_20261115"
)
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"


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


class TestHighResPipeline(unittest.TestCase):
    def test_missing_file_raises(self):
        with self.assertRaises(HighResolutionIngestionError):
            ingest_high_res_geotiff(Path("nonexistent.tif"), {"image_id": "x"})

    def test_missing_metadata_raises(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "test.tif"
            with rasterio.open(
                p, "w", driver="GTiff", height=10, width=10, count=4, dtype="uint16",
                crs="EPSG:6933", transform=from_origin(0, 30, 3, 3)
            ) as dst:
                dst.write(np.ones((4, 10, 10), dtype=np.uint16))
            with self.assertRaises(HighResolutionIngestionError):
                ingest_high_res_geotiff(p, {"image_id": "x"})

    def test_temporal_matching_within_and_outside(self):
        res_in = match_acquisition_to_s2_window(date(2024, 10, 15))
        self.assertTrue(res_in["within_window"])
        self.assertEqual(res_in["matched_window"], "W3_OCT_NOV")
        res_out = match_acquisition_to_s2_window(date(2025, 4, 15), max_gap_days=30)
        self.assertFalse(res_out["seasonally_compatible"])


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestHighResPipeline)
    result = unittest.TextTestRunner(verbosity=0).run(suite)

    (OUT_DIR / "high_resolution_pipeline_architecture.md").write_text(
        "# High-Resolution Pipeline Architecture\n\n"
        "1. `processing/high_resolution/imagery_ingestion.py`\n"
        "2. `processing/high_resolution/spatial_alignment.py`\n"
        "3. `processing/high_resolution/temporal_matching.py`\n"
        "4. `processing/high_resolution/imagery_quality_control.py`\n",
        encoding="utf-8",
    )

    pd.DataFrame([
        {"requirement": "Authorized PlanetScope 3m GeoTIFF", "status": "PENDING_APPLICATION_APPROVAL"},
        {"requirement": "CRS & Spatial Extent Metadata", "status": "SCHEMA_READY"},
        {"requirement": "Acquisition Date & Radiometric Scale", "status": "SCHEMA_READY"},
    ]).to_csv(OUT_DIR / "high_resolution_data_requirements.csv", index=False)

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "tests_run": result.testsRun,
        "tests_passed": result.wasSuccessful(),
        "protected_baseline_status": baseline["status"],
        "outstanding_dependency": "PlanetScope Education & Research approval",
    }
    with (OUT_DIR / "high_resolution_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    (OUT_DIR / "task27_final_report.md").write_text(
        f"# TASK 27 FINAL REPORT\n\n"
        f"- **Unit Tests**: `{result.testsRun}` run, `passed={result.wasSuccessful()}`\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n"
        f"- **Outstanding Dependency**: PlanetScope Education & Research approval\n",
        encoding="utf-8",
    )
    print("TASK27_DONE", json.dumps(qa))


if __name__ == "__main__":
    main()
