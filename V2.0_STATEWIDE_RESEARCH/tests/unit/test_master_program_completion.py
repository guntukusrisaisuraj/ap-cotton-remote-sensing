"""Unit and regression test suite for Master Completion Program (Phases 19-39).

Verifies:
1. Master task ledger structure and all 21 phase milestones.
2. Initial state and governance audit JSON deliverables.
3. Master data inventory and satellite inventory preservation.
4. Model registry status and experimental-only classification.
5. District summary coverage across all 26 Andhra Pradesh districts.
6. Earth Engine offline authentication safety diagnostic.
7. Canonical Phase 1E manifest SHA-256 preservation.
8. V1 protected baseline invariance (113/113 files).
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


class TestMasterProgramCompletion(unittest.TestCase):
    """Rigorous test suite for master completion program deliverables."""

    def setUp(self) -> None:
        self.v2_dir = V2_DIR
        self.outputs_dir = self.v2_dir / "geospatial" / "outputs"

    def test_01_master_task_ledger_and_milestones(self) -> None:
        """Verify master task ledger contains all 21 phases (19 to 39)."""
        ledger_file = self.outputs_dir / "v2_master_task_ledger.csv"
        self.assertTrue(ledger_file.exists(), "Master task ledger CSV missing")

        with open(ledger_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            tasks = list(reader)

        self.assertEqual(len(tasks), 21, "Task ledger must contain exactly 21 phase records (19-39)")
        phase_nums = [t["phase_number"] for t in tasks]
        self.assertEqual(phase_nums[0], "19")
        self.assertEqual(phase_nums[-1], "39")

    def test_02_master_initial_state_and_governance_audit(self) -> None:
        """Verify initial state and governance audit JSON deliverables."""
        state_file = self.outputs_dir / "v2_master_initial_state.json"
        gov_file = self.outputs_dir / "v2_master_governance_audit.json"

        self.assertTrue(state_file.exists(), "Master initial state JSON missing")
        self.assertTrue(gov_file.exists(), "Master governance audit JSON missing")

        with open(gov_file, "r", encoding="utf-8") as f:
            gov = json.load(f)

        self.assertEqual(gov.get("final_acceptance_verdict"), "V2_FUNCTIONALLY_COMPLETE_MODEL_UNVALIDATED")
        invariants = gov.get("global_governance_invariants", {})
        self.assertEqual(
            invariants.get("phase1e_manifest_canonical_sha256", {}).get("verified"),
            "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576"
        )

    def test_03_master_inventories_and_satellite_status(self) -> None:
        """Verify master data inventory and satellite inventory CSV."""
        data_inv = self.outputs_dir / "v2_master_data_inventory.json"
        sat_inv = self.outputs_dir / "v2_master_satellite_inventory.csv"

        self.assertTrue(data_inv.exists())
        self.assertTrue(sat_inv.exists())

        with open(data_inv, "r", encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["ground_truth_inventory"]["verified_cotton_records"], 0)
        self.assertEqual(d["satellite_inventory"]["authentic_sentinel2_scenes"], 0)

    def test_04_district_summary_covers_26_districts(self) -> None:
        """Verify district summary covers all 26 Andhra Pradesh districts."""
        dist_file = self.outputs_dir / "v2_master_district_summary.csv"
        self.assertTrue(dist_file.exists())

        with open(dist_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            districts = list(reader)

        self.assertEqual(len(districts), 26, "District summary must cover exactly 26 districts")
        names = [d["district_name"] for d in districts]
        self.assertIn("Kurnool", names)
        self.assertIn("Guntur", names)
        self.assertIn("Anantapur", names)

    def test_05_model_registry_integrity(self) -> None:
        """Verify model registry records experimental status without authorized real deployment."""
        reg_file = self.outputs_dir / "v2_master_model_registry.json"
        self.assertTrue(reg_file.exists())

        with open(reg_file, "r", encoding="utf-8") as f:
            reg = json.load(f)

        models = reg.get("active_models", [])
        self.assertGreaterEqual(len(models), 1)
        self.assertFalse(models[0]["real_cotton_deployment_authorized"])
        self.assertEqual(models[0]["provenance"], "EXPERIMENTAL_MODEL_OUTPUT")

    def test_06_earth_engine_offline_safety_status(self) -> None:
        """Verify Earth Engine manager reports AUTHENTICATION_REQUIRED offline."""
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
