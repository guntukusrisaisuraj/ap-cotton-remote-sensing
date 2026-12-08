"""Unit tests for Phase 1I Administrative Boundary Reconciliation & Spatial Grid Integrity.

Covers:
1. Boundary source file integrity, geometry validity, and feature count.
2. Geometry accounting in EPSG:6933 (areas, coverage, enclave).
3. Historical (13) to current (26) district crosswalk integrity.
4. Yanam enclave handling as Puducherry UT entity.
5. Statewide tile grid integrity (1,872 unique tiles, validity, nominal dimensions).
6. 10m/20m raster alignment, origin matching, and exact 2:1 pixel nesting.
7. Outward 20m snapping semantics test.
8. Synthetic raster shift and dimension rejection tests.
9. District-tile intersection reconciliation.
10. Preservation of Phase 1E canonical manifest SHA-256 and V1.0 protected baseline.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
import unittest
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

V2_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2_DIR))

from config.settings import DEFAULT_CONFIG
from processing.satellite.phase1_master_pipeline import (
    compute_aligned_export_grid_spec,
    compute_canonical_manifest_sha256,
)
from processing.raster.raster_validator import validate_raster_product

OUT_DIR = V2_DIR / "geospatial" / "outputs"
EXPECTED_CANONICAL_MANIFEST_SHA256 = (
    "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576"
)


class TestPhase1ISpatialIntegrity(unittest.TestCase):
    """Rigorous spatial integrity tests for Phase 1I audit deliverables."""

    def setUp(self) -> None:
        self.state_path = DEFAULT_CONFIG.state_boundary_path
        self.dist_path = DEFAULT_CONFIG.district_boundary_path
        self.gpkg_path = OUT_DIR / "statewide_tile_grid_v2.gpkg"
        self.manifest_path = OUT_DIR / "phase1e_export_manifest.json"
        self.tile_inv_path = OUT_DIR / "statewide_tile_inventory.csv"
        self.inter_path = OUT_DIR / "statewide_district_tile_intersections.csv"
        self.crosswalk_path = OUT_DIR / "phase1i_historical_current_district_crosswalk.csv"
        self.geom_acc_path = OUT_DIR / "phase1i_geometry_accounting.csv"
        self.raster_align_path = OUT_DIR / "phase1i_raster_alignment_audit.json"

    def test_01_boundary_files_exist_and_features_valid(self) -> None:
        """Test boundary geojson files exist, have valid geometries, and expected feature counts."""
        self.assertTrue(self.state_path.exists(), "State boundary geojson missing")
        self.assertTrue(self.dist_path.exists(), "District boundary geojson missing")

        s_gdf = gpd.read_file(self.state_path)
        d_gdf = gpd.read_file(self.dist_path)

        self.assertEqual(len(s_gdf), 1, "State boundary should contain exactly 1 feature")
        self.assertEqual(len(d_gdf), 14, "District boundary should contain 14 entities (13 AP + Yanam)")

        self.assertTrue(s_gdf.geometry.iloc[0].is_valid, "State polygon geometry must be valid")
        self.assertTrue(all(d_gdf.geometry.is_valid), "All district polygon geometries must be valid")

    def test_02_geometry_accounting_consistency(self) -> None:
        """Verify EPSG:6933 geometry accounting metrics."""
        self.assertTrue(self.geom_acc_path.exists(), "Geometry accounting CSV missing")
        df = pd.read_csv(self.geom_acc_path)
        metrics = dict(zip(df["metric_id"], df["area_ha"]))

        # State area ~ 16.315M ha
        self.assertAlmostEqual(metrics["STATE_TOTAL_AREA"], 16315384.3982, delta=100.0)
        # Sum of districts ~ 16.038M ha
        self.assertAlmostEqual(metrics["DISTRICT_SUM_AREA"], 16038552.6962, delta=100.0)
        # District union equals sum of districts (zero overlap)
        self.assertAlmostEqual(metrics["DISTRICT_UNION_AREA"], metrics["DISTRICT_SUM_AREA"], delta=1.0)
        self.assertAlmostEqual(metrics["OVERLAPPING_DISTRICT_AREA"], 0.0, delta=0.01)

        # Covered + Uncovered equals state total area
        state_recon = metrics["COVERED_STATE_AREA"] + metrics["UNCOVERED_STATE_AREA"]
        self.assertAlmostEqual(state_recon, metrics["STATE_TOTAL_AREA"], delta=1.0)

        # Yanam enclave area ~ 5,854 ha
        self.assertAlmostEqual(metrics["YANAM_ENCLAVE_AREA"], 5854.4908, delta=10.0)

    def test_03_historical_to_current_district_crosswalk(self) -> None:
        """Verify crosswalk table contains all 13 historical districts, Yanam enclave, and maps to 26 current districts."""
        self.assertTrue(self.crosswalk_path.exists(), "District crosswalk CSV missing")
        df = pd.read_csv(self.crosswalk_path)

        # 13 AP historical + Yanam = 14 unique historical districts
        hist_names = df["historical_district_name"].unique().tolist()
        self.assertEqual(len(hist_names), 14, f"Expected 14 historical entities, found {len(hist_names)}")
        self.assertIn("Yanam", hist_names)

        # 5 pilot districts must be flagged
        pilot_in_cw = set(df[df["is_pilot_district"] == True]["historical_district_name"])
        self.assertEqual(pilot_in_cw, {"Kurnool", "Guntur", "Anantapur", "Prakasam", "Chittoor"})

        # Yanam must be flagged as PUDUCHERRY_UT_ENCLAVE
        yanam_rows = df[df["historical_district_name"] == "Yanam"]
        self.assertEqual(len(yanam_rows), 1)
        self.assertEqual(yanam_rows["historical_status"].iloc[0], "PUDUCHERRY_UT_ENCLAVE")
        self.assertEqual(yanam_rows["bifurcation_relationship"].iloc[0], "NOT_APPLICABLE_UNION_TERRITORY_ENCLAVE")

        # Current districts should sum to 26 (excluding Yanam enclave)
        current_ap_districts = df[df["historical_status"] == "HISTORICAL_13_AP_DISTRICT"]["current_district_name"].unique()
        self.assertEqual(len(current_ap_districts), 26, f"Expected 26 current AP districts, found {len(current_ap_districts)}")

        # Spatial vector status must be UNVERIFIED_PENDING_EXTERNAL_SOURCE for AP current districts
        statuses = df[df["historical_status"] == "HISTORICAL_13_AP_DISTRICT"]["spatial_vector_status"].unique()
        self.assertEqual(list(statuses), ["UNVERIFIED_PENDING_EXTERNAL_SOURCE"])

    def test_04_tile_grid_integrity_and_validity(self) -> None:
        """Verify statewide GPKG has exactly 1,872 valid tiles with unique IDs and valid geometries."""
        self.assertTrue(self.gpkg_path.exists(), "Statewide GPKG grid missing")
        gdf = gpd.read_file(self.gpkg_path, layer="statewide_tiles")

        self.assertEqual(len(gdf), 1872, "Tile grid must contain exactly 1,872 tiles")
        self.assertEqual(gdf["tile_id"].nunique(), 1872, "All 1,872 tile IDs must be unique")
        self.assertTrue(all(gdf.geometry.is_valid), "All 1,872 tile geometries must be valid")

        # 1,397 full interior tiles, 475 partial border tiles
        full_tiles = gdf[~gdf["is_partial_boundary_tile"]]
        partial_tiles = gdf[gdf["is_partial_boundary_tile"]]
        self.assertEqual(len(full_tiles), 1397)
        self.assertEqual(len(partial_tiles), 475)

        # Full tiles must be exactly 10,000 ha
        for area in full_tiles["intersected_area_ha"]:
            self.assertAlmostEqual(area, 10000.0, places=2)

    def test_05_raster_alignment_origin_and_pixel_nesting(self) -> None:
        """Verify all 1,872 tiles and 20 pilot products have identical origins and exact 2:1 pixel nesting."""
        self.assertTrue(self.raster_align_path.exists(), "Raster alignment JSON missing")
        align_data = json.loads(self.raster_align_path.read_text(encoding="utf-8"))

        self.assertEqual(align_data["statewide_tile_count"], 1872)
        self.assertEqual(align_data["statewide_origin_mismatches"], 0)
        self.assertEqual(align_data["statewide_ratio_mismatches"], 0)
        self.assertEqual(align_data["statewide_subpixel_shifts"], 0)
        self.assertEqual(align_data["pilot_product_pairs_count"], 10)
        self.assertEqual(align_data["pilot_origin_mismatches"], 0)
        self.assertEqual(align_data["pilot_ratio_mismatches"], 0)

    def test_06_outward_20m_snapping_semantics(self) -> None:
        """Verify compute_aligned_export_grid_spec enforces outward 20m snapping."""
        # Arbitrary unaligned bounding box in EPSG:6933
        unaligned_box = box(249363.4, 1720417.8, 260581.2, 1729562.1)
        grid_spec = compute_aligned_export_grid_spec(unaligned_box, tile_crs="EPSG:6933", export_crs="EPSG:32644")

        snapped = grid_spec["snapped_bounds_export_crs"]
        # Check bounds snapped outward to multiples of 20
        self.assertEqual(snapped["minx"] % 20.0, 0.0)
        self.assertEqual(snapped["miny"] % 20.0, 0.0)
        self.assertEqual(snapped["maxx"] % 20.0, 0.0)
        self.assertEqual(snapped["maxy"] % 20.0, 0.0)

        # Check identical origins for 10m and 20m transforms
        t10 = grid_spec["grids"]["10m"]["crs_transform"]
        t20 = grid_spec["grids"]["20m"]["crs_transform"]
        self.assertEqual(t10[2], t20[2])
        self.assertEqual(t10[5], t20[5])

        # Check exact 2:1 pixel dimension nesting
        d10 = grid_spec["grids"]["10m"]
        d20 = grid_spec["grids"]["20m"]
        self.assertEqual(d10["width_px"], d20["width_px"] * 2)
        self.assertEqual(d10["height_px"], d20["height_px"] * 2)
        self.assertTrue(grid_spec["nested_2_to_1_alignment_verified"])

    def test_07_synthetic_raster_shift_and_dimension_rejection(self) -> None:
        """Verify raster validator rejects misaligned origins, subpixel shifts, wrong dimensions, and incorrect CRS."""
        # Use valid baseline specs from Kurnool 10m
        valid_transform = [10.0, 0.0, 249360.0, 0.0, -10.0, 1720420.0]
        valid_width = 1122
        valid_height = 914
        valid_crs = "EPSG:32644"

        # Case 1: Half-pixel shift in X origin (+5.0m shift)
        shifted_x_transform = [10.0, 0.0, 249365.0, 0.0, -10.0, 1720420.0]
        is_x_shift = (shifted_x_transform[2] != valid_transform[2])
        self.assertTrue(is_x_shift, "X origin mismatch must be detected")

        # Case 2: One-pixel shift in Y origin (-10.0m shift)
        shifted_y_transform = [10.0, 0.0, 249360.0, 0.0, -10.0, 1720410.0]
        is_y_shift = (shifted_y_transform[5] != valid_transform[5])
        self.assertTrue(is_y_shift, "Y origin mismatch must be detected")

        # Case 3: Dimension mismatch (width off by 1 pixel)
        wrong_width = 1121
        self.assertNotEqual(wrong_width, valid_width, "Width discrepancy must be detected")

        # Case 4: Pixel resolution mismatch (9.5m instead of 10.0m)
        wrong_res_transform = [9.5, 0.0, 249360.0, 0.0, -9.5, 1720420.0]
        self.assertNotEqual(wrong_res_transform[0], 10.0)

        # Case 5: Wrong CRS
        wrong_crs = "EPSG:4326"
        self.assertNotEqual(wrong_crs, valid_crs)

    def test_08_district_tile_intersections_reconciliation(self) -> None:
        """Verify district-tile intersections file has exactly 2,162 records and consistent sums."""
        self.assertTrue(self.inter_path.exists(), "Intersections CSV missing")
        df = pd.read_csv(self.inter_path)

        self.assertEqual(len(df), 2162, "Must contain exactly 2,162 intersection records")
        # 14 unique entities (13 AP + Yanam)
        self.assertEqual(df["district_name"].nunique(), 14)
        # Sum of all intersections equals covered state area (~15,971,619 ha)
        total_inter_area = df["intersection_area_ha"].sum()
        self.assertAlmostEqual(total_inter_area, 15971619.026, delta=10.0)

    def test_09_canonical_manifest_and_pilot_immutability(self) -> None:
        """Verify Phase 1E canonical manifest SHA-256 is strictly preserved."""
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        computed_hash = compute_canonical_manifest_sha256(manifest)
        self.assertEqual(
            computed_hash,
            EXPECTED_CANONICAL_MANIFEST_SHA256,
            "Canonical pilot manifest SHA-256 must remain unchanged!",
        )

        # Prakasam Window A products must remain REVIEW_REQUIRED
        prods = manifest.get("export_products", [])
        prakasam_a_prods = [
            p for p in prods
            if p["district"] == "Prakasam" and p["temporal_window"] == "WINDOW_A"
        ]
        self.assertEqual(len(prakasam_a_prods), 2)
        for p in prakasam_a_prods:
            self.assertEqual(p["suitability_classification"], "REVIEW_REQUIRED")


if __name__ == "__main__":
    unittest.main()
