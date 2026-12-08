"""Seasonal monitoring, vegetation trajectories, and change detection for AP Cotton V2.0.

Provides:
- Multi-temporal comparison between Window A (Early Peak Kharif) and Window B (Maturity/Harvest).
- Vegetation index dynamics (delta NDVI, growth / senescent trajectory).
- SAR backscatter temporal delta (soil moisture and canopy biomass increase).
- Anomaly alerts: Persistent low vigor, abrupt vegetation decline, data gaps.
- Strictly separates observed satellite dynamics from cotton confirmation.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import rasterio

NODATA_VALUE = -9999.0


class SeasonalMonitoringEngine:
    """Computes multi-temporal seasonal changes and phenology indicators."""

    def compare_temporal_windows(
        self,
        window_a_ndvi_path: Path,
        window_b_ndvi_path: Path,
        output_diff_path: Path,
    ) -> Dict[str, Any]:
        """Compute delta NDVI (Window B minus Window A) and phenology state."""
        output_diff_path.parent.mkdir(parents=True, exist_ok=True)

        with rasterio.open(window_a_ndvi_path) as src_a:
            ndvi_a = src_a.read(1)
            prof = src_a.profile
            h, w = src_a.height, src_a.width

        with rasterio.open(window_b_ndvi_path) as src_b:
            ndvi_b = src_b.read(1)

        valid_mask = (
            (ndvi_a != NODATA_VALUE) & (ndvi_b != NODATA_VALUE) &
            ~np.isnan(ndvi_a) & ~np.isnan(ndvi_b)
        )

        delta_ndvi = np.full((h, w), NODATA_VALUE, dtype=np.float32)
        delta_ndvi[valid_mask] = ndvi_b[valid_mask] - ndvi_a[valid_mask]

        # Trajectory classification:
        # > +0.10: Active canopy growth / biomass increase
        # [-0.10, +0.10]: Stable mature canopy
        # < -0.10: Senescence / defoliation / harvest
        growth_pixels = int(np.sum(valid_mask & (delta_ndvi > 0.10)))
        stable_pixels = int(np.sum(valid_mask & (delta_ndvi >= -0.10) & (delta_ndvi <= 0.10)))
        senescent_pixels = int(np.sum(valid_mask & (delta_ndvi < -0.10)))
        valid_count = int(np.sum(valid_mask))

        prof.update(dtype="float32", nodata=NODATA_VALUE, compress="deflate")
        with rasterio.open(output_diff_path, "w", **prof) as dst:
            dst.write(delta_ndvi, 1)
            dst.update_tags(
                PRODUCT_TYPE="SEASONAL_DELTA_NDVI",
                COMPARISON="WINDOW_B_MINUS_WINDOW_A",
                GENERATION_TIMESTAMP_UTC=datetime.now(timezone.utc).isoformat(),
            )

        mean_delta = float(np.mean(delta_ndvi[valid_mask])) if valid_count > 0 else 0.0

        return {
            "output_raster": str(output_diff_path),
            "valid_pixels": valid_count,
            "mean_delta_ndvi": round(mean_delta, 4),
            "trajectory_breakdown": {
                "active_growth_pixels": growth_pixels,
                "stable_canopy_pixels": stable_pixels,
                "senescent_or_harvested_pixels": senescent_pixels,
            },
            "status": "COMPLETED",
        }
