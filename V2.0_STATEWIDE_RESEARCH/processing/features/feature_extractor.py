"""Remote sensing feature engineering for AP Cotton V2.0.

Calculates:
- Optical indices: NDVI, EVI, NDWI, SAVI, NDRE, Red-Edge ratios.
- SAR features: VV, VH backscatter, VV/VH ratio, cross-polarization ratio.
- Temporal statistics: mean, median, min, max, std across multi-date composites.
- Zero-division and NoData protection throughout.
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import rasterio

NODATA_VALUE = -9999.0


def safe_normalized_difference(b1: np.ndarray, b2: np.ndarray, nodata: float = NODATA_VALUE) -> np.ndarray:
    """Compute (b1 - b2) / (b1 + b2) with robust division-by-zero and NoData handling."""
    valid_mask = (b1 != nodata) & (b2 != nodata) & ~np.isnan(b1) & ~np.isnan(b2)
    denom = b1 + b2
    valid_mask = valid_mask & (np.abs(denom) > 1e-6)

    result = np.full(b1.shape, nodata, dtype=np.float32)
    np.divide(b1 - b2, denom, out=result, where=valid_mask)
    return result


def calculate_ndvi(nir: np.ndarray, red: np.ndarray, nodata: float = NODATA_VALUE) -> np.ndarray:
    """Normalized Difference Vegetation Index: (NIR - Red) / (NIR + Red)."""
    return safe_normalized_difference(nir, red, nodata)


def calculate_ndwi(green: np.ndarray, nir: np.ndarray, nodata: float = NODATA_VALUE) -> np.ndarray:
    """Normalized Difference Water Index: (Green - NIR) / (Green + NIR)."""
    return safe_normalized_difference(green, nir, nodata)


def calculate_ndre(nir: np.ndarray, red_edge: np.ndarray, nodata: float = NODATA_VALUE) -> np.ndarray:
    """Normalized Difference Red Edge Index: (NIR - RE) / (NIR + RE)."""
    return safe_normalized_difference(nir, red_edge, nodata)


def calculate_evi(nir: np.ndarray, red: np.ndarray, blue: np.ndarray, nodata: float = NODATA_VALUE) -> np.ndarray:
    """Enhanced Vegetation Index: 2.5 * ((NIR - Red) / (NIR + 6 * Red - 7.5 * Blue + 1.0))."""
    valid_mask = (
        (nir != nodata) & (red != nodata) & (blue != nodata) &
        ~np.isnan(nir) & ~np.isnan(red) & ~np.isnan(blue)
    )
    denom = nir + 6.0 * red - 7.5 * blue + 1.0
    valid_mask = valid_mask & (np.abs(denom) > 1e-6)

    result = np.full(nir.shape, nodata, dtype=np.float32)
    num = 2.5 * (nir - red)
    np.divide(num, denom, out=result, where=valid_mask)
    # Clip physically realistic EVI to [-1.0, 1.5]
    valid_evi = valid_mask & (result >= -1.0) & (result <= 1.5)
    result[~valid_evi & valid_mask] = nodata
    return result


def calculate_savi(nir: np.ndarray, red: np.ndarray, l_factor: float = 0.5, nodata: float = NODATA_VALUE) -> np.ndarray:
    """Soil-Adjusted Vegetation Index: ((NIR - Red) / (NIR + Red + L)) * (1 + L)."""
    valid_mask = (nir != nodata) & (red != nodata) & ~np.isnan(nir) & ~np.isnan(red)
    denom = nir + red + l_factor
    valid_mask = valid_mask & (np.abs(denom) > 1e-6)

    result = np.full(nir.shape, nodata, dtype=np.float32)
    num = (nir - red) * (1.0 + l_factor)
    np.divide(num, denom, out=result, where=valid_mask)
    return result


def calculate_sar_ratio(vv_db: np.ndarray, vh_db: np.ndarray, nodata: float = NODATA_VALUE) -> np.ndarray:
    """Compute SAR polarization difference in dB: VV(dB) - VH(dB) (equivalent to VV/VH linear power ratio)."""
    valid_mask = (vv_db != nodata) & (vh_db != nodata) & ~np.isnan(vv_db) & ~np.isnan(vh_db)
    result = np.full(vv_db.shape, nodata, dtype=np.float32)
    np.subtract(vv_db, vh_db, out=result, where=valid_mask)
    return result


def extract_feature_stack(
    optical_10m: np.ndarray,  # [B2, B3, B4, B8]
    optical_20m_resampled: np.ndarray,  # [B5, B6, B7, B8A, B11, B12] resampled to 10m
    sar_data: Optional[np.ndarray] = None,  # [VV, VH]
    nodata: float = NODATA_VALUE,
) -> Tuple[np.ndarray, List[str]]:
    """Generate a combined, multi-sensor feature stack for model training and inference."""
    b2_blue = optical_10m[0]
    b3_green = optical_10m[1]
    b4_red = optical_10m[2]
    b8_nir = optical_10m[3]

    b5_re1 = optical_20m_resampled[0]
    b6_re2 = optical_20m_resampled[1]
    b7_re3 = optical_20m_resampled[2]
    b8a_re4 = optical_20m_resampled[3]
    b11_swir1 = optical_20m_resampled[4]
    b12_swir2 = optical_20m_resampled[5]

    ndvi = calculate_ndvi(b8_nir, b4_red, nodata)
    evi = calculate_evi(b8_nir, b4_red, b2_blue, nodata)
    ndwi = calculate_ndwi(b3_green, b8_nir, nodata)
    savi = calculate_savi(b8_nir, b4_red, l_factor=0.5, nodata=nodata)
    ndre = calculate_ndre(b8_nir, b5_re1, nodata)

    features = [
        b2_blue, b3_green, b4_red, b8_nir,
        b5_re1, b6_re2, b7_re3, b8a_re4, b11_swir1, b12_swir2,
        ndvi, evi, ndwi, savi, ndre
    ]
    feature_names = [
        "B2_BLUE", "B3_GREEN", "B4_RED", "B8_NIR",
        "B5_RE1", "B6_RE2", "B7_RE3", "B8A_RE4", "B11_SWIR1", "B12_SWIR2",
        "NDVI", "EVI", "NDWI", "SAVI", "NDRE"
    ]

    if sar_data is not None:
        vv = sar_data[0]
        vh = sar_data[1]
        sar_ratio = calculate_sar_ratio(vv, vh, nodata)
        features.extend([vv, vh, sar_ratio])
        feature_names.extend(["SAR_VV", "SAR_VH", "SAR_VV_MINUS_VH_DB"])

    stack = np.stack(features, axis=0)
    return stack, feature_names
