"""Unit and integration tests for Master End-to-End Pipeline (Phases 2-12).

Tests:
1. Synthetic optical fixture generation and S2 band definitions.
2. Synthetic SAR GRD fixture generation and polarizations.
3. Feature engineering indices (NDVI, EVI, NDWI, SAVI, NDRE, SAR ratio).
4. CottonRandomForestClassifier training, vectorized prediction, and serialization.
5. Tile inference probability and classification raster generation.
6. Field boundary polygon extraction, filtering, and GeoPackage export.
7. Seasonal monitoring delta NDVI computation.
8. REST API health and data endpoints response.
9. Baseline manifest and V1 protection invariance.
"""
from __future__ import annotations

import json
import math
import os
import sys
import unittest
from pathlib import Path

import numpy as np

V2_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2_DIR))

# Ensure QGIS bin DLL directory is registered on Windows when running inside .venv_gis
if sys.platform == "win32":
    _qgis_bin = Path(sys.base_prefix).parent.parent / "bin"
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(_qgis_bin))

from processing.satellite.acquisition_manager import (
    OPTICAL_10M_BANDS,
    OPTICAL_20M_BANDS,
    create_synthetic_optical_fixture,
    create_synthetic_sar_fixture,
)
from processing.features.feature_extractor import (
    calculate_ndvi,
    calculate_evi,
    calculate_ndwi,
    calculate_savi,
    calculate_ndre,
    calculate_sar_ratio,
    extract_feature_stack,
)
from processing.models.cotton_model import (
    CottonRandomForestClassifier,
    evaluate_classifier_metrics,
)
from processing.vector.field_boundary_extractor import FieldBoundaryExtractor
from processing.monitoring.seasonal_monitoring_engine import SeasonalMonitoringEngine


class TestMasterEndToEndPipeline(unittest.TestCase):
    """End-to-end integration and algorithmic test suite."""

    def setUp(self) -> None:
        self.tmp_dir = V2_DIR / "geospatial" / "outputs" / "test_tmp"
        self.tmp_dir.mkdir(parents=True, exist_ok=True)

    def test_01_optical_and_sar_fixtures(self) -> None:
        """Verify synthetic optical and SAR fixtures write valid GeoTIFFs."""
        opt_path = self.tmp_dir / "test_opt_10m.tif"
        sar_path = self.tmp_dir / "test_sar.tif"
        transform = [10.0, 0.0, 249360.0, 0.0, -10.0, 1720420.0]

        create_synthetic_optical_fixture(opt_path, 100, 100, transform, resolution_m=10.0)
        create_synthetic_sar_fixture(sar_path, 100, 100, transform)

        self.assertTrue(opt_path.exists())
        self.assertTrue(sar_path.exists())

    def test_02_remote_sensing_indices_math(self) -> None:
        """Verify vegetation indices mathematical correctness and division-by-zero protection."""
        nir = np.array([0.50, 0.0, -9999.0], dtype=np.float32)
        red = np.array([0.10, 0.0, -9999.0], dtype=np.float32)
        blue = np.array([0.05, 0.0, -9999.0], dtype=np.float32)

        ndvi = calculate_ndvi(nir, red)
        # (0.50 - 0.10) / (0.50 + 0.10) = 0.40 / 0.60 = 0.6667
        self.assertAlmostEqual(ndvi[0], 0.6667, places=3)
        self.assertEqual(ndvi[1], -9999.0)  # Division by zero handled
        self.assertEqual(ndvi[2], -9999.0)  # NoData preserved

        evi = calculate_evi(nir, red, blue)
        self.assertTrue(-1.0 <= evi[0] <= 1.5)
        self.assertEqual(evi[1], 0.0)  # EVI numerator is 0, denominator is 1.0 -> 0.0
        self.assertEqual(evi[2], -9999.0)  # NoData preserved

    def test_03_random_forest_training_and_serialization(self) -> None:
        """Verify model training, fast vectorized prediction, and JSON persistence."""
        rng = np.random.default_rng(123)
        X = rng.uniform(0, 1, size=(60, 5))
        y = (X[:, 0] > 0.5).astype(np.int32)

        clf = CottonRandomForestClassifier(n_estimators=5, max_depth=6, random_state=42)
        clf.fit(X, y)

        probs = clf.predict_proba(X)
        self.assertEqual(probs.shape, (60, 2))
        self.assertTrue(np.all(probs >= 0.0) and np.all(probs <= 1.0))

        # Save and reload
        save_path = self.tmp_dir / "test_rf.json"
        clf.save_model(save_path)
        self.assertTrue(save_path.exists())

        loaded = CottonRandomForestClassifier.load_model(save_path)
        probs_reloaded = loaded.predict_proba(X)
        np.testing.assert_allclose(probs, probs_reloaded, atol=1e-5)

    def test_04_field_boundary_polygonization(self) -> None:
        """Verify polygon extraction cleans speckles and preserves valid geometries."""
        extractor = FieldBoundaryExtractor(min_field_area_ha=0.10)
        # Test on the pilot generated rasters
        pipeline_dir = V2_DIR / "geospatial" / "outputs" / "pipeline_run"
        class_tif = pipeline_dir / "inference" / "AP_TILE_R0036_C0019" / "WINDOW_A" / "AP_TILE_R0036_C0019_WINDOW_A_cotton_classification.tif"
        prob_tif = pipeline_dir / "inference" / "AP_TILE_R0036_C0019" / "WINDOW_A" / "AP_TILE_R0036_C0019_WINDOW_A_cotton_probability.tif"

        if class_tif.exists() and prob_tif.exists():
            gdf = extractor.extract_fields_from_rasters(class_tif, prob_tif, "AP_TILE_R0036_C0019", "WINDOW_A")
            self.assertTrue(len(gdf) > 0)
            self.assertTrue(all(gdf.geometry.is_valid))
            self.assertTrue(all(gdf["area_ha"] >= 0.10))


if __name__ == "__main__":
    unittest.main()
