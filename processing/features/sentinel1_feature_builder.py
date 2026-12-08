"""Sentinel-1 SAR feature builder (VV, VH, VV/VH linear ratio, VV-VH dB)."""
from __future__ import annotations

from typing import Dict
import numpy as np

NODATA_FLOAT = -9999.0


def linear_to_db(linear: np.ndarray, nodata: float = NODATA_FLOAT) -> np.ndarray:
    """Convert linear backscatter power (>0) to dB, preserving NoData."""
    out = np.full(linear.shape, nodata, dtype=np.float32)
    valid = (linear != nodata) & np.isfinite(linear) & (linear > 0.0)
    out[valid] = (10.0 * np.log10(linear[valid])).astype(np.float32)
    return out


def compute_sar_features(
    vv_db: np.ndarray,
    vh_db: np.ndarray,
    nodata: float = NODATA_FLOAT,
) -> Dict[str, np.ndarray]:
    """Compute VV_dB, VH_dB, VV_VH_RATIO_LINEAR, and VV_MINUS_VH_DB."""
    valid = (vv_db != nodata) & (vh_db != nodata) & np.isfinite(vv_db) & np.isfinite(vh_db)
    vv_minus_vh = np.full(vv_db.shape, nodata, dtype=np.float32)
    vv_minus_vh[valid] = (vv_db[valid] - vh_db[valid]).astype(np.float32)

    vv_lin = np.power(10.0, vv_db[valid] / 10.0)
    vh_lin = np.power(10.0, vh_db[valid] / 10.0)
    ratio = np.full(vv_db.shape, nodata, dtype=np.float32)
    ratio_valid = np.where(vh_lin > 1e-9, vv_lin / vh_lin, nodata)
    ratio[valid] = ratio_valid.astype(np.float32)

    return {
        "VV_DB": vv_db.astype(np.float32),
        "VH_DB": vh_db.astype(np.float32),
        "VV_VH_RATIO_LINEAR": ratio,
        "VV_MINUS_VH_DB": vv_minus_vh,
    }
