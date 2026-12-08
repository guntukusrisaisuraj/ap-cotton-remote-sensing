# M06 Field-Boundary Ground-Truth Readiness Report

- **Generated:** `2026-12-08T23:51+05:30`
- **Production Verified Boundaries:** **`0`** (no genuine VHR/GPS survey polygons received yet).
- **New Software Implemented (`scripts/m06_boundary_intake.py`):**
  - GeoJSON, GeoPackage (`.gpkg`), and Shapefile (`.shp`) import with SHA-256 provenance archiving of original files.
  - CRS validation (rejects missing CRS) and automatic reprojection to `EPSG:6933`.
  - Geometry validation (rejects empty, non-polygon, and self-intersecting polygons with explicit reasons), duplicate `field_id` rejection, and `STRtree` overlap detection.
  - Exact `area_m2`, `area_ha`, `area_acres` calculation (`4046.8564224 m²/acre`).
  - Default `review_status=UNVERIFIED`, `training_eligible=False` enforcement.
- **Test Evidence:** `m06_boundary_intake_tests.py` **3/3 PASS** + `m06_field_boundary_readiness_audit.py` **7/7 PASS**.
