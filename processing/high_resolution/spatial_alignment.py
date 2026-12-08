"""Spatial alignment for high-resolution satellite imagery (preserving native resolution)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import numpy as np
import rasterio
from rasterio.warp import Resampling, calculate_default_transform, reproject


def align_high_res_to_aoi_crs(
    src_path: Path,
    dst_path: Path,
    target_crs: str = "EPSG:6933",
    resampling: Resampling = Resampling.bilinear,
) -> Dict[str, Any]:
    """Reproject high-resolution imagery to target_crs while preserving native resolution."""
    with rasterio.open(src_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs, target_crs, src.width, src.height, *src.bounds
        )
        profile = src.profile.copy()
        profile.update(
            crs=target_crs,
            transform=transform,
            width=width,
            height=height,
            compress="lzw",
        )
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(dst_path, "w", **profile) as dst:
            for i in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, i),
                    destination=rasterio.band(dst, i),
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=transform,
                    dst_crs=target_crs,
                    resampling=resampling,
                )
        with rasterio.open(dst_path) as check:
            arr = check.read(1)
            nodata = check.nodata
            valid_px = int(np.count_nonzero(arr != nodata)) if nodata is not None else int(arr.size)
            valid_pct = round(100.0 * valid_px / arr.size, 2) if arr.size > 0 else 0.0

    return {
        "src_path": str(src_path),
        "dst_path": str(dst_path),
        "target_crs": target_crs,
        "resampling": resampling.name,
        "width": width,
        "height": height,
        "valid_pixel_percentage": valid_pct,
    }
