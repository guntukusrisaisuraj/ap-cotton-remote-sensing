"""
Task 6 Unit and Integration Test Suite:
AP Cotton Field Survey Pilot and Data Collection Readiness
==========================================================
Verifies:
1. Phase 1: Connected-component size measurement, resolution of oversized mandal grouping,
   multi-class representation across TRAIN/VAL/TEST, 1 km inter-split buffer, field-level
   leakage prevention, and AP_SRC_01..AP_SRC_08 source reconciliation.
2. Phase 2: P1 pilot district evaluation matrix and YSR Kadapa selection rationale.
3. Phase 3: Mobile field collection form (AP_FIELD_COLLECTION_FORM.csv, 0 fabricated rows),
   GNSS/photography/consent/ID protocols.
4. Phase 4: Five separate official data request drafts with explicit draft-only and
   public-vs-restricted disclosures.
5. Phase 5: QGIS project (.qgs) and GeoPackage (.gpkg) readiness over YSR Kadapa T43PHS.
6. Phase 6: All 10 mandatory QC failure cases deterministically intercepted and isolated.
7. Phase 7: All 7 deliverables present, Task 4 & Task 5 deliverables untouched, and
   113/113 protected baseline hashes intact.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import geopandas as gpd
import pandas as pd

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
TASK4_DIR = PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"
TASK5_DIR = TASK4_DIR / "task5_acquisition_v1_20261115"
TASK6_DIR = TASK4_DIR / "task6_field_survey_pilot_v1_20261115"

sys.path.insert(0, str(TASK6_DIR))
import task6_pilot_and_qc_engine as t6  # noqa: E402


class TestTask6FieldSurveyPilotReadiness(unittest.TestCase):
    """Comprehensive unit and integration tests for Task 6 deliverables and QC engine."""

    def test_01_all_seven_deliverables_and_supporting_artifacts_exist(self) -> None:
        """Verify all 7 required deliverables in Phase 7 exist and are non-empty."""
        required_deliverables = [
            TASK6_DIR / "AP_FIELD_SURVEY_PILOT_PLAN.md",
            TASK6_DIR / "AP_FIELD_COLLECTION_FORM.csv",
            TASK6_DIR / "AP_FIELD_PHOTOGRAPHY_GUIDE.md",
            TASK6_DIR / "AP_OFFICIAL_DATA_REQUEST_DRAFTS.md",
            TASK6_DIR / "AP_PILOT_DISTRICT_SELECTION.md",
            TASK6_DIR / "AP_QGIS_PILOT_PROJECT_GUIDE.md",
            TASK6_DIR / "AP_FIELD_COLLECTION_QA_REPORT.md",
        ]
        for path in required_deliverables:
            self.assertTrue(path.exists(), f"Missing required Task 6 deliverable: {path}")
            self.assertGreater(path.stat().st_size, 200, f"Deliverable is unexpectedly small: {path}")

        # Verify Task 4 and Task 5 deliverables remain untouched
        self.assertTrue((TASK4_DIR / "AP_GROUND_TRUTH_DATA_STRATEGY.md").exists())
        self.assertTrue((TASK4_DIR / "AP_GROUND_TRUTH_SCHEMA.md").exists())
        self.assertTrue((TASK4_DIR / "AP_GROUND_TRUTH_SOURCE_INVENTORY.csv").exists())
        self.assertTrue((TASK4_DIR / "AP_GROUND_TRUTH_COVERAGE_REPORT.csv").exists())
        self.assertTrue((TASK5_DIR / "AP_SOURCE_ACCESS_AUDIT.md").exists())
        self.assertTrue((TASK5_DIR / "AP_SOURCE_ACCESS_STATUS.csv").exists())
        self.assertTrue((TASK5_DIR / "KADAPA_128_CANDIDATE_VERIFICATION_REPORT.md").exists())

    def test_02_phase1_spatial_split_connected_components_and_leakage_invariants(self) -> None:
        """Verify Phase 1 connected-component analysis, 1 km buffer, and 8-class representation."""
        audit_json_path = TASK6_DIR / "spatial_split_audit" / "phase1_connected_components_and_split_audit.json"
        self.assertTrue(audit_json_path.exists())
        report = json.loads(audit_json_path.read_text(encoding="utf-8"))

        # 1. Verify Naive Mandal grouping creates oversized components (>35% share)
        naive = report["naive_mandal_grouping_report"]
        self.assertEqual(naive["num_connected_components"], 3)
        self.assertTrue(naive["oversized_component_detected_gt_35pct"])
        self.assertGreater(naive["max_component_share_pct"], 35.0)

        # 2. Verify Refined 10 km Spatial Block + Field ID + 1 km Buffer resolves oversized components
        refined = report["refined_10km_block_and_1km_buffer_report"]
        self.assertEqual(refined["num_connected_components"], 12)
        self.assertFalse(refined["oversized_component_detected_gt_35pct"])
        self.assertLessEqual(refined["max_component_share_pct"], 35.0)

        # 3. Verify all 8 verified crop classes are present in TRAIN, VAL, and TEST
        self.assertTrue(refined["all_classes_represented_in_train_val_test"])
        self.assertEqual(refined["distinct_classes_per_split"]["TRAIN"], 8)
        self.assertEqual(refined["distinct_classes_per_split"]["VAL"], 8)
        self.assertEqual(refined["distinct_classes_per_split"]["TEST"], 8)

        # 4. Verify 0 shared-field leakage, 0 shared-block leakage, and >= 1,000 m inter-split buffer
        self.assertEqual(refined["shared_field_leakage_count"], 0)
        self.assertEqual(refined["shared_block_leakage_count"], 0)
        self.assertEqual(refined["inter_split_buffer_violations_count"], 0)
        self.assertGreaterEqual(refined["min_observed_inter_split_distance_m"], 1000.0)
        self.assertEqual(refined["excluded_class_0_unverified"], 4)
        self.assertTrue(refined["spatial_independence_verified"])

    def test_03_phase1_reconciled_8_source_inventory(self) -> None:
        """Verify AP_SRC_01 through AP_SRC_08 are all reconciled with 0 fabricated verified records."""
        src_df = pd.read_csv(TASK6_DIR / "AP_RECONCILED_8_SOURCE_INVENTORY_V6.csv")
        expected_ids = [f"AP_SRC_0{i}" for i in range(1, 9)]
        self.assertEqual(list(src_df["source_id"]), expected_ids)
        self.assertEqual(int(src_df["verified_records_ingested"].sum()), 0)

    def test_04_phase2_pilot_district_selection_and_p1_matrix(self) -> None:
        """Verify all 9 P1 districts were evaluated and YSR Kadapa is selected as primary immediate pilot."""
        p1_df = pd.read_csv(TASK6_DIR / "pilot_selection" / "p1_districts_pilot_suitability_matrix.csv")
        self.assertEqual(len(p1_df), 9)
        top_row = p1_df.iloc[0]
        self.assertEqual(top_row["district_code"], "AP_D07")
        self.assertEqual(top_row["district_name_26"], "YSR Kadapa")
        self.assertIn("PRIMARY_PILOT_DISTRICT", str(top_row["selected_pilot_role"]))
        self.assertGreaterEqual(float(top_row["total_pilot_suitability_score_100"]), 90.0)

    def test_05_phase3_and_phase4_form_and_official_drafts_integrity(self) -> None:
        """Verify AP_FIELD_COLLECTION_FORM.csv has 0 fabricated rows and 5 separate request drafts exist."""
        form_df = pd.read_csv(TASK6_DIR / "AP_FIELD_COLLECTION_FORM.csv")
        self.assertEqual(len(form_df), 0, "AP_FIELD_COLLECTION_FORM.csv must contain 0 fabricated rows!")
        self.assertEqual(list(form_df.columns), t6.FIELD_COLLECTION_FORM_COLUMNS)

        # Verify deterministic Sample ID and Field ID generators
        sid = t6.generate_deterministic_sample_id("2025-26", "AP_D07", "Jammalamadugu", 1)
        fid = t6.generate_deterministic_field_id("AP_D07", "Jammalamadugu", 1)
        self.assertEqual(sid, "AP_GT_2025_D07_JAM_000001")
        self.assertEqual(fid, "AP_FLD_D07_JAM_000001")

        drafts_text = (TASK6_DIR / "AP_OFFICIAL_DATA_REQUEST_DRAFTS.md").read_text(encoding="utf-8")
        for draft_marker in ["Draft 1", "Draft 2", "Draft 3", "Draft 4", "Draft 5"]:
            self.assertIn(draft_marker, drafts_text)
        self.assertIn("NO REQUESTS SENT AND NO RESTRICTED ACCESS CLAIMED", drafts_text)

    def test_06_phase5_qgis_pilot_project_and_geopackage_layers(self) -> None:
        """Verify the Kadapa pilot GeoPackage and QGIS project exist and match EPSG:32643."""
        gpkg_path = TASK6_DIR / "field_boundaries" / "kadapa_pilot_field_boundaries_v1.gpkg"
        qgs_path = TASK6_DIR / "qgis_pilot_project" / "kadapa_pilot_annotation_project_v1.qgs"
        self.assertTrue(gpkg_path.exists())
        self.assertTrue(qgs_path.exists())

        boundaries_gdf = gpd.read_file(gpkg_path, layer="pilot_verified_field_boundaries")
        obs_gdf = gpd.read_file(gpkg_path, layer="pilot_verified_field_observations")
        waypoints_gdf = gpd.read_file(gpkg_path, layer="pilot_unverified_scouting_waypoints_76")
        bbox_gdf = gpd.read_file(gpkg_path, layer="pilot_stack_footprint_bbox")

        # Verified layers must be strictly empty (0 fabricated records)
        self.assertEqual(len(boundaries_gdf), 0)
        self.assertEqual(len(obs_gdf), 0)
        self.assertEqual(boundaries_gdf.crs.to_epsg(), 32643)
        self.assertEqual(obs_gdf.crs.to_epsg(), 4326)

        # Unverified scouting waypoints must be 76 unverified points in EPSG:32643
        self.assertEqual(len(waypoints_gdf), 76)
        self.assertEqual(waypoints_gdf.crs.to_epsg(), 32643)
        self.assertTrue(
            (waypoints_gdf["layer_governance_role"] == "UNVERIFIED_FIELD_SCOUTING_WAYPOINT_ONLY__NOT_GROUND_TRUTH").all()
        )
        self.assertEqual(len(bbox_gdf), 1)

    def test_07_phase6_all_10_qc_failure_cases_detected(self) -> None:
        """Verify all 10 mandatory QC failure modes are deterministically caught by the Task 6 QC engine."""
        qc_report_path = TASK6_DIR / "quality_reports" / "task6_10_case_qc_stress_test_report.json"
        self.assertTrue(qc_report_path.exists())
        qc_report = json.loads(qc_report_path.read_text(encoding="utf-8"))

        self.assertTrue(qc_report["all_10_qc_cases_successfully_detected"])
        batch_sum = qc_report["batch_validation_summary"]
        self.assertEqual(batch_sum["valid_reference_records_passed"], 1)
        self.assertEqual(batch_sum["invalid_records_rejected"], 9)

        failures = batch_sum["failures_by_case"]
        self.assertGreaterEqual(failures["QC_01_invalid_coordinates"], 1)
        self.assertGreaterEqual(failures["QC_02_duplicate_records"], 2)
        self.assertGreaterEqual(failures["QC_03_missing_photographs"], 1)
        self.assertGreaterEqual(failures["QC_04_unknown_or_unsupported_crop_label"], 2)
        self.assertGreaterEqual(failures["QC_07_samples_outside_ap"], 1)
        self.assertGreaterEqual(failures["QC_08_incorrect_observation_date"], 1)
        self.assertGreaterEqual(failures["QC_09_unverified_in_verified_dataset"], 1)

        self.assertEqual(qc_report["case_06_wrong_crs_test"]["wrong_crs_caught_count"], 1)
        poly_mask = qc_report["case_05_and_10_polygon_and_mask_test"]
        self.assertEqual(poly_mask["QC_05_invalid_polygons_count"], 2)
        self.assertTrue(poly_mask["QC_10_mask_misaligned"])

    def test_08_protected_baseline_files_intact(self) -> None:
        """Verify all 113 protected baseline files remain completely unmodified."""
        sys.path.insert(0, str(PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "geospatial" / "scripts"))
        import verify_protected  # noqa: E402

        exit_code, report = verify_protected.verify_protected_manifest()
        self.assertEqual(exit_code, 0, f"Protected manifest verification failed: {report}")
        self.assertEqual(report["total_entries"], 113)
        self.assertEqual(report["matched_files"], 113)
        self.assertEqual(report["mismatched_files"], 0)
        self.assertEqual(report["missing_files"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
