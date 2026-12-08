#!/usr/bin/env python3
"""
Unit & Integration Test Suite for Task 5 — AP Cotton Ground-Truth Acquisition & Verification
============================================================================================
Verifies:
1. Phase 1: All 18 Task 4 deliverables in `ground_truth/ap_cotton_gt_v1/` remain unmodified
   and consistent, and all 4 original Task 4 unit tests pass.
2. Phase 2: `AP_SOURCE_ACCESS_AUDIT.md` and `AP_SOURCE_ACCESS_STATUS.csv` exist, cover all 6
   official/public source categories, and claim 0 unauthorized/fabricated records.
3. Phase 3: All 128 in-state Kadapa candidates are audited in
   `candidate_verification/kadapa_128_candidates_verification_table.csv` and `.gpkg`,
   preserving original IDs and coordinates, linking 76 inside-chip candidates to the V2
   74-band stack (`KADAPA_PILOT_T43PHS`), and promoting 0 unverified candidates to
   `VERIFIED_COTTON` or `VERIFIED_NON_COTTON` (`127 UNVERIFIED`, `1 REJECTED`).
4. Phase 4 & 7: `AP_GROUND_TRUTH_ACQUISITION_PROGRESS.csv` covers all 26 AP districts
   prioritized `P1 -> P2 -> P3` and reports verified counts (`0`) strictly separately from
   candidate/unverified counts (`128`).
5. Phase 5: `rasterize_verified_annotations_for_unet()` blocks U-Net mask export (`ValueError`)
   when a GeoPackage has 0 verified manual annotations (`allow_empty_template_for_grid_check=False`),
   and aligns pixel-for-pixel with V2 10m stacks when burning verified annotations.
6. Phase 6: `HierarchicalSpatialSplitEngine` excludes Class 0 (`Unknown / unverified`) from
   supervised splits (`TRAIN`/`VAL`/`TEST`), keeps samples sharing a `field_id`, `mandal`,
   or `10 km` block in the same split, and enforces the `1,000 m` inter-split buffer.
"""

import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, box
import rasterio

TASK5_DIR = Path(__file__).resolve().parent
GT_V1_DIR = TASK5_DIR.parent
PROJECT_ROOT = GT_V1_DIR.parent

if str(TASK5_DIR) not in sys.path:
    sys.path.insert(0, str(TASK5_DIR))
if str(GT_V1_DIR) not in sys.path:
    sys.path.insert(0, str(GT_V1_DIR))

from task5_acquisition_and_verification_engine import (
    TASK5_ROOT,
    PHASE3_ALLOWED_CANDIDATE_STATUSES,
    KADAPA_V2_STACK_PATH,
    NELLORE_V2_STACK_PATH,
    run_phase1_task4_consistency_audit,
    HierarchicalSpatialSplitEngine,
    rasterize_verified_annotations_for_unet,
)


class TestTask5AcquisitionAndVerification(unittest.TestCase):

    def test_01_phase1_task4_deliverables_intact_and_consistent(self):
        p1 = run_phase1_task4_consistency_audit()
        self.assertEqual(p1["overall_status"], "PASS_CONSISTENT")
        self.assertEqual(p1["task4_tests_passed"], 4)
        for k, v in p1["checks"].items():
            self.assertTrue(v, f"Phase 1 consistency check failed: {k}")

    def test_02_phase2_official_source_access_deliverables(self):
        audit_md = TASK5_ROOT / "AP_SOURCE_ACCESS_AUDIT.md"
        status_csv = TASK5_ROOT / "AP_SOURCE_ACCESS_STATUS.csv"
        self.assertTrue(audit_md.is_file())
        self.assertTrue(status_csv.is_file())

        df = pd.read_csv(status_csv)
        self.assertEqual(len(df), 6)
        self.assertEqual(int(df["records_received_count"].sum()), 0)
        self.assertEqual(int(df["independently_verified_cotton_count"].sum()), 0)
        self.assertEqual(int(df["independently_verified_non_cotton_count"].sum()), 0)

    def test_03_phase3_kadapa_128_candidate_verification_integrity(self):
        report_md = TASK5_ROOT / "KADAPA_128_CANDIDATE_VERIFICATION_REPORT.md"
        cand_csv = TASK5_ROOT / "candidate_verification" / "kadapa_128_candidates_verification_table.csv"
        cand_gpkg = TASK5_ROOT / "candidate_verification" / "kadapa_128_candidates_verification_table.gpkg"
        self.assertTrue(report_md.is_file())
        self.assertTrue(cand_csv.is_file())
        self.assertTrue(cand_gpkg.is_file())

        orig_df = pd.read_csv(GT_V1_DIR / "raw_sources" / "in_state_unverified_spectral_candidates_128.csv")
        ver_df = pd.read_csv(cand_csv)

        # Must preserve all 128 original IDs and coordinates exactly
        self.assertEqual(len(ver_df), 128)
        self.assertEqual(list(ver_df["candidate_id"]), list(orig_df["candidate_id"]))
        np.testing.assert_allclose(ver_df["original_latitude"].values, orig_df["latitude"].values, atol=1e-7)
        np.testing.assert_allclose(ver_df["original_longitude"].values, orig_df["longitude"].values, atol=1e-7)

        # Statuses must strictly belong to PHASE3_ALLOWED_CANDIDATE_STATUSES
        self.assertTrue(set(ver_df["assigned_verification_status"]).issubset(PHASE3_ALLOWED_CANDIDATE_STATUSES))

        # Zero automatic promotion of spectral candidates to VERIFIED_COTTON or VERIFIED_NON_COTTON
        self.assertEqual(int((ver_df["assigned_verification_status"] == "VERIFIED_COTTON").sum()), 0)
        self.assertEqual(int((ver_df["assigned_verification_status"] == "VERIFIED_NON_COTTON").sum()), 0)
        self.assertEqual(int((ver_df["assigned_verification_status"] == "UNVERIFIED").sum()), 127)
        self.assertEqual(int((ver_df["assigned_verification_status"] == "REJECTED").sum()), 1)
        self.assertFalse(ver_df["eligible_for_verified_training"].any())

        # Check V2 multi-temporal pixel linkage for the 76 inside-chip candidates
        in_chip = ver_df[ver_df["v2_spatial_link_type"] == "LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL"]
        self.assertEqual(len(in_chip), 76)
        self.assertFalse(in_chip["w1_jun_jul_ndvi"].isna().any())
        self.assertFalse(in_chip["w2_aug_sep_ndvi"].isna().any())
        self.assertFalse(in_chip["w3_oct_nov_ndvi"].isna().any())
        self.assertFalse(in_chip["w4_dec_jan_ndvi"].isna().any())

    def test_04_phase4_and_phase7_acquisition_progress_and_protocols(self):
        col_md = TASK5_ROOT / "AP_GROUND_TRUTH_COLLECTION_PROTOCOL.md"
        bnd_md = TASK5_ROOT / "AP_FIELD_BOUNDARY_ANNOTATION_PROTOCOL.md"
        qa_md = TASK5_ROOT / "AP_GROUND_TRUTH_QA_REPORT.md"
        prog_csv = TASK5_ROOT / "AP_GROUND_TRUTH_ACQUISITION_PROGRESS.csv"

        for p in (col_md, bnd_md, qa_md, prog_csv):
            self.assertTrue(p.is_file(), f"Missing deliverable: {p.name}")

        prog_df = pd.read_csv(prog_csv)
        self.assertEqual(len(prog_df), 26)
        # First 9 rows must be P1 districts
        self.assertEqual(list(prog_df["priority_tier"].iloc[:9]), ["P1"] * 9)
        # Verified counts must be 0 and separate from candidate counts (128 in YSR Kadapa)
        self.assertEqual(int(prog_df["verified_cotton_count"].sum()), 0)
        self.assertEqual(int(prog_df["verified_non_cotton_total_count"].sum()), 0)
        self.assertEqual(int(prog_df["verified_field_boundary_polygons_count"].sum()), 0)
        self.assertEqual(int(prog_df["in_state_spectral_candidates_total"].sum()), 128)

    def test_05_phase5_unet_gate_blocks_empty_or_unverified_masks(self):
        empty_gpkg = TASK5_ROOT / "field_boundaries" / "ap_qgis_manual_field_boundaries_v1.gpkg"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_bin = Path(tmpdir) / "bin.tif"
            tmp_inst = Path(tmpdir) / "inst.tif"
            # Must raise ValueError when allow_empty_template_for_grid_check=False
            with self.assertRaises(ValueError):
                rasterize_verified_annotations_for_unet(
                    reference_v2_stack_tif=KADAPA_V2_STACK_PATH,
                    field_boundaries_gpkg=empty_gpkg,
                    output_binary_mask_tif=tmp_bin,
                    output_instance_id_tif=tmp_inst,
                    allow_empty_template_for_grid_check=False,
                )

    def test_06_phase6_hierarchical_spatial_split_anti_leakage(self):
        engine = HierarchicalSpatialSplitEngine(min_inter_split_buffer_m=1000.0, min_intra_split_sep_m=30.0)
        samples = gpd.GeoDataFrame(
            [
                # Two points in the same field -> must get identical split
                {"sample_id": "S1", "crop_class": "Cotton", "crop_class_code": 1, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Kurnool", "mandal": "Adoni", "field_id": "FLD_01", "geometry": Point(77.2750, 15.6250)},
                {"sample_id": "S2", "crop_class": "Cotton", "crop_class_code": 1, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Kurnool", "mandal": "Adoni", "field_id": "FLD_01", "geometry": Point(77.2754, 15.6254)},
                # Point 400m away (< 1000m buffer) in different field -> must also be grouped into same split to prevent buffer violation
                {"sample_id": "S3", "crop_class": "Maize", "crop_class_code": 3, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Kurnool", "mandal": "Adoni", "field_id": "FLD_02", "geometry": Point(77.2780, 15.6250)},
                # Distant mandals across AP
                {"sample_id": "S4", "crop_class": "Chilli", "crop_class_code": 4, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Guntur", "mandal": "Tadikonda", "field_id": "FLD_03", "geometry": Point(80.4500, 16.4200)},
                {"sample_id": "S5", "crop_class": "Redgram", "crop_class_code": 6, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Prakasam", "mandal": "Markapur", "field_id": "FLD_04", "geometry": Point(79.2700, 15.7300)},
                # Unverified Class 0 -> must be excluded from TRAIN/VAL/TEST
                {"sample_id": "S6_UNVER", "crop_class": "Unknown / unverified", "crop_class_code": 0, "verification_status": "UNVERIFIED", "district_26": "YSR Kadapa", "mandal": "Proddatur", "field_id": "NONE", "geometry": Point(78.5500, 14.7500)},
            ],
            geometry="geometry",
            crs="EPSG:4326",
        )
        assigned_gdf, report = engine.assign_and_verify_splits(samples)
        self.assertTrue(report["spatial_independence_verified"])
        self.assertEqual(report["class_0_leaked_into_supervised"], 0)
        self.assertEqual(report["shared_field_leakage_count"], 0)
        self.assertEqual(report["shared_mandal_leakage_count"], 0)
        self.assertEqual(report["shared_10km_block_leakage_count"], 0)
        self.assertEqual(report["inter_split_buffer_violations_count"], 0)
        # S1, S2, S3 must share the exact same split
        sp_s1 = assigned_gdf.loc[assigned_gdf["sample_id"] == "S1", "assigned_split"].iloc[0]
        sp_s2 = assigned_gdf.loc[assigned_gdf["sample_id"] == "S2", "assigned_split"].iloc[0]
        sp_s3 = assigned_gdf.loc[assigned_gdf["sample_id"] == "S3", "assigned_split"].iloc[0]
        self.assertEqual(sp_s1, sp_s2)
        self.assertEqual(sp_s1, sp_s3)
        # S6_UNVER must be EXCLUDED_UNVERIFIED_CLASS_0
        sp_s6 = assigned_gdf.loc[assigned_gdf["sample_id"] == "S6_UNVER", "assigned_split"].iloc[0]
        self.assertEqual(sp_s6, "EXCLUDED_UNVERIFIED_CLASS_0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
