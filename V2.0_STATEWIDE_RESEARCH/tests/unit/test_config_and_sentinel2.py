"""Offline unit tests for configuration, Sentinel-2 band grouping, SCL masking, and QA60 bit decoding."""
from __future__ import annotations

import unittest
import numpy as np
from shapely.geometry import Polygon

from config.settings import (
    BandGroupConfig,
    ConfigurationError,
    ProcessingConfig,
    SCLMaskPolicy,
    load_config,
)
from processing.satellite.sentinel2_pipeline import (
    BANDS_10M,
    BANDS_20M,
    OfflineMockEEAdapter,
    Sentinel2ProcessingError,
    build_scl_mask_numpy,
    combine_scl_and_qa60_mask_numpy,
    decode_qa60_bits_numpy,
    get_product_band_spec,
    prepare_tile_processing_plan,
)


class TestConfigurationAndSentinel2Pipeline(unittest.TestCase):
    """Tests items 1, 2, 3, 4, and 17 from Section K."""

    def test_band_grouping_10m_and_20m_separation(self) -> None:
        cfg = BandGroupConfig()
        spec_10m = get_product_band_spec("10m", cfg)
        spec_20m = get_product_band_spec("20m", cfg)

        self.assertEqual(spec_10m["bands"], ["B2", "B3", "B4", "B8"])
        self.assertEqual(spec_10m["band_count"], 4)
        self.assertEqual(spec_10m["native_resolution_m"], 10.0)
        self.assertFalse(spec_10m["resampled"])

        self.assertEqual(spec_20m["bands"], ["B5", "B6", "B7", "B8A", "B11", "B12"])
        self.assertEqual(spec_20m["band_count"], 6)
        self.assertEqual(spec_20m["native_resolution_m"], 20.0)
        self.assertFalse(spec_20m["resampled"])

        with self.assertRaises(ConfigurationError):
            BandGroupConfig(bands_10m=("B2", "B3", "B4", "B5"))
        with self.assertRaises(ConfigurationError):
            BandGroupConfig(resolution_20m=10.0)

    def test_scl_masking_default_and_configurable_classes(self) -> None:
        # 2D synthetic SCL grid containing all 12 classes (0..11)
        scl_grid = np.array(
            [
                [0, 1, 2, 3],
                [4, 5, 6, 7],
                [8, 9, 10, 11],
            ],
            dtype=np.uint8,
        )

        # Default policy: retain only 4 (vegetation) and 5 (bare soil)
        valid_mask, diag = build_scl_mask_numpy(scl_grid)
        self.assertEqual(diag["retained_classes"], [4, 5])
        self.assertEqual(diag["valid_pixels"], 2)
        self.assertTrue(valid_mask[1, 0])  # class 4
        self.assertTrue(valid_mask[1, 1])  # class 5
        self.assertFalse(valid_mask[0, 0])  # class 0 (no data)
        self.assertFalse(valid_mask[0, 1])  # class 1 (saturated/defective)
        self.assertFalse(valid_mask[0, 2])  # class 2 (dark area)
        self.assertFalse(valid_mask[0, 3])  # class 3 (cloud shadow)
        self.assertFalse(valid_mask[1, 2])  # class 6 (water - excluded by default)
        self.assertFalse(valid_mask[1, 3])  # class 7 (unclassified - excluded by default)
        self.assertFalse(valid_mask[2, 0])  # class 8 (cloud medium)
        self.assertFalse(valid_mask[2, 1])  # class 9 (cloud high)
        self.assertFalse(valid_mask[2, 2])  # class 10 (cirrus)
        self.assertFalse(valid_mask[2, 3])  # class 11 (snow/ice)

        # Configurable water (class 6), dark area (class 2), and unclassified (class 7)
        policy_with_water = SCLMaskPolicy(include_water=True)
        valid_w, diag_w = build_scl_mask_numpy(scl_grid, policy=policy_with_water)
        self.assertEqual(diag_w["retained_classes"], [4, 5, 6])
        self.assertTrue(valid_w[1, 2])  # class 6 now retained
        self.assertEqual(diag_w["valid_pixels"], 3)

        # Cannot remove mandatory retained classes 4 or 5
        with self.assertRaises(ConfigurationError):
            SCLMaskPolicy(custom_retained_classes=frozenset({4}))

    def test_qa60_bit_decoding_and_availability(self) -> None:
        # Pixel values:
        # 0: clear
        # 1024 (1 << 10): opaque cloud bit 10 set
        # 2048 (1 << 11): cirrus cloud bit 11 set
        # 3072 (1024 | 2048): both bits set
        # 512 (1 << 9): unrelated bit set (should remain clear)
        qa60 = np.array([[0, 1024], [2048, 512]], dtype=np.uint16)

        clear_mask, diag = decode_qa60_bits_numpy(qa60, qa60_available=True)
        self.assertIsNotNone(clear_mask)
        self.assertTrue(diag["qa60_applied"])
        self.assertEqual(diag["opaque_cloud_pixels"], 1)
        self.assertEqual(diag["cirrus_cloud_pixels"], 1)
        self.assertEqual(diag["clear_pixels"], 2)
        self.assertTrue(clear_mask[0, 0])
        self.assertFalse(clear_mask[0, 1])
        self.assertFalse(clear_mask[1, 0])
        self.assertTrue(clear_mask[1, 1])

        # When QA60 is unavailable over the date range
        none_mask, diag_unavail = decode_qa60_bits_numpy(None, qa60_available=False)
        self.assertIsNone(none_mask)
        self.assertFalse(diag_unavail["qa60_applied"])

        # Combined SCL + QA60
        scl = np.array([[4, 4], [5, 8]], dtype=np.uint8)
        combined, c_diag = combine_scl_and_qa60_mask_numpy(scl, qa60, qa60_available=True)
        # [0,0]: SCL=4 (valid) & QA60=0 (valid) -> True
        # [0,1]: SCL=4 (valid) & QA60=1024 (opaque cloud) -> False
        # [1,0]: SCL=5 (valid) & QA60=2048 (cirrus) -> False
        # [1,1]: SCL=8 (cloud) & QA60=512 (clear) -> False
        self.assertEqual(c_diag["combined_valid_pixels"], 1)
        self.assertTrue(combined[0, 0])
        self.assertFalse(combined[0, 1])

    def test_configuration_validation_and_secret_rejection(self) -> None:
        with self.assertRaises(ConfigurationError):
            ProcessingConfig(start_date="2024-11-10", end_date="2024-06-01")
        with self.assertRaises(ConfigurationError):
            ProcessingConfig(projected_metric_crs="EPSG:4326")
        with self.assertRaises(ConfigurationError):
            load_config(overrides={"google_api_key": "secret_value"})

    def test_export_metadata_and_offline_adapter_plan(self) -> None:
        cfg = ProcessingConfig()
        adapter = OfflineMockEEAdapter()
        tile_poly = Polygon([(80.0, 16.0), (80.09, 16.0), (80.09, 16.09), (80.0, 16.09), (80.0, 16.0)])

        plan = prepare_tile_processing_plan(
            tile_id="AP_TILE_TEST_0001",
            tile_geom=tile_poly,
            config=cfg,
            adapter=adapter,
            tile_crs="EPSG:4326",
        )
        # In offline mode, export submission is never fabricated as EXPORT_REQUESTED/COMPLETED
        self.assertEqual(plan["status"], "BLOCKED")
        self.assertIn("10m", plan["products"])
        self.assertIn("20m", plan["products"])
        self.assertEqual(plan["products"]["10m"]["bands"], list(BANDS_10M))
        self.assertEqual(plan["products"]["20m"]["bands"], list(BANDS_20M))
        self.assertEqual(plan["products"]["10m"]["native_resolution_m"], 10.0)
        self.assertEqual(plan["products"]["20m"]["native_resolution_m"], 20.0)
        self.assertFalse(plan["products"]["10m"]["task_submitted_live"])
        self.assertIsNone(plan["products"]["10m"]["export_task_id"])


if __name__ == "__main__":
    unittest.main()
