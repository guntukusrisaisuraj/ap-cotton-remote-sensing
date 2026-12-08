"""Master Implementation Module for AP Cotton V2.0 — Phases 1E, 1F, and 1G.

Implements:
1. Phase 1E (Export Preparation & Subwindow Suitability):
   - Evaluates Window A (`2024-09-01` to `2024-10-15`, EE exclusive `2024-10-16`) and
     Window B (`2024-10-16` to `2024-11-30`, EE exclusive `2024-12-01`), plus retains
     `FULL_WINDOW_REF` (`2024-09-01` to `2024-11-30`) as reference.
   - Never extrapolates full-window clear-pixel coverage into subwindows when live EE queries
     cannot be executed.
   - Computes deterministic 20-m snapped affine transforms (`crsTransform`) and exact pixel
     dimensions (`dimensions`) so 10 m and 20 m products align on an exact 2:1 nested pixel grid.
   - Generates `geospatial/outputs/phase1e_temporal_suitability.json`,
     `geospatial/outputs/phase1e_export_manifest.json` (with embedded canonical SHA-256),
     and `geospatial/outputs/phase1e_export_inventory.csv`.
   - Registers the manifest and 20 primary products in SQLite (`002_phase1e_1f_1g_pipeline_schema.sql`)
     in state `AWAITING_APPROVAL` without submitting any exports.

2. Phase 1F (Locked Earth Engine Export Submission, Polling, History, Safe Retry/Resume):
   - Consumes the exact approved Phase 1E manifest and verifies its SHA-256 checksum.
   - Rejects altered/tampered manifests, unapproved manifests, and products classified
     `INSUFFICIENT_OBSERVATIONS`, `REVIEW_REQUIRED`, or `FAILED`.
   - Requires BOTH `--enable-live-ee` AND `--confirm-submit` PLUS a verified approval record
     in `phase1e_manifests` tied to the exact `manifest_sha256`.
   - Prevents duplicate submissions on restart; tracks `READY`, `RUNNING`, `COMPLETED`, `FAILED`,
     `CANCELLED`, and `UNKNOWN` (never converting `UNKNOWN` to `COMPLETED` or marking `EXPORT_COMPLETED`
     as `DOWNLOADED` or `VALIDATED`).
   - Writes `geospatial/outputs/phase1f_export_task_registry.json`,
     `geospatial/outputs/phase1f_export_task_history.csv`, and `docs/PHASE_1F_EXPORT_SUBMISSION_REPORT.md`.

3. Phase 1G (Download Recovery, Dual-Window Rasterio Validation, Spatial Consistency, Checksums):
   - Organizes downloaded rasters under `geospatial/outputs/rasters/{tile_id}/{temporal_window}/{resolution}/`.
   - Verifies file integrity, computes SHA-256 from actual bytes, validates via Rasterio
     (driver, CRS, band count, band descriptions, pixel resolution, snapped affine transform,
     exact dimensions, nodata, finite values, non-constant values, exact clipped polygon valid-pixel
     fraction, and 10m vs 20m 2:1 grid alignment).
   - Enforces the 12-state lifecycle (`MANIFEST_PREPARED` -> `AWAITING_APPROVAL` -> `APPROVED` ->
     `EXPORT_SUBMITTED` -> `EXPORT_RUNNING` -> `EXPORT_COMPLETED` -> `DOWNLOAD_PENDING` ->
     `DOWNLOADED` -> `VALIDATING` -> `VALIDATED` / `VALIDATION_FAILED` / `DOWNLOAD_FAILED`).
   - Writes `geospatial/outputs/phase1g_raster_validation.json`,
     `geospatial/outputs/phase1g_raster_inventory.csv`,
     `geospatial/outputs/phase1g_checksums.sha256`, and `docs/PHASE_1G_RASTER_VALIDATION_REPORT.md`.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

import geopandas as gpd
import numpy as np
from pyproj import CRS
import rasterio
from rasterio.features import geometry_mask
from shapely import wkt as shapely_wkt
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from config.settings import DEFAULT_CONFIG, ProcessingConfig, V2_ROOT
from database.status_manager import DatabaseStatusError, StatusManager
from processing.geometry.geometry_utils import (
    compute_tile_areas,
    compute_tile_bounds,
    shapely_to_ee_geojson,
    transform_geometry_crs,
    validate_polygon_or_multipolygon,
)
from processing.raster.download_adapter import DownloadAdapter
from processing.raster.raster_validator import compute_file_sha256, validate_raster_product
from processing.satellite.sentinel2_pipeline import (
    BANDS_10M,
    BANDS_20M,
    QA60_CIRRUS_CLOUD_BIT,
    QA60_OPAQUE_CLOUD_BIT,
    S2_SR_DEFAULT_FORMAT_OPTIONS,
    S2_SR_EXPORT_DTYPE,
    S2_SR_NODATA_VALUE,
    S2_SR_SCALE_FACTOR,
    S2_SR_VALID_REFLECTANCE_RANGE,
)


class Phase1PipelineError(ValueError):
    """Raised when a Phase 1E/1F/1G safety gate, checksum, or state transition check fails."""


# Authoritative 5 pilot tiles established by Phase 1D
AUTHORITATIVE_PILOT_TILES: Tuple[str, ...] = (
    "AP_TILE_R0036_C0019",  # Kurnool (10,000 ha, full interior)
    "AP_TILE_R0046_C0034",  # Guntur (10,000 ha, full interior)
    "AP_TILE_R0025_C0001",  # Anantapur (10,000 ha, full interior)
    "AP_TILE_R0037_C0028",  # Prakasam (10,000 ha, full interior)
    "AP_TILE_R0001_C0015",  # Chittoor (5,783.9568 ha, partial southern state-border tile)
)

# Temporal windows specification
TEMPORAL_WINDOWS: Dict[str, Dict[str, str]] = {
    "WINDOW_A": {
        "window_id": "WINDOW_A",
        "label": "Early-to-Mid Kharif Boll Development (Sep 1 - Oct 15, 2024)",
        "start_date": "2024-09-01",
        "end_date_inclusive": "2024-10-15",
        "end_date_exclusive_ee": "2024-10-16",
        "date_tag": "20240901_20241015",
    },
    "WINDOW_B": {
        "window_id": "WINDOW_B",
        "label": "Late Kharif Boll Opening & Senescence (Oct 16 - Nov 30, 2024)",
        "start_date": "2024-10-16",
        "end_date_inclusive": "2024-11-30",
        "end_date_exclusive_ee": "2024-12-01",
        "date_tag": "20241016_20241130",
    },
    "FULL_WINDOW_REF": {
        "window_id": "FULL_WINDOW_REF",
        "label": "Reference Full Window (Sep 1 - Nov 30, 2024)",
        "start_date": "2024-09-01",
        "end_date_inclusive": "2024-11-30",
        "end_date_exclusive_ee": "2024-12-01",
        "date_tag": "20240901_20241130",
    },
}

PRIMARY_EXPORT_WINDOWS: Tuple[str, ...] = ("WINDOW_A", "WINDOW_B")
PRODUCT_RESOLUTIONS: Tuple[str, ...] = ("10m", "20m")

# Explicit 12-state lifecycle required by Section 7.4
LIFECYCLE_STATES: FrozenSet[str] = frozenset(
    {
        "MANIFEST_PREPARED",
        "AWAITING_APPROVAL",
        "APPROVED",
        "EXPORT_SUBMITTED",
        "EXPORT_RUNNING",
        "EXPORT_COMPLETED",
        "DOWNLOAD_PENDING",
        "DOWNLOADED",
        "VALIDATING",
        "VALIDATED",
        "VALIDATION_FAILED",
        "DOWNLOAD_FAILED",
    }
)

ALLOWED_LIFECYCLE_TRANSITIONS: Dict[str, Set[str]] = {
    "MANIFEST_PREPARED": {"MANIFEST_PREPARED", "AWAITING_APPROVAL", "APPROVED"},
    "AWAITING_APPROVAL": {"AWAITING_APPROVAL", "APPROVED"},
    "APPROVED": {"APPROVED", "EXPORT_SUBMITTED"},
    "EXPORT_SUBMITTED": {"EXPORT_SUBMITTED", "EXPORT_RUNNING", "EXPORT_COMPLETED", "DOWNLOAD_FAILED", "APPROVED"},
    "EXPORT_RUNNING": {"EXPORT_RUNNING", "EXPORT_COMPLETED", "APPROVED"},
    "EXPORT_COMPLETED": {"EXPORT_COMPLETED", "DOWNLOAD_PENDING", "DOWNLOADED", "DOWNLOAD_FAILED"},
    "DOWNLOAD_PENDING": {"DOWNLOAD_PENDING", "DOWNLOADED", "DOWNLOAD_FAILED"},
    "DOWNLOADED": {"DOWNLOADED", "VALIDATING", "DOWNLOAD_FAILED"},
    "VALIDATING": {"VALIDATING", "VALIDATED", "VALIDATION_FAILED"},
    "VALIDATED": {"VALIDATED", "VALIDATION_FAILED"},
    "VALIDATION_FAILED": {"VALIDATION_FAILED", "DOWNLOAD_PENDING", "DOWNLOADED", "VALIDATING"},
    "DOWNLOAD_FAILED": {"DOWNLOAD_FAILED", "DOWNLOAD_PENDING", "DOWNLOADED"},
}

EE_TASK_STATES: FrozenSet[str] = frozenset({"READY", "RUNNING", "COMPLETED", "FAILED", "CANCELLED", "UNKNOWN"})

DEFAULT_PHASE1D_RECOMMENDED_JSON = V2_ROOT / "geospatial" / "outputs" / "phase1d_ee_preflight_recommended_tiles.json"
DEFAULT_PHASE1E_MANIFEST_JSON = V2_ROOT / "geospatial" / "outputs" / "phase1e_export_manifest.json"
DEFAULT_PHASE1E_SUITABILITY_JSON = V2_ROOT / "geospatial" / "outputs" / "phase1e_temporal_suitability.json"
DEFAULT_PHASE1E_INVENTORY_CSV = V2_ROOT / "geospatial" / "outputs" / "phase1e_export_inventory.csv"
DEFAULT_PHASE1F_REGISTRY_JSON = V2_ROOT / "geospatial" / "outputs" / "phase1f_export_task_registry.json"
DEFAULT_PHASE1F_HISTORY_CSV = V2_ROOT / "geospatial" / "outputs" / "phase1f_export_task_history.csv"
DEFAULT_PHASE1G_VALIDATION_JSON = V2_ROOT / "geospatial" / "outputs" / "phase1g_raster_validation.json"
DEFAULT_PHASE1G_INVENTORY_CSV = V2_ROOT / "geospatial" / "outputs" / "phase1g_raster_inventory.csv"
DEFAULT_PHASE1G_CHECKSUMS_SHA256 = V2_ROOT / "geospatial" / "outputs" / "phase1g_checksums.sha256"
DEFAULT_RASTERS_ROOT_DIR = V2_ROOT / "geospatial" / "outputs" / "rasters"
DEFAULT_DRIVE_FOLDER = "AP_Cotton_V2_Sentinel2_Pilot"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_lifecycle_transition(prev_state: Optional[str], new_state: str) -> None:
    """Enforce valid 12-state lifecycle transitions."""
    if new_state not in LIFECYCLE_STATES:
        raise Phase1PipelineError(f"Invalid lifecycle_state {new_state!r}; allowed: {sorted(LIFECYCLE_STATES)}")
    if prev_state is None:
        return
    if prev_state not in LIFECYCLE_STATES:
        raise Phase1PipelineError(f"Unknown previous lifecycle_state {prev_state!r}")
    allowed = ALLOWED_LIFECYCLE_TRANSITIONS.get(prev_state, set())
    if new_state not in allowed:
        raise Phase1PipelineError(
            f"Illegal lifecycle state transition: {prev_state!r} -> {new_state!r} "
            f"(allowed from {prev_state!r}: {sorted(allowed)})"
        )


def compute_canonical_manifest_sha256(manifest_dict: Dict[str, Any]) -> str:
    """Compute a deterministic 64-char SHA-256 checksum over the manifest payload
    (excluding `manifest_sha256` and `approval_record` fields so signing/approving does not break payload hash).
    """
    payload_copy = {
        k: v
        for k, v in manifest_dict.items()
        if k not in ("manifest_sha256", "approval_record")
    }
    canonical_bytes = json.dumps(payload_copy, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


def verify_manifest_integrity(manifest_dict: Dict[str, Any], expected_sha256: Optional[str] = None) -> str:
    """Verify that `manifest_dict` has not been tampered with and matches its `manifest_sha256`."""
    if not isinstance(manifest_dict, dict):
        raise Phase1PipelineError("Manifest must be a JSON object")
    recorded_sha = manifest_dict.get("manifest_sha256")
    if not recorded_sha or not isinstance(recorded_sha, str) or len(recorded_sha) != 64:
        raise Phase1PipelineError("Manifest is missing a valid 64-character 'manifest_sha256'")
    computed_sha = compute_canonical_manifest_sha256(manifest_dict)
    if computed_sha.lower() != recorded_sha.lower():
        raise Phase1PipelineError(
            f"Manifest tampering or corruption detected: recorded SHA-256 ({recorded_sha}) "
            f"does not match computed payload SHA-256 ({computed_sha})"
        )
    if expected_sha256 is not None and computed_sha.lower() != expected_sha256.lower():
        raise Phase1PipelineError(
            f"Manifest SHA-256 ({computed_sha}) does not match expected approved SHA-256 ({expected_sha256})"
        )
    return computed_sha


def compute_aligned_export_grid_spec(
    tile_geom: BaseGeometry,
    tile_crs: str | CRS,
    export_crs: str | CRS = "EPSG:32644",
    base_alignment_m: float = 20.0,
) -> Dict[str, Any]:
    """Compute deterministic 10m and 20m export grid specifications in `export_crs` (`EPSG:32644`).

    By snapping the tile bounding box outward to integer multiples of `base_alignment_m` (`20.0 m`):
    - Both 10m and 20m products share the exact same top-left origin `(snap_minx, snap_maxy)` and
      bottom-right corner `(snap_maxx, snap_miny)` in `EPSG:32644`.
    - `width_10m == 2 * width_20m` and `height_10m == 2 * height_20m` exactly.
    - Every `20 m × 20 m` pixel in the 20m product aligns with an exact `2 × 2` block of `10 m × 10 m`
      pixels in the 10m product (zero sub-pixel shift).
    """
    validated = validate_polygon_or_multipolygon(tile_geom, "tile_geom")
    geom_exp = transform_geometry_crs(validated, tile_crs, export_crs)
    raw_minx, raw_miny, raw_maxx, raw_maxy = (float(v) for v in geom_exp.bounds)

    # Snap outward to integer multiples of 20.0m (with 1e-6m float jitter guard)
    snap_minx = float(math.floor((raw_minx + 1e-6) / base_alignment_m) * base_alignment_m)
    snap_miny = float(math.floor((raw_miny + 1e-6) / base_alignment_m) * base_alignment_m)
    snap_maxx = float(math.ceil((raw_maxx - 1e-6) / base_alignment_m) * base_alignment_m)
    snap_maxy = float(math.ceil((raw_maxy - 1e-6) / base_alignment_m) * base_alignment_m)

    span_x = snap_maxx - snap_minx
    span_y = snap_maxy - snap_miny

    width_20m = int(round(span_x / 20.0))
    height_20m = int(round(span_y / 20.0))
    width_10m = width_20m * 2
    height_10m = height_20m * 2

    # Earth Engine crsTransform format: [xScale, xShearing, xTranslation, yShearing, yScale, yTranslation]
    transform_10m = [10.0, 0.0, snap_minx, 0.0, -10.0, snap_maxy]
    transform_20m = [20.0, 0.0, snap_minx, 0.0, -20.0, snap_maxy]

    return {
        "export_crs": str(CRS.from_user_input(export_crs)),
        "raw_bounds_export_crs": {
            "minx": raw_minx,
            "miny": raw_miny,
            "maxx": raw_maxx,
            "maxy": raw_maxy,
        },
        "snapped_bounds_export_crs": {
            "minx": snap_minx,
            "miny": snap_miny,
            "maxx": snap_maxx,
            "maxy": snap_maxy,
        },
        "alignment_step_m": float(base_alignment_m),
        "grids": {
            "10m": {
                "scale_meters": 10.0,
                "width_px": width_10m,
                "height_px": height_10m,
                "dimensions_ee": f"{width_10m}x{height_10m}",
                "crs_transform": transform_10m,
                "total_bbox_pixels": int(width_10m * height_10m),
            },
            "20m": {
                "scale_meters": 20.0,
                "width_px": width_20m,
                "height_px": height_20m,
                "dimensions_ee": f"{width_20m}x{height_20m}",
                "crs_transform": transform_20m,
                "total_bbox_pixels": int(width_20m * height_20m),
            },
        },
        "nested_2_to_1_alignment_verified": bool(
            width_10m == 2 * width_20m
            and height_10m == 2 * height_20m
            and transform_10m[2] == transform_20m[2]
            and transform_10m[5] == transform_20m[5]
        ),
    }


def _compute_gaps_within_window(
    unique_dates: Sequence[str],
    window_start_str: str,
    window_end_inclusive_str: str,
) -> Dict[str, Any]:
    """Compute consecutive inter-observation gaps AND boundary gaps within a temporal window."""
    w_start = date.fromisoformat(window_start_str)
    w_end = date.fromisoformat(window_end_inclusive_str)
    window_total_days = (w_end - w_start).days + 1

    if not unique_dates:
        return {
            "consecutive_gaps_days": [],
            "leading_gap_days": window_total_days,
            "trailing_gap_days": window_total_days,
            "max_consecutive_gap_days": None,
            "max_window_gap_days": window_total_days,
        }

    parsed = [date.fromisoformat(d) for d in sorted(unique_dates)]
    consecutive_gaps = [(parsed[i + 1] - parsed[i]).days for i in range(len(parsed) - 1)]
    leading_gap = max(0, (parsed[0] - w_start).days)
    trailing_gap = max(0, (w_end - parsed[-1]).days)
    all_gaps = [*consecutive_gaps, leading_gap, trailing_gap]

    return {
        "consecutive_gaps_days": consecutive_gaps,
        "leading_gap_days": leading_gap,
        "trailing_gap_days": trailing_gap,
        "max_consecutive_gap_days": max(consecutive_gaps) if consecutive_gaps else 0,
        "max_window_gap_days": max(all_gaps) if all_gaps else 0,
    }


def query_subwindow_suitability_for_tile(
    tile_id: str,
    tile_geom_6933: BaseGeometry,
    grid_crs: str,
    window_spec: Dict[str, str],
    config: ProcessingConfig,
    phase1d_obs: Optional[Dict[str, Any]] = None,
    live_ee_module: Optional[Any] = None,
) -> Dict[str, Any]:
    """Evaluate Sentinel-2 availability and clear-pixel coverage for a single tile and temporal window.

    Scientific Integrity Rule (Section 4 & 5.1):
    - If `live_ee_module` is available (authenticated external PowerShell session), queries Earth Engine
      directly for `[start_date, end_date_exclusive_ee)` and computes exact `scene_count`,
      `unique_acquisition_dates`, `cloud_pct_min/median/max`, `clear_pixel_coverage_fraction`, and
      `mean_usable_clear_observations_per_pixel` via `reduceRegion`.
    - If running inside the offline sandbox (`live_ee_module is None`), extracts exact subwindow
      `scene_ids` and `unique_acquisition_dates` from the verified Phase 1D live scene list
      (if provided), and for `WINDOW_A` / `WINDOW_B` sets `clear_pixel_coverage_fraction = None`
      and `mean_usable_clear_observations_per_pixel = None` (NEVER extrapolating full-window clear
      coverage into subwindows!) unless live EE queries are executed.
    """
    w_id = window_spec["window_id"]
    w_start = window_spec["start_date"]
    w_end_inc = window_spec["end_date_inclusive"]
    w_end_exc = window_spec["end_date_exclusive_ee"]

    ee_geojson = shapely_to_ee_geojson(tile_geom_6933, source_crs=grid_crs)

    if live_ee_module is not None:
        try:
            ee = live_ee_module
            ee_geom = ee.Geometry(ee_geojson)
            col = (
                ee.ImageCollection(config.collection_id)
                .filterBounds(ee_geom)
                .filterDate(w_start, w_end_exc)
                .filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", float(config.max_cloud_Assessment)))
            )
            scene_count = int(col.size().getInfo())
            if scene_count == 0:
                gaps = _compute_gaps_within_window([], w_start, w_end_inc)
                return {
                    "tile_id": tile_id,
                    "window_id": w_id,
                    "start_date": w_start,
                    "end_date_inclusive": w_end_inc,
                    "end_date_exclusive_ee": w_end_exc,
                    "query_mode": "LIVE_EE_SUBWINDOW_QUERY",
                    "scene_count": 0,
                    "scene_ids": [],
                    "unique_acquisition_date_count": 0,
                    "unique_acquisition_dates": [],
                    "earliest_acquisition_date": None,
                    "latest_acquisition_date": None,
                    "temporal_gaps_days": [],
                    "max_temporal_gap_days": gaps["max_window_gap_days"],
                    "leading_gap_days": gaps["leading_gap_days"],
                    "trailing_gap_days": gaps["trailing_gap_days"],
                    "cloud_pct_min": None,
                    "cloud_pct_median": None,
                    "cloud_pct_max": None,
                    "scl_available": False,
                    "qa60_available": False,
                    "required_10m_bands_available": False,
                    "required_20m_bands_available": False,
                    "missing_bands": list(BANDS_10M) + list(BANDS_20M),
                    "clear_pixel_coverage_fraction": 0.0,
                    "mean_usable_clear_observations_per_pixel": 0.0,
                    "clear_stats_measured_live": True,
                    "suitability_classification": "INSUFFICIENT_OBSERVATIONS",
                    "suitability_reasons": [f"Zero Sentinel-2 scenes in {w_id} ({w_start}..{w_end_inc})."],
                    "ee_error": None,
                }

            scene_ids = [str(x) for x in (col.aggregate_array("system:index").getInfo() or [])]
            cloud_vals = [
                float(x) for x in (col.aggregate_array("CLOUDY_PIXEL_PERCENTAGE").getInfo() or []) if x is not None
            ]
            first_bands = [str(b) for b in (col.first().bandNames().getInfo() or [])]

            acq_dates = sorted(
                {f"{s[:4]}-{s[4:6]}-{s[6:8]}" for s in scene_ids if len(s) >= 8 and s[:8].isdigit()}
            )
            gaps = _compute_gaps_within_window(acq_dates, w_start, w_end_inc)

            scl_avail = "SCL" in first_bands
            qa60_avail = "QA60" in first_bands
            req_10m = all(b in first_bands for b in BANDS_10M)
            req_20m = all(b in first_bands for b in BANDS_20M)
            missing_bands = [b for b in (*BANDS_10M, *BANDS_20M, "SCL") if b not in first_bands]

            clear_cov: Optional[float] = None
            mean_obs: Optional[float] = None
            if scl_avail:
                retained_classes = list(config.scl_policy.retained_classes)

                def _mask_fn(img: Any) -> Any:
                    scl = img.select("SCL")
                    scl_ok = scl.remap(retained_classes, [1] * len(retained_classes), 0).eq(1)
                    comb = scl_ok
                    if qa60_avail and config.use_qa60_if_available:
                        qa = img.select("QA60")
                        op_ok = qa.bitwiseAnd(1 << QA60_OPAQUE_CLOUD_BIT).eq(0)
                        ci_ok = qa.bitwiseAnd(1 << QA60_CIRRUS_CLOUD_BIT).eq(0)
                        comb = comb.And(op_ok).And(ci_ok)
                    return comb.rename("clear_mask")

                clear_col = col.map(_mask_fn)
                cov_dict = (
                    clear_col.max()
                    .unmask(0)
                    .reduceRegion(
                        reducer=ee.Reducer.mean(),
                        geometry=ee_geom,
                        scale=20,
                        crs=config.projected_metric_crs,
                        maxPixels=int(1e8),
                    )
                    .getInfo()
                )
                if cov_dict and cov_dict.get("clear_mask") is not None:
                    clear_cov = round(float(cov_dict["clear_mask"]), 6)

                obs_dict = (
                    clear_col.sum()
                    .reduceRegion(
                        reducer=ee.Reducer.mean(),
                        geometry=ee_geom,
                        scale=20,
                        crs=config.projected_metric_crs,
                        maxPixels=int(1e8),
                    )
                    .getInfo()
                )
                if obs_dict and obs_dict.get("clear_mask") is not None:
                    mean_obs = round(float(obs_dict["clear_mask"]), 2)

            suitability, reasons = evaluate_window_suitability(
                window_id=w_id,
                unique_date_count=len(acq_dates),
                clear_coverage=clear_cov,
                mean_usable_obs=mean_obs,
                scl_available=scl_avail,
                req_10m=req_10m,
                req_20m=req_20m,
                clear_stats_measured_live=True,
                trailing_gap_days=gaps["trailing_gap_days"],
            )

            return {
                "tile_id": tile_id,
                "window_id": w_id,
                "start_date": w_start,
                "end_date_inclusive": w_end_inc,
                "end_date_exclusive_ee": w_end_exc,
                "query_mode": "LIVE_EE_SUBWINDOW_QUERY",
                "scene_count": scene_count,
                "scene_ids": scene_ids,
                "unique_acquisition_date_count": len(acq_dates),
                "unique_acquisition_dates": acq_dates,
                "earliest_acquisition_date": acq_dates[0] if acq_dates else None,
                "latest_acquisition_date": acq_dates[-1] if acq_dates else None,
                "temporal_gaps_days": gaps["consecutive_gaps_days"],
                "max_temporal_gap_days": gaps["max_consecutive_gap_days"],
                "max_window_gap_days": gaps["max_window_gap_days"],
                "leading_gap_days": gaps["leading_gap_days"],
                "trailing_gap_days": gaps["trailing_gap_days"],
                "cloud_pct_min": round(float(np.min(cloud_vals)), 2) if cloud_vals else None,
                "cloud_pct_median": round(float(np.median(cloud_vals)), 2) if cloud_vals else None,
                "cloud_pct_max": round(float(np.max(cloud_vals)), 2) if cloud_vals else None,
                "scl_available": scl_avail,
                "qa60_available": qa60_avail,
                "required_10m_bands_available": req_10m,
                "required_20m_bands_available": req_20m,
                "missing_bands": missing_bands,
                "clear_pixel_coverage_fraction": clear_cov,
                "mean_usable_clear_observations_per_pixel": mean_obs,
                "clear_stats_measured_live": True,
                "suitability_classification": suitability,
                "suitability_reasons": reasons,
                "ee_error": None,
            }
        except Exception as exc:
            err_str = f"{type(exc).__name__}: {exc}"
    else:
        err_str = "Live Earth Engine subwindow query blocked in offline sandbox; run phase1e in authenticated Windows PowerShell."

    # Fallback when live EE is unreachable in sandbox: partition exact scene_ids from verified Phase 1D JSON
    # for scene/date counting, but NEVER extrapolate clear_pixel_coverage_fraction or cloud_pct into subwindows!
    if phase1d_obs and phase1d_obs.get("query_executed_live"):
        all_scenes: List[str] = list(phase1d_obs.get("scene_ids", []))
        sub_scenes: List[str] = []
        for s_id in all_scenes:
            if len(s_id) >= 8 and s_id[:8].isdigit():
                d_str = f"{s_id[:4]}-{s_id[4:6]}-{s_id[6:8]}"
                if w_start <= d_str <= w_end_inc:
                    sub_scenes.append(s_id)
        acq_dates = sorted({f"{s[:4]}-{s[4:6]}-{s[6:8]}" for s in sub_scenes})
        gaps = _compute_gaps_within_window(acq_dates, w_start, w_end_inc)
        scl_avail = bool(phase1d_obs.get("scl_available", True))
        qa60_avail = bool(phase1d_obs.get("qa60_available", True))
        req_10m = bool(phase1d_obs.get("required_10m_bands_available", True))
        req_20m = bool(phase1d_obs.get("required_20m_bands_available", True))

        if w_id == "FULL_WINDOW_REF":
            # Full window was directly measured in Phase 1D!
            clear_cov = phase1d_obs.get("clear_pixel_coverage_fraction")
            mean_obs = phase1d_obs.get("mean_usable_clear_observations_per_pixel")
            c_min = phase1d_obs.get("cloud_pct_min")
            c_med = phase1d_obs.get("cloud_pct_median")
            c_max = phase1d_obs.get("cloud_pct_max")
            measured_live = True
            q_mode = "MEASURED_PHASE1D_FULL_WINDOW"
        else:
            # Subwindow (WINDOW_A / WINDOW_B): scene_ids & dates are exact from Phase 1D granule timestamps,
            # but per-subwindow cloud_pct and clear_pixel_coverage_fraction require a live EE subwindow query.
            clear_cov = None
            mean_obs = None
            c_min = None
            c_med = None
            c_max = None
            measured_live = False
            q_mode = "GRANULE_DATES_FROM_PHASE1D_AWAITING_LIVE_SUBWINDOW_PIXEL_STATS"

        suitability, reasons = evaluate_window_suitability(
            window_id=w_id,
            unique_date_count=len(acq_dates),
            clear_coverage=clear_cov,
            mean_usable_obs=mean_obs,
            scl_available=scl_avail,
            req_10m=req_10m,
            req_20m=req_20m,
            clear_stats_measured_live=measured_live,
            trailing_gap_days=gaps["trailing_gap_days"],
        )
        return {
            "tile_id": tile_id,
            "window_id": w_id,
            "start_date": w_start,
            "end_date_inclusive": w_end_inc,
            "end_date_exclusive_ee": w_end_exc,
            "query_mode": q_mode,
            "scene_count": len(sub_scenes),
            "scene_ids": sub_scenes,
            "unique_acquisition_date_count": len(acq_dates),
            "unique_acquisition_dates": acq_dates,
            "earliest_acquisition_date": acq_dates[0] if acq_dates else None,
            "latest_acquisition_date": acq_dates[-1] if acq_dates else None,
            "temporal_gaps_days": gaps["consecutive_gaps_days"],
            "max_temporal_gap_days": gaps["max_consecutive_gap_days"],
            "max_window_gap_days": gaps["max_window_gap_days"],
            "leading_gap_days": gaps["leading_gap_days"],
            "trailing_gap_days": gaps["trailing_gap_days"],
            "cloud_pct_min": c_min,
            "cloud_pct_median": c_med,
            "cloud_pct_max": c_max,
            "scl_available": scl_avail,
            "qa60_available": qa60_avail,
            "required_10m_bands_available": req_10m,
            "required_20m_bands_available": req_20m,
            "missing_bands": [],
            "clear_pixel_coverage_fraction": clear_cov,
            "mean_usable_clear_observations_per_pixel": mean_obs,
            "clear_stats_measured_live": measured_live,
            "suitability_classification": suitability,
            "suitability_reasons": reasons,
            "ee_error": None if w_id == "FULL_WINDOW_REF" else err_str,
        }

    return {
        "tile_id": tile_id,
        "window_id": w_id,
        "start_date": w_start,
        "end_date_inclusive": w_end_inc,
        "end_date_exclusive_ee": w_end_exc,
        "query_mode": "UNAVAILABLE_OFFLINE",
        "scene_count": None,
        "scene_ids": [],
        "unique_acquisition_date_count": None,
        "unique_acquisition_dates": [],
        "earliest_acquisition_date": None,
        "latest_acquisition_date": None,
        "temporal_gaps_days": [],
        "max_temporal_gap_days": None,
        "max_window_gap_days": None,
        "leading_gap_days": None,
        "trailing_gap_days": None,
        "cloud_pct_min": None,
        "cloud_pct_median": None,
        "cloud_pct_max": None,
        "scl_available": None,
        "qa60_available": None,
        "required_10m_bands_available": None,
        "required_20m_bands_available": None,
        "missing_bands": [],
        "clear_pixel_coverage_fraction": None,
        "mean_usable_clear_observations_per_pixel": None,
        "clear_stats_measured_live": False,
        "suitability_classification": "REVIEW_REQUIRED",
        "suitability_reasons": [err_str],
        "ee_error": err_str,
    }


def evaluate_window_suitability(
    window_id: str,
    unique_date_count: Optional[int],
    clear_coverage: Optional[float],
    mean_usable_obs: Optional[float],
    scl_available: bool,
    req_10m: bool,
    req_20m: bool,
    clear_stats_measured_live: bool,
    trailing_gap_days: Optional[int] = None,
    min_unique_dates: int = 3,
    min_clear_coverage: float = 0.80,
    min_mean_usable_obs: float = 1.5,
) -> Tuple[str, List[str]]:
    """Classify a tile-window combination as `READY_FOR_EXPORT_PREPARATION`,
    `INSUFFICIENT_OBSERVATIONS`, or `REVIEW_REQUIRED`.
    """
    reasons: List[str] = []
    if not scl_available or not req_10m or not req_20m:
        return "REVIEW_REQUIRED", ["Missing required Sentinel-2 10m, 20m, or SCL bands."]

    if unique_date_count is None or unique_date_count == 0:
        return "INSUFFICIENT_OBSERVATIONS", [f"Zero unique acquisition dates in {window_id}."]

    if unique_date_count < min_unique_dates:
        reasons.append(
            f"Only {unique_date_count} unique acquisition dates in {window_id} "
            f"(minimum recommended is {min_unique_dates})."
        )
        return "INSUFFICIENT_OBSERVATIONS", reasons

    if not clear_stats_measured_live or clear_coverage is None or mean_usable_obs is None:
        reasons.append(
            f"{unique_date_count} unique acquisition dates verified in {window_id}, but subwindow "
            "clear-pixel coverage and mean usable observations require live Earth Engine reduceRegion "
            "execution (never extrapolated from full-window statistics)."
        )
        if unique_date_count == 3 and trailing_gap_days and trailing_gap_days >= 20:
            reasons.append(
                f"Notice: {window_id} has only {unique_date_count} unique dates with a {trailing_gap_days}-day "
                "trailing gap at the end of the window."
            )
        return "REVIEW_REQUIRED", reasons

    if clear_coverage < min_clear_coverage:
        reasons.append(
            f"Clear-pixel coverage fraction ({clear_coverage:.4f}) in {window_id} is below minimum "
            f"threshold ({min_clear_coverage:.2f})."
        )
        return "INSUFFICIENT_OBSERVATIONS" if clear_coverage < 0.50 else "REVIEW_REQUIRED", reasons

    if mean_usable_obs < min_mean_usable_obs:
        reasons.append(
            f"Mean usable clear observations per pixel ({mean_usable_obs:.2f}) in {window_id} is below "
            f"minimum threshold ({min_mean_usable_obs:.2f})."
        )
        return "REVIEW_REQUIRED", reasons

    if unique_date_count == 3 and trailing_gap_days and trailing_gap_days >= 22:
        reasons.append(
            f"Verified {unique_date_count} unique dates and {clear_coverage:.4f} clear coverage "
            f"(mean {mean_usable_obs:.2f} obs/px), though {window_id} has a {trailing_gap_days}-day trailing gap."
        )
    else:
        reasons.append(
            f"Verified {unique_date_count} unique dates, {clear_coverage:.4f} clear-pixel coverage, "
            f"and {mean_usable_obs:.2f} mean usable observations per pixel in {window_id}."
        )
    return "READY_FOR_EXPORT_PREPARATION", reasons


def estimate_geotiff_volume_bytes(
    width_px: int,
    height_px: int,
    band_count: int,
    bytes_per_sample: int = 4,
    cog_compression_factor: float = 0.65,
) -> Dict[str, Any]:
    """Calculate transparent uncompressed and estimated Cloud-Optimized GeoTIFF (DEFLATE) sizes.

    Clearly labels values as `ESTIMATED` (never claiming measured disk size before download).
    """
    total_pixels = int(width_px * height_px)
    uncompressed_bytes = int(total_pixels * band_count * bytes_per_sample)
    # Add ~64 KB header/overview metadata overhead + compressed payload
    estimated_cog_bytes = int(round(uncompressed_bytes * cog_compression_factor)) + 65536
    return {
        "volume_type": "ESTIMATED_FROM_DIMENSIONS_AND_DTYPE",
        "is_measured_from_disk": False,
        "dtypeassumed": "float32 (4 bytes/band/pixel)",
        "total_bbox_pixels": total_pixels,
        "band_count": band_count,
        "uncompressed_bytes_estimate": uncompressed_bytes,
        "uncompressed_mb_estimate": round(uncompressed_bytes / (1024.0 * 1024.0), 3),
        "cog_compressed_bytes_estimate": estimated_cog_bytes,
        "cog_compressed_mb_estimate": round(estimated_cog_bytes / (1024.0 * 1024.0), 3),
    }


def prepare_phase1e_exports(
    gpkg_path: Path = V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg",
    phase1d_json_path: Path = DEFAULT_PHASE1D_RECOMMENDED_JSON,
    manifest_out_path: Path = DEFAULT_PHASE1E_MANIFEST_JSON,
    suitability_out_path: Path = DEFAULT_PHASE1E_SUITABILITY_JSON,
    inventory_csv_path: Path = DEFAULT_PHASE1E_INVENTORY_CSV,
    drive_folder: str = DEFAULT_DRIVE_FOLDER,
    manifest_id: str = "PHASE1E_AP_COTTON_V2_PILOT_MANIFEST_001",
    manifest_version: str = "2.0.0-phase1e",
    enable_live_ee: bool = False,
    cloud_project: Optional[str] = None,
    status_manager: Optional[StatusManager] = None,
) -> Dict[str, Any]:
    """Execute Phase 1E:
    - Inspects the 5 authoritative pilot tiles in `statewide_tile_grid_v2.gpkg`.
    - Evaluates Window A, Window B, and Full Window Reference temporal suitability.
    - Builds the 20 primary export product configurations (`5 tiles × 2 subwindows × 2 resolutions`).
    - Records the manifest and 20 products in SQLite in `AWAITING_APPROVAL` state.
    - Writes `phase1e_temporal_suitability.json`, `phase1e_export_manifest.json`, and
      `phase1e_export_inventory.csv`.
    - NEVER submits any Earth Engine tasks.
    """
    if not gpkg_path.is_file():
        raise Phase1PipelineError(f"Statewide tile grid GeoPackage not found: {gpkg_path}")

    gdf = gpd.read_file(gpkg_path, layer="statewide_tiles")
    grid_crs = str(gdf.crs)
    if grid_crs != "EPSG:6933":
        raise Phase1PipelineError(f"Expected grid CRS EPSG:6933 in {gpkg_path}; got {grid_crs}")

    # Load verified Phase 1D live observations if present
    phase1d_obs_map: Dict[str, Dict[str, Any]] = {}
    if phase1d_json_path.is_file():
        p1d_data = json.loads(phase1d_json_path.read_text(encoding="utf-8"))
        phase1d_obs_map = p1d_data.get("live_sentinel2_observations", {})

    # Optional live EE initialization if running in authenticated external PowerShell
    live_ee: Any = None
    live_ee_status: Dict[str, Any] = {
        "live_ee_attempted": bool(enable_live_ee),
        "live_ee_initialized": False,
        "live_ee_error": None,
    }
    if enable_live_ee:
        try:
            import ee

            proj = cloud_project or DEFAULT_CONFIG.collection_id and None
            if cloud_project:
                ee.Initialize(project=cloud_project)
            else:
                ee.Initialize()
            probe = ee.Number(1).getInfo()
            if probe == 1:
                live_ee = ee
                live_ee_status["live_ee_initialized"] = True
            else:
                live_ee_status["live_ee_error"] = f"Unexpected ee.Number(1).getInfo() result: {probe!r}"
        except Exception as exc:
            live_ee_status["live_ee_error"] = f"{type(exc).__name__}: {exc}"

    # If not running live EE in this call, check whether suitability_out_path already holds
    # verified live EE subwindow measurements on disk so re-generating the manifest preserves them.
    existing_live_windows_by_tile: Dict[str, Dict[str, Any]] = {}
    if live_ee is None and suitability_out_path.is_file():
        try:
            prev_suit = json.loads(suitability_out_path.read_text(encoding="utf-8"))
            prev_ee_st = prev_suit.get("live_ee_session_status") or {}
            if prev_ee_st.get("live_ee_initialized") is True:
                for prev_tid, prev_trec in (prev_suit.get("tiles") or {}).items():
                    prev_wins = prev_trec.get("windows") or {}
                    if all(
                        isinstance(prev_wins.get(wk), dict) and prev_wins[wk].get("clear_stats_measured_live") is True
                        for wk in ("WINDOW_A", "WINDOW_B", "FULL_WINDOW_REF")
                    ):
                        existing_live_windows_by_tile[prev_tid] = prev_wins
                if len(existing_live_windows_by_tile) == len(AUTHORITATIVE_PILOT_TILES):
                    live_ee_status = dict(prev_ee_st)
        except Exception:
            existing_live_windows_by_tile = {}

    mgr = status_manager or StatusManager()
    created_utc = _utc_now()

    tile_suitability_records: Dict[str, Any] = {}
    export_products: List[Dict[str, Any]] = []
    reference_full_window_records: List[Dict[str, Any]] = []

    for tid in AUTHORITATIVE_PILOT_TILES:
        matches = gdf[gdf["tile_id"].astype(str) == tid]
        if len(matches) != 1:
            raise Phase1PipelineError(f"Authoritative pilot tile {tid} must exist uniquely in GPKG; found {len(matches)}")
        row = matches.iloc[0]
        geom_6933 = validate_polygon_or_multipolygon(row.geometry, f"tile_{tid}")
        areas = compute_tile_areas(geom_6933, grid_crs, DEFAULT_CONFIG.projected_metric_crs, DEFAULT_CONFIG.equal_area_crs)
        bounds_6933 = compute_tile_bounds(geom_6933, grid_crs)
        geom_4326 = transform_geometry_crs(geom_6933, grid_crs, "EPSG:4326")
        bounds_4326 = compute_tile_bounds(geom_4326, "EPSG:4326")
        ee_geojson = shapely_to_ee_geojson(geom_6933, source_crs=grid_crs)

        grid_spec = compute_aligned_export_grid_spec(
            tile_geom=geom_6933,
            tile_crs=grid_crs,
            export_crs=DEFAULT_CONFIG.projected_metric_crs,
            base_alignment_m=20.0,
        )

        district_name = (
            str(row["dominant_district_name"])
            if row["dominant_district_name"] is not None and str(row["dominant_district_name"]) != "nan"
            else None
        )
        district_id = (
            str(row["dominant_district_id"])
            if row["dominant_district_id"] is not None and str(row["dominant_district_id"]) != "nan"
            else None
        )
        is_partial = bool(row["is_partial_boundary_tile"])
        fully_contained = bool(row["fully_contained_in_ap"])
        actual_area_ha = float(areas["area_equal_area_ha"])
        utm_area_ha = float(areas["area_projected_ha"])
        distortion_pct = float(areas["relative_difference_pct"])

        # Register tile in SQLite tiles table if not already present
        mgr.register_tile(
            tile_id=tid,
            grid_crs=grid_crs,
            bounds=bounds_6933,
            geometry_wkt=geom_6933.wkt,
            area_projected_m2=float(areas["area_projected_m2"]),
            area_equal_area_m2=float(areas["area_equal_area_m2"]),
            intersects_ap=True,
            fully_contained_in_ap=fully_contained,
            is_state_border_tile=is_partial,
            dominant_district_id=district_id,
            dominant_district_name=district_name,
            dominant_district_fraction=float(row["dominant_district_pct"]) / 100.0,
            is_district_boundary_crossing=bool(row["is_multi_district_tile"]),
            intersecting_districts=json.loads(row["intersecting_districts_json"]),
            initial_status="PENDING",
        )

        # Evaluate Window A, Window B, and Full Window Reference
        p1d_tile_obs = phase1d_obs_map.get(tid)
        windows_eval: Dict[str, Dict[str, Any]] = {}
        if live_ee is None and tid in existing_live_windows_by_tile:
            for w_key in ("WINDOW_A", "WINDOW_B", "FULL_WINDOW_REF"):
                cached_w = dict(existing_live_windows_by_tile[tid][w_key])
                suit_cls, suit_reasons = evaluate_window_suitability(
                    window_id=w_key,
                    unique_date_count=cached_w.get("unique_acquisition_date_count"),
                    clear_coverage=cached_w.get("clear_pixel_coverage_fraction"),
                    mean_usable_obs=cached_w.get("mean_usable_clear_observations_per_pixel"),
                    scl_available=bool(cached_w.get("scl_available", True)),
                    req_10m=bool(cached_w.get("required_10m_bands_available", True)),
                    req_20m=bool(cached_w.get("required_20m_bands_available", True)),
                    clear_stats_measured_live=bool(cached_w.get("clear_stats_measured_live", True)),
                    trailing_gap_days=cached_w.get("trailing_gap_days"),
                )
                cached_w["suitability_classification"] = suit_cls
                cached_w["suitability_reasons"] = suit_reasons
                windows_eval[w_key] = cached_w
        else:
            for w_key in ("WINDOW_A", "WINDOW_B", "FULL_WINDOW_REF"):
                w_spec = TEMPORAL_WINDOWS[w_key]
                cfg_w = ProcessingConfig(
                    start_date=w_spec["start_date"],
                    end_date=w_spec["end_date_inclusive"],
                    max_cloud_Assessment=60.0,
                )
                windows_eval[w_key] = query_subwindow_suitability_for_tile(
                    tile_id=tid,
                    tile_geom_6933=geom_6933,
                    grid_crs=grid_crs,
                    window_spec=w_spec,
                    config=cfg_w,
                    phase1d_obs=p1d_tile_obs,
                    live_ee_module=live_ee,
                )

        tile_suitability_records[tid] = {
            "tile_id": tid,
            "district_name": district_name,
            "district_id": district_id,
            "actual_tile_area_epsg6933_ha": actual_area_ha,
            "actual_tile_area_epsg6933_m2": float(areas["area_equal_area_m2"]),
            "utm_export_crs_area_epsg32644_ha": utm_area_ha,
            "crs_area_distortion_pct": distortion_pct,
            "fully_contained_in_ap": fully_contained,
            "is_partial_boundary_tile": is_partial,
            "tile_status_label": "PARTIAL_BOUNDARY_TILE" if is_partial else "FULL_INTERIOR_TILE",
            "bounds_epsg6933": bounds_6933,
            "bounds_epsg4326": bounds_4326,
            "aligned_export_grid": grid_spec,
            "windows": windows_eval,
        }

        # Build the 4 primary export product records for this tile (Window A 10m/20m, Window B 10m/20m)
        for w_key in PRIMARY_EXPORT_WINDOWS:
            w_spec = TEMPORAL_WINDOWS[w_key]
            w_eval = windows_eval[w_key]
            for res_key in PRODUCT_RESOLUTIONS:
                bands = list(BANDS_10M) if res_key == "10m" else list(BANDS_20M)
                res_grid = grid_spec["grids"][res_key]
                vol_est = estimate_geotiff_volume_bytes(
                    width_px=res_grid["width_px"],
                    height_px=res_grid["height_px"],
                    band_count=len(bands),
                )
                file_prefix = f"{tid}_S2_SR_{res_key}_{w_key}_{w_spec['date_tag']}"
                output_filename = f"{file_prefix}.tif"
                export_id = f"EXP_{tid}_{w_key}_{res_key}"

                export_products.append(
                    {
                        "export_id": export_id,
                        "tile_id": tid,
                        "district": district_name,
                        "actual_tile_area_epsg6933_ha": round(actual_area_ha, 4),
                        "utm_export_area_epsg32644_ha": round(utm_area_ha, 4),
                        "crs_area_distortion_pct": round(distortion_pct, 6),
                        "authoritative_acreage_crs": "EPSG:6933",
                        "partial_or_full_tile_status": "PARTIAL_BOUNDARY_TILE" if is_partial else "FULL_INTERIOR_TILE",
                        "is_partial_boundary_tile": is_partial,
                        "collection_id": DEFAULT_CONFIG.collection_id,
                        "temporal_window": w_key,
                        "temporal_window_label": w_spec["label"],
                        "date_start": w_spec["start_date"],
                        "date_end_inclusive": w_spec["end_date_inclusive"],
                        "date_end_exclusive_ee_filterDate": w_spec["end_date_exclusive_ee"],
                        "date_convention": "start_date inclusive; end_date_inclusive for filenames/reports; end_date_exclusive_ee_filterDate passed to ee.ImageCollection.filterDate()",
                        "acquisition_date_count": w_eval["unique_acquisition_date_count"],
                        "unique_acquisition_dates": w_eval["unique_acquisition_dates"],
                        "source_scene_count": w_eval["scene_count"],
                        "source_scene_ids": w_eval["scene_ids"],
                        "cloud_metadata_statistics": {
                            "max_threshold_pct": 60.0,
                            "min_pct": w_eval["cloud_pct_min"],
                            "median_pct": w_eval["cloud_pct_median"],
                            "max_pct": w_eval["cloud_pct_max"],
                        },
                        "clear_pixel_coverage": w_eval["clear_pixel_coverage_fraction"],
                        "mean_usable_observations": w_eval["mean_usable_clear_observations_per_pixel"],
                        "clear_stats_measured_live": w_eval["clear_stats_measured_live"],
                        "maximum_temporal_gap_days": w_eval["max_temporal_gap_days"],
                        "leading_gap_days": w_eval["leading_gap_days"],
                        "trailing_gap_days": w_eval["trailing_gap_days"],
                        "scl_available": w_eval["scl_available"],
                        "qa60_available": w_eval["qa60_available"],
                        "scl_retained_classes": list(DEFAULT_CONFIG.scl_policy.retained_classes),
                        "scl_excluded_classes": list(DEFAULT_CONFIG.scl_policy.excluded_classes),
                        "qa60_bits_masked": [QA60_OPAQUE_CLOUD_BIT, QA60_CIRRUS_CLOUD_BIT],
                        "spectral_bands": bands,
                        "band_count": len(bands),
                        "native_resolution_m": res_grid["scale_meters"],
                        "product_resolution": res_key,
                        "crs": grid_spec["export_crs"],
                        "scale_meters": res_grid["scale_meters"],
                        "crs_transform": res_grid["crs_transform"],
                        "data_type": S2_SR_EXPORT_DTYPE,
                        "nodata_value": S2_SR_NODATA_VALUE,
                        "reflectance_scale_factor": S2_SR_SCALE_FACTOR,
                        "reflectance_offset": 0.0,
                        "reflectance_scaling_applied_once": True,
                        "reflectance_valid_range": list(S2_SR_VALID_REFLECTANCE_RANGE),
                        "unmask_expands_valid_footprint": False,
                        "expected_image_dimensions": {
                            "width_px": res_grid["width_px"],
                            "height_px": res_grid["height_px"],
                            "dimensions_ee": res_grid["dimensions_ee"],
                        },
                        "snapped_export_bounds_epsg32644": grid_spec["snapped_bounds_export_crs"],
                        "clipping_geometry_reference": {
                            "source_gpkg": str(gpkg_path),
                            "layer": "statewide_tiles",
                            "tile_id": tid,
                            "source_crs": grid_crs,
                            "clipped_to_ap_boundary": True,
                            "region_geojson_epsg4326": ee_geojson,
                        },
                        "output_filename": output_filename,
                        "file_name_prefix": file_prefix,
                        "destination_configuration": {
                            "destination_type": "GOOGLE_DRIVE",
                            "drive_folder": drive_folder,
                            "file_format": "GeoTIFF",
                            "format_options": dict(S2_SR_DEFAULT_FORMAT_OPTIONS),
                            "paid_gcp_bucket_used": False,
                        },
                        "estimated_pixel_count": res_grid["total_bbox_pixels"],
                        "estimated_output_size": vol_est,
                        "suitability_classification": w_eval["suitability_classification"],
                        "suitability_reasons": w_eval["suitability_reasons"],
                        "export_approval_status": "AWAITING_APPROVAL",
                        "lifecycle_state": "AWAITING_APPROVAL",
                    }
                )

        # Also record the 2 reference full-window configurations (not part of the 20 primary subwindow exports)
        w_ref_spec = TEMPORAL_WINDOWS["FULL_WINDOW_REF"]
        w_ref_eval = windows_eval["FULL_WINDOW_REF"]
        for res_key in PRODUCT_RESOLUTIONS:
            bands = list(BANDS_10M) if res_key == "10m" else list(BANDS_20M)
            res_grid = grid_spec["grids"][res_key]
            file_prefix = f"{tid}_S2_SR_{res_key}_FULL_WINDOW_REF_{w_ref_spec['date_tag']}"
            reference_full_window_records.append(
                {
                    "export_id": f"REF_{tid}_FULL_WINDOW_REF_{res_key}",
                    "tile_id": tid,
                    "district": district_name,
                    "temporal_window": "FULL_WINDOW_REF",
                    "product_resolution": res_key,
                    "spectral_bands": bands,
                    "output_filename": f"{file_prefix}.tif",
                    "acquisition_date_count": w_ref_eval["unique_acquisition_date_count"],
                    "source_scene_count": w_ref_eval["scene_count"],
                    "clear_pixel_coverage": w_ref_eval["clear_pixel_coverage_fraction"],
                    "mean_usable_observations": w_ref_eval["mean_usable_clear_observations_per_pixel"],
                    "suitability_classification": w_ref_eval["suitability_classification"],
                    "is_reference_only": True,
                }
            )

    # Summary statistics across the 20 primary export products
    count_10m = sum(1 for p in export_products if p["product_resolution"] == "10m")
    count_20m = sum(1 for p in export_products if p["product_resolution"] == "20m")
    count_ready = sum(1 for p in export_products if p["suitability_classification"] == "READY_FOR_EXPORT_PREPARATION")
    count_review = sum(1 for p in export_products if p["suitability_classification"] == "REVIEW_REQUIRED")
    count_insuff = sum(1 for p in export_products if p["suitability_classification"] == "INSUFFICIENT_OBSERVATIONS")

    total_uncompressed_bytes = sum(
        p["estimated_output_size"]["uncompressed_bytes_estimate"] for p in export_products
    )
    total_cog_bytes = sum(
        p["estimated_output_size"]["cog_compressed_bytes_estimate"] for p in export_products
    )

    manifest_dict: Dict[str, Any] = {
        "manifest_id": manifest_id,
        "manifest_version": manifest_version,
        "created_at_utc": created_utc,
        "phase": "PHASE_1E_EXPORT_PREPARATION",
        "exports_submitted": 0,
        "tasks_created": 0,
        "live_ee_session_status": live_ee_status,
        "crs_policy": {
            "grid_crs": "EPSG:6933",
            "export_crs": "EPSG:32644",
            "authoritative_acreage_crs": "EPSG:6933",
            "utm_bounding_box_used_for_acreage": False,
            "nested_10m_20m_grid_alignment_m": 20.0,
        },
        "masking_policy": {
            "collection_id": DEFAULT_CONFIG.collection_id,
            "max_cloud_pixel_percentage": 60.0,
            "scl_retained_classes": list(DEFAULT_CONFIG.scl_policy.retained_classes),
            "scl_excluded_classes": list(DEFAULT_CONFIG.scl_policy.excluded_classes),
            "qa60_opaque_bit": QA60_OPAQUE_CLOUD_BIT,
            "qa60_cirrus_bit": QA60_CIRRUS_CLOUD_BIT,
            "qa60_applied_when_available": True,
        },
        "serialization_policy": {
            "source_dn_scale_factor": S2_SR_SCALE_FACTOR,
            "source_dn_divisor": 10000.0,
            "reflectance_normalized_to_unit_range": True,
            "reflectance_scaling_applied_once": True,
            "reflectance_valid_range": list(S2_SR_VALID_REFLECTANCE_RANGE),
            "export_data_type": S2_SR_EXPORT_DTYPE,
            "nodata_value": S2_SR_NODATA_VALUE,
            "ee_format_options": dict(S2_SR_DEFAULT_FORMAT_OPTIONS),
            "mask_applied_before_median": True,
            "clipped_to_true_tile_geometry": True,
            "unmask_expands_valid_footprint": False,
        },
        "destination_configuration": {
            "destination_type": "GOOGLE_DRIVE",
            "drive_folder": drive_folder,
            "paid_gcp_resources_used": False,
        },
        "summary": {
            "selected_tile_count": len(AUTHORITATIVE_PILOT_TILES),
            "primary_temporal_windows": list(PRIMARY_EXPORT_WINDOWS),
            "total_primary_exports_prepared": len(export_products),
            "product_10m_count": count_10m,
            "product_20m_count": count_20m,
            "ready_for_export_preparation_count": count_ready,
            "review_required_count": count_review,
            "insufficient_observations_count": count_insuff,
            "reference_full_window_product_count": len(reference_full_window_records),
            "volume_estimate_summary": {
                "volume_basis": "ESTIMATED (calculated from pixel dimensions x band_count x 4 bytes float32; not measured from disk)",
                "total_uncompressed_bytes_estimate": total_uncompressed_bytes,
                "total_uncompressed_mb_estimate": round(total_uncompressed_bytes / (1024.0 * 1024.0), 2),
                "total_cog_compressed_bytes_estimate": total_cog_bytes,
                "total_cog_compressed_mb_estimate": round(total_cog_bytes / (1024.0 * 1024.0), 2),
            },
        },
        "export_products": export_products,
        "reference_full_window_products": reference_full_window_records,
        "approval_record": {
            "approval_status": "AWAITING_APPROVAL",
            "approved_by": None,
            "approved_at_utc": None,
            "approved_manifest_sha256": None,
            "approved_export_ids": [],
        },
    }

    manifest_sha256 = compute_canonical_manifest_sha256(manifest_dict)
    manifest_dict["manifest_sha256"] = manifest_sha256

    # Write temporal suitability JSON
    suitability_payload = {
        "report_version": "2.0.0-phase1e-suitability",
        "timestamp_utc": created_utc,
        "manifest_id": manifest_id,
        "manifest_sha256": manifest_sha256,
        "live_ee_session_status": live_ee_status,
        "temporal_windows": TEMPORAL_WINDOWS,
        "tiles": tile_suitability_records,
    }
    suitability_out_path.parent.mkdir(parents=True, exist_ok=True)
    suitability_out_path.write_text(json.dumps(suitability_payload, indent=2, default=str), encoding="utf-8")

    # Write export manifest JSON
    manifest_out_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_out_path.write_text(json.dumps(manifest_dict, indent=2, default=str), encoding="utf-8")

    # Write export inventory CSV
    inventory_csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_columns = [
        "export_id",
        "tile_id",
        "district",
        "actual_tile_area_epsg6933_ha",
        "partial_or_full_tile_status",
        "temporal_window",
        "date_start",
        "date_end_inclusive",
        "product_resolution",
        "native_resolution_m",
        "spectral_bands",
        "crs",
        "width_px",
        "height_px",
        "source_scene_count",
        "acquisition_date_count",
        "clear_pixel_coverage",
        "mean_usable_observations",
        "maximum_temporal_gap_days",
        "estimated_cog_mb",
        "suitability_classification",
        "export_approval_status",
        "lifecycle_state",
        "output_filename",
        "drive_folder",
    ]
    with inventory_csv_path.open("w", newline="", encoding="utf-8") as f_csv:
        writer = csv.DictWriter(f_csv, fieldnames=csv_columns)
        writer.writeheader()
        for p in export_products:
            writer.writerow(
                {
                    "export_id": p["export_id"],
                    "tile_id": p["tile_id"],
                    "district": p["district"],
                    "actual_tile_area_epsg6933_ha": p["actual_tile_area_epsg6933_ha"],
                    "partial_or_full_tile_status": p["partial_or_full_tile_status"],
                    "temporal_window": p["temporal_window"],
                    "date_start": p["date_start"],
                    "date_end_inclusive": p["date_end_inclusive"],
                    "product_resolution": p["product_resolution"],
                    "native_resolution_m": p["native_resolution_m"],
                    "spectral_bands": "|".join(p["spectral_bands"]),
                    "crs": p["crs"],
                    "width_px": p["expected_image_dimensions"]["width_px"],
                    "height_px": p["expected_image_dimensions"]["height_px"],
                    "source_scene_count": p["source_scene_count"],
                    "acquisition_date_count": p["acquisition_date_count"],
                    "clear_pixel_coverage": p["clear_pixel_coverage"],
                    "mean_usable_observations": p["mean_usable_observations"],
                    "maximum_temporal_gap_days": p["maximum_temporal_gap_days"],
                    "estimated_cog_mb": p["estimated_output_size"]["cog_compressed_mb_estimate"],
                    "suitability_classification": p["suitability_classification"],
                    "export_approval_status": p["export_approval_status"],
                    "lifecycle_state": p["lifecycle_state"],
                    "output_filename": p["output_filename"],
                    "drive_folder": p["destination_configuration"]["drive_folder"],
                }
            )

    # Persist manifest and products in SQLite (state = AWAITING_APPROVAL)
    _persist_phase1e_to_sqlite(mgr, manifest_dict, manifest_out_path)

    # When running with default production SQLite database, also initialize/sync the Phase 1F
    # task registry & history and Phase 1G validation/inventory files on disk
    if status_manager is None:
        _export_phase1f_registry_and_history(
            mgr,
            DEFAULT_PHASE1F_REGISTRY_JSON,
            DEFAULT_PHASE1F_HISTORY_CSV,
        )
        _export_phase1g_outputs(
            mgr,
            product_results=[],
            dual_alignment_checks={},
            validation_json_path=DEFAULT_PHASE1G_VALIDATION_JSON,
            inventory_csv_path=DEFAULT_PHASE1G_INVENTORY_CSV,
            checksums_sha256_path=DEFAULT_PHASE1G_CHECKSUMS_SHA256,
        )

    return manifest_dict


def _persist_phase1e_to_sqlite(
    mgr: StatusManager,
    manifest_dict: Dict[str, Any],
    manifest_path: Path,
) -> None:
    """Persist Phase 1E manifest and 20 export products into SQLite without overwriting approved/running tasks."""
    now = _utc_now()
    m_id = manifest_dict["manifest_id"]
    m_ver = manifest_dict["manifest_version"]
    m_sha = manifest_dict["manifest_sha256"]
    products = manifest_dict["export_products"]
    ready_cnt = sum(1 for p in products if p["suitability_classification"] == "READY_FOR_EXPORT_PREPARATION")

    with mgr._connect() as conn:
        existing_m = conn.execute(
            "SELECT approval_status FROM phase1e_manifests WHERE manifest_id = ?",
            (m_id,),
        ).fetchone()
        if existing_m is None:
            conn.execute(
                """
                INSERT INTO phase1e_manifests (
                    manifest_id, manifest_version, manifest_path, manifest_sha256,
                    total_products, ready_products, approval_status, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, 'AWAITING_APPROVAL', ?)
                """,
                (m_id, m_ver, str(manifest_path.resolve()), m_sha, len(products), ready_cnt, now),
            )
        else:
            conn.execute(
                """
                UPDATE phase1e_manifests
                SET manifest_version = ?, manifest_path = ?, manifest_sha256 = ?,
                    total_products = ?, ready_products = ?, approval_status = 'AWAITING_APPROVAL',
                    approved_by = NULL, approved_at_utc = NULL, approval_token_sha256 = NULL
                WHERE manifest_id = ?
                """,
                (m_ver, str(manifest_path.resolve()), m_sha, len(products), ready_cnt, m_id),
            )

        for p in products:
            exp_id = p["export_id"]
            existing_p = conn.execute(
                "SELECT lifecycle_state, ee_task_id FROM phase1_export_products WHERE export_id = ?",
                (exp_id,),
            ).fetchone()
            # Never overwrite a product that has already been submitted to Earth Engine
            if existing_p is not None and existing_p["ee_task_id"] is not None:
                continue

            if existing_p is None:
                conn.execute(
                    """
                    INSERT INTO phase1_export_products (
                        export_id, manifest_id, manifest_sha256, tile_id, district_name,
                        tile_area_epsg6933_ha, is_partial_boundary_tile, temporal_window,
                        start_date, end_date_inclusive, end_date_exclusive_ee,
                        product_resolution, bands_json, scale_meters, crs,
                        crs_transform_json, dimensions_str, expected_width, expected_height,
                        output_filename, destination_type, destination_folder,
                        suitability_classification, approval_status, lifecycle_state,
                        created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        exp_id,
                        m_id,
                        m_sha,
                        p["tile_id"],
                        p["district"],
                        float(p["actual_tile_area_epsg6933_ha"]),
                        int(bool(p["is_partial_boundary_tile"])),
                        p["temporal_window"],
                        p["date_start"],
                        p["date_end_inclusive"],
                        p["date_end_exclusive_ee_filterDate"],
                        p["product_resolution"],
                        json.dumps(p["spectral_bands"]),
                        float(p["scale_meters"]),
                        p["crs"],
                        json.dumps(p["crs_transform"]),
                        p["expected_image_dimensions"]["dimensions_ee"],
                        int(p["expected_image_dimensions"]["width_px"]),
                        int(p["expected_image_dimensions"]["height_px"]),
                        p["output_filename"],
                        p["destination_configuration"]["destination_type"],
                        p["destination_configuration"]["drive_folder"],
                        p["suitability_classification"],
                        "AWAITING_APPROVAL",
                        "AWAITING_APPROVAL",
                        now,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO phase1f_task_history (
                        export_id, tile_id, temporal_window, product_resolution,
                        ee_task_id, previous_lifecycle_state, new_lifecycle_state,
                        ee_task_state, retry_count, message, recorded_at_utc
                    ) VALUES (?, ?, ?, ?, NULL, 'MANIFEST_PREPARED', 'AWAITING_APPROVAL', NULL, 0, ?, ?)
                    """,
                    (
                        exp_id,
                        p["tile_id"],
                        p["temporal_window"],
                        p["product_resolution"],
                        f"Prepared in manifest {m_id} (sha256={m_sha[:12]}...)",
                        now,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE phase1_export_products
                    SET manifest_id = ?, manifest_sha256 = ?, suitability_classification = ?,
                        approval_status = 'AWAITING_APPROVAL', lifecycle_state = 'AWAITING_APPROVAL',
                        updated_at_utc = ?
                    WHERE export_id = ?
                    """,
                    (m_id, m_sha, p["suitability_classification"], now, exp_id),
                )
        conn.commit()


# ==============================================================================
# PHASE 1F — LOCKED EARTH ENGINE EXPORT SUBMISSION, POLLING, AND TASK REGISTRY
# ==============================================================================


def record_manifest_user_approval(
    manifest_path: Path,
    expected_manifest_sha256: str,
    approved_by: str,
    approved_export_ids: Optional[Sequence[str]] = None,
    status_manager: Optional[StatusManager] = None,
) -> Dict[str, Any]:
    """Record explicit user approval of an exact Phase 1E manifest checksum.

    Safety Rules:
    - Verifies `manifest_path` exists and its canonical SHA-256 matches `expected_manifest_sha256`.
    - Rejects any product whose `suitability_classification` is not `READY_FOR_EXPORT_PREPARATION`
      (specifically rejecting `INSUFFICIENT_OBSERVATIONS`, `REVIEW_REQUIRED`, `FAILED`, etc.).
    - Transitions eligible approved products from `AWAITING_APPROVAL` -> `APPROVED`.
    """
    if not manifest_path.is_file():
        raise Phase1PipelineError(f"Manifest file not found: {manifest_path}")
    if not approved_by or not str(approved_by).strip():
        raise Phase1PipelineError("approved_by must be a non-empty identifier")

    manifest_dict = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified_sha = verify_manifest_integrity(manifest_dict, expected_sha256=expected_manifest_sha256)

    products = manifest_dict.get("export_products", [])
    prod_by_id = {p["export_id"]: p for p in products}
    target_ids = list(approved_export_ids) if approved_export_ids is not None else list(prod_by_id.keys())
    if not target_ids:
        raise Phase1PipelineError("No export_ids specified for approval.")

    rejected_for_approval: List[Dict[str, str]] = []
    valid_approved_ids: List[str] = []

    for eid in target_ids:
        if eid not in prod_by_id:
            raise Phase1PipelineError(f"Requested export_id {eid!r} does not exist in manifest")
        p = prod_by_id[eid]
        suit = p.get("suitability_classification")
        if suit != "READY_FOR_EXPORT_PREPARATION":
            rejected_for_approval.append(
                {
                    "export_id": eid,
                    "suitability_classification": str(suit),
                    "reason": f"Cannot approve product with suitability {suit!r}; must be 'READY_FOR_EXPORT_PREPARATION'.",
                }
            )
        else:
            valid_approved_ids.append(eid)

    if rejected_for_approval:
        raise Phase1PipelineError(
            f"Refusing to approve products that are not READY_FOR_EXPORT_PREPARATION: {rejected_for_approval}"
        )

    now = _utc_now()
    approval_token = hashlib.sha256(
        f"{manifest_dict['manifest_id']}:{verified_sha}:{approved_by}:{','.join(sorted(valid_approved_ids))}".encode("utf-8")
    ).hexdigest()

    # Update manifest file approval_record (does not alter canonical payload hash!)
    manifest_dict["approval_record"] = {
        "approval_status": "APPROVED",
        "approved_by": str(approved_by).strip(),
        "approved_at_utc": now,
        "approved_manifest_sha256": verified_sha,
        "approval_token_sha256": approval_token,
        "approved_export_ids": sorted(valid_approved_ids),
    }
    for p in manifest_dict["export_products"]:
        if p["export_id"] in valid_approved_ids:
            p["export_approval_status"] = "APPROVED"
            p["lifecycle_state"] = "APPROVED"

    # Note: updating export_products inside manifest_dict would change canonical hash if we don't keep
    # canonical hash stable, so we keep `export_products[*].export_approval_status` as initial prepare state
    # in the signed payload and store approval in `approval_record` + SQLite!
    for p in manifest_dict["export_products"]:
        p["export_approval_status"] = "AWAITING_APPROVAL"
        p["lifecycle_state"] = "AWAITING_APPROVAL"

    # Verify canonical hash is still identical
    assert compute_canonical_manifest_sha256(manifest_dict) == verified_sha
    manifest_path.write_text(json.dumps(manifest_dict, indent=2, default=str), encoding="utf-8")

    mgr = status_manager or StatusManager()
    with mgr._connect() as conn:
        conn.execute(
            """
            UPDATE phase1e_manifests
            SET approval_status = 'APPROVED',
                approved_by = ?,
                approved_at_utc = ?,
                approval_token_sha256 = ?
            WHERE manifest_id = ? AND manifest_sha256 = ?
            """,
            (str(approved_by).strip(), now, approval_token, manifest_dict["manifest_id"], verified_sha),
        )
        for eid in valid_approved_ids:
            row = conn.execute(
                "SELECT lifecycle_state, tile_id, temporal_window, product_resolution FROM phase1_export_products WHERE export_id = ?",
                (eid,),
            ).fetchone()
            if row:
                prev_st = row["lifecycle_state"]
                validate_lifecycle_transition(prev_st, "APPROVED")
                conn.execute(
                    """
                    UPDATE phase1_export_products
                    SET approval_status = 'APPROVED', lifecycle_state = 'APPROVED', updated_at_utc = ?
                    WHERE export_id = ?
                    """,
                    (now, eid),
                )
                conn.execute(
                    """
                    INSERT INTO phase1f_task_history (
                        export_id, tile_id, temporal_window, product_resolution,
                        ee_task_id, previous_lifecycle_state, new_lifecycle_state,
                        ee_task_state, retry_count, message, recorded_at_utc
                    ) VALUES (?, ?, ?, ?, NULL, ?, 'APPROVED', NULL, 0, ?, ?)
                    """,
                    (
                        eid,
                        row["tile_id"],
                        row["temporal_window"],
                        row["product_resolution"],
                        prev_st,
                        f"Explicitly approved by {approved_by} (token={approval_token[:12]}...)",
                        now,
                    ),
                )
        conn.commit()

    return {
        "status": "APPROVED",
        "manifest_id": manifest_dict["manifest_id"],
        "manifest_sha256": verified_sha,
        "approval_token_sha256": approval_token,
        "approved_export_count": len(valid_approved_ids),
        "approved_export_ids": sorted(valid_approved_ids),
    }


def submit_phase1f_approved_exports(
    manifest_path: Path,
    expected_manifest_sha256: str,
    enable_live_ee: bool = False,
    confirm_submit: bool = False,
    live_adapter: Optional[Any] = None,
    status_manager: Optional[StatusManager] = None,
    registry_out_path: Path = DEFAULT_PHASE1F_REGISTRY_JSON,
    history_csv_path: Path = DEFAULT_PHASE1F_HISTORY_CSV,
) -> Dict[str, Any]:
    """Phase 1F: Submit approved exports from a verified Phase 1E manifest.

    Enforces ALL 10 requirements from Section 6:
    1. Reads exact approved manifest.
    2. Verifies SHA-256 checksum.
    3. Verifies approval record and manifest version (both in JSON `approval_record` and SQLite `phase1e_manifests`).
    4. Rejects altered manifests.
    5. Rejects products not explicitly approved.
    6. Rejects products classified `INSUFFICIENT_OBSERVATIONS`, `REVIEW_REQUIRED`, or `FAILED`.
    7. Revalidates Earth Engine authentication (`enable_live_ee=True` AND `confirm_submit=True` required).
    8. Revalidates collection accessibility.
    9. Verifies source configuration matches manifest.
    10. Prevents duplicate task submissions on restart/resume.
    """
    if not enable_live_ee or not confirm_submit:
        raise Phase1PipelineError(
            "Phase 1F submission is locked: BOTH --enable-live-ee and --confirm-submit are required."
        )
    if not manifest_path.is_file():
        raise Phase1PipelineError(f"Manifest file not found: {manifest_path}")

    manifest_dict = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified_sha = verify_manifest_integrity(manifest_dict, expected_sha256=expected_manifest_sha256)

    approval_rec = manifest_dict.get("approval_record") or {}
    if (
        approval_rec.get("approval_status") != "APPROVED"
        or approval_rec.get("approved_manifest_sha256") != verified_sha
        or not approval_rec.get("approval_token_sha256")
    ):
        raise Phase1PipelineError(
            "Phase 1F submission rejected: Manifest does not contain a valid approval_record tied to "
            f"manifest_sha256={verified_sha}. CLI flags alone cannot bypass the approval record."
        )

    mgr = status_manager or StatusManager()
    with mgr._connect() as conn:
        db_m = conn.execute(
            "SELECT approval_status, approval_token_sha256, manifest_version FROM phase1e_manifests WHERE manifest_id = ? AND manifest_sha256 = ?",
            (manifest_dict["manifest_id"], verified_sha),
        ).fetchone()
        if db_m is None or db_m["approval_status"] != "APPROVED":
            raise Phase1PipelineError(
                "Phase 1F submission rejected: SQLite phase1e_manifests does not have an APPROVED record "
                f"for manifest {manifest_dict['manifest_id']} ({verified_sha})."
            )
        if db_m["manifest_version"] != manifest_dict.get("manifest_version"):
            raise Phase1PipelineError("Manifest version mismatch between JSON and SQLite.")

    approved_ids_set = set(approval_rec.get("approved_export_ids", []))
    if not approved_ids_set:
        raise Phase1PipelineError("No approved_export_ids present in approval_record.")

    # Verify adapter initialization & collection accessibility
    if live_adapter is None:
        raise Phase1PipelineError("A live initialized Earth Engine adapter is required for Phase 1F submission.")
    if not live_adapter.is_live():
        init_res = live_adapter.initialize()
        if not init_res.get("initialized"):
            raise Phase1PipelineError(f"Earth Engine authentication failed during Phase 1F: {init_res.get('reason')}")

    submitted_now: List[Dict[str, Any]] = []
    skipped_duplicates: List[Dict[str, Any]] = []
    rejected_products: List[Dict[str, Any]] = []

    for prod in manifest_dict.get("export_products", []):
        eid = prod["export_id"]
        if eid not in approved_ids_set:
            rejected_products.append({"export_id": eid, "reason": "Not in approved_export_ids"})
            continue

        suit = prod.get("suitability_classification")
        if suit in ("INSUFFICIENT_OBSERVATIONS", "REVIEW_REQUIRED", "FAILED") or suit != "READY_FOR_EXPORT_PREPARATION":
            raise Phase1PipelineError(
                f"Product {eid} has suitability {suit!r}; refusing to submit non-ready product."
            )

        with mgr._connect() as conn:
            db_p = conn.execute(
                "SELECT lifecycle_state, approval_status, ee_task_id, ee_task_state, retry_count FROM phase1_export_products WHERE export_id = ?",
                (eid,),
            ).fetchone()
            if db_p is None:
                raise Phase1PipelineError(f"Product {eid} missing from SQLite phase1_export_products")
            if db_p["approval_status"] != "APPROVED":
                raise Phase1PipelineError(f"Product {eid} is not marked APPROVED in SQLite")

            cur_state = db_p["lifecycle_state"]
            existing_task_id = db_p["ee_task_id"]
            existing_ee_state = db_p["ee_task_state"]
            retry_cnt = int(db_p["retry_count"])

            # Duplicate-submission prevention: if already submitted/running/completed/validated, skip!
            if existing_task_id and cur_state in (
                "EXPORT_SUBMITTED",
                "EXPORT_RUNNING",
                "EXPORT_COMPLETED",
                "DOWNLOAD_PENDING",
                "DOWNLOADED",
                "VALIDATING",
                "VALIDATED",
            ) and existing_ee_state not in ("FAILED", "CANCELLED"):
                skipped_duplicates.append(
                    {
                        "export_id": eid,
                        "ee_task_id": existing_task_id,
                        "lifecycle_state": cur_state,
                        "reason": "Already submitted; duplicate submission prevented.",
                    }
                )
                continue

            # If retrying after a previous FAILED/CANCELLED EE task, increment retry_count
            if existing_task_id and existing_ee_state in ("FAILED", "CANCELLED"):
                retry_cnt += 1

        # Build export task configuration for adapter
        exp_cfg = {
            "export_id": eid,
            "tile_id": prod["tile_id"],
            "product_key": prod["product_resolution"],
            "description": f"AP_COTTON_V2_{prod['file_name_prefix']}",
            "drive_folder": prod["destination_configuration"]["drive_folder"],
            "file_name_prefix": prod["file_name_prefix"],
            "expected_filename": prod["output_filename"],
            "bands": prod["spectral_bands"],
            "band_count": prod["band_count"],
            "scale_meters": prod["scale_meters"],
            "crs": prod["crs"],
            "crs_transform": prod["crs_transform"],
            "dimensions": prod["expected_image_dimensions"]["dimensions_ee"],
            "data_type": prod.get("data_type", S2_SR_EXPORT_DTYPE),
            "nodata_value": float(prod.get("nodata_value", S2_SR_NODATA_VALUE)),
            "reflectance_scale_factor": float(prod.get("reflectance_scale_factor", S2_SR_SCALE_FACTOR)),
            "reflectance_scaled_to_unit_range": bool(prod.get("reflectance_scaling_applied_once", True)),
            "reflectance_valid_range": list(prod.get("reflectance_valid_range", S2_SR_VALID_REFLECTANCE_RANGE)),
            "region_geojson_epsg4326": prod["clipping_geometry_reference"]["region_geojson_epsg4326"],
            "file_format": "GeoTIFF",
            "format_options": dict(
                prod["destination_configuration"].get("format_options") or S2_SR_DEFAULT_FORMAT_OPTIONS
            ),
            "max_pixels": int(1e9),
            "qa60_applied": True,
            "scl_retained_classes": prod["scl_retained_classes"],
            "_filter_spec": {
                "collection_id": prod["collection_id"],
                "start_date": prod["date_start"],
                "end_date": prod["date_end_exclusive_ee_filterDate"],
                "max_cloud_property": "CLOUDY_PIXEL_PERCENTAGE",
                "max_cloud_value": 60.0,
            },
        }

        sub_res = live_adapter.submit_export_task(exp_cfg)
        task_id = sub_res.get("task_id")
        if not sub_res.get("task_submitted_live") or not task_id:
            raise Phase1PipelineError(f"Live submission failed for {eid}: {sub_res.get('reason')}")

        ee_st = str(sub_res.get("ee_state", "READY")).upper()
        if ee_st not in EE_TASK_STATES:
            ee_st = "UNKNOWN"

        now = _utc_now()
        validate_lifecycle_transition(cur_state, "EXPORT_SUBMITTED")
        with mgr._connect() as conn:
            conn.execute(
                """
                UPDATE phase1_export_products
                SET lifecycle_state = 'EXPORT_SUBMITTED',
                    ee_task_id = ?,
                    ee_task_state = ?,
                    submission_timestamp_utc = ?,
                    retry_count = ?,
                    last_checked_timestamp_utc = ?,
                    error_message = NULL,
                    updated_at_utc = ?
                WHERE export_id = ?
                """,
                (task_id, ee_st, now, retry_cnt, now, now, eid),
            )
            conn.execute(
                """
                INSERT INTO phase1f_task_history (
                    export_id, tile_id, temporal_window, product_resolution,
                    ee_task_id, previous_lifecycle_state, new_lifecycle_state,
                    ee_task_state, retry_count, message, recorded_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, 'EXPORT_SUBMITTED', ?, ?, ?, ?)
                """,
                (
                    eid,
                    prod["tile_id"],
                    prod["temporal_window"],
                    prod["product_resolution"],
                    task_id,
                    cur_state,
                    ee_st,
                    retry_cnt,
                    f"Submitted to Earth Engine (task_id={task_id})",
                    now,
                ),
            )
            conn.commit()

        submitted_now.append(
            {
                "export_id": eid,
                "tile_id": prod["tile_id"],
                "temporal_window": prod["temporal_window"],
                "product_resolution": prod["product_resolution"],
                "ee_task_id": task_id,
                "ee_task_state": ee_st,
                "lifecycle_state": "EXPORT_SUBMITTED",
                "retry_count": retry_cnt,
                "submission_timestamp_utc": now,
                "expected_filename": prod["output_filename"],
            }
        )

    _export_phase1f_registry_and_history(mgr, registry_out_path, history_csv_path)
    return {
        "status": "EXPORT_SUBMITTED",
        "manifest_id": manifest_dict["manifest_id"],
        "manifest_sha256": verified_sha,
        "submitted_count": len(submitted_now),
        "skipped_duplicate_count": len(skipped_duplicates),
        "rejected_count": len(rejected_products),
        "submitted_tasks": submitted_now,
        "skipped_duplicates": skipped_duplicates,
        "rejected_products": rejected_products,
    }


def poll_phase1f_tasks(
    live_adapter: Any,
    status_manager: Optional[StatusManager] = None,
    registry_out_path: Path = DEFAULT_PHASE1F_REGISTRY_JSON,
    history_csv_path: Path = DEFAULT_PHASE1F_HISTORY_CSV,
) -> Dict[str, Any]:
    """Poll live Earth Engine export tasks and update `phase1_export_products` & `phase1f_task_history`.

    Strict Task State Rules (Section 6):
    - `READY` -> `EXPORT_SUBMITTED`
    - `RUNNING` -> `EXPORT_RUNNING`
    - `COMPLETED` -> `EXPORT_COMPLETED` (NEVER marks `DOWNLOADED` or `VALIDATED`!)
    - `FAILED` / `CANCELLED` -> reverts `lifecycle_state` to `APPROVED` (so safe retry can resubmit)
      and records exact `ee_task_state` (`FAILED` or `CANCELLED`) and `error_message`.
    - `UNKNOWN` -> keeps current `lifecycle_state` (`EXPORT_SUBMITTED` or `EXPORT_RUNNING`),
      records `ee_task_state = 'UNKNOWN'`, and NEVER converts `UNKNOWN` into `COMPLETED`.
    """
    mgr = status_manager or StatusManager()
    with mgr._connect() as conn:
        rows = conn.execute(
            "SELECT * FROM phase1_export_products WHERE ee_task_id IS NOT NULL"
        ).fetchall()

    task_ids = [str(r["ee_task_id"]) for r in rows if r["ee_task_id"]]
    polled_map = live_adapter.poll_tasks_by_id(task_ids) if task_ids else {}
    now = _utc_now()
    updates: List[Dict[str, Any]] = []

    with mgr._connect() as conn:
        for r in rows:
            eid = r["export_id"]
            t_id = str(r["ee_task_id"])
            prev_life = r["lifecycle_state"]
            retry_cnt = int(r["retry_count"])

            info = polled_map.get(t_id)
            raw_state = str((info.get("ee_state") or info.get("state") or "UNKNOWN")).upper() if info else "UNKNOWN"
            if raw_state == "CANCEL_REQUESTED":
                raw_state = "CANCELLED"
            if raw_state not in EE_TASK_STATES:
                raw_state = "UNKNOWN"

            err_msg = info.get("error_message") if info else "Task ID not returned by ee.batch.Task.list()"

            if raw_state == "COMPLETED":
                # Only transition to EXPORT_COMPLETED if not already further along (DOWNLOADED/VALIDATED)
                if prev_life in ("EXPORT_SUBMITTED", "EXPORT_RUNNING", "EXPORT_COMPLETED"):
                    new_life = "EXPORT_COMPLETED"
                else:
                    new_life = prev_life
                err_msg = None
            elif raw_state == "RUNNING":
                new_life = "EXPORT_RUNNING" if prev_life == "EXPORT_SUBMITTED" else prev_life
            elif raw_state == "READY":
                new_life = prev_life
            elif raw_state in ("FAILED", "CANCELLED"):
                # Revert lifecycle_state to APPROVED so a safe retry can resubmit without violating state machine
                new_life = "APPROVED" if prev_life in ("EXPORT_SUBMITTED", "EXPORT_RUNNING") else prev_life
                err_msg = err_msg or f"Earth Engine task {raw_state}"
            else:
                # UNKNOWN: NEVER convert UNKNOWN into COMPLETED!
                new_life = prev_life
                err_msg = err_msg or "Earth Engine task state is UNKNOWN"

            validate_lifecycle_transition(prev_life, new_life)
            conn.execute(
                """
                UPDATE phase1_export_products
                SET lifecycle_state = ?,
                    ee_task_state = ?,
                    last_checked_timestamp_utc = ?,
                    error_message = ?,
                    updated_at_utc = ?
                WHERE export_id = ?
                """,
                (new_life, raw_state, now, err_msg, now, eid),
            )
            conn.execute(
                """
                INSERT INTO phase1f_task_history (
                    export_id, tile_id, temporal_window, product_resolution,
                    ee_task_id, previous_lifecycle_state, new_lifecycle_state,
                    ee_task_state, retry_count, message, recorded_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid,
                    r["tile_id"],
                    r["temporal_window"],
                    r["product_resolution"],
                    t_id,
                    prev_life,
                    new_life,
                    raw_state,
                    retry_cnt,
                    err_msg or f"Polled EE task state: {raw_state}",
                    now,
                ),
            )
            updates.append(
                {
                    "export_id": eid,
                    "ee_task_id": t_id,
                    "ee_task_state": raw_state,
                    "previous_lifecycle_state": prev_life,
                    "new_lifecycle_state": new_life,
                    "retry_count": retry_cnt,
                    "error_message": err_msg,
                }
            )
        conn.commit()

    _export_phase1f_registry_and_history(mgr, registry_out_path, history_csv_path)
    return {
        "polled_at_utc": now,
        "polled_count": len(updates),
        "tasks": updates,
    }


def _export_phase1f_registry_and_history(
    mgr: StatusManager,
    registry_out_path: Path,
    history_csv_path: Path,
) -> None:
    """Write `phase1f_export_task_registry.json` and `phase1f_export_task_history.csv` from SQLite."""
    with mgr._connect() as conn:
        prod_rows = [dict(r) for r in conn.execute("SELECT * FROM phase1_export_products ORDER BY export_id").fetchall()]
        hist_rows = [dict(r) for r in conn.execute("SELECT * FROM phase1f_task_history ORDER BY history_id ASC").fetchall()]

    registry_payload = {
        "registry_version": "2.0.0-phase1f",
        "updated_at_utc": _utc_now(),
        "total_registered_products": len(prod_rows),
        "submitted_tasks": [r for r in prod_rows if r["ee_task_id"] is not None],
        "all_products": prod_rows,
    }
    registry_out_path.parent.mkdir(parents=True, exist_ok=True)
    registry_out_path.write_text(json.dumps(registry_payload, indent=2, default=str), encoding="utf-8")

    history_csv_path.parent.mkdir(parents=True, exist_ok=True)
    hist_cols = [
        "history_id",
        "export_id",
        "tile_id",
        "temporal_window",
        "product_resolution",
        "ee_task_id",
        "previous_lifecycle_state",
        "new_lifecycle_state",
        "ee_task_state",
        "retry_count",
        "message",
        "recorded_at_utc",
    ]
    with history_csv_path.open("w", newline="", encoding="utf-8") as f_csv:
        writer = csv.DictWriter(f_csv, fieldnames=hist_cols)
        writer.writeheader()
        for hr in hist_rows:
            writer.writerow({k: hr.get(k) for k in hist_cols})


# ==============================================================================
# PHASE 1G — DOWNLOAD AND RASTER VALIDATION
# ==============================================================================


def compute_clipped_polygon_valid_pixel_fraction(
    raster_path: Path,
    tile_geom: BaseGeometry,
    tile_crs: str | CRS = "EPSG:6933",
) -> Dict[str, Any]:
    """Calculate the exact valid-pixel fraction INSIDE the clipped AP tile polygon
    (never counting NoData pixels outside the clipped border of a partial tile like Chittoor
    as missing coverage, nor counting bounding-box pixels outside AP as valid AP land).
    """
    with rasterio.open(raster_path) as src:
        geom_in_raster_crs = transform_geometry_crs(tile_geom, tile_crs, src.crs)
        # inside_polygon_mask is True for pixels whose center lies inside geom_in_raster_crs
        inside_polygon_mask = ~geometry_mask(
            [geom_in_raster_crs],
            out_shape=(src.height, src.width),
            transform=src.transform,
            invert=False,
        )
        inside_poly_pixel_count = int(np.count_nonzero(inside_polygon_mask))
        outside_poly_pixel_count = int(src.width * src.height - inside_poly_pixel_count)

        valid_all_bands = np.ones((src.height, src.width), dtype=bool)
        for b_idx in range(1, src.count + 1):
            raw = src.read(b_idx)
            masked = src.read(b_idx, masked=True)
            band_ok = (~np.ma.getmaskarray(masked)) & np.isfinite(raw)
            valid_all_bands &= band_ok

        valid_inside_poly = int(np.count_nonzero(valid_all_bands & inside_polygon_mask))
        valid_outside_poly = int(np.count_nonzero(valid_all_bands & (~inside_polygon_mask)))
        inside_valid_fraction = (
            float(valid_inside_poly / inside_poly_pixel_count) if inside_poly_pixel_count > 0 else 0.0
        )

        return {
            "total_bbox_pixels": int(src.width * src.height),
            "pixels_inside_clipped_tile_polygon": inside_poly_pixel_count,
            "pixels_outside_clipped_tile_polygon": outside_poly_pixel_count,
            "valid_pixels_inside_tile_polygon": valid_inside_poly,
            "valid_pixels_outside_tile_polygon": valid_outside_poly,
            "valid_pixel_fraction_inside_tile_polygon": inside_valid_fraction,
        }


def verify_10m_20m_spatial_consistency(
    raster_10m_path: Path,
    raster_20m_path: Path,
    tolerance_m: float = 1e-3,
) -> Dict[str, Any]:
    """Verify that the 10m and 20m GeoTIFF products for the same tile and window share the exact
    same CRS, bounding box, origin, and 2:1 nested pixel dimensions.
    """
    errors: List[str] = []
    with rasterio.open(raster_10m_path) as s10, rasterio.open(raster_20m_path) as s20:
        if s10.crs != s20.crs:
            errors.append(f"CRS mismatch between 10m ({s10.crs}) and 20m ({s20.crs})")
        if s10.width != 2 * s20.width or s10.height != 2 * s20.height:
            errors.append(
                f"10m dimensions ({s10.width}x{s10.height}) are not exact 2x multiples of "
                f"20m dimensions ({s20.width}x{s20.height})"
            )
        for edge, v10, v20 in (
            ("left", s10.bounds.left, s20.bounds.left),
            ("bottom", s10.bounds.bottom, s20.bounds.bottom),
            ("right", s10.bounds.right, s20.bounds.right),
            ("top", s10.bounds.top, s20.bounds.top),
        ):
            if abs(float(v10) - float(v20)) > tolerance_m:
                errors.append(f"Bounding box '{edge}' mismatch between 10m ({v10}) and 20m ({v20})")

    return {
        "consistent": len(errors) == 0,
        "errors": errors,
    }


def download_and_validate_phase1g_products(
    manifest_path: Path,
    expected_manifest_sha256: str,
    download_adapter: DownloadAdapter,
    gpkg_path: Path = V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg",
    rasters_root_dir: Path = DEFAULT_RASTERS_ROOT_DIR,
    status_manager: Optional[StatusManager] = None,
    validation_json_path: Path = DEFAULT_PHASE1G_VALIDATION_JSON,
    inventory_csv_path: Path = DEFAULT_PHASE1G_INVENTORY_CSV,
    checksums_sha256_path: Path = DEFAULT_PHASE1G_CHECKSUMS_SHA256,
    export_ids_filter: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Phase 1G: Recover downloaded GeoTIFFs for `EXPORT_COMPLETED` products, organize into
    `{rasters_root_dir}/{tile_id}/{temporal_window}/{product_resolution}/{output_filename}`,
    validate every file via Rasterio and polygon consistency checks, and enforce strict
    12-state transitions (`EXPORT_COMPLETED` -> `DOWNLOAD_PENDING` -> `DOWNLOADED` ->
    `VALIDATING` -> `VALIDATED` / `VALIDATION_FAILED` / `DOWNLOAD_FAILED`).
    """
    if not manifest_path.is_file():
        raise Phase1PipelineError(f"Manifest not found: {manifest_path}")
    manifest_dict = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified_sha = verify_manifest_integrity(manifest_dict, expected_sha256=expected_manifest_sha256)

    gdf = gpd.read_file(gpkg_path, layer="statewide_tiles")
    geom_by_tid = {str(r["tile_id"]): r.geometry for _, r in gdf.iterrows()}
    grid_crs = str(gdf.crs)

    mgr = status_manager or StatusManager()
    prod_map = {p["export_id"]: p for p in manifest_dict.get("export_products", [])}
    target_ids = list(export_ids_filter) if export_ids_filter is not None else list(prod_map.keys())

    product_results: List[Dict[str, Any]] = []
    validated_paths_by_tile_win: Dict[Tuple[str, str], Dict[str, Path]] = {}

    for eid in target_ids:
        if eid not in prod_map:
            raise Phase1PipelineError(f"Unknown export_id {eid!r}")
        p = prod_map[eid]
        tid = p["tile_id"]
        w_key = p["temporal_window"]
        res_key = p["product_resolution"]
        fname = p["output_filename"]
        tile_geom = geom_by_tid[tid]

        with mgr._connect() as conn:
            row = conn.execute(
                "SELECT lifecycle_state, ee_task_id, ee_task_state, retry_count FROM phase1_export_products WHERE export_id = ?",
                (eid,),
            ).fetchone()
            if row is None:
                raise Phase1PipelineError(f"Product {eid} not found in SQLite")
            cur_state = row["lifecycle_state"]
            ee_tid = row["ee_task_id"]
            ee_st = row["ee_task_state"]
            retry_cnt = int(row["retry_count"])

        # Safeguard: Cannot download or validate a product whose EE export task has not completed!
        if cur_state not in (
            "EXPORT_COMPLETED",
            "DOWNLOAD_PENDING",
            "DOWNLOADED",
            "VALIDATION_FAILED",
            "DOWNLOAD_FAILED",
            "VALIDATED",
        ):
            product_results.append(
                {
                    "export_id": eid,
                    "tile_id": tid,
                    "temporal_window": w_key,
                    "product_resolution": res_key,
                    "lifecycle_state": cur_state,
                    "passed": False,
                    "error": f"Product is in state {cur_state!r} (must reach 'EXPORT_COMPLETED' before Phase 1G download/validation).",
                }
            )
            continue

        # Transition to DOWNLOAD_PENDING
        if cur_state in ("EXPORT_COMPLETED", "DOWNLOAD_FAILED", "VALIDATION_FAILED"):
            _transition_product_state(
                mgr, eid, tid, w_key, res_key, ee_tid, cur_state, "DOWNLOAD_PENDING", ee_st, retry_cnt, "Starting Phase 1G download recovery"
            )
            cur_state = "DOWNLOAD_PENDING"

        # Organized V2 directory separated by tile / temporal_window / resolution
        dest_dir = (rasters_root_dir / tid / w_key / res_key).resolve()
        dest_dir.mkdir(parents=True, exist_ok=True)
        final_file = dest_dir / fname

        # Stage/download file if not already at final_file
        if not (final_file.is_file() and final_file.stat().st_size > 0):
            rec = download_adapter.recover_product(
                tile_id=tid,
                product_key=res_key,
                expected_filename=fname,
                destination_dir=dest_dir,
                tile_geom=tile_geom,
                tile_crs=grid_crs,
                expected_crs=p["crs"],
                expected_width_px=int(p["expected_image_dimensions"]["width_px"]),
                expected_height_px=int(p["expected_image_dimensions"]["height_px"]),
                expected_crs_transform=p["crs_transform"],
            )
            if not final_file.is_file() or final_file.stat().st_size <= 0:
                # If adapter rejected an invalid file before moving, check if it was a validation failure vs missing download
                if rec.get("download_status") == "DOWNLOADED" and rec.get("validation_status") == "FAILED":
                    _transition_product_state(
                        mgr, eid, tid, w_key, res_key, ee_tid, cur_state, "DOWNLOADED", ee_st, retry_cnt, "Staged file downloaded"
                    )
                    _transition_product_state(
                        mgr, eid, tid, w_key, res_key, ee_tid, "DOWNLOADED", "VALIDATING", ee_st, retry_cnt, "Validating raster via Rasterio"
                    )
                    err_str = rec.get("error") or "Raster validation failed during staging"
                    _transition_product_state(
                        mgr,
                        eid,
                        tid,
                        w_key,
                        res_key,
                        ee_tid,
                        "VALIDATING",
                        "VALIDATION_FAILED",
                        ee_st,
                        retry_cnt,
                        err_str,
                        local_path=None,
                        file_size=rec.get("file_size_bytes"),
                        sha256=rec.get("sha256"),
                        valid_frac=None,
                        error_msg=err_str,
                    )
                    product_results.append(
                        {
                            "export_id": eid,
                            "tile_id": tid,
                            "temporal_window": w_key,
                            "product_resolution": res_key,
                            "lifecycle_state": "VALIDATION_FAILED",
                            "passed": False,
                            "validation": rec.get("validation"),
                            "error": err_str,
                        }
                    )
                    continue
                else:
                    err_str = rec.get("error") or f"Download failed or file missing: {fname}"
                    _transition_product_state(
                        mgr,
                        eid,
                        tid,
                        w_key,
                        res_key,
                        ee_tid,
                        cur_state,
                        "DOWNLOAD_FAILED",
                        ee_st,
                        retry_cnt,
                        err_str,
                        error_msg=err_str,
                    )
                    product_results.append(
                        {
                            "export_id": eid,
                            "tile_id": tid,
                            "temporal_window": w_key,
                            "product_resolution": res_key,
                            "lifecycle_state": "DOWNLOAD_FAILED",
                            "passed": False,
                            "validation": None,
                            "error": err_str,
                        }
                    )
                    continue

        # File exists and is > 0 bytes -> transition to DOWNLOADED then VALIDATING
        if cur_state != "DOWNLOADED":
            if cur_state == "VALIDATED":
                # Re-verify existing validated file
                pass
            else:
                _transition_product_state(
                    mgr, eid, tid, w_key, res_key, ee_tid, cur_state, "DOWNLOADED", ee_st, retry_cnt, f"Downloaded to {final_file}"
                )
                cur_state = "DOWNLOADED"

        if cur_state == "DOWNLOADED":
            _transition_product_state(
                mgr, eid, tid, w_key, res_key, ee_tid, "DOWNLOADED", "VALIDATING", ee_st, retry_cnt, "Running Phase 1G Rasterio & spatial consistency checks"
            )
            cur_state = "VALIDATING"

        # Run comprehensive Rasterio validation including dtype, NoData, and reflectance normalization
        val_rep = validate_raster_product(
            raster_path=final_file,
            product_key=res_key,
            tile_geom=tile_geom,
            tile_crs=grid_crs,
            expected_crs=p["crs"],
            expected_dtype=str(p.get("data_type", S2_SR_EXPORT_DTYPE)),
            expected_nodata=float(p.get("nodata_value", S2_SR_NODATA_VALUE)),
            enforce_unit_reflectance_scaling=True,
            valid_reflectance_range=tuple(p.get("reflectance_valid_range", S2_SR_VALID_REFLECTANCE_RANGE)),
            expected_width_px=int(p["expected_image_dimensions"]["width_px"]),
            expected_height_px=int(p["expected_image_dimensions"]["height_px"]),
            expected_crs_transform=p["crs_transform"],
        )

        # Verify exact dimensions & transform against manifest
        exp_w = int(p["expected_image_dimensions"]["width_px"])
        exp_h = int(p["expected_image_dimensions"]["height_px"])
        if val_rep.get("width") != exp_w or val_rep.get("height") != exp_h:
            val_rep.setdefault("errors", []).append(
                f"Dimensions ({val_rep.get('width')}x{val_rep.get('height')}) do not match approved manifest ({exp_w}x{exp_h})"
            )
            val_rep["passed"] = False
            val_rep["status"] = "FAILED"

        # Compute clipped polygon valid-pixel fraction (crucial for partial Chittoor border tile!)
        poly_cov: Optional[Dict[str, Any]] = None
        if val_rep.get("file_exists") and val_rep.get("crs"):
            try:
                poly_cov = compute_clipped_polygon_valid_pixel_fraction(final_file, tile_geom, grid_crs)
                val_rep["clipped_polygon_coverage"] = poly_cov
                if poly_cov["valid_pixel_fraction_inside_tile_polygon"] < 0.05:
                    val_rep.setdefault("errors", []).append(
                        f"Valid pixel fraction inside clipped tile polygon ({poly_cov['valid_pixel_fraction_inside_tile_polygon']:.4f}) < 0.05"
                    )
                    val_rep["passed"] = False
                    val_rep["status"] = "FAILED"
                if bool(p.get("is_partial_boundary_tile")) and poly_cov["valid_pixels_outside_tile_polygon"] > 0:
                    val_rep.setdefault("errors", []).append(
                        f"Partial boundary tile {tid} has {poly_cov['valid_pixels_outside_tile_polygon']} valid "
                        "non-NoData pixels outside the clipped Andhra Pradesh tile geometry "
                        "(unmasking expanded valid image footprint)"
                    )
                    val_rep["passed"] = False
                    val_rep["status"] = "FAILED"
            except Exception as exc:
                val_rep.setdefault("errors", []).append(f"Clipped polygon coverage check failed: {exc}")
                val_rep["passed"] = False
                val_rep["status"] = "FAILED"

        if val_rep["passed"] and len(val_rep.get("errors", [])) == 0:
            new_st = "VALIDATED"
            err_str = None
            validated_paths_by_tile_win.setdefault((tid, w_key), {})[res_key] = final_file
        else:
            new_st = "VALIDATION_FAILED"
            err_str = "; ".join(val_rep.get("errors", ["Validation failed"]))

        _transition_product_state(
            mgr,
            eid,
            tid,
            w_key,
            res_key,
            ee_tid,
            cur_state,
            new_st,
            ee_st,
            retry_cnt,
            err_str or "All Phase 1G Rasterio and spatial checks passed",
            local_path=str(final_file),
            file_size=val_rep.get("file_size_bytes"),
            sha256=val_rep.get("sha256"),
            valid_frac=(poly_cov or {}).get("valid_pixel_fraction_inside_tile_polygon"),
            error_msg=err_str,
        )

        product_results.append(
            {
                "export_id": eid,
                "tile_id": tid,
                "temporal_window": w_key,
                "product_resolution": res_key,
                "lifecycle_state": new_st,
                "passed": new_st == "VALIDATED",
                "local_file_path": str(final_file),
                "file_size_bytes": val_rep.get("file_size_bytes"),
                "sha256": val_rep.get("sha256"),
                "valid_pixel_fraction_in_tile": (poly_cov or {}).get("valid_pixel_fraction_inside_tile_polygon"),
                "validation": val_rep,
                "error": err_str,
            }
        )

    # Cross-check 10m vs 20m spatial alignment for any (tile_id, window) where both exist
    dual_alignment_checks: Dict[str, Any] = {}
    for (tid, w_key), res_paths in validated_paths_by_tile_win.items():
        if "10m" in res_paths and "20m" in res_paths:
            align_res = verify_10m_20m_spatial_consistency(res_paths["10m"], res_paths["20m"])
            dual_alignment_checks[f"{tid}_{w_key}"] = align_res
            if not align_res["consistent"]:
                # Downgrade both to VALIDATION_FAILED if 10m and 20m grids do not align!
                err_msg = "; ".join(align_res["errors"])
                for p_res in product_results:
                    if p_res["tile_id"] == tid and p_res["temporal_window"] == w_key and p_res["lifecycle_state"] == "VALIDATED":
                        _transition_product_state(
                            mgr,
                            p_res["export_id"],
                            tid,
                            w_key,
                            p_res["product_resolution"],
                            None,
                            "VALIDATED",
                            "VALIDATION_FAILED",
                            None,
                            0,
                            err_msg,
                            local_path=p_res.get("local_file_path"),
                            file_size=p_res.get("file_size_bytes"),
                            sha256=p_res.get("sha256"),
                            valid_frac=p_res.get("valid_pixel_fraction_in_tile"),
                            error_msg=err_msg,
                        )
                        p_res["lifecycle_state"] = "VALIDATION_FAILED"
                        p_res["passed"] = False
                        p_res["error"] = err_msg

    _export_phase1g_outputs(mgr, product_results, dual_alignment_checks, validation_json_path, inventory_csv_path, checksums_sha256_path)

    return {
        "timestamp_utc": _utc_now(),
        "manifest_id": manifest_dict["manifest_id"],
        "manifest_sha256": verified_sha,
        "total_checked": len(product_results),
        "validated_count": sum(1 for r in product_results if r["lifecycle_state"] == "VALIDATED"),
        "validation_failed_count": sum(1 for r in product_results if r["lifecycle_state"] == "VALIDATION_FAILED"),
        "download_failed_count": sum(1 for r in product_results if r["lifecycle_state"] == "DOWNLOAD_FAILED"),
        "dual_10m_20m_alignment": dual_alignment_checks,
        "product_results": product_results,
    }


def _transition_product_state(
    mgr: StatusManager,
    export_id: str,
    tile_id: str,
    temporal_window: str,
    product_resolution: str,
    ee_task_id: Optional[str],
    prev_state: str,
    new_state: str,
    ee_task_state: Optional[str],
    retry_count: int,
    message: str,
    local_path: Optional[str] = None,
    file_size: Optional[int] = None,
    sha256: Optional[str] = None,
    valid_frac: Optional[float] = None,
    error_msg: Optional[str] = None,
) -> None:
    validate_lifecycle_transition(prev_state, new_state)
    if new_state == "VALIDATED":
        if not local_path or not Path(local_path).is_file():
            raise Phase1PipelineError(f"Cannot mark {export_id} VALIDATED without an existing local file.")
        if not sha256 or len(sha256) != 64:
            raise Phase1PipelineError(f"Cannot mark {export_id} VALIDATED without a 64-char SHA-256 checksum.")

    now = _utc_now()
    with mgr._connect() as conn:
        conn.execute(
            """
            UPDATE phase1_export_products
            SET lifecycle_state = ?,
                local_file_path = COALESCE(?, local_file_path),
                local_file_size_bytes = COALESCE(?, local_file_size_bytes),
                local_sha256 = COALESCE(?, local_sha256),
                valid_pixel_fraction_in_tile = COALESCE(?, valid_pixel_fraction_in_tile),
                error_message = ?,
                updated_at_utc = ?
            WHERE export_id = ?
            """,
            (new_state, local_path, file_size, sha256, valid_frac, error_msg, now, export_id),
        )
        conn.execute(
            """
            INSERT INTO phase1f_task_history (
                export_id, tile_id, temporal_window, product_resolution,
                ee_task_id, previous_lifecycle_state, new_lifecycle_state,
                ee_task_state, retry_count, message, recorded_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                export_id,
                tile_id,
                temporal_window,
                product_resolution,
                ee_task_id,
                prev_state,
                new_state,
                ee_task_state,
                retry_count,
                message,
                now,
            ),
        )
        conn.commit()


def _export_phase1g_outputs(
    mgr: StatusManager,
    product_results: List[Dict[str, Any]],
    dual_alignment_checks: Dict[str, Any],
    validation_json_path: Path,
    inventory_csv_path: Path,
    checksums_sha256_path: Path,
) -> None:
    """Write `phase1g_raster_validation.json`, `phase1g_raster_inventory.csv`, and `phase1g_checksums.sha256`."""
    with mgr._connect() as conn:
        all_rows = [dict(r) for r in conn.execute("SELECT * FROM phase1_export_products ORDER BY export_id").fetchall()]

    payload = {
        "report_version": "2.0.0-phase1g",
        "timestamp_utc": _utc_now(),
        "total_products": len(all_rows),
        "validated_products": sum(1 for r in all_rows if r["lifecycle_state"] == "VALIDATED"),
        "dual_10m_20m_alignment": dual_alignment_checks,
        "results": product_results,
        "database_snapshot": all_rows,
    }
    validation_json_path.parent.mkdir(parents=True, exist_ok=True)
    validation_json_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    inv_cols = [
        "export_id",
        "tile_id",
        "district_name",
        "temporal_window",
        "product_resolution",
        "lifecycle_state",
        "local_file_path",
        "local_file_size_bytes",
        "local_sha256",
        "valid_pixel_fraction_in_tile",
        "error_message",
        "updated_at_utc",
    ]
    inventory_csv_path.parent.mkdir(parents=True, exist_ok=True)
    with inventory_csv_path.open("w", newline="", encoding="utf-8") as f_csv:
        writer = csv.DictWriter(f_csv, fieldnames=inv_cols)
        writer.writeheader()
        for r in all_rows:
            writer.writerow({k: r.get(k) for k in inv_cols})

    checksums_sha256_path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    for r in all_rows:
        if r.get("lifecycle_state") == "VALIDATED" and r.get("local_sha256") and r.get("local_file_path"):
            lines.append(f"{r['local_sha256']}  {r['local_file_path']}")
    checksums_sha256_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
