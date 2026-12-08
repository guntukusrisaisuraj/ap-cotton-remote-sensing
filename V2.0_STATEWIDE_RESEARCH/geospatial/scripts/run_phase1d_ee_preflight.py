"""Phase 1D Read-Only Earth Engine Preflight & Sentinel-2 Data Availability Inspector.

Inspects the five selected Andhra Pradesh pilot tiles (`AP_TILE_R0000_C0015`,
`AP_TILE_R0000_C0016`, `AP_TILE_R0000_C0017`, `AP_TILE_R0001_C0014`, `AP_TILE_R0001_C0015`)
from `geospatial/outputs/statewide_tile_grid_v2.gpkg`, verifies geometry and CRS transformations
(`EPSG:6933` -> `EPSG:32644` and `EPSG:4326`), checks Earth Engine API installation and
authentication, and performs a strictly read-only live probe of `COPERNICUS/S2_SR_HARMONIZED`
when network/authentication is available.

Safety Rules:
- Strictly READ-ONLY: never creates or submits Earth Engine export tasks.
- Never downloads satellite imagery.
- Never prints or logs OAuth tokens, credentials, or private keys.
- Never fabricates scene counts, acquisition dates, or clear-pixel statistics when offline or
  when authentication/network access fails.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.metadata as importlib_metadata
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence
import urllib.request

import geopandas as gpd
import numpy as np
import pyogrio
from pyproj import CRS, Transformer
import shapely
from shapely.geometry import Polygon

V2_ROOT = Path(__file__).resolve().parent.parent.parent
if str(V2_ROOT) not in sys.path:
    sys.path.insert(0, str(V2_ROOT))

from config.settings import ProcessingConfig, load_config
from processing.geometry.geometry_utils import (
    compute_tile_areas,
    compute_tile_bounds,
    shapely_to_ee_geojson,
    transform_geometry_crs,
    validate_polygon_or_multipolygon,
)
from processing.satellite.sentinel2_pipeline import (
    BANDS_10M,
    BANDS_20M,
    QA60_CIRRUS_CLOUD_BIT,
    QA60_OPAQUE_CLOUD_BIT,
    build_collection_filter_spec,
    build_export_task_configs,
)

SELECTED_PILOT_TILE_IDS: Tuple[str, ...] = (
    "AP_TILE_R0000_C0015",
    "AP_TILE_R0000_C0016",
    "AP_TILE_R0000_C0017",
    "AP_TILE_R0001_C0014",
    "AP_TILE_R0001_C0015",
)

DEFAULT_GPKG_PATH = V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg"
DEFAULT_JSON_REPORT_PATH = V2_ROOT / "geospatial" / "outputs" / "phase1d_ee_preflight_report.json"


def check_ee_environment_and_auth(
    cloud_project: Optional[str] = None,
    attempt_live_init: bool = True,
) -> Dict[str, Any]:
    """Check Earth Engine Python API installation, credential file presence (never contents),
    network reachability, and `ee.Initialize()` + `ee.Number(1).getInfo() == 1`.
    """
    result: Dict[str, Any] = {
        "earthengine_api_installed": False,
        "earthengine_api_version": None,
        "credentials_file_exists": False,
        "credentials_path_checked": None,
        "cloud_project_configured": cloud_project
        or os.environ.get("EE_CLOUD_PROJECT")
        or os.environ.get("GOOGLE_CLOUD_PROJECT"),
        "network_reachable": False,
        "network_probe_error": None,
        "ee_initialized": False,
        "ee_init_error": None,
        "ee_init_error_type": None,
        "api_probe_passed": False,
        "api_probe_value": None,
        "api_probe_error": None,
        "collection_accessible": False,
        "collection_access_error": None,
        "auth_classification": "AUTHENTICATION_FAILED",
    }

    try:
        ee_version = importlib_metadata.version("earthengine-api")
        result["earthengine_api_installed"] = True
        result["earthengine_api_version"] = ee_version
    except Exception as exc:
        result["ee_init_error"] = f"earthengine-api package not installed: {exc}"
        return result

    # Check standard EE credentials path by existence ONLY (never read contents)
    ee_cred_path = Path.home() / ".config" / "earthengine" / "credentials"
    result["credentials_path_checked"] = str(ee_cred_path)
    result["credentials_file_exists"] = bool(ee_cred_path.is_file() and ee_cred_path.stat().st_size > 0)

    if not attempt_live_init:
        result["ee_init_error"] = "Live initialization skipped (--offline-only)."
        return result

    # Quick HTTPS reachability check to earthengine.googleapis.com
    try:
        req = urllib.request.Request("https://earthengine.googleapis.com", method="HEAD")
        with urllib.request.urlopen(req, timeout=5) as resp:
            result["network_reachable"] = True
    except urllib.error.HTTPError:
        # An HTTP 404/403 from Google servers proves outbound HTTPS/DNS is reachable
        result["network_reachable"] = True
    except Exception as net_exc:
        result["network_reachable"] = False
        result["network_probe_error"] = f"{type(net_exc).__name__}: {net_exc}"

    try:
        import ee

        proj = result["cloud_project_configured"]
        if proj:
            ee.Initialize(project=proj)
        else:
            ee.Initialize()
        result["ee_initialized"] = True
    except Exception as init_exc:
        result["ee_initialized"] = False
        result["ee_init_error_type"] = type(init_exc).__name__
        result["ee_init_error"] = f"{type(init_exc).__name__}: {init_exc}"
        return result

    try:
        import ee

        val = ee.Number(1).getInfo()
        result["api_probe_value"] = val
        result["api_probe_passed"] = val == 1
        if val != 1:
            result["api_probe_error"] = f"Expected ee.Number(1).getInfo() == 1, got {val!r}"
            return result
    except Exception as probe_exc:
        result["api_probe_passed"] = False
        result["api_probe_error"] = f"{type(probe_exc).__name__}: {probe_exc}"
        return result

    try:
        import ee

        first_img = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").limit(1).size().getInfo()
        result["collection_accessible"] = int(first_img) >= 1
        if result["collection_accessible"]:
            result["auth_classification"] = "AUTHENTICATED_AND_READY"
        else:
            result["auth_classification"] = "COLLECTION_ACCESS_FAILED"
            result["collection_access_error"] = "COPERNICUS/S2_SR_HARMONIZED returned 0 images on global limit(1) probe."
    except Exception as col_exc:
        result["collection_accessible"] = False
        result["auth_classification"] = "COLLECTION_ACCESS_FAILED"
        result["collection_access_error"] = f"{type(col_exc).__name__}: {col_exc}"

    return result


def inspect_selected_tiles_and_crs(
    gpkg_path: Path,
    tile_ids: Sequence[str],
    config: ProcessingConfig,
) -> Dict[str, Any]:
    """Verify the 5 selected pilot tiles in `statewide_tile_grid_v2.gpkg`, inspect their
    geometries, and audit the CRS conversion (`EPSG:6933` -> `EPSG:32644` and `EPSG:4326`).
    """
    if not gpkg_path.is_file():
        raise FileNotFoundError(f"Statewide tile grid GeoPackage not found: {gpkg_path}")

    layers = [str(r[0]) for r in pyogrio.list_layers(gpkg_path)]
    if "statewide_tiles" not in layers:
        raise ValueError(f"Layer 'statewide_tiles' missing from {gpkg_path}; found {layers}")

    gdf = gpd.read_file(gpkg_path, layer="statewide_tiles")
    grid_crs = str(gdf.crs)

    tile_inspections: List[Dict[str, Any]] = []
    missing_tiles: List[str] = []
    duplicate_tiles: List[str] = []

    for tid in tile_ids:
        matches = gdf[gdf["tile_id"].astype(str) == str(tid)]
        count = len(matches)
        if count == 0:
            missing_tiles.append(tid)
            continue
        if count > 1:
            duplicate_tiles.append(tid)
            continue

        row = matches.iloc[0]
        geom_6933 = validate_polygon_or_multipolygon(row.geometry, f"tile_{tid}_epsg6933")
        geom_32644 = transform_geometry_crs(geom_6933, grid_crs, config.projected_metric_crs)
        geom_4326 = transform_geometry_crs(geom_6933, grid_crs, "EPSG:4326")
        ee_geojson = shapely_to_ee_geojson(geom_6933, source_crs=grid_crs)

        # Round-trip displacement check: transform 4326 and 32644 back to 6933 and measure symmetric difference & centroid shift
        roundtrip_from_32644 = transform_geometry_crs(geom_32644, config.projected_metric_crs, grid_crs)
        roundtrip_from_4326 = transform_geometry_crs(geom_4326, "EPSG:4326", grid_crs)

        centroid_shift_32644_m = float(geom_6933.centroid.distance(roundtrip_from_32644.centroid))
        centroid_shift_4326_m = float(geom_6933.centroid.distance(roundtrip_from_4326.centroid))
        sym_diff_32644_m2 = float(geom_6933.symmetric_difference(roundtrip_from_32644).area)
        sym_diff_4326_m2 = float(geom_6933.symmetric_difference(roundtrip_from_4326).area)

        bounds_6933 = compute_tile_bounds(geom_6933, grid_crs)
        bounds_32644 = compute_tile_bounds(geom_32644, config.projected_metric_crs)
        bounds_4326 = compute_tile_bounds(geom_4326, "EPSG:4326")
        areas = compute_tile_areas(geom_6933, grid_crs, config.projected_metric_crs, config.equal_area_crs)

        # Expected pixel dimensions in EPSG:32644 at 10m and 20m
        width_32644_m = bounds_32644["maxx"] - bounds_32644["minx"]
        height_32644_m = bounds_32644["maxy"] - bounds_32644["miny"]
        px_10m_w = int(np.ceil(width_32644_m / 10.0))
        px_10m_h = int(np.ceil(height_32644_m / 10.0))
        px_20m_w = int(np.ceil(width_32644_m / 20.0))
        px_20m_h = int(np.ceil(height_32644_m / 20.0))

        # Check dummy export task configs for 10m and 20m separation
        dummy_comp = {
            "scene_count": 1,
            "qa60_applied": True,
            "scl_policy": config.scl_policy.to_dict(),
        }
        exp_cfgs = build_export_task_configs(
            tile_id=tid,
            tile_geom=geom_6933,
            composite_spec=dummy_comp,
            config=config,
            tile_crs=grid_crs,
        )

        tile_inspections.append(
            {
                "tile_id": tid,
                "exists_uniquely_in_gpkg": True,
                "row_idx": int(row["row_idx"]),
                "col_idx": int(row["col_idx"]),
                "geometry_type": geom_6933.geom_type,
                "is_valid_geometry": bool(geom_6933.is_valid),
                "grid_crs": grid_crs,
                "export_crs": config.projected_metric_crs,
                "fully_contained_in_ap": bool(row["fully_contained_in_ap"]),
                "is_partial_boundary_tile": bool(row["is_partial_boundary_tile"]),
                "nominal_cell_area_ha": float(row["nominal_cell_area_ha"]),
                "tile_area_equal_area_ha": float(areas["area_equal_area_ha"]),
                "tile_area_equal_area_m2": float(areas["area_equal_area_m2"]),
                "tile_area_export_crs_ha": float(areas["area_projected_ha"]),
                "tile_area_export_crs_m2": float(areas["area_projected_m2"]),
                "crs_area_distortion_pct": float(areas["relative_difference_pct"]),
                "ap_coverage_fraction": float(row["state_coverage_fraction"]),
                "primary_district_id": (
                    str(row["dominant_district_id"])
                    if row["dominant_district_id"] is not None and str(row["dominant_district_id"]) != "nan"
                    else None
                ),
                "primary_district_name": (
                    str(row["dominant_district_name"])
                    if row["dominant_district_name"] is not None and str(row["dominant_district_name"]) != "nan"
                    else None
                ),
                "primary_district_fraction": float(row["dominant_district_pct"]) / 100.0,
                "district_count": int(row["intersecting_district_count"]),
                "district_assignment_method": str(row["district_assignment_method"]),
                "bounds_epsg6933": bounds_6933,
                "bounds_epsg32644": bounds_32644,
                "bounds_epsg4326": bounds_4326,
                "reprojection_audit": {
                    "centroid_shift_6933_to_32644_roundtrip_m": centroid_shift_32644_m,
                    "centroid_shift_6933_to_4326_roundtrip_m": centroid_shift_4326_m,
                    "symmetric_diff_32644_roundtrip_m2": sym_diff_32644_m2,
                    "symmetric_diff_4326_roundtrip_m2": sym_diff_4326_m2,
                    "ee_geojson_type": ee_geojson["type"],
                    "ee_geojson_even_odd": ee_geojson["evenOdd"],
                    "displaced_or_expanded": bool(
                        centroid_shift_32644_m > 1e-3 or centroid_shift_4326_m > 1e-3 or sym_diff_4326_m2 > 1.0
                    ),
                },
                "export_product_verification": {
                    "10m": {
                        "bands": exp_cfgs["10m"]["bands"],
                        "scale_meters": exp_cfgs["10m"]["scale_meters"],
                        "crs": exp_cfgs["10m"]["crs"],
                        "expected_filename": exp_cfgs["10m"]["expected_filename"],
                        "approx_bbox_pixels": {"width_px": px_10m_w, "height_px": px_10m_h},
                    },
                    "20m": {
                        "bands": exp_cfgs["20m"]["bands"],
                        "scale_meters": exp_cfgs["20m"]["scale_meters"],
                        "crs": exp_cfgs["20m"]["crs"],
                        "expected_filename": exp_cfgs["20m"]["expected_filename"],
                        "approx_bbox_pixels": {"width_px": px_20m_w, "height_px": px_20m_h},
                    },
                },
            }
        )

    # Also identify top full-interior agricultural/cotton-district candidate tiles in statewide_tile_grid_v2.gpkg
    # for comparative recommendation (since R0000_C0015..R0001_C0015 are all southern border slivers!)
    cotton_districts = ["Kurnool", "Guntur", "Anantapur", "Prakasam", "Krishna"]
    recommended_interior_candidates: List[Dict[str, Any]] = []
    full_interior_gdf = gdf[
        (gdf["fully_contained_in_ap"] == True) & (gdf["is_multi_district_tile"] == False)
    ].copy()
    for dist_name in cotton_districts:
        dist_matches = full_interior_gdf[full_interior_gdf["dominant_district_name"] == dist_name]
        if len(dist_matches) > 0:
            # Pick a central interior tile in that district
            mid_pos = len(dist_matches) // 2
            r_cand = dist_matches.iloc[mid_pos]
            recommended_interior_candidates.append(
                {
                    "tile_id": str(r_cand["tile_id"]),
                    "row_idx": int(r_cand["row_idx"]),
                    "col_idx": int(r_cand["col_idx"]),
                    "primary_district_name": str(r_cand["dominant_district_name"]),
                    "tile_area_ha": float(r_cand["intersected_area_ha"]),
                    "fully_contained_in_ap": bool(r_cand["fully_contained_in_ap"]),
                    "is_partial_boundary_tile": bool(r_cand["is_partial_boundary_tile"]),
                    "bounds_epsg4326": {
                        "min_lon": float(r_cand["wgs84_min_lon"]),
                        "min_lat": float(r_cand["wgs84_min_lat"]),
                        "max_lon": float(r_cand["wgs84_max_lon"]),
                        "max_lat": float(r_cand["wgs84_max_lat"]),
                    },
                }
            )

    return {
        "gpkg_path": str(gpkg_path),
        "total_tiles_in_gpkg": len(gdf),
        "full_interior_tiles_in_gpkg": int((gdf["fully_contained_in_ap"] == True).sum()),
        "partial_boundary_tiles_in_gpkg": int((gdf["is_partial_boundary_tile"] == True).sum()),
        "requested_tile_ids": list(tile_ids),
        "missing_tile_ids": missing_tiles,
        "duplicate_tile_ids": duplicate_tiles,
        "all_five_exist_uniquely": len(missing_tiles) == 0 and len(duplicate_tiles) == 0 and len(tile_inspections) == len(tile_ids),
        "selected_tile_inspections": tile_inspections,
        "alternative_full_interior_cotton_district_candidates": recommended_interior_candidates,
    }


def query_live_ee_tile_availability(
    tile_info: Dict[str, Any],
    gpkg_gdf: gpd.GeoDataFrame,
    config: ProcessingConfig,
    compute_clear_pixel_stats: bool = True,
) -> Dict[str, Any]:
    """Query live `COPERNICUS/S2_SR_HARMONIZED` for a single tile geometry (read-only).

    Only called when `check_ee_environment_and_auth()` confirms `ee_initialized=True` and
    `collection_accessible=True`.
    """
    import ee

    tid = tile_info["tile_id"]
    row = gpkg_gdf[gpkg_gdf["tile_id"].astype(str) == tid].iloc[0]
    geom_6933 = row.geometry
    filter_spec = build_collection_filter_spec(
        tile_id=tid,
        tile_geom=geom_6933,
        config=config,
        tile_crs=str(gpkg_gdf.crs),
    )

    ee_geom = ee.Geometry(filter_spec["ee_geometry_geojson"])
    col = (
        ee.ImageCollection(config.collection_id)
        .filterBounds(ee_geom)
        .filterDate(config.start_date, config.end_date)
        .filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", float(config.max_cloud_Assessment)))
    )

    scene_count = int(col.size().getInfo())
    if scene_count == 0:
        return {
            "tile_id": tid,
            "query_executed_live": True,
            "scene_count": 0,
            "unique_acquisition_date_count": 0,
            "unique_acquisition_dates": [],
            "earliest_acquisition_date": None,
            "latest_acquisition_date": None,
            "max_temporal_gap_days": None,
            "cloud_pct_min": None,
            "cloud_pct_median": None,
            "cloud_pct_max": None,
            "scl_available": False,
            "qa60_available": False,
            "required_10m_bands_available": False,
            "required_20m_bands_available": False,
            "missing_bands": list(BANDS_10M) + list(BANDS_20M),
            "clear_pixel_coverage_fraction": None,
            "usable_observations_after_masking": 0,
            "ee_error": None,
        }

    scene_ids = [str(x) for x in (col.aggregate_array("system:index").getInfo() or [])]
    cloud_vals = [float(x) for x in (col.aggregate_array("CLOUDY_PIXEL_PERCENTAGE").getInfo() or []) if x is not None]
    first_bands = [str(b) for b in (col.first().bandNames().getInfo() or [])]

    acq_dates_sorted = sorted(
        {
            f"{s[:4]}-{s[4:6]}-{s[6:8]}"
            for s in scene_ids
            if len(s) >= 8 and s[:8].isdigit()
        }
    )

    # Calculate temporal gaps in days between unique acquisition dates
    gaps_days: List[int] = []
    if len(acq_dates_sorted) >= 2:
        parsed_dates = [datetime.strptime(d, "%Y-%m-%d").date() for d in acq_dates_sorted]
        gaps_days = [(parsed_dates[i + 1] - parsed_dates[i]).days for i in range(len(parsed_dates) - 1)]

    req_10m = all(b in first_bands for b in BANDS_10M)
    req_20m = all(b in first_bands for b in BANDS_20M)
    missing_bands = [b for b in (*BANDS_10M, *BANDS_20M, "SCL") if b not in first_bands]
    scl_avail = "SCL" in first_bands
    qa60_avail = "QA60" in first_bands

    clear_cov_fraction: Optional[float] = None
    usable_obs_count: Optional[int] = None
    if compute_clear_pixel_stats and scl_avail:
        retained_classes = list(config.scl_policy.retained_classes)

        def _add_clear_mask(img: Any) -> Any:
            scl = img.select("SCL")
            scl_ok = scl.remap(retained_classes, [1] * len(retained_classes), 0).eq(1)
            comb = scl_ok
            if qa60_avail and config.use_qa60_if_available:
                qa = img.select("QA60")
                op_ok = qa.bitwiseAnd(1 << QA60_OPAQUE_CLOUD_BIT).eq(0)
                ci_ok = qa.bitwiseAnd(1 << QA60_CIRRUS_CLOUD_BIT).eq(0)
                comb = comb.And(op_ok).And(ci_ok)
            return comb.rename("clear_mask")

        clear_col = col.map(_add_clear_mask)
        # Composite clear coverage fraction over the tile at 20m (SCL native resolution)
        any_clear_img = clear_col.max().unmask(0)
        mean_dict = any_clear_img.reduceRegion(
            reducer=ee.Reducer.mean(),
            geometry=ee_geom,
            scale=20,
            crs=config.projected_metric_crs,
            maxPixels=int(1e8),
        ).getInfo()
        if mean_dict and mean_dict.get("clear_mask") is not None:
            clear_cov_fraction = round(float(mean_dict["clear_mask"]), 6)

        # Mean clear observation count per pixel across the window
        sum_clear_img = clear_col.sum()
        obs_dict = sum_clear_img.reduceRegion(
            reducer=ee.Reducer.mean(),
            geometry=ee_geom,
            scale=20,
            crs=config.projected_metric_crs,
            maxPixels=int(1e8),
        ).getInfo()
        if obs_dict and obs_dict.get("clear_mask") is not None:
            usable_obs_count = round(float(obs_dict["clear_mask"]), 2)

    return {
        "tile_id": tid,
        "query_executed_live": True,
        "scene_count": scene_count,
        "scene_ids": scene_ids,
        "unique_acquisition_date_count": len(acq_dates_sorted),
        "unique_acquisition_dates": acq_dates_sorted,
        "earliest_acquisition_date": acq_dates_sorted[0] if acq_dates_sorted else None,
        "latest_acquisition_date": acq_dates_sorted[-1] if acq_dates_sorted else None,
        "temporal_gaps_days": gaps_days,
        "max_temporal_gap_days": max(gaps_days) if gaps_days else None,
        "cloud_pct_min": round(float(np.min(cloud_vals)), 2) if cloud_vals else None,
        "cloud_pct_median": round(float(np.median(cloud_vals)), 2) if cloud_vals else None,
        "cloud_pct_max": round(float(np.max(cloud_vals)), 2) if cloud_vals else None,
        "scl_available": scl_avail,
        "qa60_available": qa60_avail,
        "required_10m_bands_available": req_10m,
        "required_20m_bands_available": req_20m,
        "missing_bands": missing_bands,
        "clear_pixel_coverage_fraction": clear_cov_fraction,
        "mean_usable_clear_observations_per_pixel": usable_obs_count,
        "ee_error": None,
    }


def classify_pilot_tile(
    tile_geom_info: Dict[str, Any],
    auth_info: Dict[str, Any],
    live_obs: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Classify each of the five pilot tiles into one of the 6 required statuses:
    - READY_FOR_EXPORT_PREPARATION
    - INSUFFICIENT_IMAGERY
    - AUTHENTICATION_FAILED
    - COLLECTION_ACCESS_FAILED
    - GEOMETRY_ERROR
    - REVIEW_REQUIRED
    """
    tid = tile_geom_info["tile_id"]
    reasons: List[str] = []

    if not tile_geom_info.get("is_valid_geometry") or tile_geom_info["reprojection_audit"]["displaced_or_expanded"]:
        return {
            "tile_id": tid,
            "classification": "GEOMETRY_ERROR",
            "Secondary_Design_Flag": "REVIEW_REQUIRED",
            "reasons": ["Tile geometry failed validity or CRS round-trip displacement audit."],
        }

    # Check if tile is an extreme boundary sliver or lacks ADM2 district assignment
    geom_review_notes: List[str] = []
    area_ha = float(tile_geom_info["tile_area_equal_area_ha"])
    if tile_geom_info["is_partial_boundary_tile"]:
        geom_review_notes.append(
            f"Tile is a partial southern state-border sliver ({area_ha:.4f} ha = "
            f"{100.0 * tile_geom_info['ap_coverage_fraction']:.3f}% of a 10,000 ha nominal tile)."
        )
    if tile_geom_info["primary_district_name"] is None:
        geom_review_notes.append(
            "Tile lies in an ADM1-vs-ADM2 border sliver (0.4872 ha) outside the ADM2 district polygon union."
        )

    if not auth_info.get("ee_initialized") or not auth_info.get("api_probe_passed"):
        reasons.append(
            f"Earth Engine authentication/initialization failed in current environment: {auth_info.get('ee_init_error') or auth_info.get('api_probe_error')}"
        )
        if geom_review_notes:
            reasons.extend(geom_review_notes)
        return {
            "tile_id": tid,
            "classification": "AUTHENTICATION_FAILED",
            "geometry_suitability_status": "REVIEW_REQUIRED" if geom_review_notes else "SUITABLE",
            "reasons": reasons,
        }

    if not auth_info.get("collection_accessible"):
        reasons.append(
            f"Earth Engine initialized, but collection access failed: {auth_info.get('collection_access_error')}"
        )
        return {
            "tile_id": tid,
            "classification": "COLLECTION_ACCESS_FAILED",
            "geometry_suitability_status": "REVIEW_REQUIRED" if geom_review_notes else "SUITABLE",
            "reasons": reasons,
        }

    if live_obs is None or live_obs.get("ee_error"):
        reasons.append(f"Live collection query error: {live_obs.get('ee_error') if live_obs else 'Not executed'}")
        return {
            "tile_id": tid,
            "classification": "COLLECTION_ACCESS_FAILED",
            "geometry_suitability_status": "REVIEW_REQUIRED" if geom_review_notes else "SUITABLE",
            "reasons": reasons,
        }

    if live_obs["scene_count"] == 0 or live_obs["unique_acquisition_date_count"] < 2:
        reasons.append(
            f"Insufficient Sentinel-2 imagery in window ({live_obs['scene_count']} scenes, "
            f"{live_obs['unique_acquisition_date_count']} unique dates)."
        )
        return {
            "tile_id": tid,
            "classification": "INSUFFICIENT_IMAGERY",
            "geometry_suitability_status": "REVIEW_REQUIRED" if geom_review_notes else "SUITABLE",
            "reasons": reasons,
        }

    if not live_obs["scl_available"] or not live_obs["required_10m_bands_available"] or not live_obs["required_20m_bands_available"]:
        reasons.append(f"Missing required Sentinel-2 bands: {live_obs['missing_bands']}")
        return {
            "tile_id": tid,
            "classification": "REVIEW_REQUIRED",
            "geometry_suitability_status": "REVIEW_REQUIRED",
            "reasons": reasons,
        }

    if area_ha < 500.0 or tile_geom_info["primary_district_name"] is None:
        reasons.extend(geom_review_notes)
        reasons.append(
            "Although Sentinel-2 scenes cover this footprint, the tile is a small southern border sliver "
            "and should be reviewed before serving as a primary cotton benchmark tile."
        )
        return {
            "tile_id": tid,
            "classification": "REVIEW_REQUIRED",
            "geometry_suitability_status": "REVIEW_REQUIRED",
            "reasons": reasons,
        }

    reasons.append(
        f"Verified {live_obs['scene_count']} scenes across {live_obs['unique_acquisition_date_count']} unique dates "
        f"with all 10m/20m/SCL bands available."
    )
    if geom_review_notes:
        reasons.extend(geom_review_notes)

    return {
        "tile_id": tid,
        "classification": "READY_FOR_EXPORT_PREPARATION",
        "geometry_suitability_status": "PARTIAL_BORDER_TILE" if tile_geom_info["is_partial_boundary_tile"] else "FULL_INTERIOR_TILE",
        "reasons": reasons,
    }


def run_phase1d_preflight(
    gpkg_path: Path = DEFAULT_GPKG_PATH,
    tile_ids: Sequence[str] = SELECTED_PILOT_TILE_IDS,
    start_date: str = "2024-09-01",
    end_date: str = "2024-11-30",
    max_cloud_pct: float = 60.0,
    cloud_project: Optional[str] = None,
    attempt_live_ee: bool = True,
    output_json_path: Path = DEFAULT_JSON_REPORT_PATH,
) -> Dict[str, Any]:
    """Execute the complete Phase 1D read-only preflight and write the machine-readable JSON report."""
    cfg = load_config(
        overrides={
            "start_date": start_date,
            "end_date": end_date,
            "max_cloud_Assessment": max_cloud_pct,
        }
    )

    # 1. Inspect tiles & CRS transformations from statewide_tile_grid_v2.gpkg
    grid_inspection = inspect_selected_tiles_and_crs(gpkg_path, tile_ids, cfg)

    # 2. Check Earth Engine API installation, credentials, and live initialization
    auth_report = check_ee_environment_and_auth(
        cloud_project=cloud_project,
        attempt_live_init=attempt_live_ee,
    )

    # 3. Query live Sentinel-2 availability if authenticated & accessible
    live_tile_observations: Dict[str, Dict[str, Any]] = {}
    if auth_report["ee_initialized"] and auth_report["collection_accessible"]:
        gpkg_gdf = gpd.read_file(gpkg_path, layer="statewide_tiles")
        for t_info in grid_inspection["selected_tile_inspections"]:
            tid = t_info["tile_id"]
            try:
                live_tile_observations[tid] = query_live_ee_tile_availability(
                    tile_info=t_info,
                    gpkg_gdf=gpkg_gdf,
                    config=cfg,
                    compute_clear_pixel_stats=True,
                )
            except Exception as exc:
                live_tile_observations[tid] = {
                    "tile_id": tid,
                    "query_executed_live": False,
                    "scene_count": None,
                    "unique_acquisition_date_count": None,
                    "unique_acquisition_dates": [],
                    "earliest_acquisition_date": None,
                    "latest_acquisition_date": None,
                    "cloud_pct_min": None,
                    "cloud_pct_median": None,
                    "cloud_pct_max": None,
                    "scl_available": None,
                    "qa60_available": None,
                    "required_10m_bands_available": None,
                    "required_20m_bands_available": None,
                    "clear_pixel_coverage_fraction": None,
                    "ee_error": f"{type(exc).__name__}: {exc}",
                }
    else:
        for t_info in grid_inspection["selected_tile_inspections"]:
            tid = t_info["tile_id"]
            live_tile_observations[tid] = {
                "tile_id": tid,
                "query_executed_live": False,
                "scene_count": None,
                "unique_acquisition_date_count": None,
                "unique_acquisition_dates": [],
                "earliest_acquisition_date": None,
                "latest_acquisition_date": None,
                "cloud_pct_min": None,
                "cloud_pct_median": None,
                "cloud_pct_max": None,
                "scl_available": None,
                "qa60_available": None,
                "required_10m_bands_available": None,
                "required_20m_bands_available": None,
                "clear_pixel_coverage_fraction": None,
                "ee_error": auth_report.get("ee_init_error") or auth_report.get("collection_access_error"),
            }

    # 4. Classify each of the 5 tiles
    tile_classifications: List[Dict[str, Any]] = []
    for t_info in grid_inspection["selected_tile_inspections"]:
        tid = t_info["tile_id"]
        obs = live_tile_observations.get(tid)
        cls_res = classify_pilot_tile(t_info, auth_report, obs)
        tile_classifications.append(cls_res)

    report: Dict[str, Any] = {
        "report_version": "2.0.0-phase1d",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "read_only_execution": True,
        "exports_submitted": 0,
        "tasks_created": 0,
        "rasters_downloaded": 0,
        "pilot_parameters": {
            "collection_id": cfg.collection_id,
            "start_date": cfg.start_date,
            "end_date": cfg.end_date,
            "max_cloud_pct": float(cfg.max_cloud_Assessment),
            "grid_crs": cfg.equal_area_crs,
            "export_crs": cfg.projected_metric_crs,
            "bands_10m": list(BANDS_10M),
            "bands_20m": list(BANDS_20M),
            "scl_policy": cfg.scl_policy.to_dict(),
            "qa60_policy": {
                "use_qa60_if_available": cfg.use_qa60_if_available,
                "opaque_cloud_bit": QA60_OPAQUE_CLOUD_BIT,
                "cirrus_cloud_bit": QA60_CIRRUS_CLOUD_BIT,
                "historical_availability_assumed": False,
            },
        },
        "authentication_and_api_probe": auth_report,
        "grid_and_crs_inspection": grid_inspection,
        "live_sentinel2_observations": live_tile_observations,
        "tile_classifications": tile_classifications,
    }

    output_json_path.parent.mkdir(parents=True, exist_ok=True)
    output_json_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AP Cotton V2.0 - Phase 1D Read-Only Live Earth Engine Preflight Inspector"
    )
    parser.add_argument("--tile-grid", type=Path, default=DEFAULT_GPKG_PATH, help="Path to statewide_tile_grid_v2.gpkg")
    parser.add_argument(
        "--tile-ids",
        type=str,
        default=",".join(SELECTED_PILOT_TILE_IDS),
        help="Comma-separated list of 5 pilot tile IDs",
    )
    parser.add_argument("--start-date", type=str, default="2024-09-01", help="Initial date window start (YYYY-MM-DD)")
    parser.add_argument("--end-date", type=str, default="2024-11-30", help="Initial date window end (YYYY-MM-DD)")
    parser.add_argument("--max-cloud-pct", type=float, default=60.0, help="Max CLOUDY_PIXEL_PERCENTAGE filter")
    parser.add_argument("--project", type=str, default=None, help="Optional Google Cloud Project ID for ee.Initialize")
    parser.add_argument("--offline-only", action="store_true", help="Skip live ee.Initialize() attempt")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=DEFAULT_JSON_REPORT_PATH,
        help="Output path for machine-readable Phase 1D JSON report",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    tids = [t.strip() for t in args.tile_ids.split(",") if t.strip()]
    report = run_phase1d_preflight(
        gpkg_path=args.tile_grid.resolve(),
        tile_ids=tids,
        start_date=args.start_date,
        end_date=args.end_date,
        max_cloud_pct=args.max_cloud_pct,
        cloud_project=args.project,
        attempt_live_ee=not args.offline_only,
        output_json_path=args.output_json.resolve(),
    )
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
