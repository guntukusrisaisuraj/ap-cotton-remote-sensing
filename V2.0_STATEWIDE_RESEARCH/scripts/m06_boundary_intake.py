"""M06 Field-Boundary Ground-Truth Upload, Validation & Provenance Module.

Supports GeoJSON, GeoPackage (.gpkg), and Shapefile (.shp) intake:
- Preserves original uploaded file in an originals/ provenance directory.
- Validates CRS and reprojects to EPSG:6933.
- Validates polygon geometry (rejects empty/invalid/self-intersecting polygons with explicit reasons).
- Detects duplicate field_ids and overlapping polygons.
- Computes exact EPSG:6933 area_m2, area_ha, and area_acres.
- Keeps all newly uploaded boundaries UNVERIFIED and training_eligible=False until 2-reviewer approval.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
from shapely.geometry import shape
from shapely.strtree import STRtree

SQM_PER_ACRE = 4046.8564224
SUPPORTED_SUFFIXES = {".geojson", ".json", ".gpkg", ".shp"}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_geodataframe_boundaries(
    gdf: gpd.GeoDataFrame,
    source: str,
    collection_date: str,
    imagery_reference: str = "UNSPECIFIED",
) -> dict[str, Any]:
    """Validate CRS, reproject to EPSG:6933, check geometry/duplicates/overlaps, and compute areas."""
    if gdf.empty:
        return {"accepted_count": 0, "rejected_count": 1, "overlap_count": 0, "accepted": [], "rejected": [{"field_id": None, "reason": "Empty dataset"}], "overlaps": []}

    orig_crs = str(gdf.crs) if gdf.crs is not None else "MISSING_CRS"
    if gdf.crs is None:
        return {
            "accepted_count": 0,
            "rejected_count": 1,
            "overlap_count": 0,
            "accepted": [],
            "rejected": [{"field_id": None, "reason": "Missing CRS metadata; cannot safely project to EPSG:6933"}],
            "overlaps": [],
        }

    gdf_6933 = gdf.to_crs("EPSG:6933") if gdf.crs.to_epsg() != 6933 else gdf.copy()

    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    valid_geoms = []
    valid_ids = []

    for idx, row in gdf_6933.iterrows():
        fid = str(row.get("field_id") or f"UPLOAD_{idx}")
        geom = row.geometry
        if fid in seen_ids:
            rejected.append({"field_id": fid, "reason": "Duplicate field_id"})
            continue
        if geom is None or geom.is_empty:
            rejected.append({"field_id": fid, "reason": "Empty or missing geometry"})
            continue
        if not geom.is_valid:
            rejected.append({"field_id": fid, "reason": "Invalid or self-intersecting polygon geometry"})
            continue
        if geom.geom_type not in {"Polygon", "MultiPolygon"}:
            rejected.append({"field_id": fid, "reason": f"Unsupported geometry type: {geom.geom_type}"})
            continue
        area_m2 = float(geom.area)
        if area_m2 <= 0.0:
            rejected.append({"field_id": fid, "reason": "Zero-area polygon"})
            continue

        seen_ids.add(fid)
        valid_geoms.append(geom)
        valid_ids.append(fid)
        accepted.append({
            "field_id": fid,
            "district": str(row.get("district", "UNSPECIFIED")),
            "mandal": str(row.get("mandal", "UNSPECIFIED")),
            "original_crs": orig_crs,
            "crs": "EPSG:6933",
            "area_m2": round(area_m2, 4),
            "area_ha": round(area_m2 / 10000.0, 6),
            "area_acres": round(area_m2 / SQM_PER_ACRE, 6),
            "source": source,
            "collection_date": collection_date,
            "imagery_reference": imagery_reference,
            "review_status": "UNVERIFIED",
            "training_eligible": False,
        })

    overlaps: list[tuple[str, str]] = []
    if valid_geoms:
        tree = STRtree(valid_geoms)
        for i, g in enumerate(valid_geoms):
            for j in tree.query(g):
                j = int(j)
                if j <= i:
                    continue
                if g.intersects(valid_geoms[j]) and g.intersection(valid_geoms[j]).area > 1e-6:
                    overlaps.append((valid_ids[i], valid_ids[j]))

    return {
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
        "accepted": accepted,
        "rejected": rejected,
    }


def ingest_boundary_file(
    file_path: Path,
    archive_dir: Path,
    source: str,
    collection_date: str,
    imagery_reference: str = "UNSPECIFIED",
) -> dict[str, Any]:
    """Ingest a GeoJSON, GeoPackage, or Shapefile, archiving the original file for provenance."""
    if file_path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported boundary file format: {file_path.suffix}")
    archive_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archived = archive_dir / f"{ts}_{file_path.name}"
    shutil.copy2(file_path, archived)
    sha256 = _sha256_bytes(archived.read_bytes())

    gdf = gpd.read_file(file_path)
    result = validate_geodataframe_boundaries(gdf, source=source, collection_date=collection_date, imagery_reference=imagery_reference)
    result["provenance"] = {
        "original_filename": file_path.name,
        "archived_path": str(archived),
        "sha256": sha256,
        "ingested_utc": ts,
    }
    return result


def validate_geojson_payload(
    geojson_obj: dict[str, Any],
    source: str = "WEB_GEOJSON_UPLOAD",
    collection_date: str = "UNSPECIFIED",
    imagery_reference: str = "UNSPECIFIED",
) -> dict[str, Any]:
    """Validate an in-memory GeoJSON FeatureCollection uploaded from the web dashboard (EPSG:4326 default)."""
    features = geojson_obj.get("features", [])
    if not isinstance(features, list) or len(features) == 0:
        return {"accepted_count": 0, "rejected_count": 1, "overlap_count": 0, "overlaps": [], "accepted": [], "rejected": [{"field_id": None, "reason": "No GeoJSON features provided"}]}
    rows = []
    for i, feat in enumerate(features):
        props = dict(feat.get("properties") or {})
        props.setdefault("field_id", f"WEB_FIELD_{i}")
        geom = shape(feat["geometry"]) if feat.get("geometry") else None
        props["geometry"] = geom
        rows.append(props)
    gdf = gpd.GeoDataFrame(rows, crs="EPSG:4326")
    return validate_geodataframe_boundaries(gdf, source=source, collection_date=collection_date, imagery_reference=imagery_reference)
