"""Isolated unit & integration tests for M06 Field-Boundary Upload & Provenance Intake.

Uses temporary directories only; never touches production M06/M08 databases.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from m06_boundary_intake import ingest_boundary_file, validate_geojson_payload


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="m06_intake_test_"))
    archive = tmp / "originals"

    # 1. GeoPackage intake with EPSG:4326 -> EPSG:6933 reprojection + invalid/duplicate/overlap detection
    p1 = Polygon([(80.40, 16.30), (80.401, 16.30), (80.401, 16.301), (80.40, 16.301)])
    p_ov = Polygon([(80.4005, 16.30), (80.4015, 16.30), (80.4015, 16.301), (80.4005, 16.301)])
    p_bad = Polygon([(80.50, 16.30), (80.501, 16.301), (80.501, 16.30), (80.50, 16.301)])  # bowtie self-intersection
    gdf = gpd.GeoDataFrame(
        [
            {"field_id": "F1", "district": "Guntur", "geometry": p1},
            {"field_id": "F1", "district": "Guntur", "geometry": p1},  # duplicate
            {"field_id": "F2", "district": "Guntur", "geometry": p_ov},  # overlap with F1
            {"field_id": "F3", "district": "Guntur", "geometry": p_bad},  # invalid
        ],
        crs="EPSG:4326",
    )
    gpkg = tmp / "test_boundaries.gpkg"
    gdf.to_file(gpkg, driver="GPKG")

    r_gpkg = ingest_boundary_file(gpkg, archive, source="TEST_GPS_SURVEY", collection_date="2026-12-08", imagery_reference="CELL_0966_W4")
    assert r_gpkg["accepted_count"] == 2
    assert r_gpkg["rejected_count"] == 2
    assert r_gpkg["overlap_count"] == 1
    assert Path(r_gpkg["provenance"]["archived_path"]).exists()
    assert all(x["crs"] == "EPSG:6933" and x["review_status"] == "UNVERIFIED" and x["training_eligible"] is False for x in r_gpkg["accepted"])

    # 2. GeoJSON web payload validation
    gj = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {"field_id": "WEB_1", "district": "Prakasam"}, "geometry": {"type": "Polygon", "coordinates": [[[80.0, 15.5], [80.001, 15.5], [80.001, 15.501], [80.0, 15.501], [80.0, 15.5]]]}}
        ],
    }
    r_gj = validate_geojson_payload(gj, source="WEB_UPLOAD_TEST", collection_date="2026-12-08")
    assert r_gj["accepted_count"] == 1 and r_gj["rejected_count"] == 0 and r_gj["accepted"][0]["area_ha"] > 0

    # 3. Missing CRS rejection
    no_crs = tmp / "no_crs.gpkg"
    gpd.GeoDataFrame([{"field_id": "X1", "geometry": p1}]).to_file(no_crs, driver="GPKG")
    r_nocrs = ingest_boundary_file(no_crs, archive, source="NO_CRS_TEST", collection_date="2026-12-08")
    assert r_nocrs["accepted_count"] == 0 and r_nocrs["rejected_count"] == 1

    print("M06_BOUNDARY_INTAKE_TESTS_PASS: 3/3 (GPKG+reproj+overlap/dup/invalid, Web GeoJSON, Missing-CRS rejection)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
