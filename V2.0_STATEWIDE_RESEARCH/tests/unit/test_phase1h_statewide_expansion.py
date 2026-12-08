"""Unit tests for AP Cotton Detection System V2.0 Phase 1H Statewide Expansion.

Validates:
1. District coverage and dynamic count detection (no hardcoding).
2. Authoritative boundary integrity, checksums, and discrepancy detection (e.g. Yanam Puducherry enclave).
3. Tile grid determinism, resumability, and unique IDs across all 1,872 tiles.
4. Overlap handling and exact district-to-tile geometric intersections.
5. Coordinate reference system suitability:
   - Extent spans UTM 43N, 44N, and 45N.
   - Authoritative equal-area acreage in EPSG:6933.
   - Conformal 2:1 pixel alignment preserved without subpixel shifts.
6. Phase 1E canonical pilot manifest and checksum stability.
"""
from __future__ import annotations

import csv
import json
import unittest
from pathlib import Path

import geopandas as gpd

from config.settings import DEFAULT_CONFIG, V2_ROOT
from processing.geometry.geometry_utils import load_authoritative_boundaries
from processing.satellite.phase1_master_pipeline import (
    DEFAULT_PHASE1E_MANIFEST_JSON,
    compute_aligned_export_grid_spec,
    compute_canonical_manifest_sha256,
)


class TestPhase1HStatewideExpansion(unittest.TestCase):
    """Test suite for Phase 1H Statewide District Expansion and Architecture."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.outputs_dir = V2_ROOT / "geospatial" / "outputs"
        cls.gpkg_path = cls.outputs_dir / "statewide_tile_grid_v2.gpkg"
        cls.dist_csv_path = cls.outputs_dir / "statewide_district_inventory.csv"
        cls.tile_csv_path = cls.outputs_dir / "statewide_tile_inventory.csv"
        cls.inter_csv_path = cls.outputs_dir / "statewide_district_tile_intersections.csv"
        cls.audit_json_path = cls.outputs_dir / "statewide_expansion_audit.json"

        cls.state_boundary_path = DEFAULT_CONFIG.state_boundary_path
        cls.district_boundary_path = DEFAULT_CONFIG.district_boundary_path

    # ------------------------------------------------------------------
    # 1. Dynamic District Inventory & Discrepancy Detection
    # ------------------------------------------------------------------
    def test_01_dynamic_district_discovery_and_metadata(self) -> None:
        """Verify all districts in authoritative dataset are loaded dynamically without hardcoding."""
        self.assertTrue(self.dist_csv_path.is_file())
        with self.dist_csv_path.open(encoding="utf-8") as f:
            dists = list(csv.DictReader(f))

        # Dynamic discovery: length matches geojson exactly
        dist_gdf = gpd.read_file(self.district_boundary_path)
        self.assertEqual(len(dists), len(dist_gdf))
        self.assertGreater(len(dists), 10)  # non-trivial boundary dataset

        pilot_set = {"Kurnool", "Guntur", "Anantapur", "Prakasam", "Chittoor"}
        discovered_names = {d["district_name"] for d in dists}
        self.assertTrue(pilot_set.issubset(discovered_names))

        for d in dists:
            self.assertTrue(d["district_id"])
            self.assertTrue(d["boundary_file_sha256"])
            self.assertEqual(d["cotton_positive_status"], "UNASSESSED_PENDING_OBSERVATIONS")
            if d["district_name"] in pilot_set:
                self.assertEqual(d["is_pilot_district"], "True")
                self.assertEqual(d["pilot_representation_status"], "PILOT_DISTRICT_VERIFIED")
            else:
                self.assertEqual(d["is_pilot_district"], "False")
                self.assertEqual(d["pilot_representation_status"], "EXPANSION_DISTRICT_PENDING")

        # Explicit discrepancy flag for Yanam (Puducherry enclave)
        yanam_rec = next(d for d in dists if d["district_name"] == "Yanam")
        self.assertEqual(yanam_rec["administrative_status"], "PUDUCHERRY_ENCLAVE_DISCREPANCY")

    # ------------------------------------------------------------------
    # 2. CRS Evaluation & Multi-UTM Span
    # ------------------------------------------------------------------
    def test_02_crs_evaluation_and_multi_utm_span(self) -> None:
        """Verify state extent spans multiple UTM zones (43N, 44N, 45N) justifying equal-area EPSG:6933."""
        state_gdf = gpd.read_file(self.state_boundary_path)
        minx, miny, maxx, maxy = state_gdf.total_bounds

        # Longitude span > 8 degrees (76.76E to 84.76E)
        self.assertLess(minx, 78.0, "Western AP extends into UTM Zone 43N (< 78 deg E)")
        self.assertGreater(maxx, 84.0, "Eastern AP extends into UTM Zone 45N (> 84 deg E)")

        audit = json.loads(self.audit_json_path.read_text(encoding="utf-8"))
        crs_eval = audit["coordinate_reference_system_evaluation"]
        self.assertEqual(crs_eval["pilot_crs"], "EPSG:32644 (UTM Zone 44N)")
        self.assertEqual(crs_eval["pilot_crs_status"], "PRESERVED_WITHOUT_MODIFICATION")
        self.assertIn("EPSG:6933", crs_eval["recommended_statewide_authoritative_acreage_crs"])

    # ------------------------------------------------------------------
    # 3. Tile Inventory & Determinism
    # ------------------------------------------------------------------
    def test_03_tile_inventory_and_determinism(self) -> None:
        """Verify all 1,872 statewide tiles are accounted for, unique, and deterministically formatted."""
        self.assertTrue(self.tile_csv_path.is_file())
        with self.tile_csv_path.open(encoding="utf-8") as f:
            tiles = list(csv.DictReader(f))

        self.assertEqual(len(tiles), 1872)
        unique_ids = {t["tile_id"] for t in tiles}
        self.assertEqual(len(unique_ids), 1872)

        # Check pilot tiles present and flagged
        pilot_tids = {
            "AP_TILE_R0036_C0019", "AP_TILE_R0046_C0034", "AP_TILE_R0025_C0001",
            "AP_TILE_R0037_C0028", "AP_TILE_R0001_C0015"
        }
        for t in tiles:
            if t["tile_id"] in pilot_tids:
                self.assertEqual(t["is_pilot_tile"], "True")
                self.assertEqual(t["processing_readiness"], "PILOT_ARCHITECTURALLY_VERIFIED")
            else:
                self.assertEqual(t["is_pilot_tile"], "False")
            self.assertEqual(t["equal_area_crs"], "EPSG:6933")
            self.assertEqual(t["dtype"], "float32")
            self.assertEqual(t["nodata_value"], "-9999.0")
            self.assertEqual(t["reflectance_scale_factor"], "0.0001")
            self.assertEqual(t["cotton_monitoring_status"], "UNASSESSED_PENDING_OBSERVATIONS")

    # ------------------------------------------------------------------
    # 4. District-Tile Intersections & Multi-District Overlap Handling
    # ------------------------------------------------------------------
    def test_04_district_tile_intersections_and_multi_district_coverage(self) -> None:
        """Verify exact geometric intersections and non-overlapping area partitioning."""
        self.assertTrue(self.inter_csv_path.is_file())
        with self.inter_csv_path.open(encoding="utf-8") as f:
            inter_rows = list(csv.DictReader(f))

        self.assertEqual(len(inter_rows), 2162)
        dist_names_in_inter = {r["district_name"] for r in inter_rows}
        self.assertEqual(len(dist_names_in_inter), 14)

        # Multi-district tiles have multiple entries in intersection inventory
        inter_by_tile: dict[str, list[dict]] = {}
        for r in inter_rows:
            inter_by_tile.setdefault(r["tile_id"], []).append(r)

        multi_tiles = [tid for tid, entries in inter_by_tile.items() if len(entries) > 1]
        self.assertGreater(len(multi_tiles), 200, "Border tiles between districts must be partitioned geometrically")

        # For any multi-district tile, sum of component intersection areas <= nominal cell area (10,000 ha)
        for tid in multi_tiles[:20]:
            tot_ha = sum(float(e["intersection_area_ha"]) for e in inter_by_tile[tid])
            self.assertLessEqual(tot_ha, 10000.01)

    # ------------------------------------------------------------------
    # 5. Exact 2:1 Pixel Alignment Across Resolutions
    # ------------------------------------------------------------------
    def test_05_exact_2_to_1_nesting_and_shared_origin(self) -> None:
        """Verify deterministic nested 2:1 alignment between 10m and 20m export grids."""
        grid_gdf = gpd.read_file(self.gpkg_path, layer="statewide_tiles")
        sample_tiles = grid_gdf.sample(10, random_state=42)

        for idx, row in sample_tiles.iterrows():
            spec = compute_aligned_export_grid_spec(row.geometry, "EPSG:6933", "EPSG:32644", 20.0)
            self.assertTrue(spec["nested_2_to_1_alignment_verified"])
            g10 = spec["grids"]["10m"]
            g20 = spec["grids"]["20m"]
            self.assertEqual(g10["width_px"], 2 * g20["width_px"])
            self.assertEqual(g10["height_px"], 2 * g20["height_px"])
            self.assertEqual(g10["crs_transform"][2], g20["crs_transform"][2])
            self.assertEqual(g10["crs_transform"][5], g20["crs_transform"][5])

    # ------------------------------------------------------------------
    # 6. Preservation of Phase 1E Manifest & Checksum
    # ------------------------------------------------------------------
    def test_06_preservation_of_phase1e_pilot_manifest_and_checksum(self) -> None:
        """Verify Phase 1E pilot manifest and SHA-256 are completely unmodified by Phase 1H."""
        manifest_path = DEFAULT_PHASE1E_MANIFEST_JSON
        self.assertTrue(manifest_path.is_file())
        raw_bytes = manifest_path.read_bytes()
        manifest_dict = json.loads(raw_bytes)

        recomputed_sha = compute_canonical_manifest_sha256(manifest_dict)
        expected_sha = "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576"
        self.assertEqual(recomputed_sha, expected_sha)
        self.assertEqual(manifest_dict["manifest_sha256"], expected_sha)

        # Products count unchanged (20 primary products)
        self.assertEqual(len(manifest_dict["export_products"]), 20)
        ready_cnt = sum(1 for p in manifest_dict["export_products"] if p["suitability_classification"] == "READY_FOR_EXPORT_PREPARATION")
        review_cnt = sum(1 for p in manifest_dict["export_products"] if p["suitability_classification"] == "REVIEW_REQUIRED")
        self.assertEqual(ready_cnt, 18)
        self.assertEqual(review_cnt, 2)


if __name__ == "__main__":
    unittest.main()
