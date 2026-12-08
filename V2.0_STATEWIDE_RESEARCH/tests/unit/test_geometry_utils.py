"""Offline unit tests for Polygon/MultiPolygon validation, CRS transforms, EE serialization,
dominant district selection, AP boundary containment, and tile overlaps."""
from __future__ import annotations

import unittest
import geopandas as gpd
from shapely.geometry import LineString, MultiPolygon, Point, Polygon

from processing.geometry.geometry_utils import (
    GeometryError,
    calculate_district_intersections,
    check_ap_boundary_containment,
    check_tile_overlaps,
    compute_tile_areas,
    compute_tile_bounds,
    select_dominant_district,
    shapely_to_ee_geojson,
    transform_geometry_crs,
    validate_polygon_or_multipolygon,
)
from tests.fixtures.synthetic_fixtures import (
    make_synthetic_districts_gdf,
    make_synthetic_tile_polygon_utm,
)


class TestGeometryUtilities(unittest.TestCase):
    """Tests items 5, 6, 7, 8, 9, 10, and 11 from Section K."""

    def test_polygon_and_multipolygon_validation(self) -> None:
        valid_poly = Polygon([(80.0, 16.0), (80.1, 16.0), (80.1, 16.1), (80.0, 16.1), (80.0, 16.0)])
        self.assertIs(validate_polygon_or_multipolygon(valid_poly), valid_poly)

        poly2 = Polygon([(80.2, 16.0), (80.3, 16.0), (80.3, 16.1), (80.2, 16.1), (80.2, 16.0)])
        mpoly = MultiPolygon([valid_poly, poly2])
        self.assertIs(validate_polygon_or_multipolygon(mpoly), mpoly)

        # Reject empty Polygon
        with self.assertRaises(GeometryError):
            validate_polygon_or_multipolygon(Polygon())

        # Reject self-intersecting bowtie Polygon
        bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
        with self.assertRaises(GeometryError):
            validate_polygon_or_multipolygon(bowtie)

        # Reject Point / LineString
        with self.assertRaises(GeometryError):
            validate_polygon_or_multipolygon(Point(80.0, 16.0))
        with self.assertRaises(GeometryError):
            validate_polygon_or_multipolygon(LineString([(80.0, 16.0), (80.1, 16.1)]))

    def test_crs_transformation_and_area_calculation(self) -> None:
        tile_utm = make_synthetic_tile_polygon_utm(origin_x=300000.0, origin_y=1750000.0, size_m=1000.0)
        tile_wgs84 = transform_geometry_crs(tile_utm, "EPSG:32644", "EPSG:4326")
        bounds = compute_tile_bounds(tile_wgs84, "EPSG:4326")
        self.assertTrue(70.0 < bounds["minx"] < 90.0)
        self.assertTrue(10.0 < bounds["miny"] < 25.0)

        areas = compute_tile_areas(tile_wgs84, source_crs="EPSG:4326", projected_crs="EPSG:32644", equal_area_crs="EPSG:6933")
        self.assertAlmostEqual(areas["area_projected_m2"], 1_000_000.0, delta=5.0)
        self.assertGreater(areas["area_equal_area_m2"], 990_000.0)

        # Degree-based CRS must be rejected for area calculation
        with self.assertRaises(GeometryError):
            compute_tile_areas(tile_wgs84, source_crs="EPSG:4326", projected_crs="EPSG:4326")

    def test_shapely_to_ee_geojson_polygon_and_multipolygon(self) -> None:
        tile_utm = make_synthetic_tile_polygon_utm(origin_x=300000.0, origin_y=1750000.0, size_m=500.0)
        ee_poly = shapely_to_ee_geojson(tile_utm, source_crs="EPSG:32644")
        self.assertEqual(ee_poly["type"], "Polygon")
        self.assertTrue(ee_poly["evenOdd"])
        ring = ee_poly["coordinates"][0]
        self.assertGreaterEqual(len(ring), 5)
        self.assertEqual(ring[0], ring[-1])
        # Verify [lon, lat] order in Andhra Pradesh longitude/latitude range
        lon, lat = ring[0]
        self.assertTrue(75.0 <= lon <= 86.0)
        self.assertTrue(12.0 <= lat <= 20.0)

        # MultiPolygon serialization
        tile_utm_2 = make_synthetic_tile_polygon_utm(origin_x=302000.0, origin_y=1750000.0, size_m=500.0)
        mp = MultiPolygon([tile_utm, tile_utm_2])
        ee_mp = shapely_to_ee_geojson(mp, source_crs="EPSG:32644")
        self.assertEqual(ee_mp["type"], "MultiPolygon")
        self.assertEqual(len(ee_mp["coordinates"]), 2)

    def test_dominant_district_selection_non_contiguous_pandas_index(self) -> None:
        # Tile is 400m x 400m: x in [300000, 300400]
        # Synthetic_Minor_District covers x in [300000, 300150] (150m x 400m = 60,000 m2, index label 105)
        # Synthetic_Dominant_District covers x in [300150, 300400] (250m x 400m = 100,000 m2, index label 42)
        tile_utm = make_synthetic_tile_polygon_utm(origin_x=300000.0, origin_y=1750000.0, size_m=400.0)
        districts_gdf = make_synthetic_districts_gdf()

        dom = select_dominant_district(
            tile_geom=tile_utm,
            districts_gdf=districts_gdf,
            tile_crs="EPSG:32644",
            equal_area_crs="EPSG:32644",
        )
        self.assertEqual(dom["dominant_district_name"], "Synthetic_Dominant_District")
        self.assertEqual(dom["dominant_district_id"], "SYNTH_DIST_DOMINANT")
        self.assertAlmostEqual(dom["dominant_fraction"], 250.0 / 400.0, places=4)
        self.assertEqual(dom["intersecting_district_count"], 2)
        self.assertTrue(dom["is_boundary_crossing_districts"])

    def test_ap_boundary_containment_vs_intersection(self) -> None:
        state_poly = Polygon([(300000.0, 1750000.0), (310000.0, 1750000.0), (310000.0, 1760000.0), (300000.0, 1760000.0)])

        # 1. Interior tile (fully contained)
        interior_tile = make_synthetic_tile_polygon_utm(origin_x=301000.0, origin_y=1751000.0, size_m=500.0)
        res_in = check_ap_boundary_containment(interior_tile, state_poly, tile_crs="EPSG:32644", state_crs="EPSG:32644", equal_area_crs="EPSG:32644")
        self.assertTrue(res_in["intersects_state"])
        self.assertTrue(res_in["fully_contained_in_state"])
        self.assertFalse(res_in["is_state_border_tile"])

        # 2. Border-straddling tile (intersects AP, NOT fully contained)
        border_tile = make_synthetic_tile_polygon_utm(origin_x=299750.0, origin_y=1751000.0, size_m=500.0)
        res_border = check_ap_boundary_containment(border_tile, state_poly, tile_crs="EPSG:32644", state_crs="EPSG:32644", equal_area_crs="EPSG:32644")
        self.assertTrue(res_border["intersects_state"])
        self.assertFalse(res_border["fully_contained_in_state"])
        self.assertTrue(res_border["is_state_border_tile"])
        self.assertAlmostEqual(res_border["inside_state_fraction"], 0.5, places=3)

        # 3. Exterior disjoint tile
        outside_tile = make_synthetic_tile_polygon_utm(origin_x=290000.0, origin_y=1751000.0, size_m=500.0)
        res_out = check_ap_boundary_containment(outside_tile, state_poly, tile_crs="EPSG:32644", state_crs="EPSG:32644", equal_area_crs="EPSG:32644")
        self.assertFalse(res_out["intersects_state"])
        self.assertFalse(res_out["fully_contained_in_state"])
        self.assertFalse(res_out["is_state_border_tile"])

    def test_tile_overlaps_detection(self) -> None:
        t1 = make_synthetic_tile_polygon_utm(300000.0, 1750000.0, 400.0)
        t2_adjacent = make_synthetic_tile_polygon_utm(300400.0, 1750000.0, 400.0)  # touches edge only
        gdf_clean = gpd.GeoDataFrame({"tile_id": ["T1", "T2"]}, geometry=[t1, t2_adjacent], crs="EPSG:32644")
        res_clean = check_tile_overlaps(gdf_clean, equal_area_crs="EPSG:32644")
        self.assertFalse(res_clean["has_overlaps"])
        self.assertEqual(res_clean["overlap_violation_count"], 0)

        t3_overlapping = make_synthetic_tile_polygon_utm(300200.0, 1750000.0, 400.0)  # overlaps T1 and T2
        gdf_overlap = gpd.GeoDataFrame({"tile_id": ["T1", "T2", "T3"]}, geometry=[t1, t2_adjacent, t3_overlapping], crs="EPSG:32644")
        res_overlap = check_tile_overlaps(gdf_overlap, equal_area_crs="EPSG:32644")
        self.assertTrue(res_overlap["has_overlaps"])
        self.assertEqual(res_overlap["overlap_violation_count"], 2)


if __name__ == "__main__":
    unittest.main()
