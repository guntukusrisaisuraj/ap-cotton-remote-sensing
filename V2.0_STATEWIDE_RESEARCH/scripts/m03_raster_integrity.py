"""M03 Sentinel-2 Raster Integrity, CRS, Band, NoData & Valid-Pixel Validator."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import rasterio


def validate_s2_raster_integrity(raster_path: Path, min_valid_pct: float = 80.0) -> dict[str, Any]:
    """Validate a 6-band EPSG:6933 uint16 Sentinel-2 GeoTIFF against M03 QA rules."""
    p = Path(raster_path)
    if not p.exists():
        return {"valid": False, "reason": "File not found"}
    try:
        with rasterio.open(p) as src:
            crs_ok = str(src.crs) == "EPSG:6933"
            bands_ok = src.count == 6
            dtype_ok = src.dtypes[0] == "uint16"
            nodata_ok = src.nodata == 65535
            arr = src.read()
            valid_px = np.all(arr != 65535, axis=0)
            valid_pct = round(float(valid_px.mean() * 100.0), 4)
            cov_ok = valid_pct >= min_valid_pct
            reasons = []
            if not crs_ok:
                reasons.append(f"CRS mismatch: {src.crs}")
            if not bands_ok:
                reasons.append(f"Band count mismatch: {src.count}")
            if not dtype_ok:
                reasons.append(f"Dtype mismatch: {src.dtypes[0]}")
            if not nodata_ok:
                reasons.append(f"NoData mismatch: {src.nodata}")
            if not cov_ok:
                reasons.append(f"Valid pixels {valid_pct}% < {min_valid_pct}%")
            sha256 = hashlib.sha256(p.read_bytes()).hexdigest()
            return {
                "valid": len(reasons) == 0,
                "crs": str(src.crs),
                "bands": src.count,
                "dtype": src.dtypes[0],
                "nodata": src.nodata,
                "valid_pct": valid_pct,
                "sha256": sha256,
                "reasons": reasons,
            }
    except Exception as exc:
        return {"valid": False, "reason": f"Corrupt or unreadable raster: {exc}"}
