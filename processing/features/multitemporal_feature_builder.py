"""Multi-Temporal Feature Builder for Andhra Pradesh Statewide Cotton Detection (V2 QA-Resolved).

Computes per-window spectral indices and cross-window phenological trajectory features
from Sentinel-2 Level-2A Surface Reflectance seasonal composites across the four Kharif windows:
- W1_JUN_JUL: Sowing & Emergence (June–July, representative date 07-01, day 30.0)
- W2_AUG_SEP: Vegetative & Squaring (August–September, representative date 08-31, day 91.0)
- W3_OCT_NOV: Flowering & Boll Development (October–November, representative date 10-31, day 152.0)
- W4_DEC_JAN: Senescence & Picking (December–January, representative date 12-31, day 213.0)

Task 3 QA Warning Resolutions enforced:
1. EVI Numerical Stability:
   - Explicit zero-denominator protection (`|B8 + 6*B4 - 7.5*B2 + 1| > 1e-6`).
   - Strict input surface reflectance validation (`0.0 < rho <= 1.5`, finite, non-NoData).
   - Physical validity masking (`[-1.0, 2.0]`) without blind clamping to `[-1.0, 1.0]`, preserving
     high-biomass irrigated cotton canopies (`EVI > 0.70`) while masking denominator instability spikes
     to `NoData (-9999.0)` and logging exact outlier diagnostics.
2. Temporal Slope Correction (`TEMP_NDVI_SLOPE_TREND`):
   - Uses documented representative seasonal window midpoint dates (`07-01` = Day `30.0`,
     `08-31` = Day `91.0`, `10-31` = Day `152.0`, `12-31` = Day `213.0` from June 1 epoch)
     consistently across all locations rather than arbitrary individual scene dates.
   - Handles missing seasonal windows strictly: requires a valid late-season `W4_DEC_JAN` observation
     plus at least 2 earlier seasonal windows (minimum `3` valid windows spanning early/mid to late
     season, `time_span >= 120.0` days) so that a missing `W4` never produces a misleading positive
     vegetative-only green-up slope (`W1..W3`).
3. Explicit Reflectance Scaling (`ReflectanceScalingConfig`):
   - Replaces heuristic median-value detection with explicit configuration (`source_reflectance_scale=10000.0`,
     `scale_factor=0.0001`, `output_reflectance_scale=1.0`, `input_is_unscaled_dn=True`) and comprehensive
     band-specific metadata (`CANONICAL_BAND_METADATA`).
4. Native-Resolution Source Support (`B2..B12`):
   - Preserves native 10m bands (`B2, B3, B4, B8`) directly at 10m and resamples 20m Red-Edge/SWIR bands
     (`B5, B6, B7, B8A, B11, B12`) onto the target 10m grid via bilinear interpolation.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

logger = logging.getLogger(__name__)

NODATA_FLOAT: float = -9999.0
REFLECTANCE_SCALE_FACTOR: float = 0.0001
SOURCE_REFLECTANCE_DN_SCALE: float = 10000.0
OUTPUT_REFLECTANCE_SCALE: float = 1.0

# Explicit EVI validity constants (documented & tested; no blind clamping to [-1, 1])
EVI_MIN_ABS_DENOMINATOR: float = 1e-6
EVI_VALID_MIN: float = -1.0
EVI_VALID_MAX: float = 2.0
REFLECTANCE_VALID_MIN_EXCLUSIVE: float = 0.0
REFLECTANCE_VALID_MAX_INCLUSIVE: float = 1.5


@dataclass(frozen=True)
class ReflectanceScalingConfig:
    """Explicit configuration for Sentinel-2 Level-2A surface reflectance scaling.

    Eliminates median-value heuristics; explicitly defines the input DN scale factor (`10000.0`),
    multiplicative conversion factor (`0.0001`), output reflectance scale (`1.0` for `[0, 1]`
    unit surface reflectance), valid reflectance domain `(0.0, 1.5]`, output data type (`float32`),
    and NoData sentinel (`-9999.0`).
    """

    source_product_level: str = "Sentinel-2 MSI Level-2A Surface Reflectance (S2_SR_HARMONIZED / C1_L2A)"
    input_is_unscaled_dn: bool = True
    source_reflectance_scale: float = SOURCE_REFLECTANCE_DN_SCALE
    scale_factor: float = REFLECTANCE_SCALE_FACTOR
    output_reflectance_scale: float = OUTPUT_REFLECTANCE_SCALE
    valid_reflectance_min_exclusive: float = REFLECTANCE_VALID_MIN_EXCLUSIVE
    valid_reflectance_max_inclusive: float = REFLECTANCE_VALID_MAX_INCLUSIVE
    output_dtype: str = "float32"
    nodata_value: float = NODATA_FLOAT
    scaling_method: str = "EXPLICIT_MULTIPLICATIVE_DN_TO_UNIT_REFLECTANCE"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


DEFAULT_SCALING_CONFIG = ReflectanceScalingConfig()

# Canonical 10 spectral bands in strict wavelength order
CANONICAL_SPECTRAL_BANDS: Tuple[str, ...] = (
    "B2",   # Blue (490 nm, 10m)
    "B3",   # Green (560 nm, 10m)
    "B4",   # Red (665 nm, 10m)
    "B5",   # Red-Edge 1 (705 nm, 20m)
    "B6",   # Red-Edge 2 (740 nm, 20m)
    "B7",   # Red-Edge 3 (783 nm, 20m)
    "B8",   # NIR broad (842 nm, 10m)
    "B8A",  # NIR narrow / Red-Edge 4 (865 nm, 20m)
    "B11",  # SWIR 1 (1610 nm, 20m)
    "B12",  # SWIR 2 (2190 nm, 20m)
)

BANDS_10M: Tuple[str, ...] = ("B2", "B3", "B4", "B8")
BANDS_20M: Tuple[str, ...] = ("B5", "B6", "B7", "B8A", "B11", "B12")

# Band-specific metadata registry documenting native resolution, wavelength, and scaling
CANONICAL_BAND_METADATA: Dict[str, Dict[str, Any]] = {
    "B2":  {"band": "B2",  "common_name": "Blue",        "center_wavelength_nm": 490,  "native_resolution_m": 10, "target_resolution_m": 10, "resampling_to_10m": "native_10m_preserved", "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B3":  {"band": "B3",  "common_name": "Green",       "center_wavelength_nm": 560,  "native_resolution_m": 10, "target_resolution_m": 10, "resampling_to_10m": "native_10m_preserved", "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B4":  {"band": "B4",  "common_name": "Red",         "center_wavelength_nm": 665,  "native_resolution_m": 10, "target_resolution_m": 10, "resampling_to_10m": "native_10m_preserved", "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B5":  {"band": "B5",  "common_name": "Red-Edge 1",  "center_wavelength_nm": 705,  "native_resolution_m": 20, "target_resolution_m": 10, "resampling_to_10m": "bilinear",              "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B6":  {"band": "B6",  "common_name": "Red-Edge 2",  "center_wavelength_nm": 740,  "native_resolution_m": 20, "target_resolution_m": 10, "resampling_to_10m": "bilinear",              "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B7":  {"band": "B7",  "common_name": "Red-Edge 3",  "center_wavelength_nm": 783,  "native_resolution_m": 20, "target_resolution_m": 10, "resampling_to_10m": "bilinear",              "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B8":  {"band": "B8",  "common_name": "NIR Broad",   "center_wavelength_nm": 842,  "native_resolution_m": 10, "target_resolution_m": 10, "resampling_to_10m": "native_10m_preserved", "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B8A": {"band": "B8A", "common_name": "NIR Narrow",  "center_wavelength_nm": 865,  "native_resolution_m": 20, "target_resolution_m": 10, "resampling_to_10m": "bilinear",              "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B11": {"band": "B11", "common_name": "SWIR 1",      "center_wavelength_nm": 1610, "native_resolution_m": 20, "target_resolution_m": 10, "resampling_to_10m": "bilinear",              "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
    "B12": {"band": "B12", "common_name": "SWIR 2",      "center_wavelength_nm": 2190, "native_resolution_m": 20, "target_resolution_m": 10, "resampling_to_10m": "bilinear",              "source_scale": 10000.0, "output_scale": 1.0, "dtype": "float32", "nodata": NODATA_FLOAT},
}

SEASONAL_SPECTRAL_INDICES: Tuple[str, ...] = (
    "NDVI",
    "EVI",
    "NDRE",
    "NDWI",
    "SAVI",
)

# Four canonical Kharif cotton phenological windows for Andhra Pradesh.
# Representative midpoint dates are measured consistently from the June 1 Kharif epoch (Day 0 = June 1):
# - W1_JUN_JUL (Jun 01 - Jul 31, 61 days): Representative midpoint 07-01 -> Day 30.0
# - W2_AUG_SEP (Aug 01 - Sep 30, 61 days): Representative midpoint 08-31 -> Day 91.0
# - W3_OCT_NOV (Oct 01 - Nov 30, 61 days): Representative midpoint 10-31 -> Day 152.0
# - W4_DEC_JAN (Dec 01 - Jan 31, 62 days): Representative midpoint 12-31 -> Day 213.0
KHARIF_WINDOWS: Dict[str, Dict[str, Any]] = {
    "W1_JUN_JUL": {
        "window_id": "W1_JUN_JUL",
        "short_code": "W1",
        "order_index": 0,
        "representative_month_day": "07-01",
        "mid_day_of_season": 30.0,
        "months": "June-July",
        "phenological_stage": "Sowing and Emergence",
        "start_month_day": "06-01",
        "end_month_day_inclusive": "07-31",
        "end_month_day_exclusive_ee": "08-01",
    },
    "W2_AUG_SEP": {
        "window_id": "W2_AUG_SEP",
        "short_code": "W2",
        "order_index": 1,
        "representative_month_day": "08-31",
        "mid_day_of_season": 91.0,
        "months": "August-September",
        "phenological_stage": "Vegetative and Squaring",
        "start_month_day": "08-01",
        "end_month_day_inclusive": "09-30",
        "end_month_day_exclusive_ee": "10-01",
    },
    "W3_OCT_NOV": {
        "window_id": "W3_OCT_NOV",
        "short_code": "W3",
        "order_index": 2,
        "representative_month_day": "10-31",
        "mid_day_of_season": 152.0,
        "months": "October-November",
        "phenological_stage": "Flowering and Boll Development",
        "start_month_day": "10-01",
        "end_month_day_inclusive": "11-30",
        "end_month_day_exclusive_ee": "12-01",
    },
    "W4_DEC_JAN": {
        "window_id": "W4_DEC_JAN",
        "short_code": "W4",
        "order_index": 3,
        "representative_month_day": "12-31",
        "mid_day_of_season": 213.0,
        "months": "December-January",
        "phenological_stage": "Senescence and Picking",
        "start_month_day": "12-01",
        "end_month_day_inclusive": "01-31",
        "end_month_day_exclusive_ee": "02-01",
    },
}

WINDOW_ORDER: Tuple[str, ...] = (
    "W1_JUN_JUL",
    "W2_AUG_SEP",
    "W3_OCT_NOV",
    "W4_DEC_JAN",
)

# SCL classes retained for agricultural land surface reflectance
DEFAULT_RETAINED_SCL_CLASSES: Tuple[int, ...] = (4, 5)  # 4=Vegetation, 5=Bare soils
DEFAULT_EXCLUDED_SCL_CLASSES: Tuple[int, ...] = (0, 1, 2, 3, 6, 7, 8, 9, 10, 11)


def compute_sha256(path: Path) -> str:
    """Compute 64-character hex SHA-256 digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def apply_explicit_reflectance_scaling(
    raw_arr: np.ndarray,
    scaling_cfg: ReflectanceScalingConfig = DEFAULT_SCALING_CONFIG,
) -> np.ndarray:
    """Deterministically scale Sentinel-2 L2A reflectance using explicit configuration.

    Never inspects array medians or guesses scale factors. Where `raw_arr` is finite and
    not equal to `nodata_value`, multiplies by `scaling_cfg.scale_factor` (`0.0001`) if
    `scaling_cfg.input_is_unscaled_dn` is True, otherwise multiplies by `1.0`.
    """
    valid_raw = np.isfinite(raw_arr) & (raw_arr != scaling_cfg.nodata_value)
    factor = float(scaling_cfg.scale_factor) if scaling_cfg.input_is_unscaled_dn else 1.0
    out = np.full(raw_arr.shape, scaling_cfg.nodata_value, dtype=np.float32)
    out[valid_raw] = (raw_arr[valid_raw].astype(np.float64) * factor).astype(np.float32)
    return out


def safe_normalized_difference(
    b1: np.ndarray,
    b2: np.ndarray,
    nodata: float = NODATA_FLOAT,
) -> np.ndarray:
    """Compute (b1 - b2) / (b1 + b2) with strict NoData and zero-division protection."""
    valid = (
        np.isfinite(b1)
        & np.isfinite(b2)
        & (b1 != nodata)
        & (b2 != nodata)
    )
    denom = np.where(valid, b1.astype(np.float64) + b2.astype(np.float64), 0.0)
    valid = valid & (np.abs(denom) > 1e-6)

    out = np.full(b1.shape, nodata, dtype=np.float32)
    num = b1.astype(np.float64) - b2.astype(np.float64)
    div_res = np.zeros_like(denom, dtype=np.float64)
    np.divide(num, denom, out=div_res, where=valid)
    out = np.where(valid, np.clip(div_res, -1.0, 1.0), nodata).astype(np.float32)
    return out


def compute_ndvi(nir_b8: np.ndarray, red_b4: np.ndarray, nodata: float = NODATA_FLOAT) -> np.ndarray:
    """NDVI = (B8 - B4) / (B8 + B4)."""
    return safe_normalized_difference(nir_b8, red_b4, nodata)


def compute_ndre(
    nir_b8a_or_b8: np.ndarray,
    red_edge_b5: np.ndarray,
    nodata: float = NODATA_FLOAT,
) -> np.ndarray:
    """NDRE = (B8A - B5) / (B8A + B5) (falls back to B8 if B8A is NoData)."""
    return safe_normalized_difference(nir_b8a_or_b8, red_edge_b5, nodata)


def compute_ndwi(green_b3: np.ndarray, nir_b8: np.ndarray, nodata: float = NODATA_FLOAT) -> np.ndarray:
    """McFeeters NDWI = (B3 - B8) / (B3 + B8)."""
    return safe_normalized_difference(green_b3, nir_b8, nodata)


def compute_evi_with_diagnostics(
    nir_b8: np.ndarray,
    red_b4: np.ndarray,
    blue_b2: np.ndarray,
    nodata: float = NODATA_FLOAT,
    min_abs_denom: float = EVI_MIN_ABS_DENOMINATOR,
    valid_min: float = EVI_VALID_MIN,
    valid_max: float = EVI_VALID_MAX,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Compute EVI = 2.5 * (B8 - B4) / (B8 + 6.0 * B4 - 7.5 * B2 + 1.0) with full numerical diagnostics.

    Documented Validity Rules:
    1. Input Validity: `B8, B4, B2` must be finite, not equal to `nodata` (`-9999.0`), and within
       physical surface reflectance bounds `(0.0, 1.5]`.
    2. Zero-Denominator Protection: `|B8 + 6*B4 - 7.5*B2 + 1| > 1e-6`. Any pixel with `|denom| <= 1e-6`
       is masked to `nodata` (`-9999.0`).
    3. Physical Range Filtering Without Blind Clamping to `[-1, 1]`:
       - Dense agricultural canopies (including irrigated cotton at peak boll formation) legitimately
         exhibit `EVI > 0.70` and occasionally `> 1.0` when `6*B4 < 7.5*B2`.
       - Blindly clamping `EVI` to `[-1.0, 1.0]` would truncate dense canopy peaks or convert division
         instability spikes into false `1.0` vegetation maxima.
       - Therefore, values inside the physical land-surface range `[valid_min=-1.0, valid_max=2.0]`
         are preserved unclipped, while numerical instability outliers outside `[-1.0, 2.0]` are masked
         to `nodata` (`-9999.0`) and counted in the returned diagnostics dictionary.
    """
    b8_f = nir_b8.astype(np.float64)
    b4_f = red_b4.astype(np.float64)
    b2_f = blue_b2.astype(np.float64)

    input_valid = (
        np.isfinite(b8_f)
        & np.isfinite(b4_f)
        & np.isfinite(b2_f)
        & (nir_b8 != nodata)
        & (red_b4 != nodata)
        & (blue_b2 != nodata)
        & (b8_f > REFLECTANCE_VALID_MIN_EXCLUSIVE)
        & (b8_f <= REFLECTANCE_VALID_MAX_INCLUSIVE)
        & (b4_f > REFLECTANCE_VALID_MIN_EXCLUSIVE)
        & (b4_f <= REFLECTANCE_VALID_MAX_INCLUSIVE)
        & (b2_f > REFLECTANCE_VALID_MIN_EXCLUSIVE)
        & (b2_f <= REFLECTANCE_VALID_MAX_INCLUSIVE)
    )

    denom = np.where(input_valid, b8_f + 6.0 * b4_f - 7.5 * b2_f + 1.0, 0.0)
    denom_safe = input_valid & (np.abs(denom) > min_abs_denom)
    zero_denom_masked_px = int(np.count_nonzero(input_valid & ~denom_safe))

    raw_evi = np.full(nir_b8.shape, np.nan, dtype=np.float64)
    num = 2.5 * (b8_f - b4_f)
    np.divide(num, denom, out=raw_evi, where=denom_safe)

    in_physical_range = denom_safe & np.isfinite(raw_evi) & (raw_evi >= valid_min) & (raw_evi <= valid_max)
    outlier_low_px = int(np.count_nonzero(denom_safe & (raw_evi < valid_min)))
    outlier_high_px = int(np.count_nonzero(denom_safe & (raw_evi > valid_max)))
    gt_one_preserved_px = int(np.count_nonzero(in_physical_range & (raw_evi > 1.0)))

    out = np.where(in_physical_range, raw_evi, nodata).astype(np.float32)

    valid_denom_vals = np.abs(denom[denom_safe]) if np.any(denom_safe) else np.array([], dtype=np.float64)
    valid_evi_vals = out[in_physical_range] if np.any(in_physical_range) else np.array([], dtype=np.float32)

    diagnostics = {
        "formula": "2.5 * (B8 - B4) / (B8 + 6.0 * B4 - 7.5 * B2 + 1.0)",
        "min_abs_denominator_guard": min_abs_denom,
        "physical_valid_range": [valid_min, valid_max],
        "blind_clamping_to_minus1_plus1": False,
        "input_valid_pixels": int(np.count_nonzero(input_valid)),
        "zero_denominator_masked_pixels": zero_denom_masked_px,
        "outlier_below_min_masked_pixels": outlier_low_px,
        "outlier_above_max_masked_pixels": outlier_high_px,
        "high_biomass_gt_1_preserved_pixels": gt_one_preserved_px,
        "final_valid_evi_pixels": int(np.count_nonzero(in_physical_range)),
        "min_abs_denom_observed": round(float(np.min(valid_denom_vals)), 6) if valid_denom_vals.size > 0 else None,
        "evi_min_observed": round(float(np.min(valid_evi_vals)), 6) if valid_evi_vals.size > 0 else None,
        "evi_max_observed": round(float(np.max(valid_evi_vals)), 6) if valid_evi_vals.size > 0 else None,
        "evi_p99_observed": round(float(np.percentile(valid_evi_vals, 99)), 6) if valid_evi_vals.size > 0 else None,
    }
    return out, diagnostics


def compute_evi(
    nir_b8: np.ndarray,
    red_b4: np.ndarray,
    blue_b2: np.ndarray,
    nodata: float = NODATA_FLOAT,
) -> np.ndarray:
    """EVI = 2.5 * (B8 - B4) / (B8 + 6.0 * B4 - 7.5 * B2 + 1.0)."""
    out, _ = compute_evi_with_diagnostics(nir_b8, red_b4, blue_b2, nodata=nodata)
    return out


def compute_savi(
    nir_b8: np.ndarray,
    red_b4: np.ndarray,
    l_factor: float = 0.5,
    nodata: float = NODATA_FLOAT,
) -> np.ndarray:
    """SAVI = ((B8 - B4) / (B8 + B4 + L)) * (1.0 + L), L = 0.5."""
    valid = (
        np.isfinite(nir_b8)
        & np.isfinite(red_b4)
        & (nir_b8 != nodata)
        & (red_b4 != nodata)
    )
    denom = np.where(valid, nir_b8.astype(np.float64) + red_b4.astype(np.float64) + l_factor, 0.0)
    valid = valid & (np.abs(denom) > 1e-6)

    out = np.full(nir_b8.shape, nodata, dtype=np.float32)
    num = (nir_b8.astype(np.float64) - red_b4.astype(np.float64)) * (1.0 + l_factor)
    div_res = np.zeros_like(denom, dtype=np.float64)
    np.divide(num, denom, out=div_res, where=valid)
    out = np.where(valid, np.clip(div_res, -1.5, 1.5), nodata).astype(np.float32)
    return out


def compute_window_spectral_indices(
    band_dict: Dict[str, np.ndarray],
    nodata: float = NODATA_FLOAT,
    return_diagnostics: bool = False,
) -> Any:
    """Compute NDVI, EVI, NDRE, NDWI, and SAVI for a single seasonal window."""
    b2 = band_dict["B2"]
    b3 = band_dict["B3"]
    b4 = band_dict["B4"]
    b5 = band_dict["B5"]
    b8 = band_dict["B8"]
    b8a = band_dict.get("B8A", b8)

    # Use B8A for NDRE where valid, otherwise fallback to B8
    nir_for_ndre = np.where((b8a != nodata) & np.isfinite(b8a), b8a, b8)
    evi_arr, evi_diag = compute_evi_with_diagnostics(b8, b4, b2, nodata=nodata)

    indices_map = {
        "NDVI": compute_ndvi(b8, b4, nodata=nodata),
        "EVI": evi_arr,
        "NDRE": compute_ndre(nir_for_ndre, b5, nodata=nodata),
        "NDWI": compute_ndwi(b3, b8, nodata=nodata),
        "SAVI": compute_savi(b8, b4, l_factor=0.5, nodata=nodata),
    }
    if return_diagnostics:
        return indices_map, {"EVI": evi_diag}
    return indices_map


def _safe_diff(later: np.ndarray, earlier: np.ndarray, nodata: float = NODATA_FLOAT) -> np.ndarray:
    """Compute (later - earlier) only where both seasonal windows have valid observations."""
    valid = (
        np.isfinite(later)
        & np.isfinite(earlier)
        & (later != nodata)
        & (earlier != nodata)
    )
    out = np.full(later.shape, nodata, dtype=np.float32)
    out[valid] = (later[valid] - earlier[valid]).astype(np.float32)
    return out


def compute_temporal_phenology_features(
    window_indices: Dict[str, Dict[str, np.ndarray]],
    window_bands: Optional[Dict[str, Dict[str, np.ndarray]]] = None,
    nodata: float = NODATA_FLOAT,
) -> Tuple[Dict[str, np.ndarray], List[str]]:
    """Compute multi-temporal phenological trajectory features across the 4 Kharif windows.

    Features computed (14 bands):
    1.  TEMP_NDVI_MEAN             : Mean NDVI across all valid seasonal windows
    2.  TEMP_NDVI_MAX              : Peak seasonal NDVI across valid windows
    3.  TEMP_NDVI_MIN              : Minimum seasonal NDVI across valid windows
    4.  TEMP_NDVI_AMPLITUDE        : Peak minus minimum NDVI (requires >= 2 valid windows)
    5.  TEMP_NDVI_STD              : Population standard deviation of NDVI across valid windows
    6.  TEMP_NDVI_DIFF_W2_MINUS_W1 : Vegetative green-up (Aug-Sep minus Jun-Jul)
    7.  TEMP_NDVI_DIFF_W3_MINUS_W2 : Flowering/boll canopy buildup (Oct-Nov minus Aug-Sep)
    8.  TEMP_NDVI_DIFF_W4_MINUS_W3 : Senescence & boll-picking drop (Dec-Jan minus Oct-Nov)
    9.  TEMP_NDVI_DIFF_W3_MINUS_W1 : Net sowing-to-peak flowering buildup (Oct-Nov minus Jun-Jul)
    10. TEMP_NDVI_SLOPE_TREND      : Full-season linear regression slope of NDVI per 100 days across
                                     documented representative window dates (`W1=30d, W2=91d, W3=152d, W4=213d`).
                                     Requires valid late-season `W4_DEC_JAN` observation AND `>= 3` valid
                                     windows spanning `>= 120` days so a missing `W4` never produces a
                                     misleading vegetative-only (`W1..W3`) slope.
    11. TEMP_EVI_AMPLITUDE         : Peak minus minimum EVI across valid windows
    12. TEMP_NDRE_DIFF_W3_MINUS_W2 : Red-edge chlorophyll change from vegetative to flowering
    13. TEMP_SWIR_BOLL_INDEX_W4_W3 : Normalized SWIR ratio (B11-B12)/(B11+B12) change during boll opening
    14. TEMP_VALID_WINDOW_COUNT    : Number of cloud-free seasonal windows available at each pixel (0..4)
    """
    first_w = next(iter(window_indices.values()))
    sample_arr = first_w["NDVI"]
    shape = sample_arr.shape

    ndvi_stack_list: List[np.ndarray] = []
    evi_stack_list: List[np.ndarray] = []
    time_days_list: List[float] = []

    for w_id in WINDOW_ORDER:
        w_idx = window_indices.get(w_id)
        if w_idx is not None and "NDVI" in w_idx:
            ndvi_var = w_idx["NDVI"]
            evi_var = w_idx["EVI"]
        else:
            ndvi_var = np.full(shape, nodata, dtype=np.float32)
            evi_var = np.full(shape, nodata, dtype=np.float32)
        ndvi_stack_list.append(ndvi_var)
        evi_stack_list.append(evi_var)
        time_days_list.append(float(KHARIF_WINDOWS[w_id]["mid_day_of_season"]))

    # Shape: (4, H, W)
    ndvi_stack = np.stack(ndvi_stack_list, axis=0).astype(np.float64)
    evi_stack = np.stack(evi_stack_list, axis=0).astype(np.float64)

    valid_ndvi = np.isfinite(ndvi_stack) & (ndvi_stack != nodata)
    valid_count = np.sum(valid_ndvi, axis=0).astype(np.float32)

    ndvi_nan = np.where(valid_ndvi, ndvi_stack, np.nan)
    with np.errstate(all="ignore"):
        ndvi_mean = np.nanmean(ndvi_nan, axis=0)
        ndvi_max = np.nanmax(ndvi_nan, axis=0)
        ndvi_min = np.nanmin(ndvi_nan, axis=0)
        ndvi_std = np.nanstd(ndvi_nan, axis=0, ddof=0)
        ndvi_amp = ndvi_max - ndvi_min

    has_any = valid_count >= 1
    has_two = valid_count >= 2

    feat_ndvi_mean = np.where(has_any & np.isfinite(ndvi_mean), ndvi_mean, nodata).astype(np.float32)
    feat_ndvi_max = np.where(has_any & np.isfinite(ndvi_max), ndvi_max, nodata).astype(np.float32)
    feat_ndvi_min = np.where(has_any & np.isfinite(ndvi_min), ndvi_min, nodata).astype(np.float32)
    feat_ndvi_amp = np.where(has_two & np.isfinite(ndvi_amp), ndvi_amp, nodata).astype(np.float32)
    feat_ndvi_std = np.where(has_two & np.isfinite(ndvi_std), ndvi_std, nodata).astype(np.float32)

    # EVI amplitude
    valid_evi = np.isfinite(evi_stack) & (evi_stack != nodata)
    valid_evi_count = np.sum(valid_evi, axis=0)
    evi_nan = np.where(valid_evi, evi_stack, np.nan)
    with np.errstate(all="ignore"):
        evi_amp = np.nanmax(evi_nan, axis=0) - np.nanmin(evi_nan, axis=0)
    feat_evi_amp = np.where((valid_evi_count >= 2) & np.isfinite(evi_amp), evi_amp, nodata).astype(np.float32)

    # Pairwise NDVI seasonal differences
    w1_ndvi = ndvi_stack_list[0]
    w2_ndvi = ndvi_stack_list[1]
    w3_ndvi = ndvi_stack_list[2]
    w4_ndvi = ndvi_stack_list[3]

    diff_w2_w1 = _safe_diff(w2_ndvi, w1_ndvi, nodata=nodata)
    diff_w3_w2 = _safe_diff(w3_ndvi, w2_ndvi, nodata=nodata)
    diff_w4_w3 = _safe_diff(w4_ndvi, w3_ndvi, nodata=nodata)
    diff_w3_w1 = _safe_diff(w3_ndvi, w1_ndvi, nodata=nodata)

    # Full-season linear growth trend (slope per 100 days across representative window midpoint dates).
    # Representative dates: W1=30.0d (Jul 1), W2=91.0d (Aug 31), W3=152.0d (Oct 31), W4=213.0d (Dec 31).
    # Guard against missing W4: require W4_DEC_JAN to be valid AND at least 3 valid windows spanning >= 120d
    # so that a missing senescence window (W4) never produces a misleading positive W1..W3 green-up slope.
    t_arr = np.asarray(time_days_list, dtype=np.float64)[:, None, None]  # (4, 1, 1)
    t_valid = np.where(valid_ndvi, t_arr, np.nan)
    with np.errstate(all="ignore"):
        t_mean = np.nanmean(t_valid, axis=0)
        t_span = np.nanmax(t_valid, axis=0) - np.nanmin(t_valid, axis=0)
        dt = t_valid - t_mean[None, :, :]
        dy = ndvi_nan - ndvi_mean[None, :, :]
        cov_ty = np.nansum(dt * dy, axis=0)
        var_t = np.nansum(dt * dt, axis=0)
        slope_100d = np.where(var_t > 1e-6, (cov_ty / var_t) * 100.0, np.nan)

    has_w4 = valid_ndvi[3]
    has_full_season_slope = (valid_count >= 3) & has_w4 & (t_span >= 120.0) & np.isfinite(slope_100d)
    feat_ndvi_slope = np.where(has_full_season_slope, slope_100d, nodata).astype(np.float32)

    # NDRE transition W3 minus W2
    w2_ndre = window_indices.get("W2_AUG_SEP", {}).get("NDRE", np.full(shape, nodata, dtype=np.float32))
    w3_ndre = window_indices.get("W3_OCT_NOV", {}).get("NDRE", np.full(shape, nodata, dtype=np.float32))
    diff_ndre_w3_w2 = _safe_diff(w3_ndre, w2_ndre, nodata=nodata)

    # SWIR Boll/Moisture Index transition W4 minus W3
    swir_diff_w4_w3 = np.full(shape, nodata, dtype=np.float32)
    if window_bands is not None:
        w3_b = window_bands.get("W3_OCT_NOV")
        w4_b = window_bands.get("W4_DEC_JAN")
        if w3_b is not None and w4_b is not None:
            swir_w3 = safe_normalized_difference(w3_b["B11"], w3_b["B12"], nodata=nodata)
            swir_w4 = safe_normalized_difference(w4_b["B11"], w4_b["B12"], nodata=nodata)
            swir_diff_w4_w3 = _safe_diff(swir_w4, swir_w3, nodata=nodata)

    temporal_features: Dict[str, np.ndarray] = {
        "TEMP_NDVI_MEAN": feat_ndvi_mean,
        "TEMP_NDVI_MAX": feat_ndvi_max,
        "TEMP_NDVI_MIN": feat_ndvi_min,
        "TEMP_NDVI_AMPLITUDE": feat_ndvi_amp,
        "TEMP_NDVI_STD": feat_ndvi_std,
        "TEMP_NDVI_DIFF_W2_MINUS_W1": diff_w2_w1,
        "TEMP_NDVI_DIFF_W3_MINUS_W2": diff_w3_w2,
        "TEMP_NDVI_DIFF_W4_MINUS_W3": diff_w4_w3,
        "TEMP_NDVI_DIFF_W3_MINUS_W1": diff_w3_w1,
        "TEMP_NDVI_SLOPE_TREND": feat_ndvi_slope,
        "TEMP_EVI_AMPLITUDE": feat_evi_amp,
        "TEMP_NDRE_DIFF_W3_MINUS_W2": diff_ndre_w3_w2,
        "TEMP_SWIR_BOLL_INDEX_W4_W3": swir_diff_w4_w3,
        "TEMP_VALID_WINDOW_COUNT": valid_count,
    }
    return temporal_features, list(temporal_features.keys())


def verify_raster_alignment(raster_paths: Sequence[Path]) -> Dict[str, Any]:
    """Verify that a sequence of GeoTIFF rasters share identical CRS, dimensions, and affine transform."""
    if not raster_paths:
        return {"aligned": False, "reason": "No raster paths supplied", "checked_count": 0}

    ref_meta: Optional[Dict[str, Any]] = None
    mismatches: List[str] = []
    checked_files: List[str] = []

    for p in raster_paths:
        if not p.is_file():
            mismatches.append(f"Missing file: {p}")
            continue
        with rasterio.open(p) as src:
            cur = {
                "path": str(p),
                "crs": str(src.crs),
                "width": int(src.width),
                "height": int(src.height),
                "transform": [round(float(v), 6) for v in tuple(src.transform)[:6]],
                "res": [round(float(src.res[0]), 6), round(float(src.res[1]), 6)],
            }
            checked_files.append(str(p))
            if ref_meta is None:
                ref_meta = cur
            else:
                if cur["crs"] != ref_meta["crs"]:
                    mismatches.append(f"CRS mismatch in {p.name}: {cur['crs']} != {ref_meta['crs']}")
                if cur["width"] != ref_meta["width"] or cur["height"] != ref_meta["height"]:
                    mismatches.append(
                        f"Dimension mismatch in {p.name}: {cur['width']}x{cur['height']} != "
                        f"{ref_meta['width']}x{ref_meta['height']}"
                    )
                if not np.allclose(cur["transform"], ref_meta["transform"], atol=1e-4):
                    mismatches.append(
                        f"Transform mismatch in {p.name}: {cur['transform']} != {ref_meta['transform']}"
                    )

    return {
        "aligned": len(mismatches) == 0 and ref_meta is not None,
        "checked_count": len(checked_files),
        "reference_grid": ref_meta,
        "mismatches": mismatches,
    }


class MultiTemporalFeatureBuilder:
    """Builds seasonal spectral composites, vegetation indices, and multi-temporal GeoTIFF stacks."""

    def __init__(
        self,
        output_root: Path,
        nodata_value: float = NODATA_FLOAT,
        retained_scl_classes: Sequence[int] = DEFAULT_RETAINED_SCL_CLASSES,
        scaling_config: ReflectanceScalingConfig = DEFAULT_SCALING_CONFIG,
    ) -> None:
        self.output_root = Path(output_root).resolve()
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.nodata_value = float(nodata_value)
        self.retained_scl_classes = tuple(int(c) for c in retained_scl_classes)
        self.scaling_config = scaling_config

    def build_pilot_multitemporal_stack(
        self,
        location_id: str,
        district_name: str,
        tile_id: str,
        window_scene_records: Dict[str, List[Dict[str, Any]]],
        target_crs: str,
        target_transform: Affine,
        target_width: int,
        target_height: int,
        export_native_10m_upsampled: bool = True,
    ) -> Dict[str, Any]:
        """Build 4-window seasonal composites, spectral indices, and a unified multi-temporal GeoTIFF."""
        loc_dir = self.output_root / location_id
        seasonal_dir = loc_dir / "seasonal_windows"
        seasonal_dir.mkdir(parents=True, exist_ok=True)

        # Determine analysis grid (10m native resolution grid aligned to the footprint)
        base_res_x = abs(float(target_transform.a))
        if export_native_10m_upsampled and abs(base_res_x - 20.0) < 1e-3:
            analysis_width = target_width * 2
            analysis_height = target_height * 2
            analysis_transform = Affine(
                10.0,
                0.0,
                target_transform.c,
                0.0,
                -10.0,
                target_transform.f,
            )
            analysis_res_m = 10.0
        else:
            analysis_width = target_width
            analysis_height = target_height
            analysis_transform = target_transform
            analysis_res_m = base_res_x

        window_bands_all: Dict[str, Dict[str, np.ndarray]] = {}
        window_indices_all: Dict[str, Dict[str, np.ndarray]] = {}
        window_quality_summaries: Dict[str, Dict[str, Any]] = {}
        written_window_rasters: List[Path] = []

        for w_id in WINDOW_ORDER:
            scenes = window_scene_records.get(w_id, [])
            w_result = self._process_single_window(
                window_id=w_id,
                scenes=scenes,
                dst_crs=target_crs,
                dst_transform=analysis_transform,
                dst_width=analysis_width,
                dst_height=analysis_height,
                seasonal_dir=seasonal_dir,
                location_id=location_id,
                district_name=district_name,
                tile_id=tile_id,
            )
            window_bands_all[w_id] = w_result["bands"]
            window_indices_all[w_id] = w_result["indices"]
            window_quality_summaries[w_id] = w_result["quality_summary"]
            if w_result["raster_path"] is not None:
                written_window_rasters.append(Path(w_result["raster_path"]))

        # Compute cross-window temporal features
        temporal_feats, temporal_feat_names = compute_temporal_phenology_features(
            window_indices=window_indices_all,
            window_bands=window_bands_all,
            nodata=self.nodata_value,
        )

        # Assemble master multi-temporal stack GeoTIFF (74 bands total)
        stack_arrays: List[np.ndarray] = []
        band_descriptions: List[str] = []

        for w_id in WINDOW_ORDER:
            short_code = KHARIF_WINDOWS[w_id]["short_code"]
            w_b = window_bands_all[w_id]
            w_i = window_indices_all[w_id]
            for b_name in CANONICAL_SPECTRAL_BANDS:
                stack_arrays.append(w_b[b_name])
                band_descriptions.append(f"{short_code}_{b_name}")
            for idx_name in SEASONAL_SPECTRAL_INDICES:
                stack_arrays.append(w_i[idx_name])
                band_descriptions.append(f"{short_code}_{idx_name}")

        for t_name in temporal_feat_names:
            stack_arrays.append(temporal_feats[t_name])
            band_descriptions.append(t_name)

        master_stack = np.stack(stack_arrays, axis=0).astype(np.float32)
        master_tif_path = loc_dir / f"{location_id}_multitemporal_10m_stack.tif"

        profile = {
            "driver": "GTiff",
            "dtype": "float32",
            "nodata": self.nodata_value,
            "width": analysis_width,
            "height": analysis_height,
            "count": len(band_descriptions),
            "crs": target_crs,
            "transform": analysis_transform,
            "compress": "deflate",
            "tiled": True,
            "blockxsize": min(256, max(16, (analysis_width // 16) * 16)),
            "blockysize": min(256, max(16, (analysis_height // 16) * 16)),
        }

        missing_windows = [
            w_id for w_id, q in window_quality_summaries.items() if q["window_status"] != "VALID_OBSERVATIONS"
        ]
        all_missing_bands = sorted(
            {b for q in window_quality_summaries.values() for b in q["missing_or_unacquired_bands"]}
        )

        with rasterio.open(master_tif_path, "w", **profile) as dst:
            dst.write(master_stack)
            for idx_1based, desc in enumerate(band_descriptions, start=1):
                dst.set_band_description(idx_1based, desc)
            dst.update_tags(
                PRODUCT_TYPE="AP_COTTON_MULTITEMPORAL_FEATURE_STACK_V2",
                LOCATION_ID=location_id,
                DISTRICT_NAME=district_name,
                TILE_ID=tile_id,
                CRS=target_crs,
                RESOLUTION_M=str(analysis_res_m),
                NODATA_VALUE=str(self.nodata_value),
                SOURCE_REFLECTANCE_SCALE=str(self.scaling_config.source_reflectance_scale),
                REFLECTANCE_SCALE_FACTOR=str(self.scaling_config.scale_factor),
                OUTPUT_REFLECTANCE_SCALE=str(self.scaling_config.output_reflectance_scale),
                SCALING_METHOD=self.scaling_config.scaling_method,
                EVI_VALID_RANGE=f"[{EVI_VALID_MIN}, {EVI_VALID_MAX}] (no blind [-1,1] clamping; |denom|>{EVI_MIN_ABS_DENOMINATOR})",
                TEMPORAL_SLOPE_REPRESENTATIVE_DAYS="W1:30.0(07-01),W2:91.0(08-31),W3:152.0(10-31),W4:213.0(12-31)",
                SPECTRAL_BANDS_PER_WINDOW=",".join(CANONICAL_SPECTRAL_BANDS),
                INDICES_PER_WINDOW=",".join(SEASONAL_SPECTRAL_INDICES),
                TEMPORAL_FEATURES=",".join(temporal_feat_names),
                MISSING_OR_CLOUDY_WINDOWS=",".join(missing_windows) if missing_windows else "NONE",
                MISSING_BANDS=",".join(all_missing_bands) if all_missing_bands else "NONE",
                GENERATED_AT_UTC=datetime.now(timezone.utc).isoformat(),
            )

        written_window_rasters.append(master_tif_path)
        alignment_check = verify_raster_alignment(written_window_rasters)

        # Compute summary stats for temporal features
        temporal_stats_summary: Dict[str, Any] = {}
        for t_name, arr in temporal_feats.items():
            valid_mask = np.isfinite(arr) & (arr != self.nodata_value)
            valid_px = int(np.count_nonzero(valid_mask))
            if valid_px > 0:
                vals = arr[valid_mask]
                temporal_stats_summary[t_name] = {
                    "valid_pixels": valid_px,
                    "valid_pct": round(100.0 * valid_px / arr.size, 2),
                    "min": round(float(np.min(vals)), 4),
                    "mean": round(float(np.mean(vals)), 4),
                    "median": round(float(np.median(vals)), 4),
                    "max": round(float(np.max(vals)), 4),
                }
            else:
                temporal_stats_summary[t_name] = {
                    "valid_pixels": 0,
                    "valid_pct": 0.0,
                    "min": None,
                    "mean": None,
                    "median": None,
                    "max": None,
                }

        sha256_hex = compute_sha256(master_tif_path)
        metadata_out = {
            "location_id": location_id,
            "district_name": district_name,
            "tile_id": tile_id,
            "master_multitemporal_geotiff": str(master_tif_path),
            "master_geotiff_sha256": sha256_hex,
            "master_geotiff_size_bytes": int(master_tif_path.stat().st_size),
            "crs": target_crs,
            "resolution_m": analysis_res_m,
            "width_px": analysis_width,
            "height_px": analysis_height,
            "affine_transform": [float(v) for v in tuple(analysis_transform)[:6]],
            "nodata_value": self.nodata_value,
            "reflectance_scaling_config": self.scaling_config.to_dict(),
            "canonical_band_metadata": CANONICAL_BAND_METADATA,
            "temporal_slope_specification": {
                "epoch": f"{datetime.now(timezone.utc).year}-06-01 (June 1 = Day 0.0)",
                "representative_window_dates": {
                    w_id: {
                        "representative_month_day": KHARIF_WINDOWS[w_id]["representative_month_day"],
                        "mid_day_of_season": KHARIF_WINDOWS[w_id]["mid_day_of_season"],
                    }
                    for w_id in WINDOW_ORDER
                },
                "missing_window_rule": (
                    "Requires valid W4_DEC_JAN observation plus >=2 earlier seasonal windows "
                    "(>=3 valid windows total and >=120 days seasonal span); if W4 is missing, "
                    "TEMP_NDVI_SLOPE_TREND evaluates to NoData (-9999.0) rather than computing a "
                    "misleading vegetative-only W1..W3 slope."
                ),
            },
            "total_band_count": len(band_descriptions),
            "band_descriptions": band_descriptions,
            "alignment_verification": alignment_check,
            "window_quality_summaries": window_quality_summaries,
            "temporal_feature_statistics": temporal_stats_summary,
        }

        meta_json_path = loc_dir / f"{location_id}_multitemporal_metadata.json"
        meta_json_path.write_text(json.dumps(metadata_out, indent=2), encoding="utf-8")
        return metadata_out

    def _process_single_window(
        self,
        window_id: str,
        scenes: List[Dict[str, Any]],
        dst_crs: str,
        dst_transform: Affine,
        dst_width: int,
        dst_height: int,
        seasonal_dir: Path,
        location_id: str,
        district_name: str,
        tile_id: str,
    ) -> Dict[str, Any]:
        """Mask, resample, composite, and compute indices for one seasonal window."""
        total_pixels = dst_width * dst_height
        per_band_scene_stacks: Dict[str, List[np.ndarray]] = {b: [] for b in CANONICAL_SPECTRAL_BANDS}
        valid_scene_ids: List[str] = []
        valid_scene_dates: List[str] = []
        rejected_scenes: List[Dict[str, Any]] = []
        missing_spectral_bands_set: set[str] = set()
        scl_class_totals: Dict[int, int] = {}
        source_band_resolutions_observed: Dict[str, List[float]] = {}

        for sc in scenes:
            scene_id = str(sc["scene_id"])
            scene_date = str(sc.get("date", ""))
            band_paths: Dict[str, Path] = sc.get("band_paths", {})

            scl_path = band_paths.get("SCL")
            if scl_path is None or not Path(scl_path).is_file():
                rejected_scenes.append({"scene_id": scene_id, "reason": "MISSING_SCL_RASTER"})
                continue

            # Reproject/resample SCL using NEAREST neighbor to preserve discrete class codes
            scl_arr, scl_src_res = self._read_and_reproject_band_with_info(
                src_path=Path(scl_path),
                dst_crs=dst_crs,
                dst_transform=dst_transform,
                dst_width=dst_width,
                dst_height=dst_height,
                is_categorical=True,
            )
            source_band_resolutions_observed["SCL"] = scl_src_res
            for cls_code in range(12):
                cnt = int(np.count_nonzero(scl_arr == cls_code))
                if cnt > 0:
                    scl_class_totals[cls_code] = scl_class_totals.get(cls_code, 0) + cnt

            clear_mask = np.isin(scl_arr, self.retained_scl_classes)
            if int(np.count_nonzero(clear_mask)) == 0:
                rejected_scenes.append(
                    {
                        "scene_id": scene_id,
                        "date": scene_date,
                        "reason": "ZERO_CLEAR_LAND_PIXELS_AFTER_SCL_MASK",
                    }
                )
                continue

            scene_bands_data: Dict[str, np.ndarray] = {}
            any_valid_band = False
            for b_name in CANONICAL_SPECTRAL_BANDS:
                b_path = band_paths.get(b_name)
                if b_path is None or not Path(b_path).is_file():
                    missing_spectral_bands_set.add(b_name)
                    scene_bands_data[b_name] = np.full(
                        (dst_height, dst_width), self.nodata_value, dtype=np.float32
                    )
                    continue

                raw_arr, src_res = self._read_and_reproject_band_with_info(
                    src_path=Path(b_path),
                    dst_crs=dst_crs,
                    dst_transform=dst_transform,
                    dst_width=dst_width,
                    dst_height=dst_height,
                    is_categorical=False,
                )
                source_band_resolutions_observed[b_name] = src_res

                # Apply explicit reflectance scaling configuration (never median heuristics)
                scaled_arr = apply_explicit_reflectance_scaling(raw_arr, self.scaling_config)

                valid_px = (
                    clear_mask
                    & np.isfinite(scaled_arr)
                    & (scaled_arr != self.nodata_value)
                    & (scaled_arr > self.scaling_config.valid_reflectance_min_exclusive)
                    & (scaled_arr <= self.scaling_config.valid_reflectance_max_inclusive)
                )
                masked_band = np.where(valid_px, scaled_arr, np.nan).astype(np.float32)
                if np.any(valid_px):
                    any_valid_band = True
                scene_bands_data[b_name] = masked_band

            if not any_valid_band:
                rejected_scenes.append(
                    {
                        "scene_id": scene_id,
                        "date": scene_date,
                        "reason": "ALL_BANDS_NODATA_OR_ZERO_AFTER_MASK",
                    }
                )
                continue

            for b_name in CANONICAL_SPECTRAL_BANDS:
                per_band_scene_stacks[b_name].append(scene_bands_data[b_name])
            valid_scene_ids.append(scene_id)
            valid_scene_dates.append(scene_date)

        # Compute median composite across valid scenes in the window
        composited_bands: Dict[str, np.ndarray] = {}
        if len(valid_scene_ids) == 0:
            for b_name in CANONICAL_SPECTRAL_BANDS:
                composited_bands[b_name] = np.full(
                    (dst_height, dst_width), self.nodata_value, dtype=np.float32
                )
            window_status = "MISSING_OR_CLOUDY_WINDOW" if scenes else "NO_SCENE_AVAILABLE_IN_WINDOW"
        else:
            for b_name in CANONICAL_SPECTRAL_BANDS:
                b_stack = np.stack(per_band_scene_stacks[b_name], axis=0)
                b_nan = np.where(
                    np.isfinite(b_stack) & (b_stack != self.nodata_value), b_stack, np.nan
                )
                with np.errstate(all="ignore"):
                    med = np.nanmedian(b_nan, axis=0)
                composited_bands[b_name] = np.where(
                    np.isfinite(med), med, self.nodata_value
                ).astype(np.float32)
            window_status = "VALID_OBSERVATIONS"

        # Compute NDVI, EVI, NDRE, NDWI, SAVI + EVI numerical diagnostics for this window
        window_indices, idx_diagnostics = compute_window_spectral_indices(
            composited_bands, nodata=self.nodata_value, return_diagnostics=True
        )

        # Evaluate clear pixel coverage from B8 & B4
        valid_composite_mask = (
            (composited_bands["B8"] != self.nodata_value)
            & (composited_bands["B4"] != self.nodata_value)
            & np.isfinite(composited_bands["B8"])
        )
        clear_pixel_count = int(np.count_nonzero(valid_composite_mask))
        clear_coverage_pct = round(100.0 * clear_pixel_count / total_pixels, 2) if total_pixels > 0 else 0.0

        if clear_pixel_count == 0 and window_status == "VALID_OBSERVATIONS":
            window_status = "REJECTED_ZERO_CLEAR_PIXELS"

        # Write 15-band seasonal window GeoTIFF (10 spectral bands + 5 indices)
        w_short = KHARIF_WINDOWS[window_id]["short_code"]
        window_tif_path = seasonal_dir / f"{location_id}_{window_id}_10m_composite.tif"
        w_arrays: List[np.ndarray] = []
        w_descs: List[str] = []
        for b_name in CANONICAL_SPECTRAL_BANDS:
            w_arrays.append(composited_bands[b_name])
            w_descs.append(f"{w_short}_{b_name}")
        for idx_name in SEASONAL_SPECTRAL_INDICES:
            w_arrays.append(window_indices[idx_name])
            w_descs.append(f"{w_short}_{idx_name}")

        w_stack = np.stack(w_arrays, axis=0).astype(np.float32)
        w_profile = {
            "driver": "GTiff",
            "dtype": "float32",
            "nodata": self.nodata_value,
            "width": dst_width,
            "height": dst_height,
            "count": len(w_descs),
            "crs": dst_crs,
            "transform": dst_transform,
            "compress": "deflate",
        }
        with rasterio.open(window_tif_path, "w", **w_profile) as dst:
            dst.write(w_stack)
            for idx_1based, desc in enumerate(w_descs, start=1):
                dst.set_band_description(idx_1based, desc)
            dst.update_tags(
                PRODUCT_TYPE="SEASONAL_WINDOW_COMPOSITE_V2",
                WINDOW_ID=window_id,
                REPRESENTATIVE_MONTH_DAY=KHARIF_WINDOWS[window_id]["representative_month_day"],
                REPRESENTATIVE_DAY_OF_SEASON=str(KHARIF_WINDOWS[window_id]["mid_day_of_season"]),
                PHENOLOGICAL_STAGE=KHARIF_WINDOWS[window_id]["phenological_stage"],
                WINDOW_STATUS=window_status,
                VALID_SCENE_COUNT=str(len(valid_scene_ids)),
                VALID_SCENE_IDS=",".join(valid_scene_ids),
                VALID_DATES=",".join(valid_scene_dates),
                CLEAR_PIXEL_COUNT=str(clear_pixel_count),
                CLEAR_COVERAGE_PCT=str(clear_coverage_pct),
                MISSING_BANDS=",".join(sorted(missing_spectral_bands_set)),
                SOURCE_REFLECTANCE_SCALE=str(self.scaling_config.source_reflectance_scale),
                REFLECTANCE_SCALE_FACTOR=str(self.scaling_config.scale_factor),
                OUTPUT_REFLECTANCE_SCALE=str(self.scaling_config.output_reflectance_scale),
                NODATA_VALUE=str(self.nodata_value),
            )

        # Per-index summary stats
        idx_stats: Dict[str, Any] = {}
        for idx_name, idx_arr in window_indices.items():
            v_mask = np.isfinite(idx_arr) & (idx_arr != self.nodata_value)
            if np.any(v_mask):
                vals = idx_arr[v_mask]
                idx_stats[idx_name] = {
                    "min": round(float(np.min(vals)), 4),
                    "mean": round(float(np.mean(vals)), 4),
                    "median": round(float(np.median(vals)), 4),
                    "max": round(float(np.max(vals)), 4),
                }
            else:
                idx_stats[idx_name] = {"min": None, "mean": None, "median": None, "max": None}

        quality_summary = {
            "window_id": window_id,
            "representative_month_day": KHARIF_WINDOWS[window_id]["representative_month_day"],
            "representative_day_of_season": KHARIF_WINDOWS[window_id]["mid_day_of_season"],
            "months": KHARIF_WINDOWS[window_id]["months"],
            "phenological_stage": KHARIF_WINDOWS[window_id]["phenological_stage"],
            "window_status": window_status,
            "candidate_scenes_checked": len(scenes),
            "usable_scenes_composited": len(valid_scene_ids),
            "usable_scene_ids": valid_scene_ids,
            "usable_dates": valid_scene_dates,
            "rejected_scenes": rejected_scenes,
            "total_grid_pixels": total_pixels,
            "clear_land_pixels": clear_pixel_count,
            "clear_coverage_pct": clear_coverage_pct,
            "missing_or_unacquired_bands": sorted(missing_spectral_bands_set),
            "source_band_resolutions_m": source_band_resolutions_observed,
            "scl_class_pixel_counts": {str(k): v for k, v in sorted(scl_class_totals.items())},
            "index_statistics": idx_stats,
            "evi_numerical_diagnostics": idx_diagnostics["EVI"],
            "seasonal_composite_geotiff": str(window_tif_path),
            "seasonal_composite_sha256": compute_sha256(window_tif_path),
        }

        return {
            "bands": composited_bands,
            "indices": window_indices,
            "quality_summary": quality_summary,
            "raster_path": window_tif_path,
        }

    @staticmethod
    def _read_and_reproject_band_with_info(
        src_path: Path,
        dst_crs: str,
        dst_transform: Affine,
        dst_width: int,
        dst_height: int,
        is_categorical: bool = False,
    ) -> Tuple[np.ndarray, List[float]]:
        """Read a single-band GeoTIFF and reproject/resample onto the destination grid, returning source resolution."""
        from rasterio.warp import reproject

        with rasterio.open(src_path) as src:
            src_res = [round(float(src.res[0]), 2), round(float(src.res[1]), 2)]
            same_grid = (
                str(src.crs) == str(dst_crs)
                and src.width == dst_width
                and src.height == dst_height
                and np.allclose(tuple(src.transform)[:6], tuple(dst_transform)[:6], atol=1e-4)
            )
            if same_grid:
                arr = src.read(1)
                return arr.astype(np.int32 if is_categorical else np.float32), src_res

            dst_dtype = np.int32 if is_categorical else np.float32
            dst_nodata = 0 if is_categorical else NODATA_FLOAT
            dst_arr = np.full((dst_height, dst_width), dst_nodata, dtype=dst_dtype)
            reproject(
                source=rasterio.band(src, 1),
                destination=dst_arr,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=src.nodata if src.nodata is not None else 0,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                dst_nodata=dst_nodata,
                resampling=Resampling.nearest if is_categorical else Resampling.bilinear,
            )
            return dst_arr, src_res

    @classmethod
    def _read_and_reproject_band(
        cls,
        src_path: Path,
        dst_crs: str,
        dst_transform: Affine,
        dst_width: int,
        dst_height: int,
        is_categorical: bool = False,
    ) -> np.ndarray:
        arr, _ = cls._read_and_reproject_band_with_info(
            src_path=src_path,
            dst_crs=dst_crs,
            dst_transform=dst_transform,
            dst_width=dst_width,
            dst_height=dst_height,
            is_categorical=is_categorical,
        )
        return arr
