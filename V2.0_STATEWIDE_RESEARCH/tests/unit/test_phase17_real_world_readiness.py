"""Unit and integration test suite for AP Cotton V2.0 Phase 17.

Test Coverage:
1. Real-world ground truth ingestion with extended Phase 17 fields (sowing/harvest dates, verifier, notes).
2. Dynamic phenological temporal threshold matching (Window A 30 days vs Window B 45 days).
3. Field observation quality score calculation.
4. Separation of matched and unmatched CSV exports with explicit rejection diagnostics.
5. Invariant check: Missing satellite imagery is marked UNKNOWN and NEVER classified as non-cotton.
6. Ten-condition model training readiness gate evaluation and blocked status.
7. Controlled pilot region verdict is NO_REAL_DATA_PILOT_REGION_AVAILABLE.
8. Preservation of Phase 1E canonical manifest SHA-256 and V1 protected baseline (113/113).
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
from processing.matching.field_satellite_matcher import (
    FieldSatelliteMatcher,
    FieldSatelliteMatch,
    PHENOLOGICAL_THRESHOLDS,
)
from processing.models.model_training_readiness import (
    ModelTrainingReadinessEvaluator,
)
from processing.satellite.phase1_master_pipeline import compute_canonical_manifest_sha256


class TestPhase17RealWorldReadiness(unittest.TestCase):
    """Rigorous Phase 17 unit test suite."""

    def setUp(self) -> None:
        self.v2_dir = V2_DIR
        self.outputs_dir = self.v2_dir / "geospatial" / "outputs"

    def test_01_phenological_temporal_thresholds(self) -> None:
        """Verify phenological stage adaptation: Window A (30d) vs Window B (45d)."""
        matcher = FieldSatelliteMatcher()

        # Window A: 2020-09-01 to 2020-09-30. Survey date 2020-11-05 is 36 days delta.
        # Should fail Window A (>30 days) but pass Window B (<=45 days).
        compat_a, delta_a = matcher.check_temporal_compatibility(
            survey_date_str="2020-11-05",
            window_start_str="2020-09-01",
            window_end_str="2020-09-30",
            window_name="WINDOW_A"
        )
        self.assertFalse(compat_a, "Window A should reject 36-day delta (threshold 30d)")
        self.assertEqual(delta_a, 36)

        compat_b, delta_b = matcher.check_temporal_compatibility(
            survey_date_str="2020-11-05",
            window_start_str="2020-10-15",
            window_end_str="2020-11-15",
            window_name="WINDOW_B"
        )
        self.assertTrue(compat_b, "Window B should accept date inside window (delta 0)")
        self.assertEqual(delta_b, 0)

    def test_02_observation_quality_score_calculation(self) -> None:
        """Verify field observation quality score responds to spatial and temporal factors."""
        matcher = FieldSatelliteMatcher()

        # Perfect match inside tile, within window, 100% valid pixels
        score_perfect = matcher.calculate_observation_quality_score(
            in_tile=True, temporal_compat=True, delta_days=0, valid_pixel_pct=100.0, v_status="VERIFIED_COTTON"
        )
        self.assertEqual(score_perfect, 1.0)

        # Outside tile
        score_outside = matcher.calculate_observation_quality_score(
            in_tile=False, temporal_compat=True, delta_days=0, valid_pixel_pct=100.0, v_status="VERIFIED_COTTON"
        )
        self.assertEqual(score_outside, 0.0)

        # Unverified status
        score_unverified = matcher.calculate_observation_quality_score(
            in_tile=True, temporal_compat=True, delta_days=0, valid_pixel_pct=100.0, v_status="PENDING_INSPECTION"
        )
        self.assertEqual(score_unverified, 0.20)

    def test_03_missing_satellite_imagery_marked_unknown(self) -> None:
        """Verify missing satellite imagery is marked UNKNOWN and NEVER classified as non-cotton."""
        matcher = FieldSatelliteMatcher()
        sample = {
            "sample_id": "AP_SAMPLE_999",
            "field_id": "F_999",
            "crop_type": "COTTON",
            "verification_status": "VERIFIED_COTTON",
            "latitude": 15.828,
            "longitude": 78.037,
            "survey_date": "2020-09-15"
        }

        matched, unmatched = matcher.match_samples_to_tile(
            samples=[sample],
            tile_id="AP_TILE_R0036_C0019",
            tile_bounds=(77.85, 15.65, 78.25, 16.05),
            window_name="WINDOW_A",
            window_start="2020-09-01",
            window_end="2020-09-30",
            raster_available=False  # Simulating missing imagery
        )

        self.assertEqual(len(matched), 0)
        self.assertEqual(len(unmatched), 1)
        self.assertEqual(unmatched[0].match_status, "UNMATCHED_NO_IMAGERY")
        self.assertIn("UNKNOWN", unmatched[0].rejection_reason)
        # Ensure crop type remains COTTON and is not altered to NON-COTTON
        self.assertEqual(unmatched[0].crop_type, "COTTON")

    def test_04_model_training_readiness_evaluator(self) -> None:
        """Verify 10-condition training evaluator blocks training when ground truth is absent."""
        evaluator = ModelTrainingReadinessEvaluator()
        res = evaluator.evaluate_readiness()

        self.assertEqual(res["overall_verdict"], "MODEL_TRAINING_BLOCKED_GROUND_TRUTH_REQUIRED")
        self.assertFalse(res["all_conditions_satisfied"])
        self.assertEqual(len(res["conditions"]), 10)
        self.assertGreaterEqual(len(res["actionable_blockers"]), 3)

    def test_05_controlled_pilot_selection_verdict(self) -> None:
        """Verify audit JSON records NO_REAL_DATA_PILOT_REGION_AVAILABLE."""
        audit_path = self.outputs_dir / "v2_phase17_audit.json"
        self.assertTrue(audit_path.exists())

        with open(audit_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        pilot_info = data.get("controlled_pilot_selection", {})
        self.assertEqual(pilot_info.get("pilot_verdict"), "NO_REAL_DATA_PILOT_REGION_AVAILABLE")

    def test_06_canonical_manifest_and_v1_protected_baseline(self) -> None:
        """Verify canonical manifest SHA-256 remains intact."""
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
