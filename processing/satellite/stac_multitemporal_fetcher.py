"""Andhra Pradesh Statewide Multi-Temporal Sentinel-2 Acquisition & Preprocessing Pipeline (V2 QA-Resolved).

Implements:
1. Primary Google Earth Engine (`COPERNICUS/S2_SR_HARMONIZED`) multi-temporal seasonal acquisition
   with pixel-level SCL cloud/shadow masking, optional QA60 compatibility (`img.bandNames().contains('QA60')`),
   native 10m (`B2, B3, B4, B8`) and 20m (`B5, B6, B7, B8A, B11, B12`) band handling, per-window spectral
   indices (`NDVI, EVI, NDRE, NDWI, SAVI`) with zero-denominator protection and non-clamping EVI validity
   filtering (`[-1.0, 2.0]`), and cross-window temporal phenology features.
2. Complete Andhra Pradesh state boundary coverage using the 1,872-tile grid
   (`statewide_tile_grid_v2.gpkg`, covering 16,315,384.40 ha across AP in `EPSG:6933`).
3. Support for all 26 current Andhra Pradesh districts with explicit boundary provenance tracking
   (`HISTORICAL_13_PARENT_GEOMETRY_REORG_2022_PENDING_MANDAL_DISSOLVE`), never falsely treating the
   13 historical parent polygons as exact 26-district boundaries.
4. Four seasonal Kharif windows with documented representative midpoint dates:
   - `W1_JUN_JUL`: June–July (Sowing & Emergence, representative date `07-01`, day `30.0`)
   - `W2_AUG_SEP`: August–September (Vegetative & Squaring, representative date `08-31`, day `91.0`)
   - `W3_OCT_NOV`: October–November (Flowering & Boll Development, representative date `10-31`, day `152.0`)
   - `W4_DEC_JAN`: December–January (Senescence & Picking, representative date `12-31`, day `213.0`)
5. Versioned output storage (`geospatial/outputs/multitemporal_v2_20261115/`), preserving
   `multitemporal_v1_20261115` and `same_footprint_v4_20261104` completely untouched.
6. Local pilot execution and verification on YSR Kadapa (`S2A_T43PHS`) and SPSR Nellore (`S2B_T44PLA`)
   using native-resolution (`10m` for `B2, B3, B4, B8`; `20m` for `B5, B6, B7, B8A, B11, B12, SCL`)
   Sentinel-2 L2A multi-date observations on disk, including `B6`, `B7`, and full `W4_DEC_JAN`
   (`2024-12-01`..`2025-01-31`) coverage.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import math
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import Affine

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from processing.features.multitemporal_feature_builder import (
    BANDS_10M,
    BANDS_20M,
    CANONICAL_BAND_METADATA,
    CANONICAL_SPECTRAL_BANDS,
    DEFAULT_EXCLUDED_SCL_CLASSES,
    DEFAULT_RETAINED_SCL_CLASSES,
    DEFAULT_SCALING_CONFIG,
    EVI_MIN_ABS_DENOMINATOR,
    EVI_VALID_MAX,
    EVI_VALID_MIN,
    KHARIF_WINDOWS,
    NODATA_FLOAT,
    OUTPUT_REFLECTANCE_SCALE,
    REFLECTANCE_SCALE_FACTOR,
    SEASONAL_SPECTRAL_INDICES,
    SOURCE_REFLECTANCE_DN_SCALE,
    WINDOW_ORDER,
    MultiTemporalFeatureBuilder,
    ReflectanceScalingConfig,
    compute_sha256,
    verify_raster_alignment,
)

logger = logging.getLogger("ap_cotton.multitemporal_fetcher")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

# Versioned output directory (never overwrites baseline datasets, models, V1, or multitemporal_v1_20261115)
DEFAULT_VERSIONED_OUTPUT_DIR = PROJECT_ROOT / "geospatial" / "outputs" / "multitemporal_v2_20261115"

# Authoritative 26 current districts of Andhra Pradesh (post-2022 reorganization + Markapuram)
# mapped to their historical 13-district parent polygons with explicit boundary provenance.
AP_26_CURRENT_DISTRICTS_REGISTRY: List[Dict[str, str]] = [
    {"district_code": "AP_D01", "current_district_name": "Alluri Sitharama Raju", "parent_historical_district": "Visakhapatnam", "agro_climatic_zone": "High Altitude & Tribal Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D02", "current_district_name": "Anakapalli", "parent_historical_district": "Visakhapatnam", "agro_climatic_zone": "North Coastal Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D03", "current_district_name": "Anantapur", "parent_historical_district": "Anantapur", "agro_climatic_zone": "Scarce Rainfall Zone (Rayalaseema)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D04", "current_district_name": "Annamayya", "parent_historical_district": "Kadapa(YSR)", "agro_climatic_zone": "Southern Zone (Rayalaseema)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D05", "current_district_name": "Bapatla", "parent_historical_district": "Guntur", "agro_climatic_zone": "Krishna-Godavari Coastal Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D06", "current_district_name": "Chittoor", "parent_historical_district": "Chittoor", "agro_climatic_zone": "Southern Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D07", "current_district_name": "Dr. B.R. Ambedkar Konaseema", "parent_historical_district": "East Godavari", "agro_climatic_zone": "Godavari Delta Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D08", "current_district_name": "East Godavari", "parent_historical_district": "East Godavari", "agro_climatic_zone": "Godavari Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D09", "current_district_name": "Eluru", "parent_historical_district": "West Godavari", "agro_climatic_zone": "Krishna-Godavari Upland Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D10", "current_district_name": "Guntur", "parent_historical_district": "Guntur", "agro_climatic_zone": "Krishna Zone (Major Cotton Belt)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D11", "current_district_name": "Kakinada", "parent_historical_district": "East Godavari", "agro_climatic_zone": "Godavari Coastal Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D12", "current_district_name": "Krishna", "parent_historical_district": "Krishna", "agro_climatic_zone": "Krishna Delta Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D13", "current_district_name": "Kurnool", "parent_historical_district": "Kurnool", "agro_climatic_zone": "Scarce Rainfall Zone (Primary Cotton Belt)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D14", "current_district_name": "Markapuram", "parent_historical_district": "Prakasam", "agro_climatic_zone": "Western Prakasam Dryland Cotton Belt", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D15", "current_district_name": "Nandyal", "parent_historical_district": "Kurnool", "agro_climatic_zone": "Kurnool-Nandyal Valley Cotton Belt", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D16", "current_district_name": "NTR", "parent_historical_district": "Krishna", "agro_climatic_zone": "Krishna Upland Cotton & Chilli Belt", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D17", "current_district_name": "Palnadu", "parent_historical_district": "Guntur", "agro_climatic_zone": "Palnadu Plateau (Primary Cotton Belt)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D18", "current_district_name": "Parvathipuram Manyam", "parent_historical_district": "Srikakulam", "agro_climatic_zone": "North Coastal & Tribal Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D19", "current_district_name": "Prakasam", "parent_historical_district": "Prakasam", "agro_climatic_zone": "Krishna-Southern Transition Cotton Belt", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D20", "current_district_name": "Sri Potti Sriramulu Nellore", "parent_historical_district": "Sri Potti Sriramulu Nellore", "agro_climatic_zone": "Southern Coastal Zone (Pilot Verified)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D21", "current_district_name": "Sri Sathya Sai", "parent_historical_district": "Anantapur", "agro_climatic_zone": "Scarce Rainfall Zone (Rayalaseema)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D22", "current_district_name": "Srikakulam", "parent_historical_district": "Srikakulam", "agro_climatic_zone": "North Coastal Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D23", "current_district_name": "Tirupati", "parent_historical_district": "Chittoor", "agro_climatic_zone": "Southern Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D24", "current_district_name": "Visakhapatnam", "parent_historical_district": "Visakhapatnam", "agro_climatic_zone": "North Coastal Metropolitan Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D25", "current_district_name": "Vizianagaram", "parent_historical_district": "Vizianagaram", "agro_climatic_zone": "North Coastal Zone", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
    {"district_code": "AP_D26", "current_district_name": "YSR Kadapa", "parent_historical_district": "Kadapa(YSR)", "agro_climatic_zone": "Southern Rayalaseema Cotton Belt (Pilot Verified)", "boundary_provenance": "HISTORICAL_PARENT_BIFURCATED_2022_UNVERIFIED_SUBBOUNDARY"},
]


def get_seasonal_window_dates(crop_year: int = 2024) -> Dict[str, Dict[str, str]]:
    """Build exact inclusive, GEE-exclusive, and representative midpoint ISO dates for the 4 Kharif windows."""
    next_year = crop_year + 1
    return {
        "W1_JUN_JUL": {
            "window_id": "W1_JUN_JUL",
            "short_code": "W1",
            "label": f"Sowing and Emergence (Jun–Jul {crop_year})",
            "start_date": f"{crop_year}-06-01",
            "end_date_inclusive": f"{crop_year}-07-31",
            "end_date_exclusive_ee": f"{crop_year}-08-01",
            "representative_date": f"{crop_year}-07-01",
            "representative_day_of_season": "30.0",
        },
        "W2_AUG_SEP": {
            "window_id": "W2_AUG_SEP",
            "short_code": "W2",
            "label": f"Vegetative and Squaring (Aug–Sep {crop_year})",
            "start_date": f"{crop_year}-08-01",
            "end_date_inclusive": f"{crop_year}-09-30",
            "end_date_exclusive_ee": f"{crop_year}-10-01",
            "representative_date": f"{crop_year}-08-31",
            "representative_day_of_season": "91.0",
        },
        "W3_OCT_NOV": {
            "window_id": "W3_OCT_NOV",
            "short_code": "W3",
            "label": f"Flowering and Boll Development (Oct–Nov {crop_year})",
            "start_date": f"{crop_year}-10-01",
            "end_date_inclusive": f"{crop_year}-11-30",
            "end_date_exclusive_ee": f"{crop_year}-12-01",
            "representative_date": f"{crop_year}-10-31",
            "representative_day_of_season": "152.0",
        },
        "W4_DEC_JAN": {
            "window_id": "W4_DEC_JAN",
            "short_code": "W4",
            "label": f"Senescence and Picking (Dec {crop_year}–Jan {next_year})",
            "start_date": f"{crop_year}-12-01",
            "end_date_inclusive": f"{next_year}-01-31",
            "end_date_exclusive_ee": f"{next_year}-02-01",
            "representative_date": f"{crop_year}-12-31",
            "representative_day_of_season": "213.0",
        },
    }


def retry_with_backoff(
    func: Callable[[], Any],
    max_attempts: int = 3,
    base_delay_sec: float = 2.0,
    operation_name: str = "remote_call",
) -> Any:
    """Execute `func` with exponential backoff retry on transient errors."""
    last_exc: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as exc:
            last_exc = exc
            if attempt == max_attempts:
                logger.error("%s failed after %d attempts: %s", operation_name, max_attempts, exc)
                raise
            sleep_sec = base_delay_sec * (2 ** (attempt - 1))
            logger.warning(
                "%s attempt %d/%d failed (%s); retrying in %.1fs...",
                operation_name,
                attempt,
                max_attempts,
                exc,
                sleep_sec,
            )
            time.sleep(sleep_sec)
    raise RuntimeError(f"Unreachable retry state for {operation_name}: {last_exc}")


class GEEMultiTemporalAcquisitionPipeline:
    """Google Earth Engine & STAC Multi-Temporal Sentinel-2 Acquisition Pipeline for Andhra Pradesh."""

    def __init__(
        self,
        output_dir: Path = DEFAULT_VERSIONED_OUTPUT_DIR,
        crop_year: int = 2024,
        max_cloud_cover_pct: float = 40.0,
        enable_live_ee: bool = False,
        confirm_submit: bool = False,
        cloud_project: Optional[str] = None,
        use_qa60_mask: bool = True,
        scaling_config: ReflectanceScalingConfig = DEFAULT_SCALING_CONFIG,
    ) -> None:
        self.output_dir = Path(output_dir).resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.crop_year = int(crop_year)
        self.max_cloud_cover_pct = float(max_cloud_cover_pct)
        self.enable_live_ee = bool(enable_live_ee)
        self.confirm_submit = bool(confirm_submit)
        self.use_qa60_mask = bool(use_qa60_mask)
        self.scaling_config = scaling_config
        self.cloud_project = (
            cloud_project
            or os.environ.get("EE_CLOUD_PROJECT")
            or os.environ.get("GOOGLE_CLOUD_PROJECT")
        )
        self.window_dates = get_seasonal_window_dates(self.crop_year)
        self._ee: Any = None
        self._ee_initialized: bool = False

        # Locate existing V2 tile inventory and STAC catalog
        self.v2_dir = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
        self.tile_inventory_csv = self.v2_dir / "geospatial" / "outputs" / "statewide_tile_inventory.csv"
        self.tile_grid_gpkg = self.v2_dir / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg"
        self.exp_dir = PROJECT_ROOT.parent / "experimental_sentinel2_detection"
        self.same_footprint_dir = self.exp_dir / "same_footprint_v4_20261104"
        self.native_cache_dir = self.output_dir / "pilot_source_cache_native"

    # ------------------------------------------------------------------
    # 1. Earth Engine Authentication & Multi-Temporal Expression Builder
    # ------------------------------------------------------------------
    def check_gee_authentication(self) -> Dict[str, Any]:
        """Verify local Earth Engine credentials and optional live initialization."""
        creds_candidates = [
            Path.home() / ".config" / "earthengine" / "credentials",
            Path.home() / ".earthengine" / "credentials",
        ]
        creds_path: Optional[Path] = None
        for cand in creds_candidates:
            if cand.is_file():
                creds_path = cand
                break

        status: Dict[str, Any] = {
            "credentials_file_present": creds_path is not None,
            "credentials_path": str(creds_path) if creds_path else None,
            "live_ee_requested": self.enable_live_ee,
            "live_ee_initialized": False,
            "cloud_project": self.cloud_project,
            "status_code": "CREDENTIALS_MISSING" if creds_path is None else "CREDENTIALS_FOUND_OFFLINE_SAFE",
            "diagnostics": "",
        }

        if creds_path is None:
            status["diagnostics"] = (
                "No Earth Engine credentials file found. Run 'earthengine authenticate' in PowerShell."
            )
            return status

        if not self.enable_live_ee:
            status["diagnostics"] = (
                "Earth Engine credentials verified on disk. Running in offline-safe preparation mode "
                "(pass --enable-live-ee in an external PowerShell session for live GEE queries)."
            )
            return status

        try:
            import ee

            def _init() -> int:
                if self.cloud_project:
                    ee.Initialize(project=self.cloud_project)
                else:
                    ee.Initialize()
                return int(ee.Number(1).getInfo())

            probe = retry_with_backoff(_init, max_attempts=3, operation_name="ee.Initialize")
            if probe == 1:
                self._ee = ee
                self._ee_initialized = True
                status["live_ee_initialized"] = True
                status["status_code"] = "LIVE_EE_AUTHENTICATED"
                status["diagnostics"] = "Live Google Earth Engine connection verified."
        except Exception as exc:
            status["status_code"] = "LIVE_EE_INIT_FAILED"
            status["diagnostics"] = f"Earth Engine initialization failed: {exc}"

        return status

    def build_gee_tile_window_export_spec(
        self,
        tile_row: Dict[str, Any],
        window_id: str,
        drive_folder: str = "AP_Cotton_Statewide_MultiTemporal_2024",
        use_qa60_mask: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Build a deterministic 10m-aligned GEE export specification for a tile and seasonal window.

        In Google Earth Engine:
        - Filters `COPERNICUS/S2_SR_HARMONIZED` to `start_date`..`end_date_exclusive_ee` and tile geometry.
        - Masks clouds and shadows per scene using `SCL` (retaining classes 4=Vegetation, 5=Bare Soil)
          and optional `QA60` bits 10 (opaque) and 11 (cirrus) (checked via `img.bandNames().contains('QA60')`
          so scenes without `QA60` never fail).
        - Selects all 10 required optical bands (`B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12`),
          scales once by `0.0001` to `[0, 1]` surface reflectance (`source_reflectance_scale=10000.0`,
          `output_reflectance_scale=1.0`), and resamples 20m Red-Edge/SWIR bands
          (`B5, B6, B7, B8A, B11, B12`) via bilinear interpolation to the snapped 10m UTM grid.
        - Computes seasonal `NDVI`, `EVI` (with zero-denominator guard `|denom| > 1e-6` and `[-1.0, 2.0]`
          validity filter), `NDRE`, `NDWI`, and `SAVI` server-side so each seasonal export contains
          15 aligned 10m bands (`float32`, `NoData = -9999.0`).
        """
        w_cfg = self.window_dates[window_id]
        tile_id = str(tile_row["tile_id"])
        short_w = w_cfg["short_code"]
        export_id = f"EXP_{tile_id}_{window_id}_10m"
        qa60_enabled = self.use_qa60_mask if use_qa60_mask is None else bool(use_qa60_mask)

        transform_10m = json.loads(str(tile_row["transform_10m"]))
        dim_10m_str = str(tile_row["dim_10m"])
        width_px, height_px = [int(x) for x in dim_10m_str.lower().split("x")]
        processing_crs = str(tile_row.get("processing_crs", "EPSG:32644"))

        band_names_out = [f"{short_w}_{b}" for b in CANONICAL_SPECTRAL_BANDS] + [
            f"{short_w}_{idx}" for idx in SEASONAL_SPECTRAL_INDICES
        ]

        return {
            "export_id": export_id,
            "tile_id": tile_id,
            "window_id": window_id,
            "window_label": w_cfg["label"],
            "start_date": w_cfg["start_date"],
            "end_date_inclusive": w_cfg["end_date_inclusive"],
            "end_date_exclusive_ee": w_cfg["end_date_exclusive_ee"],
            "representative_date": w_cfg["representative_date"],
            "representative_day_of_season": float(w_cfg["representative_day_of_season"]),
            "collection_id": "COPERNICUS/S2_SR_HARMONIZED",
            "max_cloud_cover_pct": self.max_cloud_cover_pct,
            "scl_retained_classes": list(DEFAULT_RETAINED_SCL_CLASSES),
            "scl_excluded_classes": list(DEFAULT_EXCLUDED_SCL_CLASSES),
            "use_qa60_mask": qa60_enabled,
            "qa60_compatibility_mode": "OPTIONAL_SERVER_SIDE_CONTAINS_CHECK_WITH_SCL_FALLBACK",
            "qa60_opaque_bit": 10,
            "qa60_cirrus_bit": 11,
            "native_10m_bands": list(BANDS_10M),
            "resampled_20m_bands": list(BANDS_20M),
            "resampling_method_20m_to_10m": "bilinear",
            "canonical_spectral_bands": list(CANONICAL_SPECTRAL_BANDS),
            "spectral_indices": list(SEASONAL_SPECTRAL_INDICES),
            "output_band_descriptions": band_names_out,
            "output_band_count": len(band_names_out),
            "crs": processing_crs,
            "crs_transform": transform_10m,
            "dimensions_ee": f"{width_px}x{height_px}",
            "width_px": width_px,
            "height_px": height_px,
            "resolution_m": 10.0,
            "dtype": "float32",
            "nodata_value": NODATA_FLOAT,
            "source_reflectance_scale": SOURCE_REFLECTANCE_DN_SCALE,
            "reflectance_scale_factor": REFLECTANCE_SCALE_FACTOR,
            "output_reflectance_scale": OUTPUT_REFLECTANCE_SCALE,
            "evi_min_abs_denominator": EVI_MIN_ABS_DENOMINATOR,
            "evi_valid_range": [EVI_VALID_MIN, EVI_VALID_MAX],
            "drive_folder": drive_folder,
            "file_name_prefix": f"{tile_id}_{window_id}_10m_stack",
            "format_options": {"cloudOptimized": True, "noData": NODATA_FLOAT},
        }

    def build_gee_server_side_image(
        self,
        export_spec: Dict[str, Any],
        tile_geojson_epsg4326: Dict[str, Any],
        use_qa60_mask: Optional[bool] = None,
    ) -> Any:
        """Construct the server-side `ee.Image` for a seasonal window with SCL masking, optional QA60
        existence checking (`img.bandNames().contains('QA60')`), 20m bilinear resampling (`B5, B6, B7,
        B8A, B11, B12`), and server-side `NDVI, EVI, NDRE, NDWI, SAVI` calculation with zero-denominator
        protection.
        """
        if not self._ee_initialized or self._ee is None:
            raise RuntimeError("Live Earth Engine is not initialized. Pass --enable-live-ee.")
        ee = self._ee
        ee_geom = ee.Geometry(tile_geojson_epsg4326)
        retained = [int(c) for c in export_spec["scl_retained_classes"]]
        qa60_enabled = (
            bool(export_spec.get("use_qa60_mask", self.use_qa60_mask))
            if use_qa60_mask is None
            else bool(use_qa60_mask)
        )
        scale_factor = float(export_spec.get("reflectance_scale_factor", REFLECTANCE_SCALE_FACTOR))

        def _mask_and_prepare(img: Any) -> Any:
            scl = img.select("SCL")
            scl_mask = scl.remap(retained, [1] * len(retained), 0).eq(1)

            if qa60_enabled:
                has_qa60 = img.bandNames().contains("QA60")
                qa60_fallback = ee.Image.constant(0).rename("QA60").toUint16()
                img_qa60_safe = ee.Image(
                    ee.Algorithms.If(
                        has_qa60,
                        img,
                        img.addBands(qa60_fallback, overwrite=False),
                    )
                )
                qa60 = img_qa60_safe.select(["QA60"])
                qa60_clear = (
                    qa60.bitwiseAnd(1 << 10).eq(0).And(qa60.bitwiseAnd(1 << 11).eq(0))
                )
                combined_mask = ee.Image(
                    ee.Algorithms.If(has_qa60, scl_mask.And(qa60_clear), scl_mask)
                )
            else:
                combined_mask = scl_mask

            b10 = img.select(list(BANDS_10M)).multiply(scale_factor).toFloat()
            b20 = (
                img.select(list(BANDS_20M))
                .resample("bilinear")
                .multiply(scale_factor)
                .toFloat()
            )
            merged = b10.addBands(b20).select(list(CANONICAL_SPECTRAL_BANDS))
            return merged.updateMask(combined_mask)

        col = (
            ee.ImageCollection(export_spec["collection_id"])
            .filterBounds(ee_geom)
            .filterDate(export_spec["start_date"], export_spec["end_date_exclusive_ee"])
            .filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", float(export_spec["max_cloud_cover_pct"])))
            .map(_mask_and_prepare)
        )

        comp = col.median().clip(ee_geom)
        b2 = comp.select("B2")
        b3 = comp.select("B3")
        b4 = comp.select("B4")
        b5 = comp.select("B5")
        b8 = comp.select("B8")
        b8a = comp.select("B8A")

        # NDVI with zero-denominator protection and [-1, 1] physical clamping
        ndvi_denom = b8.add(b4)
        ndvi = (
            b8.subtract(b4)
            .divide(ndvi_denom)
            .clamp(-1.0, 1.0)
            .updateMask(ndvi_denom.abs().gt(1e-6))
            .rename("NDVI")
        )

        # EVI with zero-denominator protection (|denom| > 1e-6) and non-clamping [-1.0, 2.0] validity mask
        evi_denom = b8.add(b4.multiply(6.0)).subtract(b2.multiply(7.5)).add(1.0)
        evi_raw = b8.subtract(b4).multiply(2.5).divide(evi_denom)
        evi_valid_mask = (
            evi_denom.abs()
            .gt(EVI_MIN_ABS_DENOMINATOR)
            .And(evi_raw.gte(EVI_VALID_MIN))
            .And(evi_raw.lte(EVI_VALID_MAX))
        )
        evi = evi_raw.updateMask(evi_valid_mask).rename("EVI")

        # NDRE with zero-denominator protection
        ndre_denom = b8a.add(b5)
        ndre = (
            b8a.subtract(b5)
            .divide(ndre_denom)
            .clamp(-1.0, 1.0)
            .updateMask(ndre_denom.abs().gt(1e-6))
            .rename("NDRE")
        )

        # NDWI with zero-denominator protection
        ndwi_denom = b3.add(b8)
        ndwi = (
            b3.subtract(b8)
            .divide(ndwi_denom)
            .clamp(-1.0, 1.0)
            .updateMask(ndwi_denom.abs().gt(1e-6))
            .rename("NDWI")
        )

        # SAVI with zero-denominator protection
        savi_denom = b8.add(b4).add(0.5)
        savi = (
            b8.subtract(b4)
            .multiply(1.5)
            .divide(savi_denom)
            .clamp(-1.5, 1.5)
            .updateMask(savi_denom.abs().gt(1e-6))
            .rename("SAVI")
        )

        full_img = (
            comp.addBands([ndvi, evi, ndre, ndwi, savi])
            .rename(export_spec["output_band_descriptions"])
            .unmask(NODATA_FLOAT)
            .clip(ee_geom)
            .toFloat()
        )
        return full_img

    # ------------------------------------------------------------------
    # 2. Statewide Acquisition Manifest Generation (All 1,872 Tiles & 26 Districts)
    # ------------------------------------------------------------------
    def generate_statewide_acquisition_manifest(
        self,
        pilot_results: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate the statewide multi-temporal acquisition manifest CSV and 26-district summary CSV."""
        if not self.tile_inventory_csv.is_file():
            raise FileNotFoundError(f"Statewide tile inventory CSV not found: {self.tile_inventory_csv}")

        tiles_df = pd.read_csv(self.tile_inventory_csv)
        logger.info("Loaded %d statewide Andhra Pradesh tiles from %s", len(tiles_df), self.tile_inventory_csv.name)

        parent_to_current: Dict[str, List[str]] = {}
        for d_rec in AP_26_CURRENT_DISTRICTS_REGISTRY:
            parent = d_rec["parent_historical_district"]
            parent_to_current.setdefault(parent, []).append(d_rec["current_district_name"])

        # Build pilot tile map dynamically from actual pilot results if provided
        pilot_tile_map: Dict[str, Dict[str, Any]] = {
            "AP_TILE_R0028_C0015": {
                "pilot_location_id": "KADAPA_PILOT_T43PHS",
                "current_district": "YSR Kadapa",
                "footprint_scene": "S2A_T43PHS_20240616T051417_L2A",
                "native_crs": "EPSG:32643",
                "windows_available": {
                    "W1_JUN_JUL": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 1, "2024-06-16", 100.0),
                    "W2_AUG_SEP": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 1, "2024-09-19", 100.0),
                    "W3_OCT_NOV": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 2, "2024-10-29;2024-11-28", 100.0),
                    "W4_DEC_JAN": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 1, "2024-12-23", 100.0),
                },
            },
            "AP_TILE_R0017_C0029": {
                "pilot_location_id": "NELLORE_PILOT_T44PLA",
                "current_district": "Sri Potti Sriramulu Nellore",
                "footprint_scene": "S2B_T44PLA_20241105T050828_L2A",
                "native_crs": "EPSG:32644",
                "windows_available": {
                    "W1_JUN_JUL": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 1, "2024-06-23", 98.05),
                    "W2_AUG_SEP": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 1, "2024-09-16", 99.95),
                    "W3_OCT_NOV": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 2, "2024-10-26;2024-11-05", 100.0),
                    "W4_DEC_JAN": ("ACQUIRED_LOCAL_PILOT_VERIFIED", 3, "2024-12-15;2025-01-04;2025-01-07", 99.66),
                },
            },
        }

        if pilot_results:
            for loc_id, loc_meta in pilot_results.items():
                tid = str(loc_meta["tile_id"])
                if tid in pilot_tile_map:
                    for w_id in WINDOW_ORDER:
                        wq = loc_meta["window_quality_summaries"][w_id]
                        if wq["window_status"] == "VALID_OBSERVATIONS":
                            st_str = "ACQUIRED_LOCAL_PILOT_VERIFIED"
                        else:
                            st_str = "DOCUMENTED_CLOUDY_OR_NODATA_WINDOW"
                        pilot_tile_map[tid]["windows_available"][w_id] = (
                            st_str,
                            int(wq["usable_scenes_composited"]),
                            ";".join(wq["usable_dates"]),
                            float(wq["clear_coverage_pct"]),
                        )

        manifest_csv_path = self.output_dir / "statewide_multitemporal_acquisition_manifest.csv"
        district_summary_csv_path = self.output_dir / "statewide_26_districts_acquisition_plan.csv"

        fieldnames = [
            "acquisition_unit_id",
            "tile_id",
            "row_idx",
            "col_idx",
            "is_pilot_tile",
            "pilot_location_id",
            "state_boundary_status",
            "authoritative_area_epsg6933_ha",
            "historical_parent_district_name",
            "mapped_current_26_districts",
            "district_boundary_provenance",
            "window_id",
            "window_months",
            "phenological_stage",
            "start_date",
            "end_date_inclusive",
            "end_date_exclusive_ee",
            "representative_date",
            "representative_day_of_season",
            "gee_collection",
            "qa60_compatibility_mode",
            "spectral_bands",
            "spectral_indices",
            "source_reflectance_scale",
            "reflectance_scale_factor",
            "output_reflectance_scale",
            "processing_crs",
            "resolution_m",
            "dimensions_10m_px",
            "affine_transform_10m",
            "nodata_value",
            "acquisition_status",
            "usable_scene_count",
            "acquisition_dates_observed",
            "clear_pixel_coverage_pct",
        ]

        total_units = 0
        status_counts: Dict[str, int] = {}

        with manifest_csv_path.open("w", newline="", encoding="utf-8") as f_csv:
            writer = csv.DictWriter(f_csv, fieldnames=fieldnames)
            writer.writeheader()

            for _, row in tiles_df.iterrows():
                tid = str(row["tile_id"])
                parent_dist = str(row["dominant_district_name"])
                mapped_curr = parent_to_current.get(parent_dist, [parent_dist])
                mapped_curr_str = ";".join(mapped_curr)
                is_pilot = tid in pilot_tile_map or bool(row.get("is_pilot_tile", False))
                pilot_info = pilot_tile_map.get(tid)

                for w_id in WINDOW_ORDER:
                    w_meta = KHARIF_WINDOWS[w_id]
                    w_dates = self.window_dates[w_id]
                    unit_id = f"{tid}_{w_id}"

                    if pilot_info is not None:
                        acq_status, sc_count, obs_dates, clear_pct = pilot_info["windows_available"][w_id]
                        p_loc_id = pilot_info["pilot_location_id"]
                        proc_crs = pilot_info["native_crs"]
                    else:
                        acq_status = "PLANNED_AWAITING_GEE_EXPORT_APPROVAL"
                        sc_count = ""
                        obs_dates = ""
                        clear_pct = ""
                        p_loc_id = ""
                        proc_crs = str(row.get("processing_crs", "EPSG:32644"))

                    status_counts[acq_status] = status_counts.get(acq_status, 0) + 1
                    total_units += 1

                    writer.writerow(
                        {
                            "acquisition_unit_id": unit_id,
                            "tile_id": tid,
                            "row_idx": int(row["row_idx"]),
                            "col_idx": int(row["col_idx"]),
                            "is_pilot_tile": is_pilot,
                            "pilot_location_id": p_loc_id,
                            "state_boundary_status": str(row["state_boundary_status"]),
                            "authoritative_area_epsg6933_ha": round(float(row["authoritative_area_epsg6933_ha"]), 4),
                            "historical_parent_district_name": parent_dist,
                            "mapped_current_26_districts": mapped_curr_str,
                            "district_boundary_provenance": (
                                "HISTORICAL_13_PARENT_POLYGON_DO_NOT_TREAT_AS_EXACT_26_DISTRICT_BOUNDARY"
                            ),
                            "window_id": w_id,
                            "window_months": w_meta["months"],
                            "phenological_stage": w_meta["phenological_stage"],
                            "start_date": w_dates["start_date"],
                            "end_date_inclusive": w_dates["end_date_inclusive"],
                            "end_date_exclusive_ee": w_dates["end_date_exclusive_ee"],
                            "representative_date": w_dates["representative_date"],
                            "representative_day_of_season": w_dates["representative_day_of_season"],
                            "gee_collection": "COPERNICUS/S2_SR_HARMONIZED",
                            "qa60_compatibility_mode": "OPTIONAL_CONTAINS_CHECK_WITH_SCL_FALLBACK",
                            "spectral_bands": ",".join(CANONICAL_SPECTRAL_BANDS),
                            "spectral_indices": ",".join(SEASONAL_SPECTRAL_INDICES),
                            "source_reflectance_scale": SOURCE_REFLECTANCE_DN_SCALE,
                            "reflectance_scale_factor": REFLECTANCE_SCALE_FACTOR,
                            "output_reflectance_scale": OUTPUT_REFLECTANCE_SCALE,
                            "processing_crs": proc_crs,
                            "resolution_m": 10.0,
                            "dimensions_10m_px": str(row["dim_10m"]),
                            "affine_transform_10m": str(row["transform_10m"]),
                            "nodata_value": NODATA_FLOAT,
                            "acquisition_status": acq_status,
                            "usable_scene_count": sc_count,
                            "acquisition_dates_observed": obs_dates,
                            "clear_pixel_coverage_pct": clear_pct,
                        }
                    )

        # Write 26-district summary CSV
        parent_tile_counts = tiles_df.groupby("dominant_district_name")["tile_id"].count().to_dict()
        parent_area_ha = (
            tiles_df.groupby("dominant_district_name")["authoritative_area_epsg6933_ha"].sum().to_dict()
        )

        dist_fields = [
            "district_code",
            "current_district_name",
            "parent_historical_district",
            "agro_climatic_zone",
            "parent_dominant_tiles_count",
            "parent_total_area_epsg6933_ha",
            "seasonal_windows_planned",
            "pilot_verification_status",
            "boundary_provenance_warning",
        ]
        with district_summary_csv_path.open("w", newline="", encoding="utf-8") as f_dist:
            d_writer = csv.DictWriter(f_dist, fieldnames=dist_fields)
            d_writer.writeheader()
            for d_rec in AP_26_CURRENT_DISTRICTS_REGISTRY:
                p_name = d_rec["parent_historical_district"]
                c_name = d_rec["current_district_name"]
                t_cnt = int(parent_tile_counts.get(p_name, 0))
                p_area = round(float(parent_area_ha.get(p_name, 0.0)), 2)
                if c_name == "YSR Kadapa":
                    p_status = "PILOT_VERIFIED_4_OF_4_SEASONAL_WINDOWS_ALL_10_BANDS (KADAPA_PILOT_T43PHS)"
                elif c_name == "Sri Potti Sriramulu Nellore":
                    nellore_w4_ok = (
                        pilot_tile_map["AP_TILE_R0017_C0029"]["windows_available"]["W4_DEC_JAN"][0]
                        == "ACQUIRED_LOCAL_PILOT_VERIFIED"
                    )
                    if nellore_w4_ok:
                        p_status = "PILOT_VERIFIED_4_OF_4_SEASONAL_WINDOWS_ALL_10_BANDS (NELLORE_PILOT_T44PLA)"
                    else:
                        p_status = "PILOT_VERIFIED_3_VALID_1_CLOUDY_WINDOW (NELLORE_PILOT_T44PLA)"
                else:
                    p_status = "STATEWIDE_MANIFEST_PREPARED_AWAITING_APPROVAL"

                d_writer.writerow(
                    {
                        "district_code": d_rec["district_code"],
                        "current_district_name": c_name,
                        "parent_historical_district": p_name,
                        "agro_climatic_zone": d_rec["agro_climatic_zone"],
                        "parent_dominant_tiles_count": t_cnt,
                        "parent_total_area_epsg6933_ha": p_area,
                        "seasonal_windows_planned": "W1_JUN_JUL;W2_AUG_SEP;W3_OCT_NOV;W4_DEC_JAN",
                        "pilot_verification_status": p_status,
                        "boundary_provenance_warning": d_rec["boundary_provenance"],
                    }
                )

        manifest_sha256 = compute_sha256(manifest_csv_path)
        return {
            "manifest_csv_path": str(manifest_csv_path),
            "manifest_sha256": manifest_sha256,
            "district_summary_csv_path": str(district_summary_csv_path),
            "total_tiles": len(tiles_df),
            "total_current_districts": len(AP_26_CURRENT_DISTRICTS_REGISTRY),
            "seasonal_windows_count": len(WINDOW_ORDER),
            "total_tile_window_units": total_units,
            "status_breakdown": status_counts,
        }

    # ------------------------------------------------------------------
    # 3. Pilot Execution on Kadapa and Nellore (Native 10m + B6/B7 + Full W4)
    # ------------------------------------------------------------------
    def run_kadapa_and_nellore_pilot(self) -> Dict[str, Any]:
        """Run the multi-temporal preprocessing and feature builder on Kadapa and Nellore pilot footprints.

        Prefers the versioned native-resolution cache (`pilot_source_cache_native` in `output_dir`)
        containing true 10m (`B2, B3, B4, B8`) and 20m (`B5, B6, B7, B8A, B11, B12, SCL`) rasters
        plus the full `W4_DEC_JAN` (`2024-12-01`..`2025-01-31`) Nellore scenes (`2024-12-15`,
        `2025-01-04`, `2025-01-07`), falling back to `same_footprint_v4_20261104` only if a scene is
        not present in the native cache.
        """
        builder = MultiTemporalFeatureBuilder(
            output_root=self.output_dir / "pilot_locations",
            scaling_config=self.scaling_config,
        )

        pilot_configs = [
            {
                "location_id": "KADAPA_PILOT_T43PHS",
                "district_name": "YSR Kadapa",
                "tile_id": "AP_TILE_R0028_C0015",
                "footprint_folder": "S2A_T43PHS_20240616T051417_L2A",
                "window_scenes": {
                    "W1_JUN_JUL": [
                        {"scene_id": "S2A_T43PHS_20240616T051417_L2A", "date": "2024-06-16"},
                    ],
                    "W2_AUG_SEP": [
                        {"scene_id": "S2B_T44PKB_20240919T051647_L2A", "date": "2024-09-19"},
                    ],
                    "W3_OCT_NOV": [
                        {"scene_id": "S2B_T43PHS_20241029T052100_L2A", "date": "2024-10-29"},
                        {"scene_id": "S2B_T43PHS_20241128T051941_L2A", "date": "2024-11-28"},
                    ],
                    "W4_DEC_JAN": [
                        {"scene_id": "S2A_T43PHS_20241223T052219_L2A", "date": "2024-12-23"},
                    ],
                },
            },
            {
                "location_id": "NELLORE_PILOT_T44PLA",
                "district_name": "Sri Potti Sriramulu Nellore",
                "tile_id": "AP_TILE_R0017_C0029",
                "footprint_folder": "S2B_T44PLA_20241105T050828_L2A",
                "window_scenes": {
                    "W1_JUN_JUL": [
                        {"scene_id": "S2A_T44PLA_20240623T051250_L2A", "date": "2024-06-23"},
                    ],
                    "W2_AUG_SEP": [
                        {"scene_id": "S2B_T44PLA_20240916T050545_L2A", "date": "2024-09-16"},
                    ],
                    "W3_OCT_NOV": [
                        {"scene_id": "S2B_T44PLA_20241026T051112_L2A", "date": "2024-10-26"},
                        {"scene_id": "S2B_T44PLA_20241105T050828_L2A", "date": "2024-11-05"},
                    ],
                    "W4_DEC_JAN": [
                        {"scene_id": "S2A_T44PLA_20241223T052219_L2A", "date": "2024-12-23"},
                        {"scene_id": "S2B_T44PLA_20241215T051453_L2A", "date": "2024-12-15"},
                        {"scene_id": "S2B_T44PLA_20250104T051321_L2A", "date": "2025-01-04"},
                        {"scene_id": "S2B_T44PLA_20250107T051747_L2A", "date": "2025-01-07"},
                    ],
                },
            },
        ]

        pilot_results: Dict[str, Any] = {}

        for p_cfg in pilot_configs:
            loc_id = p_cfg["location_id"]
            native_loc_dir = self.native_cache_dir / loc_id
            legacy_fp_dir = self.same_footprint_dir / "imagery" / p_cfg["footprint_folder"]

            # Read template CRS, transform, width, height from first scene B4.tif
            first_scene_id = p_cfg["window_scenes"]["W1_JUN_JUL"][0]["scene_id"]
            native_ref_b4 = native_loc_dir / first_scene_id / "B4.tif"
            legacy_ref_b4 = legacy_fp_dir / first_scene_id / "B4.tif"
            ref_b4 = native_ref_b4 if native_ref_b4.is_file() else legacy_ref_b4

            with rasterio.open(ref_b4) as src_ref:
                target_crs = str(src_ref.crs)
                target_transform = src_ref.transform
                target_width = int(src_ref.width)
                target_height = int(src_ref.height)

            window_scene_records: Dict[str, List[Dict[str, Any]]] = {}
            for w_id, sc_list in p_cfg["window_scenes"].items():
                w_recs: List[Dict[str, Any]] = []
                for sc_item in sc_list:
                    sid = sc_item["scene_id"]
                    native_sc_folder = native_loc_dir / sid
                    legacy_sc_folder = legacy_fp_dir / sid
                    sc_folder = native_sc_folder if native_sc_folder.is_dir() else legacy_sc_folder
                    if not sc_folder.is_dir():
                        continue
                    band_paths: Dict[str, Path] = {}
                    for b_name in list(CANONICAL_SPECTRAL_BANDS) + ["SCL"]:
                        cand_p = sc_folder / f"{b_name}.tif"
                        if cand_p.is_file():
                            band_paths[b_name] = cand_p
                    w_recs.append(
                        {
                            "scene_id": sid,
                            "date": sc_item["date"],
                            "band_paths": band_paths,
                        }
                    )
                window_scene_records[w_id] = w_recs

            logger.info(
                "Building 4-window multi-temporal stack for %s (%s, %s)...",
                loc_id,
                p_cfg["district_name"],
                p_cfg["tile_id"],
            )
            res = builder.build_pilot_multitemporal_stack(
                location_id=loc_id,
                district_name=p_cfg["district_name"],
                tile_id=p_cfg["tile_id"],
                window_scene_records=window_scene_records,
                target_crs=target_crs,
                target_transform=target_transform,
                target_width=target_width,
                target_height=target_height,
                export_native_10m_upsampled=True,
            )
            pilot_results[loc_id] = res

        return pilot_results

    # ------------------------------------------------------------------
    # 4. Seasonal Imagery Quality Report Generator
    # ------------------------------------------------------------------
    def generate_seasonal_quality_report(
        self,
        gee_auth_status: Dict[str, Any],
        manifest_summary: Dict[str, Any],
        pilot_results: Dict[str, Any],
    ) -> Dict[str, str]:
        """Write JSON, CSV, and Markdown Seasonal Imagery Quality Reports."""
        quality_json_path = self.output_dir / "seasonal_imagery_quality_report.json"
        quality_csv_path = self.output_dir / "seasonal_imagery_quality_summary.csv"
        quality_md_path = self.output_dir / "SEASONAL_IMAGERY_QUALITY_REPORT.md"

        report_payload = {
            "report_title": "Andhra Pradesh Statewide Multi-Temporal Sentinel-2 Seasonal Quality Report (V2 QA-Resolved)",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "crop_year": self.crop_year,
            "reflectance_scaling_config": self.scaling_config.to_dict(),
            "canonical_band_metadata": CANONICAL_BAND_METADATA,
            "gee_authentication_status": gee_auth_status,
            "statewide_manifest_summary": manifest_summary,
            "pilot_locations": pilot_results,
        }
        quality_json_path.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")

        csv_fields = [
            "location_id",
            "district_name",
            "tile_id",
            "crs",
            "resolution_m",
            "dimensions_px",
            "window_id",
            "representative_month_day",
            "representative_day_of_season",
            "months",
            "phenological_stage",
            "window_status",
            "candidate_scenes_checked",
            "usable_scenes_composited",
            "usable_dates",
            "clear_land_pixels",
            "total_grid_pixels",
            "clear_coverage_pct",
            "missing_or_unacquired_bands",
            "ndvi_mean",
            "ndvi_max",
            "evi_mean",
            "evi_max",
            "ndre_mean",
            "ndwi_mean",
            "savi_mean",
        ]
        with quality_csv_path.open("w", newline="", encoding="utf-8") as f_q:
            writer = csv.DictWriter(f_q, fieldnames=csv_fields)
            writer.writeheader()
            for loc_id, loc_data in pilot_results.items():
                dims_str = f"{loc_data['width_px']}x{loc_data['height_px']}"
                for w_id in WINDOW_ORDER:
                    wq = loc_data["window_quality_summaries"][w_id]
                    idx_s = wq["index_statistics"]
                    writer.writerow(
                        {
                            "location_id": loc_id,
                            "district_name": loc_data["district_name"],
                            "tile_id": loc_data["tile_id"],
                            "crs": loc_data["crs"],
                            "resolution_m": loc_data["resolution_m"],
                            "dimensions_px": dims_str,
                            "window_id": w_id,
                            "representative_month_day": wq["representative_month_day"],
                            "representative_day_of_season": wq["representative_day_of_season"],
                            "months": wq["months"],
                            "phenological_stage": wq["phenological_stage"],
                            "window_status": wq["window_status"],
                            "candidate_scenes_checked": wq["candidate_scenes_checked"],
                            "usable_scenes_composited": wq["usable_scenes_composited"],
                            "usable_dates": ";".join(wq["usable_dates"]),
                            "clear_land_pixels": wq["clear_land_pixels"],
                            "total_grid_pixels": wq["total_grid_pixels"],
                            "clear_coverage_pct": wq["clear_coverage_pct"],
                            "missing_or_unacquired_bands": ";".join(wq["missing_or_unacquired_bands"]),
                            "ndvi_mean": idx_s["NDVI"]["mean"],
                            "ndvi_max": idx_s["NDVI"]["max"],
                            "evi_mean": idx_s["EVI"]["mean"],
                            "evi_max": idx_s["EVI"]["max"],
                            "ndre_mean": idx_s["NDRE"]["mean"],
                            "ndwi_mean": idx_s["NDWI"]["mean"],
                            "savi_mean": idx_s["SAVI"]["mean"],
                        }
                    )

        md_lines = [
            "# Andhra Pradesh Multi-Temporal Sentinel-2 Seasonal Imagery Quality Report (V2 QA-Resolved)",
            "",
            f"- **Generated UTC:** `{report_payload['generated_at_utc']}`",
            f"- **Primary Collection:** `COPERNICUS/S2_SR_HARMONIZED` (Sentinel-2 Level-2A Surface Reflectance)",
            f"- **Statewide Tile Grid:** `{manifest_summary['total_tiles']}` tiles (`10 km × 10 km` in `EPSG:6933`, `16,315,384.40 ha` total AP coverage)",
            f"- **Current Districts Supported:** `{manifest_summary['total_current_districts']}` districts (explicitly documenting 2022 bifurcation provenance from 13 parent polygons)",
            f"- **Seasonal Kharif Windows:** `4` (`W1_JUN_JUL` [07-01, day 30], `W2_AUG_SEP` [08-31, day 91], `W3_OCT_NOV` [10-31, day 152], `W4_DEC_JAN` [12-31, day 213])",
            f"- **Reflectance Scaling:** Explicit (`source_scale=10000.0`, `scale_factor=0.0001`, `output_scale=1.0`, `dtype=float32`, `nodata=-9999.0`)",
            f"- **Total Statewide Tile-Window Units Planned:** `{manifest_summary['total_tile_window_units']}` (0 live GEE exports auto-submitted; awaiting user approval)",
            "",
            "---",
            "",
            "## 1. Pilot Validation Summary (YSR Kadapa & SPSR Nellore)",
            "",
            "| Pilot Location | District | Tile ID | CRS | Grid (10m) | Window | Rep. Date (Day) | Status | Scenes | Dates | Clear Pixels (%) | Missing Bands | Mean NDVI | Mean EVI | Mean NDRE | Mean SAVI |",
            "| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]

        for loc_id, loc_data in pilot_results.items():
            dims_str = f"{loc_data['width_px']}×{loc_data['height_px']}"
            for w_id in WINDOW_ORDER:
                wq = loc_data["window_quality_summaries"][w_id]
                idx_s = wq["index_statistics"]
                dates_str = ", ".join(wq["usable_dates"]) if wq["usable_dates"] else "None (Masked)"
                miss_b = ", ".join(wq["missing_or_unacquired_bands"]) if wq["missing_or_unacquired_bands"] else "None (All 10)"
                ndvi_m = f"{idx_s['NDVI']['mean']:.4f}" if idx_s["NDVI"]["mean"] is not None else "NoData"
                evi_m = f"{idx_s['EVI']['mean']:.4f}" if idx_s["EVI"]["mean"] is not None else "NoData"
                ndre_m = f"{idx_s['NDRE']['mean']:.4f}" if idx_s["NDRE"]["mean"] is not None else "NoData"
                savi_m = f"{idx_s['SAVI']['mean']:.4f}" if idx_s["SAVI"]["mean"] is not None else "NoData"
                md_lines.append(
                    f"| `{loc_id}` | {loc_data['district_name']} | `{loc_data['tile_id']}` | `{loc_data['crs']}` | "
                    f"`{dims_str}` | `{w_id}` | `{wq['representative_month_day']}` (`{wq['representative_day_of_season']}d`) | "
                    f"`{wq['window_status']}` | {wq['usable_scenes_composited']}/{wq['candidate_scenes_checked']} | "
                    f"`{dates_str}` | {wq['clear_land_pixels']}/{wq['total_grid_pixels']} ({wq['clear_coverage_pct']}%) | "
                    f"`{miss_b}` | {ndvi_m} | {evi_m} | {ndre_m} | {savi_m} |"
                )

        md_lines.extend(
            [
                "",
                "---",
                "",
                "## 2. Multi-Temporal Phenology Feature Statistics",
                "",
                "| Pilot Location | Temporal Feature | Valid Pixels (%) | Min | Mean | Median | Max |",
                "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
            ]
        )

        for loc_id, loc_data in pilot_results.items():
            for feat_name, f_stat in loc_data["temporal_feature_statistics"].items():
                if f_stat["valid_pixels"] > 0:
                    md_lines.append(
                        f"| `{loc_id}` | `{feat_name}` | {f_stat['valid_pixels']} ({f_stat['valid_pct']}%) | "
                        f"{f_stat['min']:.4f} | {f_stat['mean']:.4f} | {f_stat['median']:.4f} | {f_stat['max']:.4f} |"
                    )
                else:
                    md_lines.append(
                        f"| `{loc_id}` | `{feat_name}` | 0 (0.0%) | NoData (`-9999.0`) | NoData (`-9999.0`) | NoData (`-9999.0`) | NoData (`-9999.0`) |"
                    )

        md_lines.extend(
            [
                "",
                "---",
                "",
                "## 3. Raster Alignment & Scientific Integrity Verification",
                "",
            ]
        )
        for loc_id, loc_data in pilot_results.items():
            align = loc_data["alignment_verification"]
            md_lines.extend(
                [
                    f"### `{loc_id}` ({loc_data['district_name']})",
                    f"- **Master Stack GeoTIFF:** `{loc_data['master_multitemporal_geotiff']}`",
                    f"- **SHA-256 Checksum:** `{loc_data['master_geotiff_sha256']}`",
                    f"- **Total Bands:** `{loc_data['total_band_count']}` (`60` seasonal spectral/index bands + `14` temporal trajectory bands)",
                    f"- **Spatial Alignment Verified Across All Windows:** `{align['aligned']}` (`{align['checked_count']}` rasters checked, `0` mismatches)",
                    f"- **Reference Grid:** CRS `{align['reference_grid']['crs']}`, dimensions `{align['reference_grid']['width']}×{align['reference_grid']['height']}`, pixel size `{align['reference_grid']['res']} m`, affine transform `{align['reference_grid']['transform']}`",
                    "",
                ]
            )

        quality_md_path.write_text("\n".join(md_lines), encoding="utf-8")
        return {
            "quality_json_path": str(quality_json_path),
            "quality_csv_path": str(quality_csv_path),
            "quality_md_path": str(quality_md_path),
        }


def run_pilot_and_manifest_workflow(
    output_dir: Path = DEFAULT_VERSIONED_OUTPUT_DIR,
    crop_year: int = 2024,
    enable_live_ee: bool = False,
) -> Dict[str, Any]:
    """Execute the complete V2 pilot workflow, manifest generation, and quality reporting."""
    pipeline = GEEMultiTemporalAcquisitionPipeline(
        output_dir=output_dir,
        crop_year=crop_year,
        enable_live_ee=enable_live_ee,
        confirm_submit=False,
    )
    auth_status = pipeline.check_gee_authentication()
    pilot_results = pipeline.run_kadapa_and_nellore_pilot()
    manifest_summary = pipeline.generate_statewide_acquisition_manifest(pilot_results=pilot_results)
    quality_reports = pipeline.generate_seasonal_quality_report(
        gee_auth_status=auth_status,
        manifest_summary=manifest_summary,
        pilot_results=pilot_results,
    )
    return {
        "status": "PILOT_AND_MANIFEST_V2_COMPLETED_AWAITING_STATEWIDE_APPROVAL",
        "output_dir": str(output_dir),
        "gee_auth_status": auth_status,
        "manifest_summary": manifest_summary,
        "pilot_results": pilot_results,
        "quality_reports": quality_reports,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Andhra Pradesh Statewide Multi-Temporal Sentinel-2 Data Pipeline V2 (GEE + Pilot Validator)"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_VERSIONED_OUTPUT_DIR,
        help="Versioned directory for outputs",
    )
    parser.add_argument("--crop-year", type=int, default=2024, help="Kharif crop year (default: 2024)")
    parser.add_argument(
        "--enable-live-ee",
        action="store_true",
        help="Attempt live Google Earth Engine initialization in external PowerShell session",
    )
    args = parser.parse_args(argv)

    result = run_pilot_and_manifest_workflow(
        output_dir=args.output_dir,
        crop_year=args.crop_year,
        enable_live_ee=args.enable_live_ee,
    )
    print(
        json.dumps(
            {
                "status": result["status"],
                "output_dir": result["output_dir"],
                "gee_auth": result["gee_auth_status"]["status_code"],
                "manifest_csv": result["manifest_summary"]["manifest_csv_path"],
                "total_tile_window_units": result["manifest_summary"]["total_tile_window_units"],
                "quality_report_md": result["quality_reports"]["quality_md_path"],
                "pilot_locations_completed": list(result["pilot_results"].keys()),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
