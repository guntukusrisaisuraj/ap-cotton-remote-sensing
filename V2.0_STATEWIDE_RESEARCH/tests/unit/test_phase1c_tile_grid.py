"""Offline unit and integration tests for Phase 1C statewide tile-grid generation and validation."""
from __future__ import annotations

from pathlib import Path
import shutil
import tempfile
import unittest

import geopandas as gpd
from shapely.geometry import Polygon

from config.settings import DEFAULT_CONFIG
from processing.geometry.tile_grid_generator import (
    DEFAULT_GPKG_OUTPUT_PATH,
    DISTRICT_INTERSECTIONS_LAYER_NAME,
    METADATA_LAYER_NAME,
    TILES_LAYER_NAME,
    TileGridGenerationError,
    generate_statewide_tile_grid,
    validate_statewide_tile_grid,
)
from processing.satellite.pilot_workflow import check_pilot_prerequisites


class TestPhase1CTileGridGenerator(unittest.TestCase):
    """Tests boundary clipping, partial edge tiles, unique IDs, district intersections,
    area conservation, deterministic generation, and Phase 1B integration."""

    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="v2_phase1c_test_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _create_mini_state_and_districts(self) -> tuple[Path, Path]:
        """Create a small 15km x 15km mini-state (spanning 2x2 = 4 10km cells: 1 full + 3 partial)
        and 2 districts in EPSG:6933, saved as EPSG:4326 GeoJSONs."""
        # Origin at (7500000, 1700000) in EPSG:6933, size 15,000m x 15,000m (22,500 ha)
        # Cell (0,0): [7500000..7510000, 1700000..1710000] -> full 10km x 10km (10,000 ha)
        # Cell (0,1): [7510000..7515000, 1700000..1710000] -> partial 5km x 10km (5,000 ha)
        # Cell (1,0): [7500000..7510000, 1710000..1715000] -> partial 10km x 5km (5,000 ha)
        # Cell (1,1): [7510000..7515000, 1710000..1715000] -> partial 5km x 5km (2,500 ha)
        ox, oy = 7500000.0, 1700000.0
        state_poly_eq = Polygon(
            [(ox, oy), (ox + 15000.0, oy), (ox + 15000.0, oy + 15000.0), (ox, oy + 15000.0), (ox, oy)]
        )
        # District West covers x in [ox, ox + 6000] (6km wide); District East covers x in [ox + 6000, ox + 15000] (9km wide)
        # In Cell (0,0) [ox..ox+10000]: West has 6km x 10km = 6,000 ha (dominant!), East has 4km x 10km = 4,000 ha.
        # Note: The centroid of Cell (0,0) is at x = ox + 5000 (inside West), whereas if West covered [ox..ox+4500] and
        # had an L-shape, centroid vs area could differ. Let's make an L-shaped District A vs rectangular District B
        # so the tile centroid falls in District B, while District A has the larger intersection area!
        # Specifically inside Cell (0,0) [0..10000, 0..10000]:
        # Let District B be a central vertical strip x in [3500..6500] (width 3000m -> area 3,000 ha in Cell 0,0)
        # containing the cell centroid (5000, 5000).
        # Let District A be the rest of the state (in Cell 0,0: width 7000m -> area 7,000 ha, MultiPolygon around B).
        dist_b_eq = Polygon(
            [(ox + 3500.0, oy), (ox + 6500.0, oy), (ox + 6500.0, oy + 15000.0), (ox + 3500.0, oy + 15000.0)]
        )
        dist_a_eq = state_poly_eq.difference(dist_b_eq)

        state_gdf = gpd.GeoDataFrame(
            {"shapeName": ["MiniState"], "shapeID": ["MINI_STATE_01"], "shapeGroup": ["IND"], "shapeType": ["ADM1"]},
            geometry=[state_poly_eq],
            crs="EPSG:6933",
        ).to_crs("EPSG:4326")

        dist_gdf = gpd.GeoDataFrame(
            {
                "shapeName": ["District_Area_Dominant", "District_Centroid_Trap"],
                "shapeID": ["DIST_AREA_DOM", "DIST_CENTROID_TRAP"],
                "shapeGroup": ["IND", "IND"],
                "shapeType": ["ADM2", "ADM2"],
            },
            geometry=[dist_a_eq, dist_b_eq],
            crs="EPSG:6933",
        ).to_crs("EPSG:4326")

        s_file = self.tmp_dir / "mini_state.geojson"
        d_file = self.tmp_dir / "mini_districts.geojson"
        state_gdf.to_file(s_file, driver="GeoJSON")
        dist_gdf.to_file(d_file, driver="GeoJSON")
        return s_file, d_file

    def test_boundary_clipping_centroid_trap_and_deterministic_generation(self) -> None:
        s_file, d_file = self._create_mini_state_and_districts()
        gpkg_1 = self.tmp_dir / "grid_run1.gpkg"
        meta_1 = self.tmp_dir / "grid_run1.metadata.json"
        gpkg_2 = self.tmp_dir / "grid_run2.gpkg"

        res1 = generate_statewide_tile_grid(
            state_boundary_path=s_file,
            district_boundary_path=d_file,
            output_gpkg_path=gpkg_1,
            output_metadata_json_path=meta_1,
            grid_crs="EPSG:6933",
            tile_size_m=10000.0,
        )
        res2 = generate_statewide_tile_grid(
            state_boundary_path=s_file,
            district_boundary_path=d_file,
            output_gpkg_path=gpkg_2,
            grid_crs="EPSG:6933",
            tile_size_m=10000.0,
        )

        tiles1 = res1["tiles_gdf"]
        tiles2 = res2["tiles_gdf"]
        self.assertEqual(len(tiles1), 4)
        self.assertEqual(int(tiles1["fully_contained_in_ap"].sum()), 1)
        self.assertEqual(int(tiles1["is_partial_boundary_tile"].sum()), 3)

        # Deterministic check: identical tile IDs, areas, and exact geometry equality
        self.assertEqual(tiles1["tile_id"].tolist(), tiles2["tile_id"].tolist())
        for g1, g2 in zip(tiles1.geometry, tiles2.geometry):
            self.assertTrue(g1.equals_exact(g2, tolerance=1e-6))

        # Check Cell (0,0) dominant district: centroid (5000, 5000) is inside District_Centroid_Trap (3000 ha),
        # but District_Area_Dominant has 7000 ha and MUST be chosen as dominant district!
        cell_00 = tiles1[(tiles1["row_idx"] == 0) & (tiles1["col_idx"] == 0)].iloc[0]
        self.assertEqual(cell_00["dominant_district_name"], "District_Area_Dominant")
        self.assertAlmostEqual(float(cell_00["dominant_district_area_ha"]), 7000.0, delta=1.0)
        self.assertTrue(bool(cell_00["is_multi_district_tile"]))
        self.assertEqual(int(cell_00["intersecting_district_count"]), 2)

        # Validate generated GeoPackage
        val = validate_statewide_tile_grid(
            gpkg_path=gpkg_1,
            state_boundary_path=s_file,
            district_boundary_path=d_file,
            expected_grid_crs="EPSG:6933",
        )
        self.assertTrue(val["passed"], msg=f"Validation errors: {val.get('errors')}")
        self.assertEqual(val["status"], "VALIDATED")
        self.assertAlmostEqual(val["grid_sum_area_ha"], 22500.0, delta=0.05)

    def test_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(TileGridGenerationError):
            generate_statewide_tile_grid(tile_size_m=-100.0)
        with self.assertRaises(TileGridGenerationError):
            generate_statewide_tile_grid(grid_crs="EPSG:4326")

    def test_real_statewide_tile_grid_v2_and_phase1b_integration(self) -> None:
        if not DEFAULT_GPKG_OUTPUT_PATH.is_file():
            self.skipTest(f"BLOCKED: {DEFAULT_GPKG_OUTPUT_PATH} not yet generated")

        val = validate_statewide_tile_grid(gpkg_path=DEFAULT_GPKG_OUTPUT_PATH)
        self.assertTrue(val["passed"], msg=f"Statewide grid validation failed: {val.get('errors')}")
        self.assertEqual(val["status"], "VALIDATED")
        self.assertEqual(val["crs"], "EPSG:6933")
        self.assertGreater(val["total_tiles"], 1500)
        self.assertGreater(val["partial_boundary_tiles"], 100)
        self.assertEqual(val["overlap_violation_count"], 0)
        self.assertLess(val["area_difference_ha"], 0.01)

        # Verify Phase 1B prerequisite checker discovers and validates statewide_tile_grid_v2.gpkg
        prereq = check_pilot_prerequisites(config=DEFAULT_CONFIG, max_pilot_tiles=5)
        self.assertEqual(prereq["status"], "READY", msg=f"Phase 1B prereq failed: {prereq.get('blocking_reasons')}")
        self.assertTrue(prereq["ready_for_pilot_preparation"])
        self.assertEqual(prereq["tile_grid"]["total_tiles"], val["total_tiles"])
        self.assertEqual(prereq["tile_grid"]["ap_intersecting_tiles"], val["total_tiles"])
        self.assertEqual(len(prereq["tile_grid"]["selected_pilot_tiles"]), 5)


if __name__ == "__main__":
    unittest.main()
