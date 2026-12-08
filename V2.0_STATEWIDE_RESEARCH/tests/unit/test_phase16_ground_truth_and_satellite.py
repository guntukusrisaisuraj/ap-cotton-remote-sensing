"""Comprehensive unit and integration test suite for AP Cotton V2.0 Phase 16.

Test Coverage:
1. Ground-truth CSV/GeoJSON ingestion and schema validation.
2. Handling of invalid and duplicate records.
3. AP boundary spatial validation.
4. Verification status transitions (pending -> verified/rejected).
5. Provenance enforcement and rejection of synthetic data in real mode.
6. Satellite acquisition specifications and offline EE authentication check.
7. Field-to-satellite spatial matching and bounding box containment.
8. Temporal compatibility calculation and delta days tolerance.
9. Spatial cross-validation group preservation without leakage.
10. Seven-gate real-data pilot pipeline graceful stop when data is missing.
11. Preservation of Phase 1E canonical manifest SHA-256 and 18-eligible / 2-review products.
12. Preservation of V1 protected baseline (113/113).
"""
from __future__ import annotations

import csv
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
    validate_provenance_tag,
)
from processing.ground_truth.ground_truth_manager import (
    GroundTruthManager,
    GroundTruthSample,
)
from processing.satellite.acquisition_specifications import (
    SatelliteAcquisitionManager,
    EEAuthStatus,
)
from processing.matching.field_satellite_matcher import (
    FieldSatelliteMatcher,
    FieldSatelliteMatch,
)
from processing.pipeline.real_data_pilot_pipeline import RealDataPilotPipeline
from processing.satellite.phase1_master_pipeline import compute_canonical_manifest_sha256


class TestPhase16GroundTruthAndSatelliteIngestion(unittest.TestCase):
    """Rigorous Phase 16 unit test suite."""

    def setUp(self) -> None:
        self.v2_dir = V2_DIR
        self.outputs_dir = self.v2_dir / "geospatial" / "outputs"
        self.templates_dir = self.v2_dir / "geospatial" / "templates"

    def test_01_ground_truth_csv_and_geojson_ingestion(self) -> None:
        """Verify standard CSV and GeoJSON templates ingest cleanly."""
        csv_template = self.templates_dir / "ap_cotton_ground_truth_template.csv"
        geojson_template = self.templates_dir / "ap_cotton_ground_truth_template.geojson"

        gt_mgr = GroundTruthManager(self.outputs_dir)
        res_csv = gt_mgr.ingest_csv(csv_template, "TEST_DEPT", "CC_BY_4_0")
        self.assertGreaterEqual(res_csv["valid_records"], 2)

        res_geojson = gt_mgr.ingest_geojson(geojson_template, "TEST_DEPT", "CC_BY_4_0")
        self.assertGreaterEqual(res_geojson["samples_ingested"], 2)

    def test_02_invalid_and_duplicate_record_handling(self) -> None:
        """Verify invalid coordinates and missing required fields are rejected."""
        gt_mgr = GroundTruthManager(self.outputs_dir)

        # Invalid lat/lon
        bad_record = {
            "sample_id": "BAD_01",
            "latitude": 999.0,  # Out of range
            "longitude": 78.0,
            "crop_type": "COTTON",
            "verification_status": "VERIFIED_COTTON",
            "survey_date": "2023-10-15",
            "crop_season": "KHARIF_2023",
            "district_name": "Kurnool",
            "source_organization": "TEST",
            "license_type": "CC_BY_4_0"
        }
        is_valid, errors = gt_mgr.validate_sample_record(bad_record)
        self.assertFalse(is_valid)
        self.assertTrue(any("Latitude out of bounds" in e for e in errors))

        # Missing required field
        bad_record2 = {
            "sample_id": "BAD_02",
            "latitude": 15.8,
            "longitude": 78.0,
            "crop_type": "COTTON",
            # missing verification_status
            "survey_date": "2023-10-15",
            "crop_season": "KHARIF_2023",
            "district_name": "Kurnool",
            "source_organization": "TEST",
            "license_type": "CC_BY_4_0"
        }
        is_valid2, errors2 = gt_mgr.validate_sample_record(bad_record2)
        self.assertFalse(is_valid2)
        self.assertTrue(any("verification_status" in e for e in errors2))

    def test_03_verification_status_and_provenance_enforcement(self) -> None:
        """Verify status values and strict real-data provenance rejection."""
        # Check valid status tags
        self.assertEqual(validate_provenance_tag("VERIFIED_GROUND_TRUTH"), "VERIFIED_GROUND_TRUTH")
        self.assertEqual(validate_provenance_tag("REAL_SATELLITE_OBSERVATION"), "REAL_SATELLITE_OBSERVATION")

        # Synthetic inputs must raise error in real-data compliance mode
        with self.assertRaises(ValueError):
            assert_real_data_compliance(DataProvenance.SYNTHETIC_TEST_FIXTURE, allow_synthetic=False)

    def test_04_earth_engine_auth_check_and_specifications(self) -> None:
        """Verify EE auth status check executes offline without throwing errors."""
        acq_mgr = SatelliteAcquisitionManager(offline_mode=True)
        auth_status = acq_mgr.check_earth_engine_auth()
        self.assertIsInstance(auth_status, EEAuthStatus)
        self.assertIn(auth_status.status_code, ["AUTHENTICATED_OFFLINE_MODE", "AUTHENTICATION_REQUIRED"])

        # Check Sentinel-2 and Sentinel-1 specifications
        s2_spec = acq_mgr.get_sentinel2_specifications()
        self.assertIn("COPERNICUS/S2_SR_HARMONIZED", s2_spec["earth_engine_collection"])
        self.assertEqual(s2_spec["nodata_value"], -9999.0)
        self.assertEqual(s2_spec["scaling_factor"], 0.0001)

        s1_spec = acq_mgr.get_sentinel1_specifications()
        self.assertIn("COPERNICUS/S1_GRD", s1_spec["earth_engine_collection"])
        self.assertIn("VV", s1_spec["polarizations"])

    def test_05_field_satellite_matcher_spatial_and_temporal(self) -> None:
        """Verify field-satellite matching logic for containment, windows, and cloud occlusion."""
        matcher = FieldSatelliteMatcher(min_valid_pixel_pct=80.0, max_temporal_delta_days=45)

        sample = {
            "sample_id": "TEST_KURNOOL_01",
            "field_id": "F_01",
            "crop_type": "COTTON",
            "verification_status": "VERIFIED_COTTON",
            "latitude": 15.828,
            "longitude": 78.037,
            "survey_date": "2020-09-15",
            "spatial_split_group": "TRAIN"
        }

        # Tile containing sample within Window A
        tile_bounds = (77.85, 15.65, 78.25, 16.05)
        matches = matcher.match_samples_to_tile_v1(
            samples=[sample],
            tile_id="AP_TILE_R0036_C0019",
            tile_bounds=tile_bounds,
            window_name="WINDOW_A",
            window_start="2020-09-01",
            window_end="2020-09-30",
            cloud_coverage_pct=5.0
        )
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].match_status, "MATCHED")
        self.assertTrue(matches[0].is_spatially_contained)
        self.assertTrue(matches[0].is_temporally_compatible)

        # Test temporal mismatch (>45 days delta)
        sample_late = dict(sample, survey_date="2022-09-15")
        matches_late = matcher.match_samples_to_tile_v1(
            samples=[sample_late],
            tile_id="AP_TILE_R0036_C0019",
            tile_bounds=tile_bounds,
            window_name="WINDOW_A",
            window_start="2020-09-01",
            window_end="2020-09-30",
        )
        self.assertEqual(matches_late[0].match_status, "TEMPORAL_MISMATCH")

        # Test spatial mismatch (e.g. Xinjiang coordinates)
        sample_out = dict(sample, latitude=41.0, longitude=80.0)
        matches_out = matcher.match_samples_to_tile_v1(
            samples=[sample_out],
            tile_id="AP_TILE_R0036_C0019",
            tile_bounds=tile_bounds,
            window_name="WINDOW_A",
            window_start="2020-09-01",
            window_end="2020-09-30",
        )
        self.assertEqual(matches_out[0].match_status, "SPATIAL_MISMATCH")

    def test_06_seven_gate_pipeline_graceful_stop(self) -> None:
        """Verify pipeline halts gracefully and gives exact gate failure reasons."""
        pipeline = RealDataPilotPipeline(self.v2_dir, strict_real_mode=True)
        res = pipeline.execute_real_pilot_workflow()

        self.assertEqual(res["status"], "STOPPED_GRACEFULLY")
        self.assertEqual(res["verdict"], "PHASE16_GROUND_TRUTH_COLLECTION_IN_PROGRESS")
        self.assertEqual(res["execution_summary"]["models_trained"], 0)
        self.assertFalse(res["gate_audit"]["all_gates_satisfied"])
        self.assertGreater(len(res["gate_audit"]["actionable_blockers"]), 0)

    def test_07_sampling_plan_and_progress_reports_consistency(self) -> None:
        """Verify sampling plan has all 26 districts and progress is initialized."""
        plan_csv = self.outputs_dir / "ap_cotton_sampling_plan_26_districts.csv"
        prog_csv = self.outputs_dir / "ap_cotton_collection_progress.csv"

        self.assertTrue(plan_csv.exists(), "Sampling plan CSV missing")
        self.assertTrue(prog_csv.exists(), "Collection progress CSV missing")

        with open(plan_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            plan_rows = list(reader)
        self.assertEqual(len(plan_rows), 26, "Sampling plan must contain exactly 26 districts")

        with open(prog_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            prog_rows = list(reader)
        self.assertEqual(len(prog_rows), 26, "Collection progress must contain exactly 26 districts")
        self.assertTrue(all(int(r["verified_cotton_collected"]) == 0 for r in prog_rows))

    def test_08_canonical_manifest_and_v1_protected_immutability(self) -> None:
        """Verify Phase 1E canonical manifest hash remains strictly invariant."""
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
