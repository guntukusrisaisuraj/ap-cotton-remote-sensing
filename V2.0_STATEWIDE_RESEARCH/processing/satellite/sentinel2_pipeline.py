"""Maintainable Sentinel-2 processing module for AP Cotton Detection System V2.0.

Separates responsibilities into clean functions/classes:
1. Band definitions (10m: B2, B3, B4, B8; 20m: B5, B6, B7, B8A, B11, B12).
2. SCL masking (excludes 0, 1, 3, 8, 9, 10, 11; retains 4 and 5; configurable 6, 2, 7).
3. QA60 bit decoding (explicit bit 10 opaque clouds, bit 11 cirrus; verifies availability).
4. Image collection filtering.
5. Temporal compositing.
6. Earth Engine geometry conversion (delegating to `processing.geometry.geometry_utils`).
7. Export task configuration (independent 10m and 20m products preserving native resolution).
8. Export metadata recording (never claiming EE tasks executed when offline).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from shapely.geometry.base import BaseGeometry

from config.settings import BandGroupConfig, ProcessingConfig, SCLMaskPolicy
from processing.geometry.geometry_utils import (
    compute_tile_bounds,
    shapely_to_ee_geojson,
    transform_geometry_crs,
)


class Sentinel2ProcessingError(ValueError):
    """Raised when Sentinel-2 processing configuration or inputs are invalid."""


# 1. Band definitions
BANDS_10M: Tuple[str, ...] = ("B2", "B3", "B4", "B8")
BANDS_20M: Tuple[str, ...] = ("B5", "B6", "B7", "B8A", "B11", "B12")

SCL_CLASS_DESCRIPTIONS: Dict[int, str] = {
    0: "No Data (Missing data)",
    1: "Saturated or defective pixel",
    2: "Dark features / Shadows (configurable; excluded by default)",
    3: "Cloud shadows",
    4: "Vegetation (retained)",
    5: "Not-vegetated / Bare soils (retained)",
    6: "Water (configurable; excluded by default)",
    7: "Unclassified / Low-probability cloud (configurable; excluded by default)",
    8: "Cloud medium probability",
    9: "Cloud high probability",
    10: "Thin cirrus",
    11: "Snow or ice",
}

QA60_OPAQUE_CLOUD_BIT: int = 10
QA60_CIRRUS_CLOUD_BIT: int = 11

# Explicit Sentinel-2 Surface Reflectance (COPERNICUS/S2_SR_HARMONIZED) export serialization policy
S2_SR_SCALE_FACTOR: float = 0.0001
S2_SR_EXPORT_DTYPE: str = "float32"
S2_SR_NODATA_VALUE: float = -9999.0
S2_SR_VALID_REFLECTANCE_RANGE: Tuple[float, float] = (0.0, 1.0)
S2_SR_DEFAULT_FORMAT_OPTIONS: Dict[str, Any] = {
    "cloudOptimized": True,
    "noData": S2_SR_NODATA_VALUE,
}


def get_product_band_spec(
    product_key: str,
    band_config: Optional[BandGroupConfig] = None,
) -> Dict[str, Any]:
    """Return validated band names, band count, and native spatial resolution for '10m' or '20m'."""
    cfg = band_config or BandGroupConfig()
    if product_key not in ("10m", "20m"):
        raise Sentinel2ProcessingError(f"Invalid product_key {product_key!r}; must be '10m' or '20m'")
    bands = cfg.bands_for_product(product_key)
    resolution = cfg.resolution_for_product(product_key)
    return {
        "product_key": product_key,
        "bands": list(bands),
        "band_count": len(bands),
        "native_resolution_m": float(resolution),
        "resampled": False,
    }


# 2. SCL masking
def build_scl_mask_numpy(
    scl_array: np.ndarray,
    policy: Optional[SCLMaskPolicy] = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Evaluate SCL mask on a 2D integer array.

    Returns:
        valid_mask (bool ndarray): True where pixel is retained (clear), False where masked out.
        diagnostics (dict): Per-class counts and policy provenance.
    """
    pol = policy or SCLMaskPolicy()
    arr = np.asarray(scl_array)
    if arr.ndim != 2:
        raise Sentinel2ProcessingError(f"SCL array must be 2D; got shape {arr.shape}")
    if not np.issubdtype(arr.dtype, np.integer):
        raise Sentinel2ProcessingError(f"SCL array must have integer dtype; got {arr.dtype}")

    retained = list(pol.retained_classes)
    valid_mask = np.isin(arr, retained)

    total = int(arr.size)
    valid_count = int(np.count_nonzero(valid_mask))
    class_counts = {int(c): int(np.count_nonzero(arr == c)) for c in range(12) if np.any(arr == c)}

    diagnostics = {
        "total_pixels": total,
        "valid_pixels": valid_count,
        "masked_pixels": total - valid_count,
        "valid_fraction": float(valid_count / total) if total > 0 else 0.0,
        "retained_classes": retained,
        "excluded_classes": list(pol.excluded_classes),
        "class_counts": class_counts,
        "policy": pol.to_dict(),
    }
    return valid_mask, diagnostics


# 3. QA60 bit decoding
def decode_qa60_bits_numpy(
    qa60_array: Optional[np.ndarray],
    qa60_available: bool = True,
) -> Tuple[Optional[np.ndarray], Dict[str, Any]]:
    """Explicitly decode QA60 bit 10 (opaque clouds) and bit 11 (cirrus clouds).

    Does not assume historical QA60 availability (e.g., post-Jan 2022 S2 processing baselines
    may omit or zero QA60 in some collections unless verified). If `qa60_array` is None or
    `qa60_available` is False, records `qa60_applied=False` and returns None for the mask.
    """
    if not qa60_available or qa60_array is None:
        return None, {
            "qa60_available": False,
            "qa60_applied": False,
            "opaque_cloud_bit": QA60_OPAQUE_CLOUD_BIT,
            "cirrus_cloud_bit": QA60_CIRRUS_CLOUD_BIT,
            "opaque_cloud_pixels": 0,
            "cirrus_cloud_pixels": 0,
            "clear_pixels": None,
        }

    arr = np.asarray(qa60_array)
    if arr.ndim != 2:
        raise Sentinel2ProcessingError(f"QA60 array must be 2D; got shape {arr.shape}")
    if not np.issubdtype(arr.dtype, np.integer):
        raise Sentinel2ProcessingError(f"QA60 array must have integer bitwise dtype; got {arr.dtype}")

    opaque_bit_mask = 1 << QA60_OPAQUE_CLOUD_BIT  # bit 10 (1024)
    cirrus_bit_mask = 1 << QA60_CIRRUS_CLOUD_BIT  # bit 11 (2048)

    is_opaque_cloud = (arr & opaque_bit_mask) != 0
    is_cirrus_cloud = (arr & cirrus_bit_mask) != 0
    is_clear = (~is_opaque_cloud) & (~is_cirrus_cloud)

    total = int(arr.size)
    return is_clear, {
        "qa60_available": True,
        "qa60_applied": True,
        "opaque_cloud_bit": QA60_OPAQUE_CLOUD_BIT,
        "cirrus_cloud_bit": QA60_CIRRUS_CLOUD_BIT,
        "opaque_cloud_pixels": int(np.count_nonzero(is_opaque_cloud)),
        "cirrus_cloud_pixels": int(np.count_nonzero(is_cirrus_cloud)),
        "clear_pixels": int(np.count_nonzero(is_clear)),
        "total_pixels": total,
    }


def combine_scl_and_qa60_mask_numpy(
    scl_array: np.ndarray,
    qa60_array: Optional[np.ndarray] = None,
    qa60_available: bool = False,
    policy: Optional[SCLMaskPolicy] = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Combine primary SCL mask with optional verified QA60 bit-decoded mask."""
    scl_valid, scl_diag = build_scl_mask_numpy(scl_array, policy=policy)
    qa60_valid, qa60_diag = decode_qa60_bits_numpy(qa60_array, qa60_available=qa60_available)

    if qa60_valid is not None:
        if qa60_valid.shape != scl_valid.shape:
            raise Sentinel2ProcessingError(
                f"SCL shape {scl_valid.shape} and QA60 shape {qa60_valid.shape} do not match"
            )
        combined = scl_valid & qa60_valid
    else:
        combined = scl_valid

    total = int(combined.size)
    valid_px = int(np.count_nonzero(combined))
    return combined, {
        "primary_method": "SCL",
        "qa60_applied": bool(qa60_diag["qa60_applied"]),
        "total_pixels": total,
        "combined_valid_pixels": valid_px,
        "combined_valid_fraction": float(valid_px / total) if total > 0 else 0.0,
        "scl_diagnostics": scl_diag,
        "qa60_diagnostics": qa60_diag,
    }


# 4 & 5. Collection filtering, compositing, and dependency-injected EE adapter
class EEBackendAdapter(ABC):
    """Abstract adapter boundary separating offline logic from live Earth Engine calls."""

    @abstractmethod
    def is_live(self) -> bool:
        """Return True only if connected to a live authenticated Earth Engine session."""

    @abstractmethod
    def inspect_collection(
        self,
        filter_spec: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Inspect scene count, band availability (including QA60), and scene IDs."""

    @abstractmethod
    def submit_export_task(
        self,
        export_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Submit or stage an export task without fabricating completion."""


class OfflineMockEEAdapter(EEBackendAdapter):
    """Deterministic offline adapter for unit testing without any network or OAuth calls."""

    def __init__(
        self,
        scene_ids: Optional[Sequence[str]] = None,
        available_bands_per_scene: Optional[Sequence[str]] = None,
    ) -> None:
        self._scene_ids = list(
            scene_ids
            if scene_ids is not None
            else [
                "20240921T050651_20240921T051432_T44QMD",
                "20241006T050659_20241006T051611_T44QMD",
            ]
        )
        self._bands = list(
            available_bands_per_scene
            if available_bands_per_scene is not None
            else [*BANDS_10M, *BANDS_20M, "SCL", "QA60"]
        )

    def is_live(self) -> bool:
        return False

    def inspect_collection(self, filter_spec: Dict[str, Any]) -> Dict[str, Any]:
        has_scl = "SCL" in self._bands
        has_qa60 = "QA60" in self._bands and len(self._scene_ids) > 0
        return {
            "execution_mode": "OFFLINE_MOCK",
            "collection_id": filter_spec["collection_id"],
            "scene_count": len(self._scene_ids),
            "scene_ids": list(self._scene_ids),
            "scl_available": has_scl,
            "qa60_available": has_qa60,
            "available_bands": list(self._bands),
        }

    def submit_export_task(self, export_config: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "execution_mode": "OFFLINE_MOCK",
            "task_submitted_live": False,
            "task_id": None,
            "status": "BLOCKED",
            "reason": "Offline execution mode; live Earth Engine export submission is disabled in sandbox.",
            "export_config": export_config,
        }


def build_collection_filter_spec(
    tile_id: str,
    tile_geom: BaseGeometry,
    config: ProcessingConfig,
    tile_crs: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a deterministic specification for filtering a Sentinel-2 SR collection."""
    if not tile_id or not isinstance(tile_id, str):
        raise Sentinel2ProcessingError("tile_id must be a non-empty string")
    src_crs = tile_crs or config.grid_crs
    ee_geojson = shapely_to_ee_geojson(tile_geom, source_crs=src_crs)
    wgs84_geom = transform_geometry_crs(tile_geom, src_crs, "EPSG:4326")
    bounds_wgs84 = compute_tile_bounds(wgs84_geom, "EPSG:4326")

    return {
        "tile_id": tile_id,
        "collection_id": config.collection_id,
        "start_date": config.start_date,
        "end_date": config.end_date,
        "max_cloud_property": "CLOUDY_PIXEL_PERCENTAGE",
        "max_cloud_value": float(config.max_cloud_Assessment),
        "ee_geometry_geojson": ee_geojson,
        "bounds_epsg4326": bounds_wgs84,
    }


def build_temporal_composite_spec(
    filter_spec: Dict[str, Any],
    collection_inspection: Dict[str, Any],
    config: ProcessingConfig,
) -> Dict[str, Any]:
    """Build temporal composite specification for both 10m and 20m products.

    Verifies that SCL is present and records whether QA60 was verified as available across the
    filtered date range.
    """
    scene_count = int(collection_inspection.get("scene_count", 0))
    if scene_count <= 0:
        raise Sentinel2ProcessingError(
            f"No Sentinel-2 scenes available for tile {filter_spec.get('tile_id')} "
            f"in range {filter_spec.get('start_date')}..{filter_spec.get('end_date')}"
        )
    if not collection_inspection.get("scl_available", False):
        raise Sentinel2ProcessingError("Required Sentinel-2 SCL band is missing from collection")

    qa60_verified = bool(collection_inspection.get("qa60_available", False))
    qa60_applied = bool(config.use_qa60_if_available and qa60_verified)

    return {
        "tile_id": filter_spec["tile_id"],
        "reducer": "median",
        "scene_count": scene_count,
        "scene_ids": list(collection_inspection.get("scene_ids", [])),
        "scl_policy": config.scl_policy.to_dict(),
        "qa60_verified_in_collection": qa60_verified,
        "qa60_applied": qa60_applied,
        "qa60_bits_decoded": {
            "opaque_clouds_bit": QA60_OPAQUE_CLOUD_BIT,
            "cirrus_clouds_bit": QA60_CIRRUS_CLOUD_BIT,
        }
        if qa60_applied
        else None,
        "products": {
            "10m": get_product_band_spec("10m", config.band_groups),
            "20m": get_product_band_spec("20m", config.band_groups),
        },
    }


def build_export_task_configs(
    tile_id: str,
    tile_geom: BaseGeometry,
    composite_spec: Dict[str, Any],
    config: ProcessingConfig,
    tile_crs: Optional[str] = None,
    drive_folder: str = "AP_Cotton_V2_Sentinel2_Exports",
) -> Dict[str, Dict[str, Any]]:
    """Generate separate 10m and 20m Earth Engine export task configurations.

    Preserves native spatial resolution (10.0m for B2/B3/B4/B8 and 20.0m for B5/B6/B7/B8A/B11/B12).
    Never claims 20m bands are native 10m data.
    """
    src_crs = tile_crs or config.grid_crs
    ee_geojson = shapely_to_ee_geojson(tile_geom, source_crs=src_crs)
    date_tag = f"{config.start_date.replace('-', '')}_{config.end_date.replace('-', '')}"

    export_configs: Dict[str, Dict[str, Any]] = {}
    for product_key in ("10m", "20m"):
        prod_spec = get_product_band_spec(product_key, config.band_groups)
        file_prefix = f"{tile_id}_S2_SR_{product_key}_{date_tag}"
        description = f"AP_COTTON_V2_{file_prefix}"
        export_configs[product_key] = {
            "tile_id": tile_id,
            "product_key": product_key,
            "description": description,
            "drive_folder": drive_folder,
            "file_name_prefix": file_prefix,
            "expected_filename": f"{file_prefix}.tif",
            "bands": prod_spec["bands"],
            "band_count": prod_spec["band_count"],
            "scale_meters": prod_spec["native_resolution_m"],
            "crs": config.projected_metric_crs,
            "data_type": S2_SR_EXPORT_DTYPE,
            "nodata_value": S2_SR_NODATA_VALUE,
            "reflectance_scale_factor": S2_SR_SCALE_FACTOR,
            "reflectance_scaled_to_unit_range": True,
            "reflectance_valid_range": list(S2_SR_VALID_REFLECTANCE_RANGE),
            "region_geojson_epsg4326": ee_geojson,
            "file_format": "GeoTIFF",
            "format_options": dict(S2_SR_DEFAULT_FORMAT_OPTIONS),
            "max_pixels": int(1e9),
            "qa60_applied": composite_spec["qa60_applied"],
            "scl_retained_classes": composite_spec["scl_policy"]["retained_classes"],
        }
    return export_configs


def create_export_metadata_record(
    tile_id: str,
    product_key: str,
    export_config: Dict[str, Any],
    submission_result: Dict[str, Any],
    composite_spec: Dict[str, Any],
) -> Dict[str, Any]:
    """Create a truthful export metadata record for database persistence."""
    is_live_submitted = bool(submission_result.get("task_submitted_live", False))
    task_id = submission_result.get("task_id")
    status = "EXPORT_REQUESTED" if (is_live_submitted and task_id) else "BLOCKED"

    return {
        "tile_id": tile_id,
        "product_key": product_key,
        "bands": list(export_config["bands"]),
        "band_count": int(export_config["band_count"]),
        "native_resolution_m": float(export_config["scale_meters"]),
        "crs": export_config["crs"],
        "expected_filename": export_config["expected_filename"],
        "drive_folder": export_config["drive_folder"],
        "scene_count": int(composite_spec["scene_count"]),
        "qa60_applied": bool(composite_spec["qa60_applied"]),
        "scl_retained_classes": list(composite_spec["scl_policy"]["retained_classes"]),
        "execution_mode": submission_result.get("execution_mode", "OFFLINE"),
        "task_submitted_live": is_live_submitted,
        "export_task_id": task_id,
        "status": status,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "notes": submission_result.get("reason"),
    }


def prepare_tile_processing_plan(
    tile_id: str,
    tile_geom: BaseGeometry,
    config: ProcessingConfig,
    adapter: EEBackendAdapter,
    tile_crs: Optional[str] = None,
) -> Dict[str, Any]:
    """End-to-end preparation of a single tile's 10m and 20m processing plan using injected adapter."""
    filter_spec = build_collection_filter_spec(tile_id, tile_geom, config, tile_crs=tile_crs)
    inspection = adapter.inspect_collection(filter_spec)
    if int(inspection.get("scene_count", 0)) == 0:
        return {
            "tile_id": tile_id,
            "status": "BLOCKED",
            "reason": "Zero scenes matched filter specification",
            "filter_spec": filter_spec,
            "inspection": inspection,
            "products": {},
        }

    composite_spec = build_temporal_composite_spec(filter_spec, inspection, config)
    export_configs = build_export_task_configs(
        tile_id=tile_id,
        tile_geom=tile_geom,
        composite_spec=composite_spec,
        config=config,
        tile_crs=tile_crs,
    )

    products_meta: Dict[str, Any] = {}
    for product_key, exp_cfg in export_configs.items():
        sub = adapter.submit_export_task(exp_cfg)
        products_meta[product_key] = create_export_metadata_record(
            tile_id=tile_id,
            product_key=product_key,
            export_config=exp_cfg,
            submission_result=sub,
            composite_spec=composite_spec,
        )

    all_requested = all(p["status"] == "EXPORT_REQUESTED" for p in products_meta.values())
    overall_status = "EXPORT_REQUESTED" if all_requested else "BLOCKED"

    return {
        "tile_id": tile_id,
        "status": overall_status,
        "filter_spec": filter_spec,
        "inspection": inspection,
        "composite_spec": composite_spec,
        "products": products_meta,
    }
