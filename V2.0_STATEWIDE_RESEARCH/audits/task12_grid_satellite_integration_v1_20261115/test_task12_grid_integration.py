"""
Task 12 Automated Test Suite: Grid-Based Satellite Processing Integration
"""

from __future__ import annotations

import os
import sys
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

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_bounds
from shapely.geometry import box

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
TASK11_GRID = V2_ROOT / "audits" / "task11_independent_boundary_and_grid_preparation_v1_20261115" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
TASK12_DIR = V2_ROOT / "audits" / "task12_grid_satellite_integration_v1_20261115"

sys.path.insert(0, str(PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"))
sys.path.insert(0, str(TASK12_DIR))

from validate_and_prepare_gt_v1 import KADAPA_V2_STACK_PATH, NELLORE_V2_STACK_PATH
from grid_satellite_integrator import GridSatelliteIntegrator


class TestTask12GridIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.grid_gdf = gpd.read_file(TASK11_GRID, layer="ap_grid_10km_epsg6933")
        cls.integrator = GridSatelliteIntegrator(expected_bands=74, grid_crs="EPSG:6933")

    def test_01_valid_grid_raster_intersection_kadapa_and_nellore(self) -> None:
        cell_k = self.grid_gdf[self.grid_gdf["grid_cell_id"] == "AP_GRID_10K_R028_C015"].iloc[0]
        res_k = self.integrator.evaluate_cell_raster_intersection(
            "AP_GRID_10K_R028_C015", cell_k.geometry, KADAPA_V2_STACK_PATH, expected_raster_crs="EPSG:32643"
        )
        self.assertTrue(res_k.intersects)
        self.assertTrue(res_k.bands_complete)
        self.assertEqual(res_k.band_count, 74)
        self.assertGreater(res_k.valid_data_pct, 90.0)
        self.assertEqual(res_k.processing_readiness_status, "READY_FOR_DECOUPLED_SEGMENTATION_AND_CLASSIFICATION")

    def test_02_non_intersecting_grid_cell(self) -> None:
        far_cell = box(0, 0, 10000, 10000)
        res = self.integrator.evaluate_cell_raster_intersection("FAR_CELL_001", far_cell, KADAPA_V2_STACK_PATH)
        self.assertFalse(res.intersects)
        self.assertEqual(res.processing_readiness_status, "NON_INTERSECTING")

    def test_03_raster_with_missing_bands(self) -> None:
        with rasterio.open(KADAPA_V2_STACK_PATH) as ksrc:
            kb = ksrc.bounds
        with tempfile.TemporaryDirectory() as tmp:
            tif = Path(tmp) / "missing_bands.tif"
            with rasterio.open(
                tif, "w", driver="GTiff", height=16, width=16, count=10, dtype="float32",
                crs="EPSG:32643", transform=from_bounds(kb.left, kb.bottom, kb.right, kb.top, 16, 16), nodata=-9999.0
            ) as dst:
                dst.write(np.ones((10, 16, 16), dtype="float32"))
            cell_k = self.grid_gdf[self.grid_gdf["grid_cell_id"] == "AP_GRID_10K_R028_C015"].iloc[0]
            res = self.integrator.evaluate_cell_raster_intersection("AP_GRID_10K_R028_C015", cell_k.geometry, tif)
            self.assertFalse(res.bands_complete)
            self.assertEqual(res.processing_readiness_status, "BLOCKED_MISSING_BANDS")

    def test_04_raster_with_nodata_pixels(self) -> None:
        with rasterio.open(KADAPA_V2_STACK_PATH) as ksrc:
            kb = ksrc.bounds
        with tempfile.TemporaryDirectory() as tmp:
            tif = Path(tmp) / "all_nodata.tif"
            with rasterio.open(
                tif, "w", driver="GTiff", height=16, width=16, count=74, dtype="float32",
                crs="EPSG:32643", transform=from_bounds(kb.left, kb.bottom, kb.right, kb.top, 16, 16), nodata=-9999.0
            ) as dst:
                dst.write(np.full((74, 16, 16), -9999.0, dtype="float32"))
            cell_k = self.grid_gdf[self.grid_gdf["grid_cell_id"] == "AP_GRID_10K_R028_C015"].iloc[0]
            res = self.integrator.evaluate_cell_raster_intersection("AP_GRID_10K_R028_C015", cell_k.geometry, tif)
            self.assertEqual(res.nodata_pct, 100.0)
            self.assertEqual(res.processing_readiness_status, "BLOCKED_ALL_NODATA")

    def test_05_crs_mismatch(self) -> None:
        cell_k = self.grid_gdf[self.grid_gdf["grid_cell_id"] == "AP_GRID_10K_R028_C015"].iloc[0]
        res = self.integrator.evaluate_cell_raster_intersection(
            "AP_GRID_10K_R028_C015", cell_k.geometry, KADAPA_V2_STACK_PATH, expected_raster_crs="EPSG:32644"
        )
        self.assertFalse(res.crs_match)
        self.assertEqual(res.processing_readiness_status, "BLOCKED_CRS_MISMATCH")

    def test_06_duplicate_grid_ids_detection(self) -> None:
        dup_gdf = gpd.GeoDataFrame(
            {"grid_cell_id": ["C1", "C1", "C2"], "geometry": [box(0, 0, 1, 1), box(1, 1, 2, 2), box(2, 2, 3, 3)]},
            crs="EPSG:6933",
        )
        dups = self.integrator.validate_unique_grid_ids(dup_gdf)
        self.assertEqual(dups, ["C1"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
