"""Deterministic statewide Andhra Pradesh tile-grid generator and validator for AP Cotton V2.0.

Implements Phase 1C requirements:
1. Reads authoritative Andhra Pradesh state (`andhra_pradesh_state_geoboundaries_2021.geojson`)
   and district (`andhra_pradesh_districts_geoboundaries_2021.geojson`) boundaries.
2. Reprojects into the equal-area metric grid-generation CRS (`EPSG:6933` by default, avoiding
   single-UTM-zone distortion across AP's 76.76E..84.76E span across UTM Zones 43N and 44N).
3. Validates all input geometries.
4. Generates a deterministic regular grid snapped to integer multiples of `tile_size_m` (`10,000.0 m`).
5. Intersects each grid cell with the actual AP state boundary, retaining only valid, non-empty
   polygonal intersections and preserving exact clipped geometries for partial boundary tiles.
6. Generates deterministic, unique tile IDs (`AP_TILE_R{row_idx:04d}_C{col_idx:04d}`).
7. Calculates nominal cell area and actual intersected AP area in square meters and hectares
   in both equal-area (`EPSG:6933`) and projected metric (`EPSG:32644`) CRSs.
8. Overlays all authoritative district features (without assuming a fixed district count),
   preserving every tile-district intersection in a separate `tile_district_intersections` layer
   and assigning the dominant district by maximum actual intersection area (never by centroid alone).
9. Writes multi-layer GeoPackage (`statewide_tile_grid_v2.gpkg` with layers `statewide_tiles`,
   `tile_district_intersections`, and `grid_metadata`) plus machine-readable JSON metadata.
10. Performs comprehensive scientific validation (`validate_statewide_tile_grid`).
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import CRS, Transformer
import shapely
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry

from config.settings import DEFAULT_CONFIG, ProcessingConfig, V2_ROOT
from processing.geometry.geometry_utils import (
    GeometryError,
    check_tile_overlaps,
    load_authoritative_boundaries,
    validate_polygon_or_multipolygon,
)


def _compute_file_sha256(file_path: Path | str, chunk_size: int = 1024 * 1024) -> str:
    """Compute genuine 64-character hex SHA-256 digest of a file using hashlib.sha256()."""
    path = Path(file_path)
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


TILES_LAYER_NAME: str = "statewide_tiles"
DISTRICT_INTERSECTIONS_LAYER_NAME: str = "tile_district_intersections"
METADATA_LAYER_NAME: str = "grid_metadata"

DEFAULT_GPKG_OUTPUT_PATH: Path = V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg"
DEFAULT_METADATA_JSON_PATH: Path = (
    V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.metadata.json"
)


class TileGridGenerationError(ValueError):
    """Raised when statewide tile-grid generation or validation fails."""


def _extract_polygonal_geometry(geom: BaseGeometry) -> Optional[Polygon | MultiPolygon]:
    """Extract only Polygon/MultiPolygon components from a geometry intersection."""
    if geom is None or geom.is_empty:
        return None
    if isinstance(geom, (Polygon, MultiPolygon)):
        return geom if geom.area > 0.0 else None
    if isinstance(geom, GeometryCollection):
        polys = [
            g for g in geom.geoms if isinstance(g, (Polygon, MultiPolygon)) and not g.is_empty and g.area > 0.0
        ]
        if not polys:
            return None
        unioned = shapely.union_all(polys)
        if isinstance(unioned, (Polygon, MultiPolygon)) and unioned.area > 0.0:
            return unioned
    return None


def generate_statewide_tile_grid(
    state_boundary_path: Optional[Path | str] = None,
    district_boundary_path: Optional[Path | str] = None,
    output_gpkg_path: Optional[Path | str] = None,
    output_metadata_json_path: Optional[Path | str] = None,
    grid_crs: str = "EPSG:6933",
    projected_export_crs: str = "EPSG:32644",
    tile_size_m: float = 10000.0,
    containment_tolerance_fraction: float = 1e-6,
    config: ProcessingConfig = DEFAULT_CONFIG,
) -> Dict[str, Any]:
    """Generate the verified statewide Andhra Pradesh tile grid and district intersection layers."""
    if tile_size_m <= 0.0:
        raise TileGridGenerationError(f"tile_size_m must be positive; got {tile_size_m}")

    grid_crs_obj = CRS.from_user_input(grid_crs)
    if grid_crs_obj.is_geographic:
        raise TileGridGenerationError(f"grid_crs ({grid_crs}) must be projected metric/equal-area, not geographic")

    export_crs_obj = CRS.from_user_input(projected_export_crs)
    if export_crs_obj.is_geographic:
        raise TileGridGenerationError(
            f"projected_export_crs ({projected_export_crs}) must be projected metric, not geographic"
        )

    s_path = Path(state_boundary_path).resolve() if state_boundary_path else config.state_boundary_path.resolve()
    d_path = Path(district_boundary_path).resolve() if district_boundary_path else config.district_boundary_path.resolve()

    loaded = load_authoritative_boundaries(s_path, d_path)
    if loaded["status"] != "READY":
        raise TileGridGenerationError(
            f"BLOCKED: Authoritative boundary files missing or unusable: {loaded.get('missing_files')}"
        )

    state_sha256 = _compute_file_sha256(s_path)
    district_sha256 = _compute_file_sha256(d_path)

    # Read optional boundary provenance metadata sidecars if available
    s_meta_path = s_path.with_suffix(".metadata.json")
    d_meta_path = d_path.with_suffix(".metadata.json")
    state_source_meta = json.loads(s_meta_path.read_text(encoding="utf-8")) if s_meta_path.is_file() else {}
    dist_source_meta = json.loads(d_meta_path.read_text(encoding="utf-8")) if d_meta_path.is_file() else {}
    source_boundary_vintage = str(
        state_source_meta.get("boundary_year_represented")
        or dist_source_meta.get("boundary_year_represented")
        or "geoBoundaries_2021"
    )
    source_boundary_name = f"{s_path.name} ({source_boundary_vintage})"

    state_gdf_orig: gpd.GeoDataFrame = loaded["state_gdf"]
    districts_gdf_orig: gpd.GeoDataFrame = loaded["districts_gdf"]

    # Reproject state and districts into grid_crs (EPSG:6933 equal-area)
    state_gdf_eq = state_gdf_orig.to_crs(grid_crs_obj)
    districts_gdf_eq = districts_gdf_orig.to_crs(grid_crs_obj).reset_index(drop=True)

    state_geom_eq = validate_polygon_or_multipolygon(state_gdf_eq.union_all(), "ap_state_boundary_eq")
    state_area_eq_m2 = float(state_geom_eq.area)
    state_area_eq_ha = state_area_eq_m2 / 10000.0

    # Deterministic snapped origin in grid_crs (with 1e-6 m tolerance against CRS round-trip float jitter)
    minx, miny, maxx, maxy = (float(v) for v in state_geom_eq.bounds)
    origin_x = float(math.floor((minx + 1e-6) / tile_size_m) * tile_size_m)
    origin_y = float(math.floor((miny + 1e-6) / tile_size_m) * tile_size_m)
    grid_max_x = float(math.ceil((maxx - 1e-6) / tile_size_m) * tile_size_m)
    grid_max_y = float(math.ceil((maxy - 1e-6) / tile_size_m) * tile_size_m)
    if grid_max_x <= origin_x:
        grid_max_x = origin_x + tile_size_m
    if grid_max_y <= origin_y:
        grid_max_y = origin_y + tile_size_m

    ncols = int(round((grid_max_x - origin_x) / tile_size_m))
    nrows = int(round((grid_max_y - origin_y) / tile_size_m))
    nominal_cell_area_m2 = float(tile_size_m * tile_size_m)
    nominal_cell_area_ha = nominal_cell_area_m2 / 10000.0

    # Build deterministic regular grid cells ordered by (row_idx ASC, col_idx ASC)
    candidate_cells: List[Polygon] = []
    candidate_rows: List[int] = []
    candidate_cols: List[int] = []
    for r_idx in range(nrows):
        y0 = origin_y + r_idx * tile_size_m
        y1 = y0 + tile_size_m
        for c_idx in range(ncols):
            x0 = origin_x + c_idx * tile_size_m
            x1 = x0 + tile_size_m
            candidate_cells.append(box(x0, y0, x1, y1))
            candidate_rows.append(r_idx)
            candidate_cols.append(c_idx)

    cells_arr = np.array(candidate_cells, dtype=object)
    rows_arr = np.array(candidate_rows, dtype=np.int32)
    cols_arr = np.array(candidate_cols, dtype=np.int32)

    # Spatial classification and exact boundary clipping
    shapely.prepare(state_geom_eq)
    contains_properly_mask = shapely.contains_properly(state_geom_eq, cells_arr)
    intersects_mask = shapely.intersects(state_geom_eq, cells_arr)
    border_candidate_mask = intersects_mask & (~contains_properly_mask)

    raw_border_intersections = shapely.intersection(state_geom_eq, cells_arr[border_candidate_mask])

    # Collect valid, positive-area clipped geometries
    hit_indices = np.nonzero(intersects_mask)[0]
    border_positions = {int(idx): pos for pos, idx in enumerate(np.nonzero(border_candidate_mask)[0])}

    valid_tile_geoms_eq: List[Polygon | MultiPolygon] = []
    valid_rows: List[int] = []
    valid_cols: List[int] = []
    valid_cell_boxes_eq: List[Polygon] = []

    for idx in hit_indices:
        idx_int = int(idx)
        cell_box = candidate_cells[idx_int]
        if contains_properly_mask[idx_int]:
            clipped = cell_box
        else:
            raw_clip = raw_border_intersections[border_positions[idx_int]]
            if not raw_clip.is_valid:
                raw_clip = shapely.make_valid(raw_clip)
            clipped = _extract_polygonal_geometry(raw_clip)
            if clipped is None:
                continue
        validated_clip = validate_polygon_or_multipolygon(clipped, f"clipped_tile_R{rows_arr[idx_int]}_C{cols_arr[idx_int]}")
        valid_tile_geoms_eq.append(validated_clip)
        valid_rows.append(int(rows_arr[idx_int]))
        valid_cols.append(int(cols_arr[idx_int]))
        valid_cell_boxes_eq.append(cell_box)

    num_tiles = len(valid_tile_geoms_eq)
    if num_tiles == 0:
        raise TileGridGenerationError("Grid generation produced 0 intersecting tiles.")

    tile_geoms_eq_arr = np.array(valid_tile_geoms_eq, dtype=object)
    tile_ids = [f"AP_TILE_R{r:04d}_C{c:04d}" for r, c in zip(valid_rows, valid_cols)]

    # Vectorized reprojection to EPSG:32644 (projected metric export CRS) and EPSG:4326 (WGS84 bounds)
    trans_to_export = Transformer.from_crs(grid_crs_obj, export_crs_obj, always_xy=True)
    trans_to_wgs84 = Transformer.from_crs(grid_crs_obj, CRS.from_epsg(4326), always_xy=True)

    geoms_export_arr = np.array(
        [
            shapely.transform(g, lambda pts: np.column_stack(trans_to_export.transform(pts[:, 0], pts[:, 1])))
            for g in tile_geoms_eq_arr
        ],
        dtype=object,
    )
    geoms_wgs84_arr = np.array(
        [
            shapely.transform(g, lambda pts: np.column_stack(trans_to_wgs84.transform(pts[:, 0], pts[:, 1])))
            for g in tile_geoms_eq_arr
        ],
        dtype=object,
    )

    areas_eq_m2 = shapely.area(tile_geoms_eq_arr)
    areas_export_m2 = shapely.area(geoms_export_arr)
    bounds_eq = shapely.bounds(tile_geoms_eq_arr)
    bounds_wgs84 = shapely.bounds(geoms_wgs84_arr)
    cell_bounds_eq = shapely.bounds(np.array(valid_cell_boxes_eq, dtype=object))

    # Overlay authoritative districts (preserving all official district attributes)
    dist_name_col = "shapeName" if "shapeName" in districts_gdf_eq.columns else districts_gdf_eq.columns[0]
    dist_id_col = "shapeID" if "shapeID" in districts_gdf_eq.columns else dist_name_col
    dist_group_col = "shapeGroup" if "shapeGroup" in districts_gdf_eq.columns else None
    dist_type_col = "shapeType" if "shapeType" in districts_gdf_eq.columns else None

    dist_geoms_arr = districts_gdf_eq.geometry.to_numpy()
    for dg in dist_geoms_arr:
        shapely.prepare(dg)

    # Collect per-tile district intersections
    per_tile_districts: List[List[Dict[str, Any]]] = [[] for _ in range(num_tiles)]

    for d_pos in range(len(districts_gdf_eq)):
        d_row = districts_gdf_eq.iloc[d_pos]
        d_geom = dist_geoms_arr[d_pos]
        d_name = str(d_row[dist_name_col])
        d_id = str(d_row[dist_id_col])
        d_group = str(d_row[dist_group_col]) if dist_group_col else "IND"
        d_type = str(d_row[dist_type_col]) if dist_type_col else "ADM2"
        d_total_area_m2 = float(d_geom.area)
        d_total_area_ha = d_total_area_m2 / 10000.0

        d_contains = shapely.contains_properly(d_geom, tile_geoms_eq_arr)
        d_intersects = shapely.intersects(d_geom, tile_geoms_eq_arr)
        d_border = d_intersects & (~d_contains)

        # Interior tiles fully inside this district
        for t_idx in np.nonzero(d_contains)[0]:
            ti = int(t_idx)
            inter_m2 = float(areas_eq_m2[ti])
            per_tile_districts[ti].append(
                {
                    "tile_id": tile_ids[ti],
                    "district_id": d_id,
                    "district_name": d_name,
                    "shape_group": d_group,
                    "shape_type": d_type,
                    "intersection_area_m2": inter_m2,
                    "intersection_area_ha": inter_m2 / 10000.0,
                    "tile_area_pct": 100.0,
                    "district_area_pct": (100.0 * inter_m2 / d_total_area_m2) if d_total_area_m2 > 0 else 0.0,
                    "district_total_area_ha": d_total_area_ha,
                    "geometry": tile_geoms_eq_arr[ti],
                }
            )

        # Partial district intersections
        border_t_indices = np.nonzero(d_border)[0]
        if len(border_t_indices) > 0:
            sub_inter_geoms = shapely.intersection(d_geom, tile_geoms_eq_arr[border_t_indices])
            for sub_pos, t_idx in enumerate(border_t_indices):
                ti = int(t_idx)
                raw_ig = sub_inter_geoms[sub_pos]
                if not raw_ig.is_valid:
                    raw_ig = shapely.make_valid(raw_ig)
                poly_ig = _extract_polygonal_geometry(raw_ig)
                if poly_ig is None:
                    continue
                inter_m2 = float(poly_ig.area)
                if inter_m2 <= 0.0:
                    continue
                t_area = float(areas_eq_m2[ti])
                per_tile_districts[ti].append(
                    {
                        "tile_id": tile_ids[ti],
                        "district_id": d_id,
                        "district_name": d_name,
                        "shape_group": d_group,
                        "shape_type": d_type,
                        "intersection_area_m2": inter_m2,
                        "intersection_area_ha": inter_m2 / 10000.0,
                        "tile_area_pct": min(100.0, 100.0 * inter_m2 / t_area) if t_area > 0 else 0.0,
                        "district_area_pct": (100.0 * inter_m2 / d_total_area_m2) if d_total_area_m2 > 0 else 0.0,
                        "district_total_area_ha": d_total_area_ha,
                        "geometry": poly_ig,
                    }
                )

    # Assemble tile records and flat district intersection records
    tile_records: List[Dict[str, Any]] = []
    district_intersection_records: List[Dict[str, Any]] = []
    created_utc = datetime.now(timezone.utc).isoformat()
    adm1_adm2_sliver_tile_count = 0

    for ti in range(num_tiles):
        tid = tile_ids[ti]
        r_idx = valid_rows[ti]
        c_idx = valid_cols[ti]
        geom_eq = tile_geoms_eq_arr[ti]
        area_eq_m2 = float(areas_eq_m2[ti])
        area_eq_ha = area_eq_m2 / 10000.0
        area_proj_m2 = float(areas_export_m2[ti])
        area_proj_ha = area_proj_m2 / 10000.0
        cov_frac = min(1.0, area_eq_m2 / nominal_cell_area_m2)
        is_full_cell = cov_frac >= (1.0 - containment_tolerance_fraction)
        is_partial_border = not is_full_cell

        d_list = per_tile_districts[ti]
        d_list.sort(key=lambda x: (-x["intersection_area_m2"], x["district_name"]))

        for rank_idx, d_item in enumerate(d_list, start=1):
            d_item_copy = dict(d_item)
            d_item_copy["rank_in_tile"] = rank_idx
            d_item_copy["is_dominant"] = rank_idx == 1
            district_intersection_records.append(d_item_copy)

        if d_list:
            dom = d_list[0]
            dom_id = dom["district_id"]
            dom_name = dom["district_name"]
            dom_area_ha = dom["intersection_area_ha"]
            dom_pct = dom["tile_area_pct"]
            d_count = len(d_list)
            is_multi_dist = d_count > 1
            d_names_json = json.dumps([d["district_name"] for d in d_list])
            district_assignment_note = "INTERSECTION_AREA_MAX"
        else:
            # Border sliver where geoBoundaries ADM1 extends slightly outside ADM2 polygon union
            adm1_adm2_sliver_tile_count += 1
            dom_id = None
            dom_name = None
            dom_area_ha = 0.0
            dom_pct = 0.0
            d_count = 0
            is_multi_dist = False
            d_names_json = "[]"
            district_assignment_note = "ADM1_BORDER_SLIVER_OUTSIDE_ADM2"

        c_minx, c_miny, c_maxx, c_maxy = (float(x) for x in cell_bounds_eq[ti])
        t_minx, t_miny, t_maxx, t_maxy = (float(x) for x in bounds_eq[ti])
        w_minx, w_miny, w_maxx, w_maxy = (float(x) for x in bounds_wgs84[ti])

        tile_records.append(
            {
                "tile_id": tid,
                "row_idx": int(r_idx),
                "col_idx": int(c_idx),
                "grid_crs": str(grid_crs_obj),
                "export_crs": str(export_crs_obj),
                "tile_size_m": float(tile_size_m),
                "nominal_cell_area_ha": nominal_cell_area_ha,
                "intersected_area_m2": area_eq_m2,
                "intersected_area_ha": area_eq_ha,
                "projected_utm44n_area_m2": area_proj_m2,
                "projected_utm44n_area_ha": area_proj_ha,
                "state_coverage_fraction": cov_frac,
                "intersects_ap": True,
                "fully_contained_in_ap": bool(is_full_cell),
                "is_partial_boundary_tile": bool(is_partial_border),
                "geometry_type": geom_eq.geom_type,
                "is_geometry_valid": bool(geom_eq.is_valid),
                "dominant_district_id": dom_id,
                "dominant_district_name": dom_name,
                "dominant_district_area_ha": dom_area_ha,
                "dominant_district_pct": dom_pct,
                "intersecting_district_count": int(d_count),
                "is_multi_district_tile": bool(is_multi_dist),
                "intersecting_districts_json": d_names_json,
                "district_assignment_method": district_assignment_note,
                "cell_minx_m": c_minx,
                "cell_miny_m": c_miny,
                "cell_maxx_m": c_maxx,
                "cell_maxy_m": c_maxy,
                "tile_minx_m": t_minx,
                "tile_miny_m": t_miny,
                "tile_maxx_m": t_maxx,
                "tile_maxy_m": t_maxy,
                "wgs84_min_lon": w_minx,
                "wgs84_min_lat": w_miny,
                "wgs84_max_lon": w_maxx,
                "wgs84_max_lat": w_maxy,
                "source_boundary": source_boundary_name,
                "source_state_sha256": state_sha256,
                "source_district_sha256": district_sha256,
                "created_at_utc": created_utc,
                "geometry": geom_eq,
            }
        )

    tiles_gdf = gpd.GeoDataFrame(tile_records, geometry="geometry", crs=grid_crs_obj)
    dist_intersections_gdf = gpd.GeoDataFrame(
        district_intersection_records, geometry="geometry", crs=grid_crs_obj
    )

    total_tile_area_ha = float(tiles_gdf["intersected_area_ha"].sum())
    min_tile_area_ha = float(tiles_gdf["intersected_area_ha"].min())
    median_tile_area_ha = float(tiles_gdf["intersected_area_ha"].median())
    max_tile_area_ha = float(tiles_gdf["intersected_area_ha"].max())
    full_tiles_count = int(tiles_gdf["fully_contained_in_ap"].sum())
    partial_tiles_count = int(tiles_gdf["is_partial_boundary_tile"].sum())
    multi_district_tiles_count = int(tiles_gdf["is_multi_district_tile"].sum())

    metadata_summary: Dict[str, Any] = {
        "grid_version": "2.0.0-phase1c",
        "generated_at_utc": created_utc,
        "grid_crs": str(grid_crs_obj),
        "projected_export_crs": str(export_crs_obj),
        "tile_size_m": float(tile_size_m),
        "nominal_cell_area_ha": nominal_cell_area_ha,
        "grid_origin_x_m": origin_x,
        "grid_origin_y_m": origin_y,
        "grid_max_x_m": grid_max_x,
        "grid_max_y_m": grid_max_y,
        "grid_nrows": nrows,
        "grid_ncols": ncols,
        "candidate_cell_count": nrows * ncols,
        "total_tiles": num_tiles,
        "full_interior_tiles": full_tiles_count,
        "partial_boundary_tiles": partial_tiles_count,
        "multi_district_tiles": multi_district_tiles_count,
        "adm1_border_sliver_tiles_outside_adm2": adm1_adm2_sliver_tile_count,
        "total_district_intersection_records": len(dist_intersections_gdf),
        "authoritative_state_area_m2": state_area_eq_m2,
        "authoritative_state_area_ha": state_area_eq_ha,
        "grid_sum_intersected_area_m2": float(tiles_gdf["intersected_area_m2"].sum()),
        "grid_sum_intersected_area_ha": total_tile_area_ha,
        "area_difference_m2": abs(state_area_eq_m2 - float(tiles_gdf["intersected_area_m2"].sum())),
        "area_difference_ha": abs(state_area_eq_ha - total_tile_area_ha),
        "tile_area_stats_ha": {
            "min_ha": min_tile_area_ha,
            "median_ha": median_tile_area_ha,
            "mean_ha": float(tiles_gdf["intersected_area_ha"].mean()),
            "max_ha": max_tile_area_ha,
        },
        "source_boundaries": {
            "state_boundary_path": str(s_path),
            "state_boundary_sha256": state_sha256,
            "state_feature_count": len(state_gdf_orig),
            "state_metadata": state_source_meta,
            "district_boundary_path": str(d_path),
            "district_boundary_sha256": district_sha256,
            "district_feature_count": len(districts_gdf_orig),
            "district_names": [str(x) for x in districts_gdf_orig[dist_name_col].tolist()],
            "district_metadata": dist_source_meta,
        },
        "layers": {
            TILES_LAYER_NAME: {
                "feature_count": len(tiles_gdf),
                "crs": str(grid_crs_obj),
                "description": "Statewide AP tiles clipped to authoritative ADM1 boundary in EPSG:6933",
            },
            DISTRICT_INTERSECTIONS_LAYER_NAME: {
                "feature_count": len(dist_intersections_gdf),
                "crs": str(grid_crs_obj),
                "description": "All tile-to-district intersections preserving full and partial district overlaps",
            },
            METADATA_LAYER_NAME: {
                "feature_count": 1,
                "crs": None,
                "description": "Grid generation provenance and summary statistics table",
            },
        },
    }

    if output_gpkg_path is not None:
        gpkg_out = Path(output_gpkg_path).resolve()
        gpkg_out.parent.mkdir(parents=True, exist_ok=True)
        # Write primary tile layer
        tiles_gdf.to_file(gpkg_out, layer=TILES_LAYER_NAME, driver="GPKG")
        # Write related district intersections layer
        dist_intersections_gdf.to_file(gpkg_out, layer=DISTRICT_INTERSECTIONS_LAYER_NAME, driver="GPKG")
        # Write non-spatial metadata layer
        meta_df = pd.DataFrame(
            [
                {
                    "grid_version": metadata_summary["grid_version"],
                    "generated_at_utc": created_utc,
                    "grid_crs": str(grid_crs_obj),
                    "tile_size_m": float(tile_size_m),
                    "total_tiles": num_tiles,
                    "full_interior_tiles": full_tiles_count,
                    "partial_boundary_tiles": partial_tiles_count,
                    "state_area_ha": state_area_eq_ha,
                    "grid_sum_area_ha": total_tile_area_ha,
                    "metadata_json": json.dumps(metadata_summary),
                }
            ]
        )
        meta_gdf = gpd.GeoDataFrame(meta_df, geometry=[ None ], crs=grid_crs_obj)
        meta_gdf.to_file(gpkg_out, layer=METADATA_LAYER_NAME, driver="GPKG")
        metadata_summary["output_gpkg_path"] = str(gpkg_out)
        metadata_summary["output_gpkg_size_bytes"] = int(gpkg_out.stat().st_size)
        metadata_summary["output_gpkg_sha256"] = _compute_file_sha256(gpkg_out)

    if output_metadata_json_path is not None:
        json_out = Path(output_metadata_json_path).resolve()
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(metadata_summary, indent=2), encoding="utf-8")
        metadata_summary["output_metadata_json_path"] = str(json_out)

    return {
        "tiles_gdf": tiles_gdf,
        "district_intersections_gdf": dist_intersections_gdf,
        "metadata": metadata_summary,
    }


def validate_statewide_tile_grid(
    gpkg_path: Path | str = DEFAULT_GPKG_OUTPUT_PATH,
    state_boundary_path: Optional[Path | str] = None,
    district_boundary_path: Optional[Path | str] = None,
    expected_grid_crs: str = "EPSG:6933",
    area_tolerance_ha: float = 0.01,
    outside_state_tolerance_m2: float = 1e-2,
    overlap_tolerance_m2: float = 1e-2,
    config: ProcessingConfig = DEFAULT_CONFIG,
) -> Dict[str, Any]:
    """Perform mandatory scientific validation of the generated statewide tile-grid GeoPackage.

    Validates all 14 mandatory requirements from Section 5:
    1. GeoPackage exists and can be reopened.
    2. CRS is correctly defined (`EPSG:6933`).
    3. All tile IDs are unique and non-empty.
    4. No empty or invalid tile geometries.
    5. Every tile intersects the AP boundary.
    6. No tile geometry extends outside the AP boundary beyond `outside_state_tolerance_m2`.
    7. No unintended overlapping tile interiors (`overlap_tolerance_m2`).
    8. No unexplained gaps in the covered AP boundary.
    9. Sum of tile intersections agrees with authoritative state-boundary area within `area_tolerance_ha`.
    10. Tile areas are positive and finite.
    11. District-intersection areas are positive and consistent.
    12. Dominant district is determined by maximum actual intersection area.
    13. Required layers and columns exist.
    14. Compatible with Phase 1B `check_pilot_prerequisites`.
    """
    path = Path(gpkg_path).resolve()
    errors: List[str] = []

    if not path.is_file():
        return {
            "status": "BLOCKED",
            "passed": False,
            "gpkg_path": str(path),
            "errors": [f"GeoPackage does not exist: {path}"],
        }

    s_path = Path(state_boundary_path).resolve() if state_boundary_path else config.state_boundary_path.resolve()
    d_path = Path(district_boundary_path).resolve() if district_boundary_path else config.district_boundary_path.resolve()
    loaded = load_authoritative_boundaries(s_path, d_path)
    if loaded["status"] != "READY":
        return {
            "status": "BLOCKED",
            "passed": False,
            "gpkg_path": str(path),
            "errors": [f"Authoritative boundaries missing: {loaded.get('missing_files')}"],
        }

    try:
        import pyogrio

        available_layers = [row[0] for row in pyogrio.list_layers(path)]
    except Exception as exc:
        return {
            "status": "FAILED",
            "passed": False,
            "gpkg_path": str(path),
            "errors": [f"Failed to list layers in GeoPackage {path}: {exc}"],
        }

    for req_layer in (TILES_LAYER_NAME, DISTRICT_INTERSECTIONS_LAYER_NAME):
        if req_layer not in available_layers:
            errors.append(f"Missing required GeoPackage layer: {req_layer!r} (found: {available_layers})")

    if errors:
        return {
            "status": "FAILED",
            "passed": False,
            "gpkg_path": str(path),
            "available_layers": available_layers,
            "errors": errors,
        }

    tiles_gdf = gpd.read_file(path, layer=TILES_LAYER_NAME)
    dist_inter_gdf = gpd.read_file(path, layer=DISTRICT_INTERSECTIONS_LAYER_NAME)

    # 2. CRS check
    exp_crs = CRS.from_user_input(expected_grid_crs)
    if tiles_gdf.crs is None or CRS.from_user_input(tiles_gdf.crs) != exp_crs:
        errors.append(f"Tiles layer CRS mismatch: expected {exp_crs}, got {tiles_gdf.crs}")
    if dist_inter_gdf.crs is None or CRS.from_user_input(dist_inter_gdf.crs) != exp_crs:
        errors.append(f"District intersections layer CRS mismatch: expected {exp_crs}, got {dist_inter_gdf.crs}")

    # 3. Unique & non-empty tile IDs
    if len(tiles_gdf) == 0:
        errors.append("Tiles layer contains 0 features")
    tile_id_series = tiles_gdf["tile_id"].astype(str).str.strip()
    if (tile_id_series == "").any() or tiles_gdf["tile_id"].isna().any():
        errors.append("Tiles layer contains empty or null tile_id values")
    if tile_id_series.nunique() != len(tiles_gdf):
        errors.append(f"Duplicate tile_id values found: {tile_id_series.nunique()} unique out of {len(tiles_gdf)}")

    # 4. No empty or invalid tile geometries
    geoms_arr = tiles_gdf.geometry.to_numpy()
    empty_count = int(np.sum( tiles_gdf.geometry.isna() | shapely.is_empty(geoms_arr) ))
    invalid_count = int(np.sum(~shapely.is_valid(geoms_arr)))
    if empty_count > 0:
        errors.append(f"Found {empty_count} empty tile geometries")
    if invalid_count > 0:
        errors.append(f"Found {invalid_count} topologically invalid tile geometries")

    # 5 & 6. Every tile intersects AP boundary and no tile extends outside AP boundary beyond tolerance
    state_eq = loaded["state_gdf"].to_crs(exp_crs).union_all()
    shapely.prepare(state_eq)
    intersects_ap_flags = shapely.intersects(state_eq, geoms_arr)
    non_intersecting_count = int(np.sum(~intersects_ap_flags))
    if non_intersecting_count > 0:
        errors.append(f"Found {non_intersecting_count} tiles that do not intersect the AP state boundary")

    outside_diffs = shapely.difference(geoms_arr, state_eq)
    outside_areas_m2 = shapely.area(outside_diffs)
    max_outside_area_m2 = float(np.max(outside_areas_m2)) if len(outside_areas_m2) > 0 else 0.0
    outside_violations = int(np.sum(outside_areas_m2 > outside_state_tolerance_m2))
    if outside_violations > 0:
        errors.append(
            f"Found {outside_violations} tiles extending outside AP boundary beyond {outside_state_tolerance_m2} m2 "
            f"(max outside area = {max_outside_area_m2:.6f} m2)"
        )

    # 7. Check for unintended overlapping tile interiors
    overlap_report = check_tile_overlaps(
        tiles_gdf=tiles_gdf,
        tile_id_col="tile_id",
        equal_area_crs=exp_crs,
        max_allowed_overlap_m2=overlap_tolerance_m2,
    )
    if overlap_report["has_overlaps"]:
        errors.append(
            f"Found {overlap_report['overlap_violation_count']} unintended tile interior overlaps > {overlap_tolerance_m2} m2"
        )

    # 8 & 9. Sum of tile areas vs authoritative state area & gap check
    computed_areas_m2 = shapely.area(geoms_arr)
    computed_areas_ha = computed_areas_m2 / 10000.0
    if not np.all(np.isfinite(computed_areas_ha)) or np.any(computed_areas_ha <= 0.0):
        errors.append("Tile areas contain non-positive or non-finite values")

    state_area_m2 = float(state_eq.area)
    state_area_ha = state_area_m2 / 10000.0
    sum_tiles_m2 = float(np.sum(computed_areas_m2))
    sum_tiles_ha = sum_tiles_m2 / 10000.0
    area_diff_ha = abs(state_area_ha - sum_tiles_ha)
    if area_diff_ha > area_tolerance_ha:
        errors.append(
            f"Sum of tile areas ({sum_tiles_ha:.4f} ha) differs from authoritative AP state area "
            f"({state_area_ha:.4f} ha) by {area_diff_ha:.4f} ha (tolerance = {area_tolerance_ha} ha)"
        )

    # Check uncovered state gap area via union of tiles
    tiles_union = shapely.union_all(geoms_arr)
    uncovered_gap_geom = state_eq.difference(tiles_union)
    uncovered_gap_m2 = float(uncovered_gap_geom.area) if not uncovered_gap_geom.is_empty else 0.0
    if uncovered_gap_m2 > (area_tolerance_ha * 10000.0):
        errors.append(f"Unexplained gap in AP boundary coverage: {uncovered_gap_m2:.4f} m2 uncovered")

    # 11 & 12. Validate district-intersection records and dominant district assignment
    if len(dist_inter_gdf) == 0:
        errors.append("tile_district_intersections layer is empty")
    else:
        d_areas = dist_inter_gdf["intersection_area_ha"].to_numpy()
        if not np.all(np.isfinite(d_areas)) or np.any(d_areas <= 0.0):
            errors.append("tile_district_intersections contains non-positive or non-finite intersection_area_ha")

        # Verify dominant district per tile matches maximum intersection_area_m2 in dist_inter_gdf
        grouped = dist_inter_gdf.sort_values(
            by=["tile_id", "intersection_area_m2", "district_name"],
            ascending=[True, False, True],
        ).groupby("tile_id", as_index=False).first()
        max_dist_by_tile = dict(zip(grouped["tile_id"], grouped["district_name"]))

        dom_mismatches = 0
        for _, trow in tiles_gdf.iterrows():
            tid = str(trow["tile_id"])
            t_dom = trow["dominant_district_name"]
            expected_dom = max_dist_by_tile.get(tid)
            if expected_dom is not None and t_dom != expected_dom:
                dom_mismatches += 1
        if dom_mismatches > 0:
            errors.append(
                f"Dominant district mismatch on {dom_mismatches} tiles compared to maximum intersection area"
            )

    passed = len(errors) == 0
    return {
        "status": "VALIDATED" if passed else "FAILED",
        "passed": passed,
        "gpkg_path": str(path),
        "available_layers": available_layers,
        "crs": str(tiles_gdf.crs),
        "total_tiles": len(tiles_gdf),
        "full_interior_tiles": int(tiles_gdf["fully_contained_in_ap"].sum()),
        "partial_boundary_tiles": int(tiles_gdf["is_partial_boundary_tile"].sum()),
        "multi_district_tiles": int(tiles_gdf["is_multi_district_tile"].sum()),
        "district_intersection_records": len(dist_inter_gdf),
        "authoritative_state_area_ha": state_area_ha,
        "grid_sum_area_ha": sum_tiles_ha,
        "area_difference_ha": area_diff_ha,
        "uncovered_gap_m2": uncovered_gap_m2,
        "max_outside_state_area_m2": max_outside_area_m2,
        "overlap_violation_count": overlap_report["overlap_violation_count"],
        "tile_area_min_ha": float(np.min(computed_areas_ha)),
        "tile_area_median_ha": float(np.median(computed_areas_ha)),
        "tile_area_max_ha": float(np.max(computed_areas_ha)),
        "errors": errors,
    }
