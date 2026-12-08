"""Field geometry validation, EPSG:6933 acreage calculation, and administrative aggregation."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

import geopandas as gpd
from shapely.strtree import STRtree

from . import SQM_PER_ACRE

EXCLUDED_CROP_LABELS = {"UNKNOWN", "NEEDS_REVIEW"}


def validate_field_geometries(gdf: gpd.GeoDataFrame) -> dict[str, Any]:
    """Validate EPSG:6933 polygons, detect duplicate field_ids, invalid geometries, and overlaps."""
    if gdf.crs is None or gdf.crs.to_epsg() != 6933:
        raise ValueError(f"Expected EPSG:6933 for equal-area calculation, got {gdf.crs}")

    dup_ids = gdf[gdf["field_id"].duplicated()]["field_id"].tolist()
    invalid_mask = (~gdf.geometry.is_valid) | gdf.geometry.is_empty
    valid_gdf = gdf[~invalid_mask & ~gdf["field_id"].duplicated()].copy()

    # Detect overlapping pairs among valid geometries
    overlaps: list[tuple[str, str]] = []
    geoms = valid_gdf.geometry.tolist()
    fids = valid_gdf["field_id"].tolist()
    if geoms:
        tree = STRtree(geoms)
        for i, g in enumerate(geoms):
            for j in tree.query(g):
                j = int(j)
                if j <= i:
                    continue
                if g.intersects(geoms[j]) and g.intersection(geoms[j]).area > 1e-6:
                    overlaps.append((fids[i], fids[j]))

    return {
        "total_rows": len(gdf),
        "valid_rows": len(valid_gdf),
        "invalid_rows": int(invalid_mask.sum()),
        "duplicate_field_ids": dup_ids,
        "overlapping_pairs": overlaps,
        "valid_gdf": valid_gdf,
    }


def compute_field_acreage(valid_gdf: gpd.GeoDataFrame) -> list[dict[str, Any]]:
    """Compute exact field-wise area_m2 and area_acres, separating verified vs unverified vs excluded."""
    rows: list[dict[str, Any]] = []
    for _, r in valid_gdf.iterrows():
        area_m2 = float(r.geometry.area)
        area_ha = area_m2 / 10000.0
        area_acres = area_m2 / SQM_PER_ACRE
        crop = str(r.get("crop_label", "UNKNOWN")).upper()
        rev_st = str(r.get("review_status", "UNVERIFIED")).upper()
        is_excluded = (crop in EXCLUDED_CROP_LABELS)
        is_verified = (rev_st == "VERIFIED" and not is_excluded)
        rows.append({
            "field_id": r["field_id"],
            "district": r.get("district", "UNSPECIFIED"),
            "mandal": r.get("mandal", "UNSPECIFIED"),
            "village": r.get("village", "UNSPECIFIED"),
            "crop_label": crop,
            "review_status": rev_st,
            "provenance": str(r.get("provenance", "UNSPECIFIED")),
            "source": str(r.get("source", "UNSPECIFIED")),
            "area_m2": round(area_m2, 4),
            "area_ha": round(area_ha, 6),
            "area_acres": round(area_acres, 6),
            "verified_crop_acreage_eligible": is_verified,
            "excluded_from_verified_acreage": is_excluded,
        })
    return rows


def aggregate_by_admin(field_rows: list[dict[str, Any]], group_col: str = "district") -> dict[str, dict[str, float]]:
    """Aggregate verified cotton/non-cotton/fallow vs unverified/excluded acreage by admin unit."""
    agg: dict[str, dict[str, float]] = defaultdict(lambda: {
        "verified_cotton_acres": 0.0,
        "verified_non_cotton_acres": 0.0,
        "verified_fallow_acres": 0.0,
        "unverified_classified_acres": 0.0,
        "excluded_unknown_needs_review_acres": 0.0,
    })
    for r in field_rows:
        key = str(r.get(group_col, "UNSPECIFIED"))
        ac = float(r["area_acres"])
        if r["excluded_from_verified_acreage"]:
            agg[key]["excluded_unknown_needs_review_acres"] += ac
        elif r["verified_crop_acreage_eligible"]:
            c = r["crop_label"]
            if c == "COTTON":
                agg[key]["verified_cotton_acres"] += ac
            elif c == "NON_COTTON":
                agg[key]["verified_non_cotton_acres"] += ac
            elif c == "FALLOW":
                agg[key]["verified_fallow_acres"] += ac
        else:
            agg[key]["unverified_classified_acres"] += ac
    return {k: {m: round(v, 6) for m, v in d.items()} for k, d in agg.items()}


def run_production_acreage_guarded(verified_field_count: int) -> dict[str, Any]:
    """Refuses to fabricate statewide or district cotton acreage when verified count == 0."""
    if verified_field_count <= 0:
        return {
            "actual_cotton_acreage": "NOT_AVAILABLE",
            "verified_fields": 0,
            "reason": "Zero independently verified field boundaries and crop labels available; no estimates fabricated.",
        }
    raise RuntimeError("Production acreage reporting requires explicit authorization and verified dataset.")


def export_acreage_reports(
    field_rows: list[dict[str, Any]],
    district_agg: dict[str, dict[str, float]],
    out_dir: Any,
    is_test_geometry: bool = True,
) -> dict[str, str]:
    """Export field-wise and district-wise acreage reports in JSON and CSV with explicit test/production tagging."""
    import csv
    import json
    from pathlib import Path

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    json_path = out_path / "m10_acreage_report.json"
    csv_path = out_path / "m10_district_acreage.csv"

    payload = {
        "is_test_geometry_verification": is_test_geometry,
        "actual_cotton_acreage": "NOT_AVAILABLE" if is_test_geometry else "REQUIRES_VERIFIED_PRODUCTION_GATE",
        "crs": "EPSG:6933",
        "sqm_per_hectare": 10000.0,
        "sqm_per_acre": SQM_PER_ACRE,
        "field_count": len(field_rows),
        "district_aggregation": district_agg,
        "fields": field_rows,
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    cols = [
        "district",
        "verified_cotton_acres",
        "verified_non_cotton_acres",
        "verified_fallow_acres",
        "unverified_classified_acres",
        "excluded_unknown_needs_review_acres",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for dist, vals in sorted(district_agg.items()):
            w.writerow({"district": dist, **vals})

    return {"json": str(json_path), "csv": str(csv_path)}


def aggregate_hierarchy(field_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Produce field-wise, mandal-wise, district-wise, and statewide aggregation separating verified vs unverified acres."""
    by_dist = aggregate_by_admin(field_rows, group_col="district")
    statewide = {
        "verified_cotton_acres": round(sum(d["verified_cotton_acres"] for d in by_dist.values()), 6),
        "verified_non_cotton_acres": round(sum(d["verified_non_cotton_acres"] for d in by_dist.values()), 6),
        "verified_fallow_acres": round(sum(d["verified_fallow_acres"] for d in by_dist.values()), 6),
        "unverified_classified_acres": round(sum(d["unverified_classified_acres"] for d in by_dist.values()), 6),
        "excluded_unknown_needs_review_acres": round(sum(d["excluded_unknown_needs_review_acres"] for d in by_dist.values()), 6),
    }
    return {
        "field_count": len(field_rows),
        "by_mandal": aggregate_by_admin(field_rows, group_col="mandal"),
        "by_district": by_dist,
        "statewide": statewide,
    }
