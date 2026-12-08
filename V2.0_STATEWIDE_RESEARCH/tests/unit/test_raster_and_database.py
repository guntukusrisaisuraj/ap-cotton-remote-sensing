"""Offline unit tests for Rasterio validation, SHA-256 checksums, download adapter,
and SQLite database status transitions."""
from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import tempfile
import unittest

from database.status_manager import DatabaseStatusError, StatusManager
from geospatial.scripts.verify_protected import verify_protected_manifest
from processing.raster.download_adapter import (
    GoogleDriveAuthenticatedAdapterStub,
    OfflineLocalFixtureRecoveryAdapter,
)
from processing.raster.raster_validator import (
    compute_file_sha256,
    validate_raster_product,
    validate_tile_dual_products,
)
from processing.satellite.sentinel2_pipeline import BANDS_10M, BANDS_20M
from tests.fixtures.synthetic_fixtures import (
    make_synthetic_tile_polygon_utm,
    write_synthetic_geotiff_fixture,
)


class TestRasterDatabaseAndRecovery(unittest.TestCase):
    """Tests items 12, 13, 14, 15, and 16 from Section K."""

    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="v2_unit_test_"))
        self.tile_utm = make_synthetic_tile_polygon_utm(origin_x=300000.0, origin_y=1750000.0, size_m=400.0)
        self.tile_id = "AP_SYNTH_TILE_0001"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_missing_raster_returns_blocked_not_pass(self) -> None:
        missing_path = self.tmp_dir / "nonexistent_10m.tif"
        res = validate_raster_product(
            raster_path=missing_path,
            product_key="10m",
            tile_geom=self.tile_utm,
            tile_crs="EPSG:32644",
            expected_crs="EPSG:32644",
        )
        self.assertEqual(res["status"], "BLOCKED")
        self.assertFalse(res["passed"])
        self.assertFalse(res["file_exists"])
        self.assertIsNone(res["sha256"])

    def test_valid_10m_and_20m_rasters_and_sha256(self) -> None:
        r10 = write_synthetic_geotiff_fixture(
            self.tmp_dir / "synth_10m.tif",
            tile_geom_utm=self.tile_utm,
            resolution_m=10.0,
            band_names=BANDS_10M,
        )
        r20 = write_synthetic_geotiff_fixture(
            self.tmp_dir / "synth_20m.tif",
            tile_geom_utm=self.tile_utm,
            resolution_m=20.0,
            band_names=BANDS_20M,
        )

        # Verify SHA-256 matches direct hashlib.sha256()
        expected_sha = hashlib.sha256(r10.read_bytes()).hexdigest()
        actual_sha = compute_file_sha256(r10)
        self.assertEqual(len(actual_sha), 64)
        self.assertEqual(actual_sha, expected_sha)

        dual = validate_tile_dual_products(
            tile_id=self.tile_id,
            raster_10m_path=r10,
            raster_20m_path=r20,
            tile_geom=self.tile_utm,
            tile_crs="EPSG:32644",
            expected_crs="EPSG:32644",
        )
        self.assertEqual(dual["tile_status"], "VALIDATED")
        self.assertTrue(dual["both_products_validated"])
        self.assertEqual(dual["products"]["10m"]["width"], 40)  # 400m / 10m = 40px
        self.assertEqual(dual["products"]["10m"]["height"], 40)
        self.assertEqual(dual["products"]["20m"]["width"], 20)  # 400m / 20m = 20px
        self.assertEqual(dual["products"]["20m"]["height"], 20)

    def test_corrupted_all_nodata_or_wrong_bands_rejected(self) -> None:
        # All-nodata raster must fail
        nodata_tif = write_synthetic_geotiff_fixture(
            self.tmp_dir / "all_nodata.tif",
            tile_geom_utm=self.tile_utm,
            resolution_m=10.0,
            band_names=BANDS_10M,
            all_nodata=True,
        )
        res_nd = validate_raster_product(nodata_tif, "10m", self.tile_utm, tile_crs="EPSG:32644")
        self.assertEqual(res_nd["status"], "FAILED")
        self.assertFalse(res_nd["passed"])

        # Constant-value raster must fail
        const_tif = write_synthetic_geotiff_fixture(
            self.tmp_dir / "constant.tif",
            tile_geom_utm=self.tile_utm,
            resolution_m=10.0,
            band_names=BANDS_10M,
            constant_values=True,
        )
        res_const = validate_raster_product(const_tif, "10m", self.tile_utm, tile_crs="EPSG:32644")
        self.assertEqual(res_const["status"], "FAILED")
        self.assertFalse(res_const["passed"])

        # Wrong band ordering/count must fail
        wrong_bands_tif = write_synthetic_geotiff_fixture(
            self.tmp_dir / "wrong_bands.tif",
            tile_geom_utm=self.tile_utm,
            resolution_m=10.0,
            band_names=("B4", "B3", "B2"),
        )
        res_wb = validate_raster_product(wrong_bands_tif, "10m", self.tile_utm, tile_crs="EPSG:32644")
        self.assertEqual(res_wb["status"], "FAILED")
        self.assertFalse(res_wb["passed"])

    def test_offline_download_adapter_and_drive_stub(self) -> None:
        stage_dir = self.tmp_dir / "stage"
        dest_dir = self.tmp_dir / "dest"
        fname_10m = f"{self.tile_id}_S2_SR_10m_20240601_20241231.tif"
        write_synthetic_geotiff_fixture(
            stage_dir / fname_10m,
            tile_geom_utm=self.tile_utm,
            resolution_m=10.0,
            band_names=BANDS_10M,
        )

        adapter = OfflineLocalFixtureRecoveryAdapter(staging_dir=stage_dir)
        self.assertFalse(adapter.is_network_enabled())
        rec = adapter.recover_product(
            tile_id=self.tile_id,
            product_key="10m",
            expected_filename=fname_10m,
            destination_dir=dest_dir,
            tile_geom=self.tile_utm,
            tile_crs="EPSG:32644",
        )
        self.assertEqual(rec["status"], "VALIDATED")
        self.assertEqual(rec["source_type"], "LOCAL_OFFLINE_STAGE")
        self.assertFalse(rec["live_drive_download"])
        self.assertTrue(Path(rec["local_path"]).is_file())
        self.assertEqual(len(rec["sha256"]), 64)

        # Missing file in offline adapter -> BLOCKED
        rec_missing = adapter.recover_product(
            tile_id=self.tile_id,
            product_key="20m",
            expected_filename="missing_20m.tif",
            destination_dir=dest_dir,
            tile_geom=self.tile_utm,
            tile_crs="EPSG:32644",
        )
        self.assertEqual(rec_missing["status"], "BLOCKED")

        # Live Google Drive stub in offline sandbox -> BLOCKED
        drive_stub = GoogleDriveAuthenticatedAdapterStub()
        self.assertFalse(drive_stub.is_network_enabled())
        stub_res = drive_stub.recover_product(
            tile_id=self.tile_id,
            product_key="10m",
            expected_filename=fname_10m,
            destination_dir=dest_dir,
            tile_geom=self.tile_utm,
            tile_crs="EPSG:32644",
        )
        self.assertEqual(stub_res["status"], "BLOCKED")
        self.assertFalse(stub_res["live_drive_download"])

    def test_database_creation_and_strict_status_transitions(self) -> None:
        db_file = self.tmp_dir / "test_status.db"
        mgr = StatusManager(db_path=db_file)
        tables = mgr.list_tables()
        for expected_table in (
            "administrative_units",
            "dataset_catalogue",
            "export_tasks",
            "processing_runs",
            "raster_outputs",
            "satellite_scenes",
            "schema_migrations",
            "status_history",
            "tiles",
            "validation_results",
        ):
            self.assertIn(expected_table, tables)

        mgr.register_tile(
            tile_id=self.tile_id,
            grid_crs="EPSG:32644",
            bounds={"minx": 300000.0, "miny": 1750000.0, "maxx": 300400.0, "maxy": 1750400.0},
            geometry_wkt=self.tile_utm.wkt,
            area_projected_m2=160000.0,
            area_equal_area_m2=160000.0,
            intersects_ap=True,
            fully_contained_in_ap=True,
            is_state_border_tile=False,
        )
        mgr.create_processing_run(
            run_id="RUN_UNIT_001",
            start_date="2024-06-01",
            end_date="2024-12-31",
            collection_id="COPERNICUS/S2_SR_HARMONIZED",
            config_dict={"mode": "unit_test"},
            execution_mode="OFFLINE",
        )
        # Duplicate run_id must be rejected to protect history
        with self.assertRaises(DatabaseStatusError):
            mgr.create_processing_run(
                run_id="RUN_UNIT_001",
                start_date="2024-06-01",
                end_date="2024-12-31",
                collection_id="COPERNICUS/S2_SR_HARMONIZED",
                config_dict={},
            )

        # Cannot jump directly to VALIDATED without a downloaded file
        r10 = write_synthetic_geotiff_fixture(
            self.tmp_dir / "db_10m.tif",
            tile_geom_utm=self.tile_utm,
            resolution_m=10.0,
            band_names=BANDS_10M,
        )
        r20 = write_synthetic_geotiff_fixture(
            self.tmp_dir / "db_20m.tif",
            tile_geom_utm=self.tile_utm,
            resolution_m=20.0,
            band_names=BANDS_20M,
        )
        val_10 = validate_raster_product(r10, "10m", self.tile_utm, tile_crs="EPSG:32644")
        val_20 = validate_raster_product(r20, "20m", self.tile_utm, tile_crs="EPSG:32644")

        with self.assertRaises(DatabaseStatusError):
            mgr.record_product_validation("RUN_UNIT_001", self.tile_id, "10m", "2024-06-01_2024-12-31", val_10)

        # Record download for 10m and validate 10m -> tile aggregate is still NOT VALIDATED because 20m is missing
        mgr.record_product_download("RUN_UNIT_001", self.tile_id, "10m", "2024-06-01_2024-12-31", r10)
        mgr.record_product_validation("RUN_UNIT_001", self.tile_id, "10m", "2024-06-01_2024-12-31", val_10)
        tile_state_1 = mgr.get_tile_status(self.tile_id)
        self.assertNotEqual(tile_state_1["current_status"], "VALIDATED")

        # Now download and validate 20m -> tile aggregate transitions to VALIDATED
        mgr.record_product_download("RUN_UNIT_001", self.tile_id, "20m", "2024-06-01_2024-12-31", r20)
        mgr.record_product_validation("RUN_UNIT_001", self.tile_id, "20m", "2024-06-01_2024-12-31", val_20)
        tile_state_2 = mgr.get_tile_status(self.tile_id)
        self.assertEqual(tile_state_2["current_status"], "VALIDATED")

        history = mgr.get_status_history(self.tile_id)
        self.assertGreaterEqual(len(history), 5)

    def test_protected_manifest_verifier_error_and_pass_handling(self) -> None:
        sample_file = self.tmp_dir / "protected_sample.txt"
        sample_file.write_bytes(b"AP_COTTON_V1_PROTECTED_TEST_BYTES")
        expected_sha = hashlib.sha256(sample_file.read_bytes()).hexdigest().upper()
        expected_size = sample_file.stat().st_size

        # 1. Valid manifest entry -> exit code 0, VERIFIED
        valid_manifest = self.tmp_dir / "valid_baseline.tsv"
        valid_manifest.write_text(f"{expected_sha}\t{expected_size}\t{sample_file}\n", encoding="utf-8")
        code_ok, rep_ok = verify_protected_manifest(valid_manifest, self.tmp_dir)
        self.assertEqual(code_ok, 0)
        self.assertEqual(rep_ok["status"], "VERIFIED")
        self.assertEqual(rep_ok["matched_files"], 1)
        self.assertEqual(rep_ok["mismatched_files"], 0)
        self.assertEqual(rep_ok["missing_files"], 0)
        self.assertEqual(rep_ok["malformed_entries"], 0)

        # 2. Mismatched SHA-256 -> exit code 1, FAILED
        bad_sha_manifest = self.tmp_dir / "bad_sha.tsv"
        bad_sha_manifest.write_text(f"{'0' * 64}\t{expected_size}\t{sample_file}\n", encoding="utf-8")
        code_mismatch, rep_mismatch = verify_protected_manifest(bad_sha_manifest, self.tmp_dir)
        self.assertEqual(code_mismatch, 1)
        self.assertEqual(rep_mismatch["status"], "FAILED")
        self.assertEqual(rep_mismatch["mismatched_files"], 1)

        # 3. Missing protected file -> exit code 1, FAILED
        missing_file_manifest = self.tmp_dir / "missing_file.tsv"
        missing_file_manifest.write_text(
            f"{expected_sha}\t{expected_size}\t{self.tmp_dir / 'absent.txt'}\n", encoding="utf-8"
        )
        code_missing, rep_missing = verify_protected_manifest(missing_file_manifest, self.tmp_dir)
        self.assertEqual(code_missing, 1)
        self.assertEqual(rep_missing["status"], "FAILED")
        self.assertEqual(rep_missing["missing_files"], 1)

        # 4. Malformed manifest entry -> exit code 1, FAILED
        malformed_manifest = self.tmp_dir / "malformed.tsv"
        malformed_manifest.write_text("NOT_A_VALID_SHA256\tnot_an_int\n", encoding="utf-8")
        code_mal, rep_mal = verify_protected_manifest(malformed_manifest, self.tmp_dir)
        self.assertEqual(code_mal, 1)
        self.assertEqual(rep_mal["status"], "FAILED")
        self.assertEqual(rep_mal["malformed_entries"], 1)

        # 5. Missing manifest file itself -> exit code 2, BLOCKED
        code_no_man, rep_no_man = verify_protected_manifest(self.tmp_dir / "no_such_manifest.tsv", self.tmp_dir)
        self.assertEqual(code_no_man, 2)
        self.assertEqual(rep_no_man["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
