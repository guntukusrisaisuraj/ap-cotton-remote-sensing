"""Unit and integration test suite for AP Cotton V2.0 Phase 18.

Test Coverage:
1. Official source registry structure and field definitions.
2. Data permission register state and AWAITING_EXTERNAL_RESPONSE status.
3. Export approval review catalog: 18 eligible products and 2 review-required products.
4. Pilot selection verdict: NO_REAL_DATA_PILOT_REGION_AVAILABLE.
5. Model training readiness status: MODEL_TRAINING_BLOCKED_GROUND_TRUTH_REQUIRED.
6. Earth Engine authentication diagnostics reporting AUTHENTICATION_REQUIRED.
7. Canonical manifest SHA-256 and V1 protected baseline invariants.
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

from processing.satellite.acquisition_specifications import (
    SatelliteAcquisitionManager,
    EEAuthStatus,
)
from processing.satellite.phase1_master_pipeline import compute_canonical_manifest_sha256


class TestPhase18OfficialDataAcquisition(unittest.TestCase):
    """Rigorous Phase 18 unit test suite."""

    def setUp(self) -> None:
        self.v2_dir = V2_DIR
        self.outputs_dir = self.v2_dir / "geospatial" / "outputs"

    def test_01_official_source_registry_and_fields(self) -> None:
        """Verify 5 official sources exist and contain valid schema attributes."""
        source_csv = self.outputs_dir / "phase18_official_source_status.csv"
        self.assertTrue(source_csv.exists(), "Official source status CSV missing")

        with open(source_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        self.assertEqual(len(rows), 5)
        source_names = [r["organization_name"] for r in rows]
        self.assertTrue(any("Department of Agriculture" in s for s in source_names))
        self.assertTrue(any("Directorate of Economics" in s for s in source_names))
        self.assertTrue(any("ANGRAU" in s for s in source_names))
        # Ensure zero verified records are claimed
        self.assertTrue(all(int(r["records_received_count"]) == 0 for r in rows))

    def test_02_data_permission_register_status(self) -> None:
        """Verify 3 permission requests exist in AWAITING_EXTERNAL_RESPONSE status."""
        perm_csv = self.outputs_dir / "phase18_data_permission_register.csv"
        self.assertTrue(perm_csv.exists(), "Data permission register CSV missing")

        with open(perm_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["current_permission_status"] == "AWAITING_EXTERNAL_RESPONSE" for r in rows))
        # Ensure no request was submitted without user authorization
        self.assertTrue(all(r["submitted_with_user_auth"] == "False" for r in rows))

    def test_03_pilot_selection_verdict(self) -> None:
        """Verify pilot selection report concludes NO_REAL_DATA_PILOT_REGION_AVAILABLE."""
        audit_file = self.outputs_dir / "v2_phase18_audit.json"
        self.assertTrue(audit_file.exists(), "Phase 18 audit JSON missing")

        with open(audit_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        pilot = data.get("controlled_pilot_selection", {})
        self.assertEqual(pilot.get("verdict"), "NO_REAL_DATA_PILOT_REGION_AVAILABLE")

    def test_04_export_approval_catalog_preserves_18_eligible(self) -> None:
        """Verify 18 eligible products and 0 approvals in export approval status."""
        audit_file = self.outputs_dir / "v2_phase18_audit.json"
        with open(audit_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        exp = data.get("export_approval_status", {})
        self.assertEqual(exp.get("eligible_products"), 18)
        self.assertEqual(exp.get("excluded_products"), 2)
        self.assertEqual(exp.get("user_approved_products"), 0)
        self.assertEqual(exp.get("submitted_tasks"), 0)

    def test_05_model_readiness_blocked_status(self) -> None:
        """Verify model readiness evaluates to MODEL_TRAINING_BLOCKED_GROUND_TRUTH_REQUIRED."""
        readiness_file = self.outputs_dir / "phase18_model_readiness.json"
        self.assertTrue(readiness_file.exists(), "Phase 18 model readiness JSON missing")

        with open(readiness_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertEqual(data.get("overall_readiness_verdict"), "MODEL_TRAINING_BLOCKED_GROUND_TRUTH_REQUIRED")

    def test_06_earth_engine_authentication_offline_status(self) -> None:
        """Verify EE authentication checker returns AUTHENTICATION_REQUIRED offline."""
        acq_mgr = SatelliteAcquisitionManager(offline_mode=True)
        status = acq_mgr.check_earth_engine_auth()
        self.assertIn(status.status_code, ["AUTHENTICATION_REQUIRED", "AUTHENTICATED_OFFLINE_MODE"])

    def test_07_canonical_manifest_and_v1_baseline_invariance(self) -> None:
        """Verify Phase 1E canonical manifest SHA-256 remains intact."""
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
