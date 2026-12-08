"""Dedicated Phase 1C CLI for generating, inspecting, and validating the statewide AP tile grid.

Supports offline execution using `.venv_gis` without requiring Earth Engine authentication:
- `generate` : Generates `geospatial/outputs/statewide_tile_grid_v2.gpkg` and
               `geospatial/outputs/statewide_tile_grid_v2.metadata.json`, then runs validation.
- `validate` : Runs all mandatory scientific and topological validations on an existing GeoPackage.
- `inspect`  : Prints layer names, schema fields, CRS, area statistics, and district summary.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

# Ensure V2_ROOT is on sys.path when invoked as a script
V2_ROOT = Path(__file__).resolve().parent.parent.parent
if str(V2_ROOT) not in sys.path:
    sys.path.insert(0, str(V2_ROOT))

import geopandas as gpd
import pyogrio

from config.settings import DEFAULT_CONFIG
from processing.geometry.tile_grid_generator import (
    DEFAULT_GPKG_OUTPUT_PATH,
    DEFAULT_METADATA_JSON_PATH,
    DISTRICT_INTERSECTIONS_LAYER_NAME,
    METADATA_LAYER_NAME,
    TILES_LAYER_NAME,
    TileGridGenerationError,
    generate_statewide_tile_grid,
    validate_statewide_tile_grid,
)


def _cmd_generate(args: argparse.Namespace) -> int:
    gen_res = generate_statewide_tile_grid(
        state_boundary_path=args.state_boundary,
        district_boundary_path=args.district_boundary,
        output_gpkg_path=args.output_gpkg,
        output_metadata_json_path=args.output_metadata,
        grid_crs=args.grid_crs,
        projected_export_crs=args.export_crs,
        tile_size_m=args.tile_size_m,
    )
    val_res = validate_statewide_tile_grid(
        gpkg_path=args.output_gpkg,
        state_boundary_path=args.state_boundary,
        district_boundary_path=args.district_boundary,
        expected_grid_crs=args.grid_crs,
    )
    summary = {
        "generation_metadata": gen_res["metadata"],
        "validation_report": val_res,
    }
    print(json.dumps(summary, indent=2, default=str))
    return 0 if val_res["passed"] else 1


def _cmd_validate(args: argparse.Namespace) -> int:
    val_res = validate_statewide_tile_grid(
        gpkg_path=args.gpkg,
        state_boundary_path=args.state_boundary,
        district_boundary_path=args.district_boundary,
        expected_grid_crs=args.grid_crs,
    )
    print(json.dumps(val_res, indent=2, default=str))
    return 0 if val_res["passed"] else 1


def _cmd_inspect(args: argparse.Namespace) -> int:
    gpkg_path = Path(args.gpkg).resolve()
    if not gpkg_path.is_file():
        print(json.dumps({"status": "BLOCKED", "error": f"GeoPackage not found: {gpkg_path}"}, indent=2))
        return 2

    layers_raw = pyogrio.list_layers(gpkg_path)
    layers_info = [{"layer_name": str(r[0]), "geometry_type": str(r[1]) if r[1] is not None else None} for r in layers_raw]

    tiles_gdf = gpd.read_file(gpkg_path, layer=TILES_LAYER_NAME)
    dist_gdf = gpd.read_file(gpkg_path, layer=DISTRICT_INTERSECTIONS_LAYER_NAME)

    dominant_counts = (
        tiles_gdf["dominant_district_name"]
        .fillna("ADM1_BORDER_SLIVER_OUTSIDE_ADM2")
        .value_counts()
        .to_dict()
    )

    info = {
        "gpkg_path": str(gpkg_path),
        "file_size_bytes": int(gpkg_path.stat().st_size),
        "layers": layers_info,
        "tiles_layer": {
            "layer_name": TILES_LAYER_NAME,
            "crs": str(tiles_gdf.crs),
            "feature_count": len(tiles_gdf),
            "columns": [str(c) for c in tiles_gdf.columns],
            "geometry_types": tiles_gdf.geom_type.value_counts().to_dict(),
            "full_interior_tiles": int(tiles_gdf["fully_contained_in_ap"].sum()),
            "partial_boundary_tiles": int(tiles_gdf["is_partial_boundary_tile"].sum()),
            "multi_district_tiles": int(tiles_gdf["is_multi_district_tile"].sum()),
            "total_intersected_area_ha": float(tiles_gdf["intersected_area_ha"].sum()),
            "min_tile_area_ha": float(tiles_gdf["intersected_area_ha"].min()),
            "median_tile_area_ha": float(tiles_gdf["intersected_area_ha"].median()),
            "max_tile_area_ha": float(tiles_gdf["intersected_area_ha"].max()),
            "first_5_tile_ids": tiles_gdf["tile_id"].head(5).tolist(),
            "dominant_district_tile_counts": dominant_counts,
        },
        "district_intersections_layer": {
            "layer_name": DISTRICT_INTERSECTIONS_LAYER_NAME,
            "crs": str(dist_gdf.crs),
            "feature_count": len(dist_gdf),
            "columns": [str(c) for c in dist_gdf.columns],
            "distinct_districts_intersected": int(dist_gdf["district_name"].nunique()),
        },
    }
    print(json.dumps(info, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AP Cotton V2.0 - Phase 1C Statewide Tile Grid Generator & Validator CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. generate
    p_gen = sub.add_parser("generate", help="Generate and validate statewide_tile_grid_v2.gpkg")
    p_gen.add_argument("--state-boundary", type=Path, default=DEFAULT_CONFIG.state_boundary_path)
    p_gen.add_argument("--district-boundary", type=Path, default=DEFAULT_CONFIG.district_boundary_path)
    p_gen.add_argument("--output-gpkg", type=Path, default=DEFAULT_GPKG_OUTPUT_PATH)
    p_gen.add_argument("--output-metadata", type=Path, default=DEFAULT_METADATA_JSON_PATH)
    p_gen.add_argument("--grid-crs", type=str, default="EPSG:6933")
    p_gen.add_argument("--export-crs", type=str, default="EPSG:32644")
    p_gen.add_argument("--tile-size-m", type=float, default=10000.0)
    p_gen.set_defaults(func=_cmd_generate)

    # 2. validate
    p_val = sub.add_parser("validate", help="Validate an existing statewide tile grid GeoPackage")
    p_val.add_argument("--gpkg", type=Path, default=DEFAULT_GPKG_OUTPUT_PATH)
    p_val.add_argument("--state-boundary", type=Path, default=DEFAULT_CONFIG.state_boundary_path)
    p_val.add_argument("--district-boundary", type=Path, default=DEFAULT_CONFIG.district_boundary_path)
    p_val.add_argument("--grid-crs", type=str, default="EPSG:6933")
    p_val.set_defaults(func=_cmd_validate)

    # 3. inspect
    p_ins = sub.add_parser("inspect", help="Inspect layers, columns, and summary stats of the tile grid GeoPackage")
    p_ins.add_argument("--gpkg", type=Path, default=DEFAULT_GPKG_OUTPUT_PATH)
    p_ins.set_defaults(func=_cmd_inspect)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except TileGridGenerationError as exc:
        print(f"TILE_GRID_ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
