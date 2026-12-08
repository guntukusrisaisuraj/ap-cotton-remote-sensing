# Data Quality Validation Report

- **M06 Geometry & CRS Checks (`m06_boundary_intake_tests.py`):** **3/3 PASS**
  - Missing CRS -> rejected with explicit reason.
  - Self-intersecting bowtie polygon -> rejected (`Invalid or self-intersecting polygon geometry`).
  - Duplicate `field_id` -> rejected (`Duplicate field_id`).
  - Overlapping polygons -> detected via `STRtree` (`overlap_count=1`).
- **M08 Eligibility & Spatial Checks (`e2e_classification_pipeline_tests.py`):** **6/6 PASS**
  - `UNKNOWN`, `NEEDS_REVIEW`, `NDVI_ONLY`, `SAR_ONLY`, `UNVERIFIED`, and `training_eligible=0` -> `6/6` excluded.
  - `10 km` spatial blocks + `5 km` buffer -> zero field/block leakage verified.
