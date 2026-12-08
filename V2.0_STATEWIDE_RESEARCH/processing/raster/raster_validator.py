"""Rasterio-based raster validation module for AP Cotton Detection System V2.0.

Validates:
- File existence (missing file -> status='BLOCKED', never 'VALIDATED' or 'PASS').
- Raster readability via Rasterio.
- Expected CRS matching.
- Expected band count and band descriptions (10m: B2, B3, B4, B8; 20m: B5, B6, B7, B8A, B11, B12).
- Native spatial resolution (10.0m or 20.0m) and affine transform validity.
- Expected raster dimensions calculated dynamically from tile geometry, CRS, transform, and resolution
  (never hardcoding 1000x1000).
- Raster footprint intersection and containment against the tile geometry within permitted tolerance.
- Nodata handling, finite pixel values, valid pixel coverage, rejection of all-nodata outputs,
  and rejection of constant/corrupted outputs.
- Real SHA-256 checksum calculation using `hashlib.sha256()`.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from pyproj import CRS
import rasterio
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from config.settings import BandGroupConfig, DEFAULT_CONFIG
from processing.geometry.geometry_utils import (
    transform_geometry_crs,
    validate_polygon_or_multipolygon,
)


class RasterValidationError(ValueError):
    """Raised when validation inputs or parameters are invalid."""


def compute_file_sha256(file_path: Path | str, chunk_size: int = 1024 * 1024) -> str:
    """Compute full 64-character hexadecimal SHA-256 digest of a file using `hashlib.sha256()`."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Cannot compute SHA-256; file does not exist: {path}")
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    digest = hasher.hexdigest()
    assert len(digest) == 64, "SHA-256 digest must be 64 hex characters"
    return digest


def calculate_expected_dimensions(
    tile_geom: BaseGeometry,
    tile_crs: str | CRS,
    raster_crs: str | CRS,
    resolution_m: float,
) -> Dict[str, Any]:
    """Calculate expected pixel width and height from actual tile bounds in the target raster CRS."""
    if resolution_m <= 0.0:
        raise RasterValidationError(f"resolution_m must be positive; got {resolution_m}")
    r_crs = CRS.from_user_input(raster_crs)
    if r_crs.is_geographic:
        raise RasterValidationError(f"raster_crs ({raster_crs}) must be projected metric to calculate meter dimensions")

    geom_in_raster_crs = transform_geometry_crs(tile_geom, tile_crs, r_crs)
    minx, miny, maxx, maxy = (float(x) for x in geom_in_raster_crs.bounds)
    span_x = maxx - minx
    span_y = maxy - miny

    expected_width = int(round(span_x / resolution_m))
    expected_height = int(round(span_y / resolution_m))
    # Preliminary geometry-derived estimate only (±2 px). Rasters exported on an approved, snapped
    # manifest grid must instead be validated with exact `expected_width_px`/`expected_height_px`
    # in `validate_raster_product` (see Phase 1G).
    min_width = max(1, int(math.floor(span_x / resolution_m)) - 2)
    max_width = int(math.ceil(span_x / resolution_m)) + 2
    min_height = max(1, int(math.floor(span_y / resolution_m)) - 2)
    max_height = int(math.ceil(span_y / resolution_m)) + 2

    return {
        "bounds_in_raster_crs": {"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy},
        "span_x_m": span_x,
        "span_y_m": span_y,
        "resolution_m": float(resolution_m),
        "expected_width": expected_width,
        "expected_height": expected_height,
        "allowed_width_range": (min_width, max_width),
        "allowed_height_range": (min_height, max_height),
    }


def validate_raster_product(
    raster_path: Path | str,
    product_key: str,
    tile_geom: BaseGeometry,
    tile_crs: str | CRS = "EPSG:4326",
    expected_crs: str | CRS = "EPSG:32644",
    band_config: Optional[BandGroupConfig] = None,
    min_valid_pixel_fraction: float = 0.05,
    min_footprint_coverage_fraction: float = 0.95,
    resolution_tolerance_m: float = 0.05,
    expected_dtype: Optional[str] = "float32",
    expected_nodata: Optional[float] = -9999.0,
    enforce_unit_reflectance_scaling: bool = True,
    valid_reflectance_range: Tuple[float, float] = (0.0, 1.0),
    expected_width_px: Optional[int] = None,
    expected_height_px: Optional[int] = None,
    expected_crs_transform: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """Validate a single downloaded Sentinel-2 GeoTIFF product ('10m' or '20m').

    Dimension semantics:
    - If `expected_width_px` and `expected_height_px` are given (approved manifest grid), the raster
      width/height must match EXACTLY; if `expected_crs_transform` (EE order
      `[xScale, xShear, xTrans, yShear, yScale, yTrans]`) is given, the affine must match within 1e-6.
    - Otherwise a preliminary geometry-derived estimate (±2 px) is applied.

    Returns a dictionary containing:
    - `status`: 'VALIDATED' if all checks pass, 'BLOCKED' if the file does not exist,
      or 'FAILED' if any integrity/scientific check fails.
    - `passed`: bool (True only when `status == 'VALIDATED'`).
    - `errors`: list of failure strings.
    - Full metadata (SHA-256, file_size_bytes, CRS, resolution, dimensions, footprint coverage, etc.).
    """
    validate_polygon_or_multipolygon(tile_geom, "tile_geom")
    b_cfg = band_config or DEFAULT_CONFIG.band_groups
    expected_bands = list(b_cfg.bands_for_product(product_key))
    expected_res = float(b_cfg.resolution_for_product(product_key))
    exp_crs_obj = CRS.from_user_input(expected_crs)

    path = Path(raster_path)
    if not path.is_file():
        return {
            "status": "BLOCKED",
            "passed": False,
            "product_key": product_key,
            "raster_path": str(path),
            "file_exists": False,
            "file_size_bytes": None,
            "sha256": None,
            "errors": [f"Raster file does not exist on disk: {path}"],
        }

    file_size = int(path.stat().st_size)
    if file_size <= 0:
        return {
            "status": "FAILED",
            "passed": False,
            "product_key": product_key,
            "raster_path": str(path),
            "file_exists": True,
            "file_size_bytes": file_size,
            "sha256": None,
            "errors": ["Raster file is 0 bytes (empty file)"],
        }

    sha256_hex = compute_file_sha256(path)
    errors: List[str] = []

    try:
        src = rasterio.open(path)
    except Exception as exc:
        return {
            "status": "FAILED",
            "passed": False,
            "product_key": product_key,
            "raster_path": str(path),
            "file_exists": True,
            "file_size_bytes": file_size,
            "sha256": sha256_hex,
            "errors": [f"Rasterio failed to open file: {exc}"],
        }

    with src:
        # 1. CRS check
        if src.crs is None:
            errors.append("Raster CRS is missing (None)")
            src_crs_obj = None
        else:
            try:
                src_crs_obj = CRS.from_user_input(src.crs)
                if src_crs_obj != exp_crs_obj:
                    errors.append(f"CRS mismatch: expected {exp_crs_obj.to_string()}, got {src_crs_obj.to_string()}")
            except Exception as exc:
                src_crs_obj = None
                errors.append(f"Invalid raster CRS {src.crs}: {exc}")

        # 2. Band count & band descriptions check
        if src.count != len(expected_bands):
            errors.append(f"Band count mismatch for {product_key}: expected {len(expected_bands)}, got {src.count}")

        actual_descriptions = [str(d) if d is not None else "" for d in src.descriptions]
        if actual_descriptions != expected_bands:
            errors.append(
                f"Band descriptions/ordering mismatch for {product_key}: "
                f"expected {expected_bands}, got {actual_descriptions}"
            )

        # 3. Transform & resolution check
        transform = src.transform
        det = float(transform.a * transform.e - transform.b * transform.d)
        if not np.isfinite([transform.a, transform.b, transform.c, transform.d, transform.e, transform.f]).all() or abs(det) < 1e-12:
            errors.append(f"Invalid or degenerate affine transform: {tuple(transform)[:6]}")

        res_x, res_y = float(abs(src.res[0])), float(abs(src.res[1]))
        if abs(res_x - expected_res) > resolution_tolerance_m or abs(res_y - expected_res) > resolution_tolerance_m:
            errors.append(
                f"Resolution mismatch for {product_key}: expected ({expected_res}, {expected_res})m, "
                f"got ({res_x}, {res_y})m"
            )

        # 4. Expected dimensions & footprint check
        dim_info: Dict[str, Any] = {}
        footprint_info: Dict[str, Any] = {}
        if src_crs_obj is not None and not src_crs_obj.is_geographic:
            dim_info = calculate_expected_dimensions(
                tile_geom=tile_geom,
                tile_crs=tile_crs,
                raster_crs=src_crs_obj,
                resolution_m=expected_res,
            )
            if expected_width_px is not None and expected_height_px is not None:
                dim_info["dimension_check_mode"] = "EXACT_APPROVED_MANIFEST_GRID"
                dim_info["exact_expected_width"] = int(expected_width_px)
                dim_info["exact_expected_height"] = int(expected_height_px)
                if int(src.width) != int(expected_width_px) or int(src.height) != int(expected_height_px):
                    errors.append(
                        f"Dimensions {src.width}x{src.height}px do not exactly match approved grid "
                        f"{int(expected_width_px)}x{int(expected_height_px)}px"
                    )
                if expected_crs_transform is not None:
                    t_exp = [float(x) for x in expected_crs_transform]
                    t_act = [transform.a, transform.b, transform.c, transform.d, transform.e, transform.f]
                    if any(abs(a - e) > 1e-6 for a, e in zip(t_act, t_exp)):
                        errors.append(
                            f"Affine transform {t_act} does not exactly match approved crsTransform {t_exp}"
                        )
            else:
                dim_info["dimension_check_mode"] = "PRELIMINARY_GEOMETRY_ESTIMATE_PM2PX"
                min_w, max_w = dim_info["allowed_width_range"]
                min_h, max_h = dim_info["allowed_height_range"]
                if not (min_w <= src.width <= max_w):
                    errors.append(
                        f"Width {src.width}px outside expected range [{min_w}, {max_w}] "
                        f"(expected ~{dim_info['expected_width']}px from tile geometry)"
                    )
                if not (min_h <= src.height <= max_h):
                    errors.append(
                        f"Height {src.height}px outside expected range [{min_h}, {max_h}] "
                        f"(expected ~{dim_info['expected_height']}px from tile geometry)"
                    )

            tile_in_raster_crs = transform_geometry_crs(tile_geom, tile_crs, src_crs_obj)
            raster_box = box(float(src.bounds.left), float(src.bounds.bottom), float(src.bounds.right), float(src.bounds.top))
            tile_area = float(tile_in_raster_crs.area)
            inter_area = float(raster_box.intersection(tile_in_raster_crs).area) if raster_box.intersects(tile_in_raster_crs) else 0.0
            coverage_fraction = inter_area / tile_area if tile_area > 0 else 0.0
            footprint_info = {
                "raster_bounds": {
                    "left": float(src.bounds.left),
                    "bottom": float(src.bounds.bottom),
                    "right": float(src.bounds.right),
                    "top": float(src.bounds.top),
                },
                "tile_area_m2": tile_area,
                "footprint_intersection_area_m2": inter_area,
                "tile_footprint_coverage_fraction": coverage_fraction,
            }
            if inter_area <= 0.0:
                errors.append("Raster footprint does not intersect tile geometry")
            elif coverage_fraction < min_footprint_coverage_fraction:
                errors.append(
                    f"Raster footprint covers only {coverage_fraction:.4f} of tile geometry "
                    f"(minimum required: {min_footprint_coverage_fraction:.4f})"
                )

        # 5. Data type, NoData, pixel values, finite check, reflectance scaling, and constant/corrupted check
        actual_dtypes = [str(dt) for dt in src.dtypes] if src.dtypes else []
        if expected_dtype is not None:
            if not actual_dtypes or any(dt != expected_dtype for dt in actual_dtypes):
                errors.append(
                    f"Data type mismatch for {product_key}: expected all bands to be {expected_dtype!r}, "
                    f"got {actual_dtypes}"
                )

        nodata_val = src.nodata
        if expected_nodata is not None:
            if nodata_val is None or not math.isclose(float(nodata_val), float(expected_nodata), rel_tol=1e-6, abs_tol=1e-6):
                errors.append(
                    f"NoData metadata mismatch for {product_key}: expected {expected_nodata}, got {nodata_val}"
                )

        total_pixels = int(src.width * src.height)
        band_stats: List[Dict[str, Any]] = []
        valid_mask_all_bands = np.ones((src.height, src.width), dtype=bool)
        ref_min_allowed, ref_max_allowed = float(valid_reflectance_range[0]), float(valid_reflectance_range[1])

        for b_idx in range(1, src.count + 1):
            raw_band = src.read(b_idx)
            masked_band = src.read(b_idx, masked=True)
            is_finite = np.isfinite(raw_band)
            if not np.all(is_finite):
                # Allow NaN only if NaN is explicitly configured as nodata
                if nodata_val is None or not np.isnan(nodata_val):
                    errors.append(f"Band {b_idx} contains non-finite (NaN/Inf) pixel values without NaN nodata")

            band_valid = (~ np.ma.getmaskarray(masked_band)) & is_finite
            if expected_nodata is not None:
                band_valid &= ~np.isclose(raw_band, float(expected_nodata), rtol=1e-6, atol=1e-6)
            valid_mask_all_bands &= band_valid
            valid_px = int(np.count_nonzero(band_valid))

            if valid_px == 0:
                errors.append(f"Band {b_idx} contains 0 valid pixels (all-nodata)")
                band_stats.append(
                    {
                        "band_index": b_idx,
                        "valid_pixels": 0,
                        "min": None,
                        "max": None,
                        "std": None,
                    }
                )
            else:
                valid_vals = raw_band[band_valid].astype(np.float64)
                b_min = float(np.min(valid_vals))
                b_max = float(np.max(valid_vals))
                b_std = float(np.std(valid_vals))
                if b_std == 0.0 or b_min == b_max:
                    errors.append(f"Band {b_idx} has constant pixel value ({b_min}); corrupted or synthetic constant raster")
                if enforce_unit_reflectance_scaling:
                    if b_min < ref_min_allowed - 1e-4 or b_max > ref_max_allowed + 1e-4:
                        errors.append(
                            f"Band {b_idx} valid reflectance range [{b_min:.6f}, {b_max:.6f}] outside normalized "
                            f"Sentinel-2 surface reflectance bounds [{ref_min_allowed:.2f}, {ref_max_allowed:.2f}] "
                            "(possible unscaled raw DN values or corrupted nodata)"
                        )
                    elif b_max <= 0.0005 and b_max > 0.0:
                        errors.append(
                            f"Band {b_idx} maximum valid value ({b_max:.8f}) <= 0.0005 indicates double-scaled "
                            "surface reflectance (divided by 10000 twice)"
                        )
                band_stats.append(
                    {
                        "band_index": b_idx,
                        "valid_pixels": valid_px,
                        "min": b_min,
                        "max": b_max,
                        "std": b_std,
                    }
                )

        joint_valid_pixels = int(np.count_nonzero(valid_mask_all_bands))
        joint_valid_fraction = float(joint_valid_pixels / total_pixels) if total_pixels > 0 else 0.0
        if joint_valid_pixels == 0:
            errors.append("Raster is completely nodata across all bands")
        elif joint_valid_fraction < min_valid_pixel_fraction:
            errors.append(
                f"Valid pixel coverage fraction ({joint_valid_fraction:.4f}) is below minimum threshold ({min_valid_pixel_fraction:.4f})"
            )

        passed = len(errors) == 0
        return {
            "status": "VALIDATED" if passed else "FAILED",
            "passed": passed,
            "product_key": product_key,
            "raster_path": str(path),
            "file_exists": True,
            "file_size_bytes": file_size,
            "sha256": sha256_hex,
            "crs": str(src.crs) if src.crs else None,
            "width": int(src.width),
            "height": int(src.height),
            "band_count": int(src.count),
            "band_descriptions": actual_descriptions,
            "resolution_m": (res_x, res_y),
            "transform": tuple(float(x) for x in transform)[:6],
            "nodata": nodata_val,
            "dtype": str(src.dtypes[0]) if src.dtypes else None,
            "total_pixels": total_pixels,
            "valid_pixels": joint_valid_pixels,
            "valid_pixel_fraction": joint_valid_fraction,
            "expected_dimensions": dim_info,
            "footprint_validation": footprint_info,
            "band_statistics": band_stats,
            "errors": errors,
        }


def validate_tile_dual_products(
    tile_id: str,
    raster_10m_path: Path | str,
    raster_20m_path: Path | str,
    tile_geom: BaseGeometry,
    tile_crs: str | CRS = "EPSG:4326",
    expected_crs: str | CRS = "EPSG:32644",
    band_config: Optional[BandGroupConfig] = None,
) -> Dict[str, Any]:
    """Validate both 10m and 20m raster products for a tile.

    A tile is marked 'VALIDATED' only if BOTH the 10m and 20m local rasters exist and pass
    every Rasterio validation check.
    """
    res_10m = validate_raster_product(
        raster_path=raster_10m_path,
        product_key="10m",
        tile_geom=tile_geom,
        tile_crs=tile_crs,
        expected_crs=expected_crs,
        band_config=band_config,
    )
    res_20m = validate_raster_product(
        raster_path=raster_20m_path,
        product_key="20m",
        tile_geom=tile_geom,
        tile_crs=tile_crs,
        expected_crs=expected_crs,
        band_config=band_config,
    )

    if res_10m["status"] == "VALIDATED" and res_20m["status"] == "VALIDATED":
        tile_status = "VALIDATED"
    elif res_10m["status"] == "FAILED" or res_20m["status"] == "FAILED":
        tile_status = "FAILED"
    else:
        tile_status = "BLOCKED"

    return {
        "tile_id": tile_id,
        "tile_status": tile_status,
        "both_products_validated": tile_status == "VALIDATED",
        "products": {
            "10m": res_10m,
            "20m": res_20m,
        },
    }
