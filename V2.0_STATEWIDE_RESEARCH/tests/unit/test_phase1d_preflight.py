"""Unit and integration tests for Phase 1D Earth Engine Preflight & Sentinel-2 Availability Inspector."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from geospatial.scripts.run_phase1d_ee_preflight import (
    DEFAULT_GPKG_PATH,
    SELECTED_PILOT_TILE_IDS,
    classify_pilot_tile,
    inspect_selected_tiles_and_crs,
    run_phase1d_preflight,
)
from config.settings import load_config


class TestPhase1DPreflightInspector(unittest.TestCase):
    """Tests for Phase 1D read-only preflight inspection, CRS audit, and tile classification."""

    def test_five_selected_tiles_exist_uniquely_and_pass_crs_audit(self) -> None:
        cfg = load_config(overrides={"start_date": "2024-09-01", "end_date": "2024-11-30"})
        res = inspect_selected_tiles_and_crs(DEFAULT_GPKG_PATH, SELECTED_PILOT_TILE_IDS, cfg)

        self.assertTrue(res["all_five_exist_uniquely"])
        self.assertEqual(res["missing_tile_ids"], [])
        self.assertEqual(res["duplicate_tile_ids"], [])
        self.assertEqual(len(res["selected_tile_inspections"]), 5)

        for item in res["selected_tile_inspections"]:
            self.assertTrue(item["exists_uniquely_in_gpkg"])
            self.assertTrue(item["is_valid_geometry"])
            self.assertEqual(item["grid_crs"], "EPSG:6933")
            self.assertEqual(item["export_crs"], "EPSG:32644")
            self.assertFalse(item["reprojection_audit"]["displaced_or_expanded"])
            self.assertLess(item["reprojection_audit"]["centroid_shift_6933_to_32644_roundtrip_m"], 1e-6)
            self.assertLess(item["reprojection_audit"]["centroid_shift_6933_to_4326_roundtrip_m"], 1e-6)
            # 10m and 20m separation
            p10 = item["export_product_verification"]["10m"]
            p20 = item["export_product_verification"]["20m"]
            self.assertEqual(p10["bands"], ["B2", "B3", "B4", "B8"])
            self.assertEqual(p10["scale_meters"], 10.0)
            self.assertEqual(p20["bands"], ["B5", "B6", "B7", "B8A", "B11", "B12"])
            self.assertEqual(p20["scale_meters"], 20.0)

        # Verify alternative full-interior cotton district candidates are populated
        cands = res["alternative_full_interior_cotton_district_candidates"]
        self.assertEqual(len(cands), 5)
        for c in cands:
            self.assertTrue(c["fully_contained_in_ap"])
            self.assertFalse(c["is_partial_boundary_tile"])
            self.assertAlmostEqual(c["tile_area_ha"], 10000.0, places=3)

    def test_tile_classification_states(self) -> None:
        sample_tile = {
            "tile_id": "AP_TILE_R0001_C0015",
            "is_valid_geometry": True,
            "is_partial_boundary_tile": True,
            "tile_area_equal_area_ha": 5783.9568,
            "ap_coverage_fraction": 0.57839568,
            "primary_district_name": "Chittoor",
            "reprojection_audit": {"displaced_or_expanded": False},
        }
        # 1. AUTHENTICATION_FAILED when ee_initialized is False
        cls_auth = classify_pilot_tile(
            sample_tile,
            {"ee_initialized": False, "api_probe_passed": False, "ee_init_error": "TransportError"},
            None,
        )
        self.assertEqual(cls_auth["classification"], "AUTHENTICATION_FAILED")

        # 2. READY_FOR_EXPORT_PREPARATION when authenticated and sufficient scenes exist on a >=500 ha tile
        cls_ready = classify_pilot_tile(
            sample_tile,
            {"ee_initialized": True, "api_probe_passed": True, "collection_accessible": True},
            {
                "scene_count": 12,
                "unique_acquisition_date_count": 12,
                "scl_available": True,
                "required_10m_bands_available": True,
                "required_20m_bands_available": True,
                "missing_bands": [],
                "ee_error": None,
            },
        )
        self.assertEqual(cls_ready["classification"], "READY_FOR_EXPORT_PREPARATION")

        # 3. REVIEW_REQUIRED for tiny border sliver (e.g., 0.4872 ha AP_TILE_R0000_C0015) even when scenes exist
        sliver_tile = dict(sample_tile)
        sliver_tile["tile_id"] = "AP_TILE_R0000_C0015"
        sliver_tile["tile_area_equal_area_ha"] = 0.4872
        sliver_tile["ap_coverage_fraction"] = 0.00004872
        sliver_tile["primary_district_name"] = None
        cls_sliver = classify_pilot_tile(
            sliver_tile,
            {"ee_initialized": True, "api_probe_passed": True, "collection_accessible": True},
            {
                "scene_count": 12,
                "unique_acquisition_date_count": 12,
                "scl_available": True,
                "required_10m_bands_available": True,
                "required_20m_bands_available": True,
                "missing_bands": [],
                "ee_error": None,
            },
        )
        self.assertEqual(cls_sliver["classification"], "REVIEW_REQUIRED")

    def test_offline_preflight_writes_valid_json_without_submitting_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_json = Path(tmpdir) / "preflight.json"
            rep = run_phase1d_preflight(
                gpkg_path=DEFAULT_GPKG_PATH,
                tile_ids=SELECTED_PILOT_TILE_IDS,
                attempt_live_ee=False,
                output_json_path=out_json,
            )
            self.assertTrue(out_json.is_file())
            loaded = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(loaded["read_only_execution"])
            self.assertEqual(loaded["exports_submitted"], 0)
            self.assertEqual(loaded["tasks_created"], 0)
            self.assertEqual(loaded["rasters_downloaded"], 0)
            self.assertEqual(len(loaded["tile_classifications"]), 5)
            self.assertEqual(rep["exports_submitted"], 0)


if __name__ == "__main__":
    unittest.main()
