"""M04 Sentinel-1 SAR Auxiliary Feature Extraction & Sentinel-2 Alignment Module.

Software-readiness module for AP Cotton Remote Sensing.
- Keeps optical (S2) and SAR (S1_*) features strictly distinguishable.
- Missing SAR observations are recorded explicitly as NaN + S1_{W}_missing=1.0 (never 0.0).
- SAR-only observations are auxiliary-only and cannot create verified cotton labels.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

WINDOWS = ("W1", "W2", "W3", "W4")
S1_NAME_RE = re.compile(
    r"^(S1[AB])_(IW)_(GRDH)_(1S[A-Z]{2})_(\d{8}T\d{6})_(\d{8}T\d{6})_([0-9A-F]+)_?(?:[0-9A-F]+)?_(vv|vh)\.tif$",
    re.IGNORECASE,
)


def parse_s1_granule_metadata(filename: str) -> dict[str, Any]:
    """Parse Sentinel-1 GRD granule metadata from filename without fabricating missing fields."""
    m = S1_NAME_RE.match(Path(filename).name)
    if not m:
        return {"valid_granule_name": False, "filename": Path(filename).name}
    sat, mode, prod, proc_lvl, start_ts, stop_ts, orbit, pol = m.groups()
    acq_dt = datetime.strptime(start_ts, "%Y%m%dT%H%M%S")
    return {
        "valid_granule_name": True,
        "satellite": sat.upper(),
        "sensor_mode": mode.upper(),
        "product_type": prod.upper(),
        "processing_level": proc_lvl.upper(),
        "acquisition_start_utc": acq_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "acquisition_date": acq_dt.strftime("%Y-%m-%d"),
        "stop_utc": stop_ts,
        "abs_orbit": orbit,
        "polarization": pol.upper(),
        "processing_version": "M04_SAR_AUX_V1",
    }


def inspect_sar_raster(raster_path: Path) -> dict[str, Any]:
    """Inspect a Sentinel-1 GeoTIFF and report verified vs unexecuted preprocessing steps."""
    meta = parse_s1_granule_metadata(raster_path.name)
    with rasterio.open(raster_path) as src:
        arr = src.read(1)
        dtype = src.dtypes[0]
        nodata = src.nodata
        if nodata is not None:
            valid_mask = (arr != nodata) & np.isfinite(arr)
        elif dtype == "uint16":
            valid_mask = arr > 0
        else:
            valid_mask = np.isfinite(arr)
        valid_frac = float(valid_mask.mean())
        valid_vals = arr[valid_mask]
        min_v = float(valid_vals.min()) if valid_vals.size > 0 else float("nan")
        max_v = float(valid_vals.max()) if valid_vals.size > 0 else float("nan")
        std_v = float(valid_vals.std()) if valid_vals.size > 0 else float("nan")
        is_float_db = dtype.startswith("float")
        return {
            "path": str(raster_path),
            "metadata": meta,
            "crs": str(src.crs),
            "shape": [src.height, src.width],
            "resolution_m": [float(src.res[0]), float(src.res[1])],
            "dtype": dtype,
            "nodata": nodata,
            "valid_pixel_fraction": round(valid_frac, 6),
            "min_valid": min_v,
            "max_valid": max_v,
            "std_valid": round(std_v, 6) if np.isfinite(std_v) else float("nan"),
            "is_constant_or_degenerate": bool(valid_vals.size == 0 or min_v == max_v),
            "units": "dB_or_linear_float" if is_float_db else "GRD_UINT16_DN_UNCALIBRATED",
            "preprocessing_verified": {
                "grd_input_compatible": meta.get("product_type") == "GRDH",
                "crs_epsg6933_aligned": str(src.crs) == "EPSG:6933",
                "pixel_grid_10m": (abs(src.res[0] - 10.0) < 1e-6 and abs(src.res[1] - 10.0) < 1e-6),
                "radiometric_calibration_verified": is_float_db,
                "thermal_noise_removal_verified": False,
                "speckle_filtering_verified": False,
                "terrain_correction_verified": False,
            },
        }


def check_s1_s2_alignment(
    s1_path: Path,
    s2_path: Path,
    s1_date: str | None = None,
    s2_date: str | None = None,
    max_temporal_gap_days: int = 15,
) -> dict[str, Any]:
    """Verify spatial CRS, pixel-grid compatibility, and temporal matching between S1 and S2."""
    with rasterio.open(s1_path) as s1, rasterio.open(s2_path) as s2:
        crs_match = str(s1.crs) == str(s2.crs) == "EPSG:6933"
        shape_match = (s1.height == s2.height) and (s1.width == s2.width)
        transform_match = tuple(round(x, 4) for x in s1.transform[:6]) == tuple(round(x, 4) for x in s2.transform[:6])
        res_match = (abs(s1.res[0] - s2.res[0]) < 1e-6) and (abs(s1.res[1] - s2.res[1]) < 1e-6)

    temporal_gap_days = None
    temporal_match = None
    if s1_date and s2_date:
        d1 = datetime.strptime(s1_date, "%Y-%m-%d")
        d2 = datetime.strptime(s2_date, "%Y-%m-%d")
        temporal_gap_days = abs((d1 - d2).days)
        temporal_match = temporal_gap_days <= max_temporal_gap_days

    return {
        "s1_path": str(s1_path),
        "s2_path": str(s2_path),
        "crs_match_epsg6933": crs_match,
        "shape_match": shape_match,
        "resolution_match": res_match,
        "transform_exact_match": transform_match,
        "spatial_aligned": bool(crs_match and shape_match and res_match and transform_match),
        "s1_date": s1_date,
        "s2_date": s2_date,
        "temporal_gap_days": temporal_gap_days,
        "max_temporal_gap_days": max_temporal_gap_days,
        "temporal_match": temporal_match,
    }


def extract_field_s1_features(window_sar_obs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Extract per-window SAR features (VV, VH, VV/VH ratio, VV-VH, valid_frac, temporal deltas).

    Missing SAR observations are ALWAYS encoded as NaN + S1_{W}_missing=1.0, never 0.0.
    """
    feats: dict[str, Any] = {}
    eps = 1e-6
    for w in WINDOWS:
        obs = window_sar_obs.get(w, {})
        vv = obs.get("VV")
        vh = obs.get("VH")
        vfrac = obs.get("valid_frac")
        missing = (
            vv is None
            or vh is None
            or not np.isfinite(vv)
            or not np.isfinite(vh)
            or (vfrac is not None and float(vfrac) <= 0.0)
        )
        feats[f"S1_{w}_missing"] = 1.0 if missing else 0.0
        if missing:
            feats[f"S1_{w}_VV"] = float("nan")
            feats[f"S1_{w}_VH"] = float("nan")
            feats[f"S1_{w}_VV_VH_RATIO"] = float("nan")
            feats[f"S1_{w}_VV_MINUS_VH"] = float("nan")
            feats[f"S1_{w}_valid_frac"] = 0.0 if vfrac is None else float(vfrac)
            continue
        vv_f, vh_f = float(vv), float(vh)
        feats[f"S1_{w}_VV"] = round(vv_f, 6)
        feats[f"S1_{w}_VH"] = round(vh_f, 6)
        feats[f"S1_{w}_VV_VH_RATIO"] = round(vv_f / (vh_f + eps), 6) if abs(vh_f) > eps else float("nan")
        feats[f"S1_{w}_VV_MINUS_VH"] = round(vv_f - vh_f, 6)
        feats[f"S1_{w}_valid_frac"] = round(float(vfrac) if vfrac is not None else 1.0, 6)

    # Temporal backscatter changes only when both consecutive genuine windows are present
    for prev_w, curr_w in (("W1", "W2"), ("W2", "W3"), ("W3", "W4")):
        for pol in ("VV", "VH"):
            a = feats[f"S1_{prev_w}_{pol}"]
            b = feats[f"S1_{curr_w}_{pol}"]
            key = f"S1_DELTA_{curr_w}_{prev_w}_{pol}"
            feats[key] = round(b - a, 6) if (np.isfinite(a) and np.isfinite(b)) else float("nan")

    return feats


def merge_s2_and_s1_features(s2_features: dict[str, float], s1_features: dict[str, Any]) -> dict[str, Any]:
    """Combine 48-feature S2 dictionary with S1_* auxiliary features without key collisions."""
    overlap = set(s2_features.keys()) & set(s1_features.keys())
    if overlap:
        raise ValueError(f"Optical/SAR feature namespace collision: {sorted(overlap)}")
    merged = dict(s2_features)
    merged.update(s1_features)
    merged["sar_auxiliary_only"] = True
    merged["sar_can_create_verified_cotton_label"] = False
    return merged


def apply_lee_speckle_filter(arr: np.ndarray, window_size: int = 3) -> np.ndarray:
    """Apply documented Lee adaptive speckle filter to a 2D SAR array while preserving NaN."""
    from scipy.ndimage import uniform_filter

    if window_size < 3 or window_size % 2 == 0:
        raise ValueError("window_size must be an odd integer >= 3")
    data = arr.astype(np.float64)
    nan_mask = ~np.isfinite(data)
    filled = np.where(nan_mask, 0.0, data)
    mean = uniform_filter(filled, size=window_size)
    sqr_mean = uniform_filter(filled * filled, size=window_size)
    var = np.maximum(sqr_mean - mean * mean, 0.0)
    overall_var = float(np.nanvar(data)) if np.any(~nan_mask) else 0.0
    weights = var / np.maximum(var + overall_var, 1e-12)
    filtered = mean + weights * (filled - mean)
    filtered[nan_mask] = np.nan
    return filtered.astype(np.float32)


def align_raster_to_reference_in_memory(src_path: Path, ref_path: Path) -> dict[str, Any]:
    """Reproject and align a source raster to a reference raster's CRS/transform/shape in memory."""
    from rasterio.warp import Resampling, reproject

    with rasterio.open(ref_path) as ref, rasterio.open(src_path) as src:
        dst = np.full((ref.height, ref.width), np.nan, dtype=np.float32)
        reproject(
            source=rasterio.band(src, 1),
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=ref.transform,
            dst_crs=ref.crs,
            resampling=Resampling.bilinear,
            dst_nodata=np.nan,
        )
        valid_frac = float(np.isfinite(dst).mean())
        return {
            "aligned_crs": str(ref.crs),
            "aligned_shape": [ref.height, ref.width],
            "aligned_res": [float(ref.res[0]), float(ref.res[1])],
            "valid_fraction": round(valid_frac, 6),
        }


def export_sar_qc_and_features(
    cell_id: str,
    features: dict[str, Any],
    qc_summary: dict[str, Any],
    out_dir: Path,
) -> dict[str, str]:
    """Export SAR features and QC provenance report to JSON and CSV."""
    import csv
    import json
    import math

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{cell_id}_sar_features_qc.json"
    csv_path = out_dir / f"{cell_id}_sar_features.csv"
    clean_feats = {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in features.items()}
    json_path.write_text(
        json.dumps({"cell_id": cell_id, "qc": qc_summary, "features": clean_feats}, indent=2),
        encoding="utf-8",
    )
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["feature", "value"])
        for k, v in clean_feats.items():
            w.writerow([k, "" if v is None else v])
    return {"json": str(json_path), "csv": str(csv_path)}


def validate_sar_raster_integrity(raster_path: Path) -> dict[str, Any]:
    """Validate readability, granule metadata, EPSG:6933 CRS, 10m resolution, and degeneracy of a SAR GeoTIFF."""
    p = Path(raster_path)
    if not p.exists():
        return {"valid_file": False, "reason": "File not found"}
    try:
        info = inspect_sar_raster(p)
        ok = (
            info["metadata"].get("valid_granule_name") is True
            and info["crs"] == "EPSG:6933"
            and info["preprocessing_verified"]["pixel_grid_10m"] is True
        )
        return {
            "valid_file": ok,
            "polarization": info["metadata"].get("polarization"),
            "crs": info["crs"],
            "is_constant_or_degenerate": info["is_constant_or_degenerate"],
            "units": info["units"],
        }
    except Exception as exc:
        return {"valid_file": False, "reason": f"Unreadable SAR raster: {exc}"}
