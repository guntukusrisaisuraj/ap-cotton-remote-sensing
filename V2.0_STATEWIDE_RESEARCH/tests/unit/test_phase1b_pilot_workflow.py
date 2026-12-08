"""Offline unit tests for Phase 1B pilot prerequisites, 5-tile cap, and export/download safeguards."""
from __future__ import annotations

from pathlib import Path
import shutil
import tempfile
import unittest

import geopandas as gpd
from shapely.geometry import Polygon

from config.settings import DEFAULT_CONFIG
from database.status_manager import StatusManager
from processing.raster.download_adapter import OfflineLocalFixtureRecoveryAdapter
from processing.satellite.pilot_workflow import (
    MAX_PILOT_TILES,
    LiveEarthEngineBackendAdapter,
    OfflineMockEEAdapter,
    PilotWorkflowError,
    check_pilot_prerequisites,
    prepare_pilot_exports,
    recover_and_validate_pilot_tile,
    submit_approved_pilot_exports,
)
from processing.satellite.sentinel2_pipeline import BANDS_10M, BANDS_20M
from tests.fixtures.synthetic_fixtures import write_synthetic_geotiff_fixture


class TestPhase1BPilotSafeguards(unittest.TestCase):
    """Offline tests for Phase 1B prerequisite checking, 5-tile cap, and separation of stages."""

    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="v2_phase1b_test_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_missing_default_tile_grid_reports_blocked(self) -> None:
        # When no tile grid GPKG exists in geospatial/outputs, prerequisite check must report BLOCKED
        prereq = check_pilot_prerequisites(
            config=DEFAULT_CONFIG,
            tile_grid_path=self.tmp_dir / "nonexistent_grid.gpkg",
        )
        self.assertEqual(prereq["status"], "BLOCKED")
        self.assertFalse(prereq["ready_for_pilot_preparation"])
        self.assertEqual(prereq["boundaries"]["status"], "READY")
        self.assertGreater(len(prereq["missing_prerequisites"]), 0)

    def test_five_tile_hard_cap_enforced(self) -> None:
        with self.assertRaises(PilotWorkflowError):
            check_pilot_prerequisites(max_pilot_tiles=6)
        with self.assertRaises(PilotWorkflowError):
            check_pilot_prerequisites(requested_tile_ids=["T1", "T2", "T3", "T4", "T5", "T6"])

    def test_live_adapter_blocked_by_default_in_offline_mode(self) -> None:
        adapter = LiveEarthEngineBackendAdapter(allow_live_network=False)
        self.assertFalse(adapter.is_live())
        init_res = adapter.initialize()
        self.assertEqual(init_res["status"], "BLOCKED")
        self.assertFalse(init_res["initialized"])

    def test_pilot_prepare_and_safeguards_with_fixture_grid(self) -> None:
        # Create a 6-tile fixture GPKG inside AP (Guntur area ~80.35E, 16.25N in EPSG:32644)
        # Note: strictly in self.tmp_dir for unit testing software safeguards
        tiles = []
        ids = []
        for idx in range(6):
            ox = 430000.0 + idx * 500.0
            oy = 1800000.0
            poly = Polygon([(ox, oy), (ox + 400.0, oy), (ox + 400.0, oy + 400.0), (ox, oy + 400.0), (ox, oy)])
            tiles.append(poly)
            ids.append(f"AP_PILOT_TEST_{idx + 1:04d}")

        gdf = gpd.GeoDataFrame({"tile_id": ids}, geometry=tiles, crs="EPSG:32644")
        gpkg_path = self.tmp_dir / "fixture_grid.gpkg"
        gdf.to_file(gpkg_path, driver="GPKG")

        prereq = check_pilot_prerequisites(
            config=DEFAULT_CONFIG,
            tile_grid_path=gpkg_path,
            max_pilot_tiles=MAX_PILOT_TILES,
        )
        self.assertEqual(prereq["status"], "READY")
        self.assertEqual(prereq["tile_grid"]["total_tiles"], 6)
        # Capped at MAX_PILOT_TILES (5)
        self.assertEqual(len(prereq["tile_grid"]["selected_pilot_tiles"]), 5)

        db_path = self.tmp_dir / "pilot_test.db"
        mgr = StatusManager(db_path=db_path)
        mock_adapter = OfflineMockEEAdapter()

        prep = prepare_pilot_exports(
            config=DEFAULT_CONFIG,
            adapter=mock_adapter,
            status_manager=mgr,
            run_id="PILOT_TEST_RUN_01",
            tile_grid_path=gpkg_path,
            max_pilot_tiles=2,
        )
        self.assertEqual(prep["status"], "PREPARED_AWAITING_USER_SUBMISSION")
        self.assertEqual(prep["prepared_tile_count"], 2)

        # Unapproved submission must raise PilotWorkflowError
        live_stub = LiveEarthEngineBackendAdapter(allow_live_network=False)
        with self.assertRaises(PilotWorkflowError):
            submit_approved_pilot_exports(prep, live_stub, mgr, user_approved=False)

        # Verify local recovery and validation requires BOTH 10m and 20m products
        plan0 = prep["tile_plans"][0]
        tid0 = plan0["tile_id"]
        tile0_geom = tiles[0]
        f10 = plan0["products"]["10m"]["expected_filename"]
        f20 = plan0["products"]["20m"]["expected_filename"]

        stage_dir = self.tmp_dir / "stage"
        out_dir = self.tmp_dir / "outputs"
        # Write only 10m first -> tile must remain BLOCKED (not VALIDATED)
        write_synthetic_geotiff_fixture(stage_dir / f10, tile0_geom, 10.0, BANDS_10M)
        dl_adapter = OfflineLocalFixtureRecoveryAdapter(staging_dir=stage_dir)

        rec_partial = recover_and_validate_pilot_tile(
            run_id="PILOT_TEST_RUN_01",
            tile_id=tid0,
            tile_geom=tile0_geom,
            tile_crs="EPSG:32644",
            expected_10m_filename=f10,
            expected_20m_filename=f20,
            date_range="2024-06-01_2024-12-31",
            download_adapter=dl_adapter,
            status_manager=mgr,
            outputs_dir=out_dir,
        )
        self.assertFalse(rec_partial["both_products_validated"])
        self.assertEqual(rec_partial["tile_status"], "BLOCKED")

        # Now stage 20m -> both products exist and pass Rasterio validation -> VALIDATED
        write_synthetic_geotiff_fixture(stage_dir / f20, tile0_geom, 20.0, BANDS_20M)
        rec_full = recover_and_validate_pilot_tile(
            run_id="PILOT_TEST_RUN_01",
            tile_id=tid0,
            tile_geom=tile0_geom,
            tile_crs="EPSG:32644",
            expected_10m_filename=f10,
            expected_20m_filename=f20,
            date_range="2024-06-01_2024-12-31",
            download_adapter=dl_adapter,
            status_manager=mgr,
            outputs_dir=out_dir,
        )
        self.assertTrue(rec_full["both_products_validated"])
        self.assertEqual(rec_full["tile_status"], "VALIDATED")
        self.assertEqual(len(rec_full["products"]["10m"]["sha256"]), 64)
        self.assertEqual(len(rec_full["products"]["20m"]["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
