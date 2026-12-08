#!/usr/bin/env python3
"""
Task 12 — Reusable Grid-Based Satellite Processing Integration Module
=====================================================================
Integrates the 1,872-cell statewide equal-area grid (EPSG:6933) with
multi-temporal 74-band Sentinel-2 feature stacks.
Keeps Field Segmentation and Cotton Classification strictly decoupled.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.windows import from_bounds
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry


@dataclass
class GridRasterIntegrationResult:
    grid_cell_id: str
    raster_path: str
    raster_exists: bool
    raster_crs: Optional[str]
    expected_crs: str
    crs_match: bool
    band_count: int
    expected_bands: int
    bands_complete: bool
    intersects: bool
    intersection_area_ha: float
    overlap_pct_of_raster: float
    valid_data_pct: float
    nodata_pct: float
    processing_readiness_status: str
    notes: str = ""


class GridSatelliteIntegrator:
    """Reusable interface between EPSG:6933 grid cells and 74-band Sentinel-2 stacks."""

    def __init__(self, expected_bands: int = 74, grid_crs: str = "EPSG:6933"):
        self.expected_bands = expected_bands
        self.grid_crs = grid_crs

    @staticmethod
    def validate_unique_grid_ids(grid_gdf: gpd.GeoDataFrame, id_col: str = "grid_cell_id") -> List[str]:
        dups = grid_gdf[grid_gdf[id_col].duplicated()][id_col].astype(str).tolist()
        return dups

    def evaluate_cell_raster_intersection(
        self,
        grid_cell_id: str,
        grid_geometry: BaseGeometry,
        raster_path: Path,
        expected_raster_crs: Optional[str] = None,
    ) -> GridRasterIntegrationResult:
        if not raster_path.exists():
            return GridRasterIntegrationResult(
                grid_cell_id=grid_cell_id,
                raster_path=str(raster_path),
                raster_exists=False,
                raster_crs=None,
                expected_crs=expected_raster_crs or "ANY",
                crs_match=False,
                band_count=0,
                expected_bands=self.expected_bands,
                bands_complete=False,
                intersects=False,
                intersection_area_ha=0.0,
                overlap_pct_of_raster=0.0,
                valid_data_pct=0.0,
                nodata_pct=100.0,
                processing_readiness_status="BLOCKED_MISSING_RASTER",
                notes="Raster file not found on disk.",
            )

        with rasterio.open(raster_path) as src:
            r_crs = str(src.crs) if src.crs else "NONE"
            crs_match = True if expected_raster_crs is None else (r_crs == expected_raster_crs)
            b_count = int(src.count)
            bands_complete = b_count == self.expected_bands
            nodata_val = src.nodata

            r_bounds_poly = box(*src.bounds)
            r_footprint_6933 = (
                gpd.GeoSeries([r_bounds_poly], crs=src.crs).to_crs(self.grid_crs).iloc[0]
                if src.crs
                else r_bounds_poly
            )

            intersects = bool(grid_geometry.intersects(r_footprint_6933))
            inter_area_ha = 0.0
            overlap_pct = 0.0
            valid_pct = 0.0
            nodata_pct = 100.0

            if intersects:
                inter_geom = grid_geometry.intersection(r_footprint_6933)
                inter_area_ha = round(float(inter_geom.area) / 1e4, 4)
                r_area = float(r_footprint_6933.area)
                overlap_pct = round(100.0 * float(inter_geom.area) / r_area, 2) if r_area > 0 else 0.0

                # Window-based read of Band 1 for valid/NoData coverage
                arr = src.read(1)
                total_px = arr.size
                if nodata_val is not None and not np.isnan(nodata_val):
                    valid_mask = (arr != nodata_val) & np.isfinite(arr)
                else:
                    valid_mask = np.isfinite(arr)
                valid_px = int(np.sum(valid_mask))
                valid_pct = round(100.0 * valid_px / total_px, 2) if total_px > 0 else 0.0
                nodata_pct = round(100.0 - valid_pct, 2)

            if not crs_match:
                status = "BLOCKED_CRS_MISMATCH"
            elif not intersects:
                status = "NON_INTERSECTING"
            elif not bands_complete:
                status = "BLOCKED_MISSING_BANDS"
            elif valid_pct == 0.0:
                status = "BLOCKED_ALL_NODATA"
            else:
                status = "READY_FOR_DECOUPLED_SEGMENTATION_AND_CLASSIFICATION"

            return GridRasterIntegrationResult(
                grid_cell_id=grid_cell_id,
                raster_path=str(raster_path),
                raster_exists=True,
                raster_crs=r_crs,
                expected_crs=expected_raster_crs or r_crs,
                crs_match=crs_match,
                band_count=b_count,
                expected_bands=self.expected_bands,
                bands_complete=bands_complete,
                intersects=intersects,
                intersection_area_ha=inter_area_ha,
                overlap_pct_of_raster=overlap_pct,
                valid_data_pct=valid_pct,
                nodata_pct=nodata_pct,
                processing_readiness_status=status,
            )
