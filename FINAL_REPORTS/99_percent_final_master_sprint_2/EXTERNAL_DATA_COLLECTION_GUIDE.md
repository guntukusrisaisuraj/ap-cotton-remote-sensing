# External Data Collection Guide (EXT-01 & EXT-02)

## EXT-01 — Genuine Field Boundaries
- **Accepted Formats:** GeoJSON (`.geojson`), GeoPackage (`.gpkg`), Shapefile (`.shp`).
- **CRS:** Any valid CRS (automatically projected to `EPSG:6933`; missing CRS rejected).
- **Required Metadata:** `field_id`, `district`, `source`, `collection_date`, `imagery_reference`, plus `provenance.json` and `human_reviewers.json`.
- **Upload:** Dashboard `Upload GeoJSON Boundaries (M06)` -> `POST /api/prototype/m06/upload` or `scripts/m06_boundary_intake.py`.

## EXT-02 — Genuine Cotton & Non-Cotton Labels
- **Minimum Gate:** `>= 30` verified `COTTON` + `>= 30` verified `NON_COTTON` fields across `>= 4` spatially independent 10 km blocks (`>= 5 km` buffer).
- **Required Metadata:** `field_id`, `district`, `crop_label`, `observation_date`, `reference_source` (not `NDVI_ONLY`/`SAR_ONLY`), `EPSG:6933` centroid, and two distinct human reviewer approvals (`POST /api/prototype/gt/records` + `POST /api/prototype/gt/review`).
