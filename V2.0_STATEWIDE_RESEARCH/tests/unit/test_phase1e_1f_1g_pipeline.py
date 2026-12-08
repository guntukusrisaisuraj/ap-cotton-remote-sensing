"""Comprehensive automated unit test suite for Phases 1E, 1F, and 1G of AP Cotton V2.0.

Covers all 24 mandatory testing scenarios:
1.  Manifest generation (20 primary products = 10 x 10m + 10 x 20m across 5 tiles x 2 windows).
2.  Manifest SHA-256 checksum verification (`verify_manifest_integrity`).
3.  Manifest tampering rejection (`Phase1PipelineError` when payload is modified).
4.  Tile ID validation (exact 5 authoritative pilot tiles).
5.  Temporal window validation (`WINDOW_A` 2024-09-01..2024-10-15, `WINDOW_B` 2024-10-16..2024-11-30).
6.  Band configuration validation (`10m`: B2,B3,B4,B8; `20m`: B5,B6,B7,B8A,B11,B12).
7.  Export approval enforcement (rejects unapproved manifests, rejects `REVIEW_REQUIRED` / `INSUFFICIENT_OBSERVATIONS` without explicit Ready status, requires both `--enable-live-ee` and `--confirm-submit`).
8.  Duplicate task prevention on restart or repeated submission.
9.  Task polling (`READY`, `RUNNING`, `COMPLETED`, `FAILED`, `CANCELLED`, `UNKNOWN` — never converting `UNKNOWN` to `COMPLETED`).
10. Task status transitions and append-only `phase1f_task_history`.
11. Retry/recovery behavior after `FAILED` or `CANCELLED` task (`retry_count` incremented).
12. Download integrity (atomic `.part` staging, rejects missing/empty files).
13. SHA-256 generation from actual file bytes.
14. Raster CRS validation (`EPSG:32644`).
15. Raster band-count and band-description validation.
16. Raster resolution and snapped `crsTransform` validation.
17. Nodata validation.
18. All-nodata rejection.
19. Constant-raster rejection.
20. Geometry footprint consistency.
21. 10 m / 20 m nested 2:1 grid spatial alignment (`verify_10m_20m_spatial_consistency`).
22. Partial-border tile handling (`AP_TILE_R0001_C0015` Chittoor clipped polygon valid-pixel fraction via `compute_clipped_polygon_valid_pixel_fraction`).
23. Database 12-state lifecycle transitions (`MANIFEST_PREPARED` through `VALIDATED` / `VALIDATION_FAILED` / `DOWNLOAD_FAILED`).
24. No false `VALIDATED` state when EE task is only `EXPORT_COMPLETED` or local file is missing/invalid.
"""
from __future__ import annotations

import copy
import gc
import json
import math
from pathlib import Path
import shutil
import tempfile
import unittest
from typing import Any, Dict, List

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from shapely.geometry import Polygon, box

from database.status_manager import StatusManager
from processing.geometry.geometry_utils import transform_geometry_crs
from processing.raster.download_adapter import OfflineLocalFixtureRecoveryAdapter
from processing.satellite.phase1_master_pipeline import (
    AUTHORITATIVE_PILOT_TILES,
    BANDS_10M,
    BANDS_20M,
    LIFECYCLE_STATES,
    PRIMARY_EXPORT_WINDOWS,
    TEMPORAL_WINDOWS,
    Phase1PipelineError,
    compute_aligned_export_grid_spec,
    compute_canonical_manifest_sha256,
    compute_clipped_polygon_valid_pixel_fraction,
    download_and_validate_phase1g_products,
    evaluate_window_suitability,
    poll_phase1f_tasks,
    prepare_phase1e_exports,
    record_manifest_user_approval,
    submit_phase1f_approved_exports,
    validate_lifecycle_transition,
    verify_10m_20m_spatial_consistency,
    verify_manifest_integrity,
)


class FakeEarthEngineSubmissionAdapter:
    """In-memory mock adapter simulating Earth Engine task submission and status polling."""

    def __init__(self) -> None:
        self.submitted_configs: List[Dict[str, Any]] = []
        self.task_states: Dict[str, Dict[str, Any]] = {}
        self._counter = 100

    def is_live(self) -> bool:
        return True

    def initialize(self) -> Dict[str, Any]:
        return {"initialized": True, "reason": None}

    def submit_export_task(self, export_config: Dict[str, Any], confirm_export: bool = True) -> Dict[str, Any]:
        self._counter += 1
        task_id = f"FAKE_EE_TASK_{self._counter}"
        self.submitted_configs.append(copy.deepcopy(export_config))
        self.task_states[task_id] = {
            "task_id": task_id,
            "state": "READY",
            "description": export_config.get("description", ""),
            "error_message": None,
        }
        return {
            "task_submitted_live": True,
            "task_id": task_id,
            "state": "READY",
            "description": export_config.get("description", ""),
        }

    def poll_tasks_by_id(self, task_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        out: Dict[str, Dict[str, Any]] = {}
        for tid in task_ids:
            if tid in self.task_states:
                out[tid] = copy.deepcopy(self.task_states[tid])
            else:
                out[tid] = {
                    "task_id": tid,
                    "state": "UNKNOWN",
                    "description": None,
                    "error_message": "Task ID not found in FakeEarthEngineSubmissionAdapter",
                }
        return out


def _write_synthetic_valid_raster(
    path: Path,
    crs_str: str,
    transform_list: List[float],
    width: int,
    height: int,
    bands: List[str],
    nodata: float = -9999.0,
    all_nodata: bool = False,
    constant_val: float | None = None,
    mask_outside_polygon: Any | None = None,
) -> Path:
    """Create a synthetic GeoTIFF matching exact CRS, Affine transform, dimensions, and bands."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Earth Engine crsTransform is [xScale, xShearing, xTranslation, yShearing, yScale, yTranslation]
    aff = Affine(
        transform_list[0],
        transform_list[1],
        transform_list[2],
        transform_list[3],
        transform_list[4],
        transform_list[5],
    )
    rng = np.random.default_rng(42)
    profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": len(bands),
        "dtype": "float32",
        "crs": crs_str,
        "transform": aff,
        "nodata": nodata,
    }
    with rasterio.open(path, "w", **profile) as dst:
        for idx, bname in enumerate(bands, start=1):
            if all_nodata:
                arr = np.full((height, width), nodata, dtype=np.float32)
            elif constant_val is not None:
                arr = np.full((height, width), constant_val, dtype=np.float32)
            else:
                arr = rng.uniform(0.05, 0.45, size=(height, width)).astype(np.float32)
            if mask_outside_polygon is not None:
                outside_mask = geometry_mask(
                    [mask_outside_polygon],
                    out_shape=(height, width),
                    transform=aff,
                    invert=False,
                )
                arr[outside_mask] = nodata
            dst.write(arr, idx)
            dst.set_band_description(idx, bname)
    return path


class TestPhase1E1F1GPipeline(unittest.TestCase):
    """Tests all 24 mandatory scenarios for Phases 1E, 1F, and 1G."""

    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="phase1e_1f_1g_test_"))
        self.db_path = self.tmp_dir / "test_status.db"
        self.mgr = StatusManager(db_path=self.db_path)

        self.manifest_path = self.tmp_dir / "phase1e_export_manifest.json"
        self.suitability_path = self.tmp_dir / "phase1e_temporal_suitability.json"
        self.inventory_csv = self.tmp_dir / "phase1e_export_inventory.csv"
        self.registry_json = self.tmp_dir / "phase1f_export_task_registry.json"
        self.history_csv = self.tmp_dir / "phase1f_export_task_history.csv"
        self.val_json = self.tmp_dir / "phase1g_raster_validation.json"
        self.val_csv = self.tmp_dir / "phase1g_raster_inventory.csv"
        self.checksums_path = self.tmp_dir / "phase1g_checksums.sha256"
        self.staging_dir = self.tmp_dir / "staging_downloads"
        self.rasters_root = self.tmp_dir / "rasters"
        self.staging_dir.mkdir(parents=True, exist_ok=True)

        # Prepare Phase 1E manifest in offline sandbox mode (uses authoritative gpkg + phase1d json)
        self.manifest_dict = prepare_phase1e_exports(
            manifest_out_path=self.manifest_path,
            suitability_out_path=self.suitability_path,
            inventory_csv_path=self.inventory_csv,
            enable_live_ee=False,
            status_manager=self.mgr,
        )

    def tearDown(self) -> None:
        self.mgr = None  # type: ignore[assignment]
        gc.collect()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _promote_all_products_to_ready_for_test(self) -> str:
        """Helper for Phase 1F/1G unit tests: simulate live EE subwindow suitability measurement
        having classified all 20 products as `READY_FOR_EXPORT_PREPARATION`, recompute canonical
        SHA-256, and update both manifest JSON and SQLite.
        """
        m_data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        for p in m_data["export_products"]:
            p["clear_pixel_coverage"] = 0.995
            p["mean_usable_observations"] = 4.2
            p["suitability_classification"] = "READY_FOR_EXPORT_PREPARATION"
            p["suitability_reasons"] = ["Simulated live EE suitability pass for unit testing."]
        m_data["summary"]["ready_for_export_preparation_count"] = 20
        m_data["summary"]["review_required_count"] = 0
        new_sha = compute_canonical_manifest_sha256(m_data)
        m_data["manifest_sha256"] = new_sha
        self.manifest_path.write_text(json.dumps(m_data, indent=2), encoding="utf-8")

        with self.mgr._connect() as conn:
            conn.execute(
                "UPDATE phase1e_manifests SET manifest_sha256 = ?, ready_products = 20 WHERE manifest_id = ?",
                (new_sha, m_data["manifest_id"]),
            )
            conn.execute(
                "UPDATE phase1_export_products SET manifest_sha256 = ?, suitability_classification = 'READY_FOR_EXPORT_PREPARATION'",
                (new_sha,),
            )
            conn.commit()
        return new_sha

    # ------------------------------------------------------------------
    # 1. Manifest generation
    # ------------------------------------------------------------------
    def test_01_manifest_generation_produces_20_primary_products(self) -> None:
        self.assertTrue(self.manifest_path.is_file())
        self.assertTrue(self.suitability_path.is_file())
        self.assertTrue(self.inventory_csv.is_file())

        products = self.manifest_dict["export_products"]
        self.assertEqual(len(products), 20)
        count_10m = sum(1 for p in products if p["product_resolution"] == "10m")
        count_20m = sum(1 for p in products if p["product_resolution"] == "20m")
        self.assertEqual(count_10m, 10)
        self.assertEqual(count_20m, 10)
        self.assertEqual(self.manifest_dict["exports_submitted"], 0)
        self.assertEqual(self.manifest_dict["tasks_created"], 0)

    # ------------------------------------------------------------------
    # 2. Manifest SHA-256 checksum verification
    # ------------------------------------------------------------------
    def test_02_manifest_checksum_verification(self) -> None:
        sha = self.manifest_dict["manifest_sha256"]
        self.assertEqual(len(sha), 64)
        loaded_dict = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        computed_sha = verify_manifest_integrity(loaded_dict, expected_sha256=sha)
        self.assertEqual(computed_sha, sha)

    # ------------------------------------------------------------------
    # 3. Manifest tampering rejection
    # ------------------------------------------------------------------
    def test_03_manifest_tampering_rejection(self) -> None:
        original_sha = self.manifest_dict["manifest_sha256"]
        tampered = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        tampered["export_products"][0]["scale_meters"] = 30.0

        with self.assertRaises(Phase1PipelineError) as ctx:
            verify_manifest_integrity(tampered, expected_sha256=original_sha)
        self.assertIn("tampering", str(ctx.exception).lower())

    # ------------------------------------------------------------------
    # 4. Tile ID validation
    # ------------------------------------------------------------------
    def test_04_tile_id_validation_matches_authoritative_5_tiles(self) -> None:
        expected_tiles = set(AUTHORITATIVE_PILOT_TILES)
        manifest_tiles = {p["tile_id"] for p in self.manifest_dict["export_products"]}
        self.assertEqual(manifest_tiles, expected_tiles)
        self.assertEqual(
            expected_tiles,
            {
                "AP_TILE_R0036_C0019",
                "AP_TILE_R0046_C0034",
                "AP_TILE_R0025_C0001",
                "AP_TILE_R0037_C0028",
                "AP_TILE_R0001_C0015",
            },
        )

    # ------------------------------------------------------------------
    # 5. Temporal window validation
    # ------------------------------------------------------------------
    def test_05_temporal_window_validation(self) -> None:
        windows_seen = {p["temporal_window"] for p in self.manifest_dict["export_products"]}
        self.assertEqual(windows_seen, set(PRIMARY_EXPORT_WINDOWS))
        for p in self.manifest_dict["export_products"]:
            if p["temporal_window"] == "WINDOW_A":
                self.assertEqual(p["date_start"], "2024-09-01")
                self.assertEqual(p["date_end_inclusive"], "2024-10-15")
                self.assertEqual(p["date_end_exclusive_ee_filterDate"], "2024-10-16")
            elif p["temporal_window"] == "WINDOW_B":
                self.assertEqual(p["date_start"], "2024-10-16")
                self.assertEqual(p["date_end_inclusive"], "2024-11-30")
                self.assertEqual(p["date_end_exclusive_ee_filterDate"], "2024-12-01")

    # ------------------------------------------------------------------
    # 6. Band configuration validation
    # ------------------------------------------------------------------
    def test_06_band_configuration_validation(self) -> None:
        for p in self.manifest_dict["export_products"]:
            if p["product_resolution"] == "10m":
                self.assertEqual(tuple(p["spectral_bands"]), BANDS_10M)
                self.assertEqual(p["scale_meters"], 10.0)
            else:
                self.assertEqual(tuple(p["spectral_bands"]), BANDS_20M)
                self.assertEqual(p["scale_meters"], 20.0)

    # ------------------------------------------------------------------
    # 7. Export approval enforcement
    # ------------------------------------------------------------------
    def test_07_export_approval_enforcement_blocks_unapproved_and_non_ready_products(self) -> None:
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sha = self.manifest_dict["manifest_sha256"]

        # 7a: Rejects when enable_live_ee or confirm_submit is False
        with self.assertRaises(Phase1PipelineError):
            submit_phase1f_approved_exports(
                manifest_path=self.manifest_path,
                expected_manifest_sha256=sha,
                enable_live_ee=False,
                confirm_submit=True,
                live_adapter=fake_ee,
                status_manager=self.mgr,
            )

        # 7b: Rejects when manifest has not been approved yet
        with self.assertRaises(Phase1PipelineError) as ctx_unapp:
            submit_phase1f_approved_exports(
                manifest_path=self.manifest_path,
                expected_manifest_sha256=sha,
                enable_live_ee=True,
                confirm_submit=True,
                live_adapter=fake_ee,
                status_manager=self.mgr,
            )
        self.assertIn("approval_record", str(ctx_unapp.exception).lower())

        # 7c: Rejects approval when products are in REVIEW_REQUIRED (not READY_FOR_EXPORT_PREPARATION)
        with self.assertRaises(Phase1PipelineError) as ctx_rev:
            record_manifest_user_approval(
                manifest_path=self.manifest_path,
                expected_manifest_sha256=sha,
                approved_by="unit_test_user",
                status_manager=self.mgr,
            )
        self.assertIn("REVIEW_REQUIRED", str(ctx_rev.exception))
        self.assertEqual(len(fake_ee.submitted_configs), 0)

    # ------------------------------------------------------------------
    # 8. Duplicate task prevention
    # ------------------------------------------------------------------
    def test_08_duplicate_task_prevention_on_repeated_submission(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        target_id = "EXP_AP_TILE_R0036_C0019_WINDOW_A_10m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[target_id],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        res1 = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        self.assertEqual(res1["submitted_count"], 1)
        self.assertEqual(res1["skipped_duplicate_count"], 0)

        # Second call with same approved manifest must skip duplicate submission
        res2 = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        self.assertEqual(res2["submitted_count"], 0)
        self.assertEqual(res2["skipped_duplicate_count"], 1)
        self.assertEqual(len(fake_ee.submitted_configs), 1)

    # ------------------------------------------------------------------
    # 9. Task polling (including UNKNOWN never becoming COMPLETED)
    # ------------------------------------------------------------------
    def test_09_task_polling_handles_ready_running_unknown_completed(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        target_id = "EXP_AP_TILE_R0046_C0034_WINDOW_B_10m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[target_id],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        task_id = sub["submitted_tasks"][0]["ee_task_id"]

        # Simulate RUNNING
        fake_ee.task_states[task_id]["state"] = "RUNNING"
        poll1 = poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)
        self.assertEqual(poll1["tasks"][0]["new_lifecycle_state"], "EXPORT_RUNNING")

        # Simulate UNKNOWN (e.g. transient API lookup miss) -> MUST NOT become EXPORT_COMPLETED or VALIDATED
        del fake_ee.task_states[task_id]
        poll_unk = poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)
        self.assertEqual(poll_unk["tasks"][0]["ee_task_state"], "UNKNOWN")
        self.assertEqual(poll_unk["tasks"][0]["new_lifecycle_state"], "EXPORT_RUNNING")

        # Simulate COMPLETED -> transitions to EXPORT_COMPLETED (not VALIDATED)
        fake_ee.task_states[task_id] = {"task_id": task_id, "state": "COMPLETED", "error_message": None}
        poll_done = poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)
        self.assertEqual(poll_done["tasks"][0]["new_lifecycle_state"], "EXPORT_COMPLETED")

    # ------------------------------------------------------------------
    # 10. Task status transitions & append-only history
    # ------------------------------------------------------------------
    def test_10_task_status_transitions_recorded_in_append_only_history(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        target_id = "EXP_AP_TILE_R0025_C0001_WINDOW_B_20m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[target_id],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        t_id = sub["submitted_tasks"][0]["ee_task_id"]
        fake_ee.task_states[t_id]["state"] = "RUNNING"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        with self.mgr._connect() as conn:
            hist = conn.execute(
                "SELECT new_lifecycle_state FROM phase1f_task_history WHERE export_id = ? ORDER BY history_id ASC",
                (target_id,),
            ).fetchall()
        states = [r["new_lifecycle_state"] for r in hist]
        self.assertEqual(states, ["AWAITING_APPROVAL", "APPROVED", "EXPORT_SUBMITTED", "EXPORT_RUNNING"])

    # ------------------------------------------------------------------
    # 11. Retry/recovery behavior after FAILED task
    # ------------------------------------------------------------------
    def test_11_retry_recovery_after_failed_task_increments_retry_count(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        target_id = "EXP_AP_TILE_R0037_C0028_WINDOW_A_10m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[target_id],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub1 = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        t1 = sub1["submitted_tasks"][0]["ee_task_id"]
        self.assertEqual(sub1["submitted_tasks"][0]["retry_count"], 0)

        # Simulate FAILED task in EE
        fake_ee.task_states[t1]["state"] = "FAILED"
        fake_ee.task_states[t1]["error_message"] = "Simulated Earth Engine memory limit exceeded"
        poll_fail = poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)
        self.assertEqual(poll_fail["tasks"][0]["ee_task_state"], "FAILED")
        # Product reverts to APPROVED so retry submission can proceed cleanly
        self.assertEqual(poll_fail["tasks"][0]["new_lifecycle_state"], "APPROVED")

        # Re-submit -> should succeed and increment retry_count to 1
        sub2 = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        self.assertEqual(sub2["submitted_count"], 1)
        self.assertEqual(sub2["submitted_tasks"][0]["retry_count"], 1)
        self.assertNotEqual(sub2["submitted_tasks"][0]["ee_task_id"], t1)

    # ------------------------------------------------------------------
    # 12 & 13. Download integrity and SHA-256 generation from actual bytes
    # ------------------------------------------------------------------
    def test_12_and_13_download_integrity_and_sha256_generation(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        pair_ids = [
            "EXP_AP_TILE_R0036_C0019_WINDOW_A_10m",
            "EXP_AP_TILE_R0036_C0019_WINDOW_A_20m",
        ]
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=pair_ids,
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        for t in sub["submitted_tasks"]:
            fake_ee.task_states[t["ee_task_id"]]["state"] = "COMPLETED"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        # Write valid synthetic rasters into staging_dir
        m_data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        for p in m_data["export_products"]:
            if p["export_id"] in pair_ids:
                _write_synthetic_valid_raster(
                    path=self.staging_dir / p["output_filename"],
                    crs_str=p["crs"],
                    transform_list=p["crs_transform"],
                    width=p["expected_image_dimensions"]["width_px"],
                    height=p["expected_image_dimensions"]["height_px"],
                    bands=p["spectral_bands"],
                )

        adapter = OfflineLocalFixtureRecoveryAdapter(self.staging_dir)
        val_res = download_and_validate_phase1g_products(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            download_adapter=adapter,
            rasters_root_dir=self.rasters_root,
            validation_json_path=self.val_json,
            inventory_csv_path=self.val_csv,
            checksums_sha256_path=self.checksums_path,
            status_manager=self.mgr,
            export_ids_filter=pair_ids,
        )
        self.assertEqual(val_res["validated_count"], 2)
        self.assertEqual(val_res["validation_failed_count"], 0)
        checksum_text = self.checksums_path.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(checksum_text), 2)
        for line in checksum_text:
            parts = line.split("  ")
            self.assertEqual(len(parts[0]), 64)
            self.assertTrue(Path(parts[1]).is_file())

    def test_13_sha256_generation_matches_actual_file_bytes(self) -> None:
        import hashlib
        p = self.manifest_dict["export_products"][0]
        r_path = _write_synthetic_valid_raster(
            path=self.tmp_dir / p["output_filename"],
            crs_str=p["crs"],
            transform_list=p["crs_transform"],
            width=p["expected_image_dimensions"]["width_px"],
            height=p["expected_image_dimensions"]["height_px"],
            bands=p["spectral_bands"],
        )
        expected_sha = hashlib.sha256(r_path.read_bytes()).hexdigest()
        from processing.raster.raster_validator import compute_file_sha256
        self.assertEqual(compute_file_sha256(r_path), expected_sha)
        self.assertEqual(len(expected_sha), 64)

    # ------------------------------------------------------------------
    # 14. Raster CRS validation
    # ------------------------------------------------------------------
    def test_14_raster_crs_validation_rejects_wrong_crs(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        eid = "EXP_AP_TILE_R0036_C0019_WINDOW_A_10m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[eid],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        fake_ee.task_states[sub["submitted_tasks"][0]["ee_task_id"]]["state"] = "COMPLETED"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        p = next(x for x in self.manifest_dict["export_products"] if x["export_id"] == eid)
        # Write raster with wrong CRS (EPSG:32643 instead of EPSG:32644)
        _write_synthetic_valid_raster(
            path=self.staging_dir / p["output_filename"],
            crs_str="EPSG:32643",
            transform_list=p["crs_transform"],
            width=p["expected_image_dimensions"]["width_px"],
            height=p["expected_image_dimensions"]["height_px"],
            bands=p["spectral_bands"],
        )
        adapter = OfflineLocalFixtureRecoveryAdapter(self.staging_dir)
        res = download_and_validate_phase1g_products(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            download_adapter=adapter,
            rasters_root_dir=self.rasters_root,
            validation_json_path=self.val_json,
            inventory_csv_path=self.val_csv,
            checksums_sha256_path=self.checksums_path,
            status_manager=self.mgr,
            export_ids_filter=[eid],
        )
        self.assertEqual(res["validated_count"], 0)
        self.assertEqual(res["validation_failed_count"], 1)
        self.assertEqual(res["product_results"][0]["lifecycle_state"], "VALIDATION_FAILED")

    # ------------------------------------------------------------------
    # 15. Raster band-count validation
    # ------------------------------------------------------------------
    def test_15_raster_band_count_validation_rejects_missing_band(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        eid = "EXP_AP_TILE_R0036_C0019_WINDOW_A_20m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[eid],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        fake_ee.task_states[sub["submitted_tasks"][0]["ee_task_id"]]["state"] = "COMPLETED"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        p = next(x for x in self.manifest_dict["export_products"] if x["export_id"] == eid)
        # Write only 4 bands instead of 6 required 20m bands
        _write_synthetic_valid_raster(
            path=self.staging_dir / p["output_filename"],
            crs_str=p["crs"],
            transform_list=p["crs_transform"],
            width=p["expected_image_dimensions"]["width_px"],
            height=p["expected_image_dimensions"]["height_px"],
            bands=["B5", "B6", "B7", "B8A"],
        )
        adapter = OfflineLocalFixtureRecoveryAdapter(self.staging_dir)
        res = download_and_validate_phase1g_products(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            download_adapter=adapter,
            rasters_root_dir=self.rasters_root,
            validation_json_path=self.val_json,
            inventory_csv_path=self.val_csv,
            checksums_sha256_path=self.checksums_path,
            status_manager=self.mgr,
            export_ids_filter=[eid],
        )
        self.assertEqual(res["validated_count"], 0)
        self.assertEqual(res["validation_failed_count"], 1)

    # ------------------------------------------------------------------
    # 16. Raster resolution validation
    # ------------------------------------------------------------------
    def test_16_raster_resolution_validation_rejects_wrong_pixel_size(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        eid = "EXP_AP_TILE_R0036_C0019_WINDOW_B_10m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[eid],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        fake_ee.task_states[sub["submitted_tasks"][0]["ee_task_id"]]["state"] = "COMPLETED"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        p = next(x for x in self.manifest_dict["export_products"] if x["export_id"] == eid)
        bad_transform = list(p["crs_transform"])
        bad_transform[0] = 20.0
        bad_transform[4] = -20.0
        _write_synthetic_valid_raster(
            path=self.staging_dir / p["output_filename"],
            crs_str=p["crs"],
            transform_list=bad_transform,
            width=p["expected_image_dimensions"]["width_px"],
            height=p["expected_image_dimensions"]["height_px"],
            bands=p["spectral_bands"],
        )
        adapter = OfflineLocalFixtureRecoveryAdapter(self.staging_dir)
        res = download_and_validate_phase1g_products(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            download_adapter=adapter,
            rasters_root_dir=self.rasters_root,
            validation_json_path=self.val_json,
            inventory_csv_path=self.val_csv,
            checksums_sha256_path=self.checksums_path,
            status_manager=self.mgr,
            export_ids_filter=[eid],
        )
        self.assertEqual(res["validated_count"], 0)
        self.assertEqual(res["validation_failed_count"], 1)

    # ------------------------------------------------------------------
    # 17, 18, 19. Nodata validation, All-nodata rejection, Constant-raster rejection
    # ------------------------------------------------------------------
    def test_17_18_19_nodata_and_all_nodata_and_constant_raster_rejection(self) -> None:
        ready_sha = self._promote_all_products_to_ready_for_test()
        eids = [
            "EXP_AP_TILE_R0046_C0034_WINDOW_A_10m",
            "EXP_AP_TILE_R0046_C0034_WINDOW_A_20m",
        ]
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=eids,
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        for t in sub["submitted_tasks"]:
            fake_ee.task_states[t["ee_task_id"]]["state"] = "COMPLETED"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        p_all_nodata = next(x for x in self.manifest_dict["export_products"] if x["export_id"] == eids[0])
        p_constant = next(x for x in self.manifest_dict["export_products"] if x["export_id"] == eids[1])

        # 18: All-nodata raster
        _write_synthetic_valid_raster(
            path=self.staging_dir / p_all_nodata["output_filename"],
            crs_str=p_all_nodata["crs"],
            transform_list=p_all_nodata["crs_transform"],
            width=p_all_nodata["expected_image_dimensions"]["width_px"],
            height=p_all_nodata["expected_image_dimensions"]["height_px"],
            bands=p_all_nodata["spectral_bands"],
            all_nodata=True,
        )
        # 19: Constant-value raster
        _write_synthetic_valid_raster(
            path=self.staging_dir / p_constant["output_filename"],
            crs_str=p_constant["crs"],
            transform_list=p_constant["crs_transform"],
            width=p_constant["expected_image_dimensions"]["width_px"],
            height=p_constant["expected_image_dimensions"]["height_px"],
            bands=p_constant["spectral_bands"],
            constant_val=0.25,
        )

        adapter = OfflineLocalFixtureRecoveryAdapter(self.staging_dir)
        res = download_and_validate_phase1g_products(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            download_adapter=adapter,
            rasters_root_dir=self.rasters_root,
            validation_json_path=self.val_json,
            inventory_csv_path=self.val_csv,
            checksums_sha256_path=self.checksums_path,
            status_manager=self.mgr,
            export_ids_filter=eids,
        )
        self.assertEqual(res["validated_count"], 0)
        self.assertEqual(res["validation_failed_count"], 2)

    def test_18_all_nodata_raster_rejected_by_validator(self) -> None:
        from processing.raster.raster_validator import validate_raster_product
        p = self.manifest_dict["export_products"][0]
        t_list = p["crs_transform"]
        w = p["expected_image_dimensions"]["width_px"]
        h = p["expected_image_dimensions"]["height_px"]
        tile_poly_utm = box(t_list[2], t_list[5] - h * 10.0, t_list[2] + w * 10.0, t_list[5])
        r_path = _write_synthetic_valid_raster(
            path=self.tmp_dir / p["output_filename"],
            crs_str=p["crs"],
            transform_list=p["crs_transform"],
            width=w,
            height=h,
            bands=p["spectral_bands"],
            all_nodata=True,
        )
        rep = validate_raster_product(
            r_path,
            product_key=p["product_resolution"],
            tile_geom=tile_poly_utm,
            tile_crs="EPSG:32644",
            expected_crs=p["crs"],
        )
        self.assertFalse(rep["passed"])
        self.assertEqual(rep["valid_pixel_fraction"], 0.0)

    def test_19_constant_raster_rejected_by_validator(self) -> None:
        from processing.raster.raster_validator import validate_raster_product
        p = self.manifest_dict["export_products"][0]
        t_list = p["crs_transform"]
        w = p["expected_image_dimensions"]["width_px"]
        h = p["expected_image_dimensions"]["height_px"]
        tile_poly_utm = box(t_list[2], t_list[5] - h * 10.0, t_list[2] + w * 10.0, t_list[5])
        r_path = _write_synthetic_valid_raster(
            path=self.tmp_dir / p["output_filename"],
            crs_str=p["crs"],
            transform_list=p["crs_transform"],
            width=w,
            height=h,
            bands=p["spectral_bands"],
            constant_val=0.33,
        )
        rep = validate_raster_product(
            r_path,
            product_key=p["product_resolution"],
            tile_geom=tile_poly_utm,
            tile_crs="EPSG:32644",
            expected_crs=p["crs"],
        )
        self.assertFalse(rep["passed"])
        self.assertTrue(any("constant" in e.lower() for e in rep["errors"]))

    def test_20_geometry_footprint_consistency_verified(self) -> None:
        p = self.manifest_dict["export_products"][0]
        t_list = p["crs_transform"]
        w = p["expected_image_dimensions"]["width_px"]
        h = p["expected_image_dimensions"]["height_px"]
        tile_poly_utm = box(t_list[2] + 50.0, t_list[5] - h * 10.0 + 50.0, t_list[2] + w * 10.0 - 50.0, t_list[5] - 50.0)
        grid_spec = compute_aligned_export_grid_spec(tile_poly_utm, "EPSG:32644", "EPSG:32644", 20.0)
        self.assertTrue(grid_spec["nested_2_to_1_alignment_verified"])
        self.assertEqual(grid_spec["grids"]["10m"]["width_px"], 2 * grid_spec["grids"]["20m"]["width_px"])
        self.assertEqual(grid_spec["grids"]["10m"]["height_px"], 2 * grid_spec["grids"]["20m"]["height_px"])

    # ------------------------------------------------------------------
    # 20 & 21. Geometry footprint consistency & 10m/20m spatial alignment
    # ------------------------------------------------------------------
    def test_20_and_21_geometry_footprint_and_10m_20m_spatial_alignment(self) -> None:
        p10 = next(
            x
            for x in self.manifest_dict["export_products"]
            if x["export_id"] == "EXP_AP_TILE_R0025_C0001_WINDOW_A_10m"
        )
        p20 = next(
            x
            for x in self.manifest_dict["export_products"]
            if x["export_id"] == "EXP_AP_TILE_R0025_C0001_WINDOW_A_20m"
        )
        r10 = _write_synthetic_valid_raster(
            path=self.tmp_dir / p10["output_filename"],
            crs_str=p10["crs"],
            transform_list=p10["crs_transform"],
            width=p10["expected_image_dimensions"]["width_px"],
            height=p10["expected_image_dimensions"]["height_px"],
            bands=p10["spectral_bands"],
        )
        r20 = _write_synthetic_valid_raster(
            path=self.tmp_dir / p20["output_filename"],
            crs_str=p20["crs"],
            transform_list=p20["crs_transform"],
            width=p20["expected_image_dimensions"]["width_px"],
            height=p20["expected_image_dimensions"]["height_px"],
            bands=p20["spectral_bands"],
        )
        consistency = verify_10m_20m_spatial_consistency(r10, r20)
        self.assertTrue(consistency["consistent"])
        self.assertEqual(len(consistency["errors"]), 0)

    # ------------------------------------------------------------------
    # 22. Partial-border tile handling (Chittoor AP_TILE_R0001_C0015)
    # ------------------------------------------------------------------
    def test_22_partial_border_tile_handling_chittoor_clipped_polygon(self) -> None:
        p_chittoor = next(
            x
            for x in self.manifest_dict["export_products"]
            if x["export_id"] == "EXP_AP_TILE_R0001_C0015_WINDOW_A_10m"
        )
        self.assertTrue(p_chittoor["is_partial_boundary_tile"])
        self.assertAlmostEqual(p_chittoor["actual_tile_area_epsg6933_ha"], 5783.9568, places=3)

        # Create a clipped polygon occupying ~58% of the bounding box in EPSG:32644
        t_list = p_chittoor["crs_transform"]
        w = p_chittoor["expected_image_dimensions"]["width_px"]
        h = p_chittoor["expected_image_dimensions"]["height_px"]
        minx = t_list[2]
        maxy = t_list[5]
        maxx = minx + w * 10.0
        miny = maxy - h * 10.0
        clipped_poly_utm = box(minx, miny + 0.42 * (maxy - miny), maxx, maxy)

        # Write raster where pixels OUTSIDE the clipped AP polygon are NoData (-9999),
        # and pixels INSIDE the clipped AP polygon are 100% valid
        r_path = _write_synthetic_valid_raster(
            path=self.tmp_dir / "chittoor_clipped.tif",
            crs_str="EPSG:32644",
            transform_list=t_list,
            width=w,
            height=h,
            bands=p_chittoor["spectral_bands"],
            mask_outside_polygon=clipped_poly_utm,
        )
        cov = compute_clipped_polygon_valid_pixel_fraction(
            raster_path=r_path,
            tile_geom=clipped_poly_utm,
            tile_crs="EPSG:32644",
        )
        # Valid fraction INSIDE the clipped AP polygon must be 1.0 (100%), even though ~42% of the bbox is NoData!
        self.assertAlmostEqual(cov["valid_pixel_fraction_inside_tile_polygon"], 1.0, places=4)
        self.assertEqual(cov["valid_pixels_outside_tile_polygon"], 0)
        self.assertGreater(cov["pixels_outside_clipped_tile_polygon"], 0)

    # ------------------------------------------------------------------
    # 23 & 24. Database lifecycle transitions & no false VALIDATED state
    # ------------------------------------------------------------------
    def test_23_and_24_database_lifecycle_transitions_and_no_false_validated(self) -> None:
        # 23: Verify allowed and disallowed transitions across the 12-state machine
        validate_lifecycle_transition("MANIFEST_PREPARED", "AWAITING_APPROVAL")
        validate_lifecycle_transition("AWAITING_APPROVAL", "APPROVED")
        validate_lifecycle_transition("APPROVED", "EXPORT_SUBMITTED")
        validate_lifecycle_transition("EXPORT_SUBMITTED", "EXPORT_RUNNING")
        validate_lifecycle_transition("EXPORT_RUNNING", "EXPORT_COMPLETED")
        validate_lifecycle_transition("EXPORT_COMPLETED", "DOWNLOAD_PENDING")
        validate_lifecycle_transition("DOWNLOAD_PENDING", "DOWNLOADED")
        validate_lifecycle_transition("DOWNLOADED", "VALIDATING")
        validate_lifecycle_transition("VALIDATING", "VALIDATED")

        # Cannot jump directly from EXPORT_COMPLETED or DOWNLOADED to VALIDATED without VALIDATING
        with self.assertRaises(Phase1PipelineError):
            validate_lifecycle_transition("EXPORT_COMPLETED", "VALIDATED")
        with self.assertRaises(Phase1PipelineError):
            validate_lifecycle_transition("DOWNLOADED", "VALIDATED")

    def test_24_no_false_validated_state_when_local_file_missing(self) -> None:
        # 24: When an EE task is EXPORT_COMPLETED, but the local file is missing from staging/Drive,
        # Phase 1G must transition to DOWNLOAD_FAILED (never VALIDATED)
        ready_sha = self._promote_all_products_to_ready_for_test()
        eid = "EXP_AP_TILE_R0001_C0015_WINDOW_B_20m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[eid],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        fake_ee.task_states[sub["submitted_tasks"][0]["ee_task_id"]]["state"] = "COMPLETED"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        # Do NOT write any file into staging_dir -> recovery must fail cleanly with DOWNLOAD_FAILED
        adapter = OfflineLocalFixtureRecoveryAdapter(self.staging_dir)
        res = download_and_validate_phase1g_products(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            download_adapter=adapter,
            rasters_root_dir=self.rasters_root,
            validation_json_path=self.val_json,
            inventory_csv_path=self.val_csv,
            checksums_sha256_path=self.checksums_path,
            status_manager=self.mgr,
            export_ids_filter=[eid],
        )
        self.assertEqual(res["validated_count"], 0)
        self.assertEqual(res["download_failed_count"], 1)
        self.assertEqual(res["product_results"][0]["lifecycle_state"], "DOWNLOAD_FAILED")

    # ------------------------------------------------------------------
    # 25. Export Serialization Correction: Single scaling, float32, -9999.0 NoData, formatOptions, mask before median
    # ------------------------------------------------------------------
    def test_25_export_serialization_ee_call_graph_scales_once_float32_and_nodata_format_options(self) -> None:
        from processing.satellite.pilot_workflow import LiveEarthEngineBackendAdapter
        from processing.satellite.sentinel2_pipeline import (
            S2_SR_EXPORT_DTYPE,
            S2_SR_NODATA_VALUE,
            S2_SR_SCALE_FACTOR,
        )

        # Build a call-recording mock Earth Engine module to inspect exact EE operations
        call_log: List[str] = []
        export_calls: List[Dict[str, Any]] = []

        class _MockEEImage:
            def __init__(self, label: str, ops: List[str] | None = None) -> None:
                self.label = label
                self.ops: List[str] = list(ops or [])

            def select(self, bands: Any) -> "_MockEEImage":
                op = f"select({bands})"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def remap(self, from_vals: Any, to_vals: Any, default_val: Any) -> "_MockEEImage":
                op = f"remap({from_vals},{to_vals},{default_val})"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def eq(self, val: Any) -> "_MockEEImage":
                op = f"eq({val})"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def bitwiseAnd(self, val: Any) -> "_MockEEImage":
                op = f"bitwiseAnd({val})"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def And(self, other: Any) -> "_MockEEImage":
                op = "And()"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def updateMask(self, mask: Any) -> "_MockEEImage":
                op = "updateMask(combined_mask)"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def unmask(self, *args: Any, **kwargs: Any) -> "_MockEEImage":
                op = f"unmask({args})"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def multiply(self, factor: float) -> "_MockEEImage":
                op = f"multiply({factor})"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def divide(self, divisor: float) -> "_MockEEImage":
                op = f"divide({divisor})"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def toFloat(self) -> "_MockEEImage":
                op = "toFloat()"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

            def clip(self, geom: Any) -> "_MockEEImage":
                op = "clip(ee_geom)"
                call_log.append(f"{self.label}.{op}")
                return _MockEEImage(self.label, self.ops + [op])

        class _MockEECollection:
            def __init__(self, cid: str) -> None:
                self.cid = cid

            def filterBounds(self, geom: Any) -> "_MockEECollection":
                call_log.append("col.filterBounds")
                return self

            def filterDate(self, start: str, end: str) -> "_MockEECollection":
                call_log.append(f"col.filterDate({start},{end})")
                return self

            def filter(self, flt: Any) -> "_MockEECollection":
                call_log.append("col.filter")
                return self

            def map(self, fn: Any) -> "_MockEECollection":
                call_log.append("col.map(_mask_scene)")
                # Execute scene mask function once on a representative scene
                sample_scene = _MockEEImage("scene")
                masked_scene = fn(sample_scene)
                # Verify scene function never calls multiply/divide or unmask!
                self.scene_ops = masked_scene.ops
                return self

            def median(self) -> _MockEEImage:
                call_log.append("col.median()")
                return _MockEEImage("composite", ["median()"])

        class _MockEETask:
            def start(self) -> None:
                call_log.append("task.start()")

            def status(self) -> Dict[str, Any]:
                return {"id": "MOCK_LIVE_TASK_999", "state": "READY"}

        class _MockEEModule:
            @staticmethod
            def Geometry(geojson: Any) -> Dict[str, Any]:
                return {"geojson": geojson}

            @staticmethod
            def ImageCollection(cid: str) -> _MockEECollection:
                return _MockEECollection(cid)

            class Filter:
                @staticmethod
                def lte(prop: str, val: float) -> Tuple[str, float]:
                    return (prop, val)

            class batch:
                class Export:
                    class image:
                        @staticmethod
                        def toDrive(**kwargs: Any) -> _MockEETask:
                            export_calls.append(kwargs)
                            return _MockEETask()

        adapter = LiveEarthEngineBackendAdapter(allow_export_submission=True)
        adapter._ee = _MockEEModule()
        adapter._initialized = True

        prod = self.manifest_dict["export_products"][0]
        exp_cfg = {
            "export_id": prod["export_id"],
            "tile_id": prod["tile_id"],
            "product_key": prod["product_resolution"],
            "description": f"AP_COTTON_V2_{prod['file_name_prefix']}",
            "drive_folder": prod["destination_configuration"]["drive_folder"],
            "file_name_prefix": prod["file_name_prefix"],
            "expected_filename": prod["output_filename"],
            "bands": prod["spectral_bands"],
            "band_count": prod["band_count"],
            "scale_meters": prod["scale_meters"],
            "crs": prod["crs"],
            "crs_transform": prod["crs_transform"],
            "dimensions": prod["expected_image_dimensions"]["dimensions_ee"],
            "data_type": prod["data_type"],
            "nodata_value": prod["nodata_value"],
            "reflectance_scale_factor": prod["reflectance_scale_factor"],
            "region_geojson_epsg4326": prod["clipping_geometry_reference"]["region_geojson_epsg4326"],
            "file_format": "GeoTIFF",
            "format_options": prod["destination_configuration"]["format_options"],
            "max_pixels": int(1e9),
            "qa60_applied": True,
            "scl_retained_classes": prod["scl_retained_classes"],
            "_filter_spec": {
                "collection_id": prod["collection_id"],
                "start_date": prod["date_start"],
                "end_date": prod["date_end_exclusive_ee_filterDate"],
                "max_cloud_property": "CLOUDY_PIXEL_PERCENTAGE",
                "max_cloud_value": 60.0,
            },
        }

        res = adapter.submit_export_task(exp_cfg)
        self.assertTrue(res["task_submitted_live"])
        self.assertEqual(len(export_calls), 1)
        ek = export_calls[0]
        composite_img: _MockEEImage = ek["image"]

        # 1. Reflectance scaling occurs EXACTLY ONCE across the entire pipeline
        multiply_calls = [c for c in call_log if "multiply(" in c or "divide(" in c]
        self.assertEqual(multiply_calls, [f"composite.multiply({S2_SR_SCALE_FACTOR})"])

        # 2. Output dtype is explicitly cast to float32 (.toFloat()) and clipped to true tile polygon
        self.assertEqual(
            composite_img.ops,
            ["median()", f"multiply({S2_SR_SCALE_FACTOR})", "toFloat()", "clip(ee_geom)"],
        )

        # 3. Unmask is NEVER called before median() or on the composite (preserving true footprint)
        unmask_calls = [c for c in call_log if "unmask(" in c]
        self.assertEqual(unmask_calls, [])

        # 4. Explicit formatOptions NoData configuration (-9999.0) and cloudOptimized=True
        self.assertEqual(ek["formatOptions"], {"cloudOptimized": True, "noData": -9999.0})
        self.assertEqual(prod["data_type"], S2_SR_EXPORT_DTYPE)
        self.assertEqual(prod["nodata_value"], S2_SR_NODATA_VALUE)
        self.assertEqual(prod["reflectance_scale_factor"], S2_SR_SCALE_FACTOR)

    # ------------------------------------------------------------------
    # 26. Export Serialization Validation: Rejects unscaled DN, double-scaled, wrong dtype, wrong NoData, and exterior unmasking
    # ------------------------------------------------------------------
    def test_26_phase1g_validator_rejects_unscaled_dn_double_scaled_wrong_dtype_and_wrong_nodata(self) -> None:
        from processing.raster.raster_validator import validate_raster_product

        p = self.manifest_dict["export_products"][0]
        t_list = p["crs_transform"]
        w = p["expected_image_dimensions"]["width_px"]
        h = p["expected_image_dimensions"]["height_px"]
        tile_poly_utm = box(t_list[2], t_list[5] - h * 10.0, t_list[2] + w * 10.0, t_list[5])
        aff = Affine(t_list[0], t_list[1], t_list[2], t_list[3], t_list[4], t_list[5])
        rng = np.random.default_rng(123)

        # Case A: Unscaled raw DN values (e.g. 1200..4200 instead of 0.12..0.42) -> MUST FAIL
        unscaled_path = self.tmp_dir / "unscaled_dn.tif"
        with rasterio.open(
            unscaled_path,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=len(p["spectral_bands"]),
            dtype="float32",
            crs=p["crs"],
            transform=aff,
            nodata=-9999.0,
        ) as dst:
            for idx, bname in enumerate(p["spectral_bands"], start=1):
                arr = rng.uniform(1200.0, 4200.0, size=(h, w)).astype(np.float32)
                dst.write(arr, idx)
                dst.set_band_description(idx, bname)
        rep_unscaled = validate_raster_product(
            unscaled_path,
            product_key=p["product_resolution"],
            tile_geom=tile_poly_utm,
            tile_crs="EPSG:32644",
            expected_crs=p["crs"],
        )
        self.assertFalse(rep_unscaled["passed"])
        self.assertTrue(any("outside normalized" in e for e in rep_unscaled["errors"]))

        # Case B: Double-scaled reflectance (divided by 10000 twice -> 0.000012..0.000042) -> MUST FAIL
        double_scaled_path = self.tmp_dir / "double_scaled.tif"
        with rasterio.open(
            double_scaled_path,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=len(p["spectral_bands"]),
            dtype="float32",
            crs=p["crs"],
            transform=aff,
            nodata=-9999.0,
        ) as dst:
            for idx, bname in enumerate(p["spectral_bands"], start=1):
                arr = rng.uniform(0.000012, 0.000042, size=(h, w)).astype(np.float32)
                dst.write(arr, idx)
                dst.set_band_description(idx, bname)
        rep_double = validate_raster_product(
            double_scaled_path,
            product_key=p["product_resolution"],
            tile_geom=tile_poly_utm,
            tile_crs="EPSG:32644",
            expected_crs=p["crs"],
        )
        self.assertFalse(rep_double["passed"])
        self.assertTrue(any("double-scaled" in e for e in rep_double["errors"]))

        # Case C: Wrong dtype (uint16 or float64 instead of float32) -> MUST FAIL
        wrong_dtype_path = self.tmp_dir / "wrong_dtype_float64.tif"
        with rasterio.open(
            wrong_dtype_path,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=len(p["spectral_bands"]),
            dtype="float64",
            crs=p["crs"],
            transform=aff,
            nodata=-9999.0,
        ) as dst:
            for idx, bname in enumerate(p["spectral_bands"], start=1):
                arr = rng.uniform(0.10, 0.40, size=(h, w)).astype(np.float64)
                dst.write(arr, idx)
                dst.set_band_description(idx, bname)
        rep_dtype = validate_raster_product(
            wrong_dtype_path,
            product_key=p["product_resolution"],
            tile_geom=tile_poly_utm,
            tile_crs="EPSG:32644",
            expected_crs=p["crs"],
        )
        self.assertFalse(rep_dtype["passed"])
        self.assertTrue(any("Data type mismatch" in e for e in rep_dtype["errors"]))

        # Case D: Wrong NoData metadata (0.0 or None instead of -9999.0) -> MUST FAIL
        wrong_nodata_path = self.tmp_dir / "wrong_nodata.tif"
        with rasterio.open(
            wrong_nodata_path,
            "w",
            driver="GTiff",
            height=h,
            width=w,
            count=len(p["spectral_bands"]),
            dtype="float32",
            crs=p["crs"],
            transform=aff,
            nodata=0.0,
        ) as dst:
            for idx, bname in enumerate(p["spectral_bands"], start=1):
                arr = rng.uniform(0.10, 0.40, size=(h, w)).astype(np.float32)
                dst.write(arr, idx)
                dst.set_band_description(idx, bname)
        rep_nodata = validate_raster_product(
            wrong_nodata_path,
            product_key=p["product_resolution"],
            tile_geom=tile_poly_utm,
            tile_crs="EPSG:32644",
            expected_crs=p["crs"],
        )
        self.assertFalse(rep_nodata["passed"])
        self.assertTrue(any("NoData metadata mismatch" in e for e in rep_nodata["errors"]))

    # ------------------------------------------------------------------
    # 27. Partial Chittoor border tile rejects unmasked exterior pixels & Prakasam WINDOW_A stays REVIEW_REQUIRED
    # ------------------------------------------------------------------
    def test_27_partial_chittoor_rejects_unmasked_exterior_and_prakasam_window_a_stays_review_required(self) -> None:
        # Verify that in the production live suitability evaluation (mean_usable_obs = 1.44 < 1.50),
        # Prakasam WINDOW_A remains strictly REVIEW_REQUIRED
        suit_cls, suit_reasons = evaluate_window_suitability(
            window_id="WINDOW_A",
            unique_date_count=3,
            clear_coverage=0.996407,
            mean_usable_obs=1.44,
            scl_available=True,
            req_10m=True,
            req_20m=True,
            clear_stats_measured_live=True,
            trailing_gap_days=22,
        )
        self.assertEqual(suit_cls, "REVIEW_REQUIRED")
        self.assertTrue(any("1.44" in r and "1.50" in r for r in suit_reasons))

        # Verify that if a partial border tile (Chittoor AP_TILE_R0001_C0015) is exported WITHOUT clipping
        # (so exterior pixels outside the Andhra Pradesh boundary contain valid reflectance instead of -9999.0 NoData),
        # Phase 1G validation rejects it for expanding the valid image footprint!
        ready_sha = self._promote_all_products_to_ready_for_test()
        eid = "EXP_AP_TILE_R0001_C0015_WINDOW_A_10m"
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="unit_test_user",
            approved_export_ids=[eid],
            status_manager=self.mgr,
        )
        fake_ee = FakeEarthEngineSubmissionAdapter()
        sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_ee,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        fake_ee.task_states[sub["submitted_tasks"][0]["ee_task_id"]]["state"] = "COMPLETED"
        poll_phase1f_tasks(fake_ee, self.mgr, self.registry_json, self.history_csv)

        p_chittoor = next(x for x in self.manifest_dict["export_products"] if x["export_id"] == eid)
        # Write a full bounding-box raster WITHOUT masking outside the clipped Chittoor polygon
        _write_synthetic_valid_raster(
            path=self.staging_dir / p_chittoor["output_filename"],
            crs_str=p_chittoor["crs"],
            transform_list=p_chittoor["crs_transform"],
            width=p_chittoor["expected_image_dimensions"]["width_px"],
            height=p_chittoor["expected_image_dimensions"]["height_px"],
            bands=p_chittoor["spectral_bands"],
            mask_outside_polygon=None,
        )
        adapter = OfflineLocalFixtureRecoveryAdapter(self.staging_dir)
        res = download_and_validate_phase1g_products(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            download_adapter=adapter,
            rasters_root_dir=self.rasters_root,
            validation_json_path=self.val_json,
            inventory_csv_path=self.val_csv,
            checksums_sha256_path=self.checksums_path,
            status_manager=self.mgr,
            export_ids_filter=[eid],
        )
        self.assertEqual(res["validated_count"], 0)
        self.assertEqual(res["validation_failed_count"], 1)
        self.assertIn("outside the clipped Andhra Pradesh tile geometry", res["product_results"][0]["error"])

    # ------------------------------------------------------------------
    # 28. Dimension tolerance regression: preliminary ±2 estimate vs exact approved-grid validation
    # ------------------------------------------------------------------
    def test_28_exact_manifest_dimensions_and_transform_enforced_preliminary_pm2(self) -> None:
        from processing.raster.raster_validator import calculate_expected_dimensions, validate_raster_product

        p = next(
            x for x in self.manifest_dict["export_products"]
            if x["export_id"] == "EXP_AP_TILE_R0001_C0015_WINDOW_A_10m"
        )
        p20 = next(
            x for x in self.manifest_dict["export_products"]
            if x["export_id"] == "EXP_AP_TILE_R0001_C0015_WINDOW_A_20m"
        )
        t = p["crs_transform"]
        w = p["expected_image_dimensions"]["width_px"]
        h = p["expected_image_dimensions"]["height_px"]
        # Nested grids: 10m == 2 x 20m and shared origin
        self.assertEqual(w, 2 * p20["expected_image_dimensions"]["width_px"])
        self.assertEqual(h, 2 * p20["expected_image_dimensions"]["height_px"])
        self.assertEqual(t[2], p20["crs_transform"][2])
        self.assertEqual(t[5], p20["crs_transform"][5])

        full_bbox = box(t[2], t[5] - h * 10.0, t[2] + w * 10.0, t[5])
        inner = full_bbox.buffer(-15.0)  # tile geometry strictly inside the 20m-snapped grid

        # Preliminary estimate is back to ±2 px
        est = calculate_expected_dimensions(inner, "EPSG:32644", "EPSG:32644", 10.0)
        self.assertEqual(est["allowed_height_range"][1] - int(math.ceil(est["span_y_m"] / 10.0)), 2)

        def _check(width: int, height: int, transform: List[float], exact: bool) -> Dict[str, Any]:
            path = _write_synthetic_valid_raster(
                path=self.tmp_dir / f"dimchk_{width}x{height}_{transform[2]}_{exact}.tif",
                crs_str=p["crs"], transform_list=transform, width=width, height=height,
                bands=p["spectral_bands"],
            )
            kw: Dict[str, Any] = {}
            if exact:
                kw = dict(expected_width_px=w, expected_height_px=h, expected_crs_transform=t)
            return validate_raster_product(
                path, product_key="10m", tile_geom=inner, tile_crs="EPSG:32644",
                expected_crs=p["crs"], **kw,
            )

        # Exact approved grid passes in exact mode
        ok = _check(w, h, list(t), exact=True)
        self.assertTrue(ok["passed"], ok["errors"])
        self.assertEqual(ok["expected_dimensions"]["dimension_check_mode"], "EXACT_APPROVED_MANIFEST_GRID")
        # Off-by-one in either direction is rejected in exact mode
        for dw, dh in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            bad = _check(w + dw, h + dh, list(t), exact=True)
            self.assertFalse(bad["passed"])
            self.assertTrue(any("do not exactly match approved grid" in e for e in bad["errors"]))
        # Shifted origin (one 10m pixel) is rejected in exact mode
        shifted = list(t)
        shifted[2] += 10.0
        bad_t = _check(w, h, shifted, exact=True)
        self.assertFalse(bad_t["passed"])
        self.assertTrue(any("crsTransform" in e for e in bad_t["errors"]))
        # A raster 5 px too tall is rejected by the preliminary ±2 estimate too
        too_tall = _check(w, h + 5, list(t), exact=False)
        self.assertFalse(too_tall["passed"])

    # ------------------------------------------------------------------
    # 29. Phase 1F Export Authorization Package Safety Checks:
    #     - 18 products eligible, 2 Prakasam WINDOW_A products excluded
    #     - Explicit product authorization required (unauthorized products rejected)
    #     - Stale approval SHA rejected
    #     - Duplicate task prevention
    #     - Destination validation (Drive vs invalid destination)
    #     - Dry-run enforcement (missing confirmation blocks submission)
    # ------------------------------------------------------------------
    def test_29_phase1f_authorization_package_safety_and_dry_run_enforcement(self) -> None:
        p_all = self.manifest_dict["export_products"]
        self.assertEqual(len(p_all), 20)

        # 1. Verify 18 eligible products and 2 excluded products
        excluded_ids = [
            "EXP_AP_TILE_R0037_C0028_WINDOW_A_10m",
            "EXP_AP_TILE_R0037_C0028_WINDOW_A_20m",
        ]
        eligible_ids = [p["export_id"] for p in p_all if p["export_id"] not in excluded_ids]
        self.assertEqual(len(eligible_ids), 18)
        self.assertEqual(len(excluded_ids), 2)

        # Confirm that attempting to approve an excluded REVIEW_REQUIRED product raises Phase1PipelineError
        sha = self.manifest_dict["manifest_sha256"]
        with self.assertRaises(Phase1PipelineError) as ctx_rev:
            record_manifest_user_approval(
                manifest_path=self.manifest_path,
                expected_manifest_sha256=sha,
                approved_by="test_auditor",
                approved_export_ids=excluded_ids,
                status_manager=self.mgr,
            )
        self.assertIn("REVIEW_REQUIRED", str(ctx_rev.exception))

        # 2. Dry-run enforcement: Missing confirm_submit or enable_live_ee must raise Phase1PipelineError
        with self.assertRaises(Phase1PipelineError) as ctx_dry1:
            submit_phase1f_approved_exports(
                manifest_path=self.manifest_path,
                expected_manifest_sha256=sha,
                enable_live_ee=False,
                confirm_submit=False,
                status_manager=self.mgr,
            )
        self.assertIn("locked", str(ctx_dry1.exception).lower())

        with self.assertRaises(Phase1PipelineError) as ctx_dry2:
            submit_phase1f_approved_exports(
                manifest_path=self.manifest_path,
                expected_manifest_sha256=sha,
                enable_live_ee=True,
                confirm_submit=False,
                status_manager=self.mgr,
            )
        self.assertIn("confirm-submit", str(ctx_dry2.exception).lower())

        # 3. Stale approval hash: Submitting with an altered or outdated hash must be rejected
        fake_adapter = FakeEarthEngineSubmissionAdapter()
        with self.assertRaises(Phase1PipelineError) as ctx_stale:
            submit_phase1f_approved_exports(
                manifest_path=self.manifest_path,
                expected_manifest_sha256="deadbeef" * 8,
                enable_live_ee=True,
                confirm_submit=True,
                live_adapter=fake_adapter,
                status_manager=self.mgr,
            )
        self.assertIn("does not match", str(ctx_stale.exception).lower())

        # 4. Explicit product authorization: Authorizing only a subset (e.g. 2 of the 18 eligible)
        # must reject any non-approved product from submission
        ready_sha = self._promote_all_products_to_ready_for_test()
        target_subset = [eligible_ids[0], eligible_ids[1]]
        record_manifest_user_approval(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            approved_by="test_auditor",
            approved_export_ids=target_subset,
            status_manager=self.mgr,
        )
        res_sub = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_adapter,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        self.assertEqual(res_sub["submitted_count"], 2)
        # All other 18 products in the manifest must be in rejected_products (not approved)
        self.assertEqual(len(res_sub["rejected_products"]), 18)
        self.assertTrue(all(r["reason"] == "Not in approved_export_ids" for r in res_sub["rejected_products"]))

        # 5. Duplicate task submission prevention
        res_dup = submit_phase1f_approved_exports(
            manifest_path=self.manifest_path,
            expected_manifest_sha256=ready_sha,
            enable_live_ee=True,
            confirm_submit=True,
            live_adapter=fake_adapter,
            status_manager=self.mgr,
            registry_out_path=self.registry_json,
            history_csv_path=self.history_csv,
        )
        self.assertEqual(res_dup["submitted_count"], 0)
        self.assertEqual(res_dup["skipped_duplicate_count"], 2)
        self.assertEqual(len(fake_adapter.submitted_configs), 2)

        # 6. Destination validation: Verified that every eligible product configuration has
        # destination_type == 'GOOGLE_DRIVE' and drive_folder == 'AP_Cotton_V2_Sentinel2_Pilot'
        for p in p_all:
            if p["export_id"] in eligible_ids:
                dest = p["destination_configuration"]
                self.assertEqual(dest["destination_type"], "GOOGLE_DRIVE")
                self.assertEqual(dest["drive_folder"], "AP_Cotton_V2_Sentinel2_Pilot")
                self.assertFalse(dest["paid_gcp_bucket_used"])
                self.assertEqual(dest["format_options"], {"cloudOptimized": True, "noData": -9999.0})


if __name__ == "__main__":
    unittest.main()
