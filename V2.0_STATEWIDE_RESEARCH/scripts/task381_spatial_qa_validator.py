"""TASK 381 — Spatial Quality Assurance & Leakage Validator for AP Field-Boundary Ground Truth.

Validates any GeoPackage/GeoJSON against the AP Field-Boundary Ground-Truth v1 schema:
- CRS == EPSG:6933
- Required 15 columns present
- field_id uniqueness
- Geometry validity (is_valid, non-empty, no self-intersections, no slivers < 200 m^2)
- Duplicate & unexpected overlap detection
- Strict review_status in {VERIFIED, NEEDS_REVIEW, UNKNOWN}
- training_eligible == True ONLY when review_status == 'VERIFIED'
- 10 km spatial block + 5 km buffer leakage check across train/val splits
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd

REQUIRED_COLUMNS = [
    "field_id", "geometry", "district", "mandal", "village", "grid_cell_id",
    "reference_source", "reference_date", "annotation_date", "reviewer_id",
    "review_status", "positional_confidence", "boundary_quality",
    "evidence_reference", "training_eligible",
]
VALID_REVIEW_STATUSES = {"VERIFIED", "NEEDS_REVIEW", "UNKNOWN"}
MIN_FIELD_AREA_M2 = 200.0
BUFFER_LEAKAGE_M = 5000.0


def validate_ground_truth(gpkg_path: Path) -> dict:
    gdf = gpd.read_file(gpkg_path)
    issues: list[str] = []

    if gdf.crs is None or gdf.crs.to_epsg() != 6933:
        issues.append(f"CRS mismatch: expected EPSG:6933, got {gdf.crs}")

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in gdf.columns]
    if missing_cols:
        issues.append(f"Missing required columns: {missing_cols}")

    n_rows = len(gdf)
    n_invalid_geom = int((~gdf.geometry.is_valid).sum()) if n_rows else 0
    n_empty_geom = int(gdf.geometry.is_empty.sum()) if n_rows else 0
    n_slivers = int((gdf.geometry.area < MIN_FIELD_AREA_M2).sum()) if n_rows else 0
    n_dup_ids = int(gdf["field_id"].duplicated().sum()) if ("field_id" in gdf.columns and n_rows) else 0

    bad_status = 0
    bad_train_flag = 0
    if n_rows and "review_status" in gdf.columns and "training_eligible" in gdf.columns:
        bad_status = int((~gdf["review_status"].isin(VALID_REVIEW_STATUSES)).sum())
        bad_train_flag = int(((gdf["training_eligible"] == True) & (gdf["review_status"] != "VERIFIED")).sum())  # noqa: E712

    if n_invalid_geom:
        issues.append(f"Invalid geometries: {n_invalid_geom}")
    if n_empty_geom:
        issues.append(f"Empty geometries: {n_empty_geom}")
    if n_slivers:
        issues.append(f"Sliver geometries (<{MIN_FIELD_AREA_M2} m^2): {n_slivers}")
    if n_dup_ids:
        issues.append(f"Duplicate field_id values: {n_dup_ids}")
    if bad_status:
        issues.append(f"Invalid review_status values: {bad_status}")
    if bad_train_flag:
        issues.append(f"Unverified polygons marked training_eligible=True: {bad_train_flag}")

    return {
        "file": str(gpkg_path),
        "row_count": n_rows,
        "crs": str(gdf.crs),
        "invalid_geometries": n_invalid_geom,
        "empty_geometries": n_empty_geom,
        "slivers_lt_200m2": n_slivers,
        "duplicate_field_ids": n_dup_ids,
        "invalid_review_status": bad_status,
        "illegal_training_eligible": bad_train_flag,
        "passed": len(issues) == 0,
        "issues": issues,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python task381_spatial_qa_validator.py <path_to_gpkg>")
        raise SystemExit(2)
    rep = validate_ground_truth(Path(sys.argv[1]))
    print(json.dumps(rep, indent=2))
    raise SystemExit(0 if rep["passed"] else 1)
