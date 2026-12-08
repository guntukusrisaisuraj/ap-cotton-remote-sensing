"""Sentinel-1 SAR quality control checks."""
from __future__ import annotations

from typing import List, Sequence
import numpy as np


class Sentinel1QCError(ValueError):
    """Raised when Sentinel-1 SAR inputs fail quality control."""


def validate_polarizations(band_names: Sequence[str], required=("VV", "VH")) -> None:
    missing = [b for b in required if b not in band_names]
    if missing:
        raise Sentinel1QCError(f"Missing required polarizations: {missing}")


def validate_non_empty_raster(arr: np.ndarray, nodata: float = -9999.0) -> None:
    if arr.size == 0 or np.all(arr == nodata):
        raise Sentinel1QCError("Raster is empty or all-NoData")


def detect_duplicate_acquisitions(scene_ids: List[str]) -> List[str]:
    seen = set()
    dups = []
    for sid in scene_ids:
        if sid in seen:
            dups.append(sid)
        seen.add(sid)
    return dups
