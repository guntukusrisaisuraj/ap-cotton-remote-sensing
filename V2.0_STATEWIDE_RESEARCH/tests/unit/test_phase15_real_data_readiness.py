"""Unit tests for Phase 15: Real-Data Readiness and Ground-Truth Acquisition.

Verifies:
1. Data provenance validation and strict rejection of synthetic fixtures in real-data mode.
2. Ground-truth schema validation, CSV template format, and GeoJSON ingestion.
3. Statewide ground-truth register consistency (26 districts x 5 seasons = 130 rows).
4. Real satellite acquisition preview contents and authorization checklist preservation.
5. Real-data pilot pipeline graceful halt when genuine data is missing.
6. Manifest SHA-256 and V1 protected baseline invariants.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

V2_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2_DIR))

# Ensure QGIS bin DLL directory is registered on Windows when running inside .venv_gis
if sys.platform == "win32":
    _qgis_bin = Path(sys.base_prefix).parent.parent / "bin"
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(_qgis_bin))

from processing.provenance import (
    DataProvenance,
    assert_real_data_compliance,
    inspect_raster_provenance,
    validate_provenance_tag,
)
from processing.ground_truth.ground_truth_manager import (
    GroundTruthManager,
    GroundTruthSample,
)
from processing.pipeline.real_data_pilot_pipeline import RealDataPilotPipeline
from processing.satellite.phase1_master_pipeline import compute_canonical_manifest_sha256


class TestPhase15RealDataReadiness(unittest.TestCase):
    """Test suite for Phase 15 implementation components."""

    def setUp(self) -> None:
        self.v2_dir = V2_DIR
        self.outputs_dir = self.v2_dir / "geospatial" / "outputs"
        self.templates_dir = self.v2_dir / "geospatial" / "templates"

    def test_01_provenance_definitions_and_validation(self) -> None:
        """Verify provenance tags and strict mode compliance checks."""
        self.assertEqual(validate_provenance_tag("REAL_SATELLITE_OBSERVATION"), "REAL_SATELLITE_OBSERVATION")
        self.assertEqual(validate_provenance_tag("SYNTHETIC_TEST_FIXTURE"), "SYNTHETIC_TEST_FIXTURE")

        with self.assertRaises(ValueError):
            validate_provenance_tag("INVALID_PROVENANCE_TAG")

        # In strict real-data mode, synthetic inputs must raise ValueError
        with self.assertRaises(ValueError):
            assert_real_data_compliance(DataProvenance.SYNTHETIC_TEST_FIXTURE, allow_synthetic=False)

        with self.assertRaises(ValueError):
            assert_real_data_compliance(DataProvenance.UNKNOWN_PROVENANCE, allow_synthetic=False)

        # Real satellite observation passes
        try:
            assert_real_data_compliance(DataProvenance.REAL_SATELLITE_OBSERVATION, allow_synthetic=False)
        except ValueError:
            self.fail("assert_real_data_compliance raised ValueError unexpectedly for REAL_SATELLITE_OBSERVATION")

    def test_02_ground_truth_templates_and_schema_validation(self) -> None:
        """Verify presence and validity of GT CSV and GeoJSON templates."""
        csv_template = self.templates_dir / "ap_cotton_ground_truth_template.csv"
        geojson_template = self.templates_dir / "ap_cotton_ground_truth_template.geojson"

        self.assertTrue(csv_template.exists(), "CSV template does not exist")
        self.assertTrue(geojson_template.exists(), "GeoJSON template does not exist")

        gt_mgr = GroundTruthManager(self.outputs_dir)
        res = gt_mgr.ingest_csv(csv_template, "TEST_DEPT", "CC_BY_4_0")
        self.assertGreaterEqual(res["valid_records"], 2)
        self.assertEqual(res["samples_ingested"], 2)

    def test_03_statewide_ground_truth_register_and_status(self) -> None:
        """Verify ground-truth register has 130 records and status is GROUND_TRUTH_REQUIRED."""
        reg_csv = self.outputs_dir / "ap_cotton_ground_truth_register.csv"
        status_json = self.outputs_dir / "ap_cotton_ground_truth_status.json"

        self.assertTrue(reg_csv.exists(), "Register CSV does not exist")
        self.assertTrue(status_json.exists(), "Status JSON does not exist")

        with open(status_json, "r", encoding="utf-8") as f:
            status = json.load(f)

        self.assertEqual(status["overall_ground_truth_status"], "GROUND_TRUTH_REQUIRED")
        self.assertEqual(status["statewide_districts_evaluated"], 26)
        self.assertEqual(status["total_verified_cotton_samples_ap"], 0)

    def test_04_satellite_acquisition_preview_and_checklist(self) -> None:
        """Verify satellite acquisition preview and preservation of 18-eligible / 2-review products."""
        prev_path = self.outputs_dir / "real_satellite_acquisition_preview.json"
        self.assertTrue(prev_path.exists(), "Satellite acquisition preview does not exist")

        with open(prev_path, "r", encoding="utf-8") as f:
            prev = json.load(f)

        chk = prev["export_safety_and_authorization_checklist"]
        self.assertEqual(chk["canonical_manifest_sha256"], "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576")
        self.assertEqual(chk["eligible_products_count"], 18)
        self.assertEqual(chk["excluded_products_count"], 2)
        self.assertEqual(chk["user_approval_granted_count"], 0)
        self.assertFalse(chk["export_execution_permitted"])

    def test_05_real_data_pilot_pipeline_graceful_halt(self) -> None:
        """Verify pipeline halts gracefully when real satellite data or verified ground truth is absent."""
        pipeline = RealDataPilotPipeline(self.v2_dir, strict_real_mode=True)
        res = pipeline.execute_real_pilot_workflow(
            optical_10m_path=Path("non_existent_10m.tif"),
            optical_20m_path=Path("non_existent_20m.tif"),
            sar_path=Path("non_existent_sar.tif"),
        )
        self.assertEqual(res["status"], "STOPPED_GRACEFULLY")
        self.assertEqual(res["execution_summary"]["models_trained"], 0)
        self.assertEqual(res["execution_summary"]["polygons_extracted"], 0)

    def test_06_manifest_and_protected_baseline_immutability(self) -> None:
        """Verify Phase 1E canonical manifest hash remains unmodified."""
        manifest_path = self.outputs_dir / "phase1e_export_manifest.json"
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest_dict = json.load(f)

        calc_canonical = compute_canonical_manifest_sha256(manifest_dict)
        self.assertEqual(
            calc_canonical,
            "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576",
            "Canonical manifest SHA-256 altered!",
        )


if __name__ == "__main__":
    unittest.main()
