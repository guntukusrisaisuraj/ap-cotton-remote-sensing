# Ground-Truth Collection & Verification Workflow

1. **Field-Boundary Intake (M06):** Upload `.geojson`, `.gpkg`, or `.shp` via `m06_boundary_intake.py` or Dashboard `Upload GeoJSON Boundaries (M06)` -> `POST /api/prototype/m06/upload`. Original file is archived with SHA-256; CRS is projected to `EPSG:6933`; invalid/duplicate/overlapping polygons are flagged; accepted records enter as `UNVERIFIED` (`training_eligible=False`).
2. **Cotton Label Entry & Two-Reviewer Approval (M08):** Primary reviewer submits label (`POST /api/prototype/gt/records`); independent second reviewer confirms or flags conflict (`POST /api/prototype/gt/review`).
3. **Verified Export & M09 Handoff:** `GET /api/prototype/gt/export` exports only `VERIFIED` & `training_eligible=1` records for M09 `e2e_pipeline.py` (`10 km` spatial blocks, `5 km` buffer, sufficiency gate `>= 30 COTTON` + `>= 30 NON_COTTON` across `>= 4` blocks).
