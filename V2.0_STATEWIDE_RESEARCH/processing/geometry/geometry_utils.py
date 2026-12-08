"""Geospatial geometry utilities for AP Cotton Detection System V2.0.

Implements:
- Polygon and MultiPolygon validation (rejects empty, invalid, degenerate, or non-polygonal geometries).
- Explicit CRS transformation via PyProj (prohibits degree-based area computation).
- Shapely-to-Earth-Engine geometry serialization (GeoJSON EPSG:4326 exterior/interior rings,
  never calling `.geometry()` on a Shapely Polygon).
- Tile bounds and projected/equal-area metric area calculations.
- District intersection area calculation and dominant district selection using actual intersection area
  (never mixing Pandas index labels with positional `.iloc` indexes).
- Andhra Pradesh boundary containment checks (distinguishing `intersects` from `fully_contained`).
- Pairwise tile overlap checks with configurable area tolerance.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import CRS, Transformer
import shapely
from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.validation import explain_validity


class GeometryError(ValueError):
    """Raised when a geometry or CRS operation fails scientific validation."""


def validate_polygon_or_multipolygon(geom: Any, name: str = "geometry") -> Polygon | MultiPolygon:
    """Validate that `geom` is a non-empty, valid Shapely Polygon or MultiPolygon."""
    if geom is None or not isinstance(geom, BaseGeometry):
        raise GeometryError(f"{name} must be a Shapely geometry instance; got {type(geom).__name__}")
    if geom.is_empty:
        raise GeometryError(f"{name} is empty")
    if not isinstance(geom, (Polygon, MultiPolygon)):
        raise GeometryError(f"{name} must be a Polygon or MultiPolygon; got {geom.geom_type}")
    if not geom.is_valid:
        reason = explain_validity(geom)
        raise GeometryError(f"{name} is topologically invalid: {reason}")
    if geom.area <= 0.0:
        raise GeometryError(f"{name} has zero or non-positive planar area ({geom.area})")

    # Verify all coordinates are finite
    coords_check = mapping(geom)
    if not _all_coords_finite(coords_check.get("coordinates", [])):
        raise GeometryError(f"{name} contains non-finite (NaN/Inf) coordinates")

    return geom


def _all_coords_finite(coords: Any) -> bool:
    if isinstance(coords, (int, float, np.number)):
        return bool(np.isfinite(coords))
    if isinstance(coords, (list, tuple)):
        return bool(coords) and all(_all_coords_finite(c) for c in coords)
    return False


def transform_geometry_crs(
    geom: BaseGeometry,
    source_crs: str | CRS,
    target_crs: str | CRS,
) -> Polygon | MultiPolygon:
    """Transform a validated Polygon/MultiPolygon from `source_crs` to `target_crs` using always_xy=True."""
    validated = validate_polygon_or_multipolygon(geom, "input_geometry")
    try:
        src = CRS.from_user_input(source_crs)
        dst = CRS.from_user_input(target_crs)
    except Exception as exc:
        raise GeometryError(f"Invalid CRS specification ({source_crs!r} -> {target_crs!r}): {exc}") from exc

    if src == dst:
        return validated

    transformer = Transformer.from_crs(src, dst, always_xy=True)
    transformed = shapely.transform(
        validated,
        lambda coords: np.column_stack(transformer.transform(coords[:, 0], coords[:, 1])),
    )
    return validate_polygon_or_multipolygon(transformed, "transformed_geometry")


def _ring_to_lonlat_list(ring_coords: Any) -> List[List[float]]:
    coords: List[List[float]] = []
    for pt in ring_coords:
        lon, lat = float(pt[0]), float(pt[1])
        if not (np.isfinite(lon) and np.isfinite(lat)):
            raise GeometryError(f"Non-finite coordinate in ring: ({lon}, {lat})")
        if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
            raise GeometryError(
                f"Coordinate ({lon}, {lat}) out of WGS84 [lon in -180..180, lat in -90..90] bounds; "
                "ensure CRS transformation to EPSG:4326 and (lon, lat) coordinate order."
            )
        coords.append([lon, lat])
    if len(coords) < 4:
        raise GeometryError(f"LinearRing must have at least 4 coordinates; got {len(coords)}")
    if coords[0] != coords[-1]:
        coords.append(list(coords[0]))
    return coords


def shapely_to_ee_geojson(
    geom: BaseGeometry,
    source_crs: str | CRS = "EPSG:4326",
) -> Dict[str, Any]:
    """Serialize a Shapely Polygon or MultiPolygon into a validated GeoJSON dict in EPSG:4326.

    Never calls `.geometry()` on a Shapely Polygon. Explicitly transforms to EPSG:4326 if
    `source_crs` is different, validates [longitude, latitude] ordering, and preserves holes.
    """
    if hasattr(geom, "geometry") and callable(getattr(geom, "geometry")):
        raise GeometryError("Passed object appears to be a GeoSeries/EE object; expected a Shapely Polygon/MultiPolygon")

    geom_wgs84 = transform_geometry_crs(geom, source_crs, "EPSG:4326")

    if isinstance(geom_wgs84, Polygon):
        exterior = _ring_to_lonlat_list(geom_wgs84.exterior.coords)
        interiors = [_ring_to_lonlat_list(r.coords) for r in geom_wgs84.interiors]
        return {
            "type": "Polygon",
            "coordinates": [exterior, *interiors],
            "evenOdd": True,
        }
    if isinstance(geom_wgs84, MultiPolygon):
        poly_coords = []
        for poly in geom_wgs84.geoms:
            ext = _ring_to_lonlat_list(poly.exterior.coords)
            ints = [_ring_to_lonlat_list(r.coords) for r in poly.interiors]
            poly_coords.append([ext, *ints])
        return {
            "type": "MultiPolygon",
            "coordinates": poly_coords,
            "evenOdd": True,
        }
    raise GeometryError(f"Unsupported geometry type after transformation: {geom_wgs84.geom_type}")


def shapely_to_ee_geometry(
    geom: BaseGeometry,
    source_crs: str | CRS = "EPSG:4326",
    ee_geometry_factory: Optional[Callable[[Dict[str, Any]], Any]] = None,
) -> Any:
    """Convert a Shapely Polygon/MultiPolygon into an Earth Engine geometry (or injected adapter).

    By default, if `ee_geometry_factory` is provided, invokes `ee_geometry_factory(geojson_dict)`.
    This enables full offline unit testing without triggering network or OAuth calls.
    """
    geojson_dict = shapely_to_ee_geojson(geom, source_crs=source_crs)
    if ee_geometry_factory is not None:
        return ee_geometry_factory(geojson_dict)
    return geojson_dict


def compute_tile_bounds(geom: BaseGeometry, source_crs: str | CRS = "EPSG:4326") -> Dict[str, float]:
    """Compute validated bounding box (minx, miny, maxx, maxy) for a tile geometry."""
    validated = validate_polygon_or_multipolygon(geom, "tile_geometry")
    _ = CRS.from_user_input(source_crs)
    minx, miny, maxx, maxy = (float(x) for x in validated.bounds)
    if not (minx < maxx and miny < maxy):
        raise GeometryError(f"Degenerate tile bounds: ({minx}, {miny}, {maxx}, {maxy})")
    return {"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy}


def compute_tile_areas(
    geom: BaseGeometry,
    source_crs: str | CRS = "EPSG:4326",
    projected_crs: str | CRS = "EPSG:32644",
    equal_area_crs: str | CRS = "EPSG:6933",
) -> Dict[str, float]:
    """Compute tile area in both projected metric CRS (e.g. UTM 44N) and equal-area CRS (EPSG:6933).

    Explicitly rejects geographic (degree-based) CRS for area calculation.
    """
    proj_crs_obj = CRS.from_user_input(projected_crs)
    eq_crs_obj = CRS.from_user_input(equal_area_crs)
    if proj_crs_obj.is_geographic:
        raise GeometryError(f"projected_crs ({projected_crs}) is geographic; degree-based area is prohibited")
    if eq_crs_obj.is_geographic:
        raise GeometryError(f"equal_area_crs ({equal_area_crs}) is geographic; degree-based area is prohibited")

    geom_proj = transform_geometry_crs(geom, source_crs, proj_crs_obj)
    geom_eq = transform_geometry_crs(geom, source_crs, eq_crs_obj)

    area_proj_m2 = float(geom_proj.area)
    area_eq_m2 = float(geom_eq.area)
    diff_pct = 100.0 * abs(area_proj_m2 - area_eq_m2) / area_eq_m2 if area_eq_m2 > 0 else 0.0

    return {
        "projected_crs": str(proj_crs_obj),
        "equal_area_crs": str(eq_crs_obj),
        "area_projected_m2": area_proj_m2,
        "area_projected_ha": area_proj_m2 / 10000.0,
        "area_equal_area_m2": area_eq_m2,
        "area_equal_area_ha": area_eq_m2 / 10000.0,
        "relative_difference_pct": diff_pct,
    }


def calculate_district_intersections(
    tile_geom: BaseGeometry,
    districts_gdf: gpd.GeoDataFrame,
    tile_crs: str | CRS = "EPSG:4326",
    equal_area_crs: str | CRS = "EPSG:6933",
    district_name_col: str = "shapeName",
    district_id_col: Optional[str] = "shapeID",
) -> List[Dict[str, Any]]:
    """Calculate exact intersection areas between a tile geometry and administrative districts.

    Uses an equal-area/projected metric CRS and iterates safely over rows without confusing
    Pandas index labels (`.loc` / `idxmax`) with positional `.iloc` indexes.
    """
    validated_tile = validate_polygon_or_multipolygon(tile_geom, "tile_geom")
    if districts_gdf is None or len(districts_gdf) == 0:
        raise GeometryError("districts_gdf is empty or None")
    if districts_gdf.crs is None:
        raise GeometryError("districts_gdf is missing a valid CRS")
    if district_name_col not in districts_gdf.columns:
        raise GeometryError(f"districts_gdf lacks required column {district_name_col!r}")

    eq_crs = CRS.from_user_input(equal_area_crs)
    if eq_crs.is_geographic:
        raise GeometryError(f"equal_area_crs ({equal_area_crs}) must be projected metric, not geographic")

    tile_eq = transform_geometry_crs(validated_tile, tile_crs, eq_crs)
    tile_area_m2 = float(tile_eq.area)
    districts_eq = districts_gdf.to_crs(eq_crs)

    intersections: List[Dict[str, Any]] = []
    # Use explicit row iteration on reset-index or named attributes so non-contiguous Pandas indices never break
    for idx_label, row in districts_eq.iterrows():
        d_geom = row.geometry
        if d_geom is None or d_geom.is_empty:
            continue
        if not tile_eq.intersects(d_geom):
            continue
        inter_geom = tile_eq.intersection(d_geom)
        inter_area = float(inter_geom.area) if not inter_geom.is_empty else 0.0
        if inter_area <= 0.0:
            continue
        d_name = str(row[district_name_col])
        d_id = (
            str(row[district_id_col])
            if (district_id_col and district_id_col in districts_eq.columns and pd.notna(row[district_id_col]))
            else d_name
        )
        intersections.append(
            {
                "pandas_index_label": idx_label,
                "district_id": d_id,
                "district_name": d_name,
                "intersection_area_m2": inter_area,
                "tile_coverage_fraction": inter_area / tile_area_m2 if tile_area_m2 > 0 else 0.0,
            }
        )

    intersections.sort(key=lambda x: (-x["intersection_area_m2"], x["district_name"]))
    return intersections


def select_dominant_district(
    tile_geom: BaseGeometry,
    districts_gdf: gpd.GeoDataFrame,
    tile_crs: str | CRS = "EPSG:4326",
    equal_area_crs: str | CRS = "EPSG:6933",
    district_name_col: str = "shapeName",
    district_id_col: Optional[str] = "shapeID",
    boundary_crossing_min_fraction: float = 1e-4,
) -> Dict[str, Any]:
    """Select the dominant district by largest actual intersection area and flag boundary-crossing tiles."""
    intersections = calculate_district_intersections(
        tile_geom=tile_geom,
        districts_gdf=districts_gdf,
        tile_crs=tile_crs,
        equal_area_crs=equal_area_crs,
        district_name_col=district_name_col,
        district_id_col=district_id_col,
    )
    if not intersections:
        return {
            "dominant_district_id": None,
            "dominant_district_name": None,
            "dominant_area_m2": 0.0,
            "dominant_fraction": 0.0,
            "intersecting_district_count": 0,
            "intersecting_district_names": [],
            "is_boundary_crossing_districts": False,
            "intersections": [],
        }

    significant = [
        item for item in intersections if item["tile_coverage_fraction"] >= boundary_crossing_min_fraction
    ] or [intersections[0]]
    dominant = significant[0]

    return {
        "dominant_district_id": dominant["district_id"],
        "dominant_district_name": dominant["district_name"],
        "dominant_area_m2": dominant["intersection_area_m2"],
        "dominant_fraction": dominant["tile_coverage_fraction"],
        "intersecting_district_count": len(significant),
        "intersecting_district_names": [item["district_name"] for item in significant],
        "is_boundary_crossing_districts": len(significant) > 1,
        "intersections": significant,
    }


def check_ap_boundary_containment(
    tile_geom: BaseGeometry,
    state_geom_or_gdf: BaseGeometry | gpd.GeoDataFrame,
    tile_crs: str | CRS = "EPSG:4326",
    state_crs: str | CRS = "EPSG:4326",
    equal_area_crs: str | CRS = "EPSG:6933",
    containment_tolerance_fraction: float = 1e-4,
) -> Dict[str, Any]:
    """Check whether a tile intersects Andhra Pradesh vs. is fully contained within Andhra Pradesh.

    Explicitly distinguishes:
    - `intersects_state`: True if intersection area > 0.
    - `fully_contained_in_state`: True only if the tile lies inside the state boundary within
      `containment_tolerance_fraction` (e.g., 99.99% of tile area inside state).
    - `is_state_border_tile`: True if the tile intersects the state but is not fully contained.
    """
    validated_tile = validate_polygon_or_multipolygon(tile_geom, "tile_geom")
    eq_crs = CRS.from_user_input(equal_area_crs)
    if eq_crs.is_geographic:
        raise GeometryError("equal_area_crs must be projected metric")

    tile_eq = transform_geometry_crs(validated_tile, tile_crs, eq_crs)

    if isinstance(state_geom_or_gdf, gpd.GeoDataFrame):
        if state_geom_or_gdf.crs is None:
            raise GeometryError("state_gdf is missing a CRS")
        state_eq_gdf = state_geom_or_gdf.to_crs(eq_crs)
        state_eq = unary_union(state_eq_gdf.geometry)
    elif isinstance(state_geom_or_gdf, BaseGeometry):
        state_eq = transform_geometry_crs(state_geom_or_gdf, state_crs, eq_crs)
    else:
        raise GeometryError("state_geom_or_gdf must be a Shapely geometry or GeoDataFrame")

    tile_area_m2 = float(tile_eq.area)
    if not tile_eq.intersects(state_eq):
        return {
            "intersects_state": False,
            "fully_contained_in_state": False,
            "is_state_border_tile": False,
            "tile_area_m2": tile_area_m2,
            "state_intersection_area_m2": 0.0,
            "inside_state_fraction": 0.0,
            "outside_state_area_m2": tile_area_m2,
        }

    inter_geom = tile_eq.intersection(state_eq)
    inter_area_m2 = float(inter_geom.area) if not inter_geom.is_empty else 0.0
    inside_fraction = min(1.0, inter_area_m2 / tile_area_m2) if tile_area_m2 > 0 else 0.0
    outside_area_m2 = max(0.0, tile_area_m2 - inter_area_m2)

    intersects = inter_area_m2 > 0.0
    fully_contained = intersects and (inside_fraction >= (1.0 - containment_tolerance_fraction))
    is_border = intersects and not fully_contained

    return {
        "intersects_state": bool(intersects),
        "fully_contained_in_state": bool(fully_contained),
        "is_state_border_tile": bool(is_border),
        "tile_area_m2": tile_area_m2,
        "state_intersection_area_m2": inter_area_m2,
        "inside_state_fraction": inside_fraction,
        "outside_state_area_m2": outside_area_m2,
    }


def check_tile_overlaps(
    tiles_gdf: gpd.GeoDataFrame,
    tile_id_col: str = "tile_id",
    equal_area_crs: str | CRS = "EPSG:6933",
    max_allowed_overlap_m2: float = 0.01,
) -> Dict[str, Any]:
    """Check a GeoDataFrame of tiles for interior overlaps exceeding `max_allowed_overlap_m2`.

    Shared boundary edges/corners have 0.0 intersection area and are valid; interior polygon
    overlaps > `max_allowed_overlap_m2` are flagged as violations.
    """
    if tiles_gdf is None or len(tiles_gdf) == 0:
        raise GeometryError("tiles_gdf is empty")
    if tiles_gdf.crs is None:
        raise GeometryError("tiles_gdf must have a valid CRS")
    if tile_id_col not in tiles_gdf.columns:
        raise GeometryError(f"tiles_gdf missing column {tile_id_col!r}")

    eq_crs = CRS.from_user_input(equal_area_crs)
    if eq_crs.is_geographic:
        raise GeometryError("equal_area_crs must be projected metric")

    projected = tiles_gdf.to_crs(eq_crs).reset_index(drop=True)
    sindex = projected.sindex
    overlaps: List[Dict[str, Any]] = []

    for i in range(len(projected)):
        geom_i = projected.geometry.iloc[i]
        tid_i = str(projected[tile_id_col].iloc[i])
        candidate_idxs = sindex.query(geom_i, predicate="intersects")
        for j in candidate_idxs:
            if j <= i:
                continue
            geom_j = projected.geometry.iloc[j]
            inter = geom_i.intersection(geom_j)
            overlap_area = float(inter.area) if not inter.is_empty else 0.0
            if overlap_area > max_allowed_overlap_m2:
                tid_j = str(projected[tile_id_col].iloc[j])
                overlaps.append(
                    {
                        "tile_id_a": tid_i,
                        "tile_id_b": tid_j,
                        "overlap_area_m2": overlap_area,
                    }
                )

    return {
        "tile_count": len(projected),
        "overlap_violation_count": len(overlaps),
        "has_overlaps": len(overlaps) > 0,
        "overlaps": overlaps,
    }


def load_authoritative_boundaries(
    state_path: Path | str,
    district_path: Path | str,
) -> Dict[str, Any]:
    """Load and validate authoritative Andhra Pradesh state and district boundary files if present.

    If files are absent, returns status='BLOCKED' without fabricating substitute boundaries.
    """
    s_path = Path(state_path)
    d_path = Path(district_path)
    missing = [str(p) for p in (s_path, d_path) if not p.is_file()]
    if missing:
        return {
            "status": "BLOCKED",
            "missing_files": missing,
            "state_gdf": None,
            "districts_gdf": None,
        }

    state_gdf = gpd.read_file(s_path)
    districts_gdf = gpd.read_file(d_path)
    if state_gdf.crs is None or districts_gdf.crs is None:
        raise GeometryError("Authoritative boundary files are missing CRS definitions")

    for idx, row in state_gdf.iterrows():
        validate_polygon_or_multipolygon(row.geometry, f"state_feature_{idx}")
    for idx, row in districts_gdf.iterrows():
        validate_polygon_or_multipolygon(row.geometry, f"district_feature_{idx}")

    return {
        "status": "READY",
        "missing_files": [],
        "state_feature_count": len(state_gdf),
        "district_feature_count": len(districts_gdf),
        "state_crs": str(state_gdf.crs),
        "district_crs": str(districts_gdf.crs),
        "state_gdf": state_gdf,
        "districts_gdf": districts_gdf,
    }
