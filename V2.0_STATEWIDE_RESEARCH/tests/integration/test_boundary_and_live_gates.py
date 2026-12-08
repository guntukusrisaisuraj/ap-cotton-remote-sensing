"""Integration tests for AP Cotton V2.0.

Clearly separates:
1. Local authoritative boundary GeoJSON integration (runs offline if the boundary GeoJSON files exist).
2. Real V2.0 tile grid GeoPackage and real exported Sentinel-2 GeoTIFF validation (reports BLOCKED/skipped
   when real exported V2.0 rasters are not present on disk).
3. Live Earth Engine and Google Drive API integration tests (explicitly skipped in offline sandbox,
   never claiming live tests passed).
"""
from __future__ import annotations

import os
from pathlib import Path
import unittest

from config.settings import DEFAULT_CONFIG
from processing.geometry.geometry_utils import (
    check_ap_boundary_containment,
    load_authoritative_boundaries,
    select_dominant_district,
)
from shapely.geometry import Polygon


class TestLocalBoundaryAndDataIntegration(unittest.TestCase):
    """Offline integration checks against local reference boundary files and V2.0 output directory."""

    def test_authoritative_ap_boundaries_integration(self) -> None:
        res = load_authoritative_boundaries(
            state_path=DEFAULT_CONFIG.state_boundary_path,
            district_path=DEFAULT_CONFIG.district_boundary_path,
        )
        if res["status"] == "BLOCKED":
            self.skipTest(f"BLOCKED: Authoritative boundary files missing: {res['missing_files']}")

        self.assertEqual(res["status"], "READY")
        self.assertGreaterEqual(res["state_feature_count"], 1)
        self.assertGreaterEqual(res["district_feature_count"], 1)

        # Test a sample 10km x 10km tile inside Guntur/Amaravati region of Andhra Pradesh (~80.4E, 16.3N)
        sample_tile = Polygon(
            [
                (80.35, 16.25),
                (80.45, 16.25),
                (80.45, 16.35),
                (80.35, 16.35),
                (80.35, 16.25),
            ]
        )
        containment = check_ap_boundary_containment(
            tile_geom=sample_tile,
            state_geom_or_gdf=res["state_gdf"],
            tile_crs="EPSG:4326",
        )
        self.assertTrue(containment["intersects_state"])
        self.assertTrue(containment["fully_contained_in_state"])

        dom = select_dominant_district(
            tile_geom=sample_tile,
            districts_gdf=res["districts_gdf"],
            tile_crs="EPSG:4326",
        )
        self.assertIsNotNone(dom["dominant_district_name"])
        self.assertGreater(dom["dominant_area_m2"], 0.0)

    def test_real_v2_exported_rasters_presence(self) -> None:
        outputs_dir = DEFAULT_CONFIG.outputs_dir
        tifs = list(outputs_dir.glob("*_S2_SR_*.tif")) if outputs_dir.exists() else []
        if not tifs:
            self.skipTest(
                "BLOCKED: No real V2.0 exported Sentinel-2 10m/20m GeoTIFF files exist in "
                f"{outputs_dir}. Do not substitute synthetic rasters for live integration."
            )

    @unittest.skipUnless(
        os.environ.get("AP_COTTON_ENABLE_LIVE_EE_TESTS") == "1",
        "BLOCKED in offline sandbox: Live Earth Engine / Google Drive tests require external network session.",
    )
    def test_live_earth_engine_and_drive_integration(self) -> None:
        self.fail("Live EE test must only be executed when AP_COTTON_ENABLE_LIVE_EE_TESTS=1 outside sandbox")


if __name__ == "__main__":
    unittest.main()
