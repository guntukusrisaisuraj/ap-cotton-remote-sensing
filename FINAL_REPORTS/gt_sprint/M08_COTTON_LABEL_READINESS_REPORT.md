# M08 Cotton Label Readiness Report

- **Generated:** `2026-12-08T23:51+05:30`
- **Production Database (`ap_cotton_gt_production.sqlite`):** **`0`** total records (`0` `COTTON`, `0` `NON_COTTON`, `0` `FALLOW`, `0` `VERIFIED`, `0` `training_eligible`).
- **Workflow & API Enhancements:**
  - Five-class schema preserved (`COTTON`, `NON_COTTON`, `FALLOW`, `UNKNOWN`, `NEEDS_REVIEW`).
  - Added `GET /api/prototype/gt/export` exporting ONLY `VERIFIED` and `training_eligible==1` records.
  - Strictly excludes `UNKNOWN`, `NEEDS_REVIEW`, `NDVI_ONLY`, `SAR_ONLY`, and `UNVERIFIED` records from training.
- **Training Gate:** `TRAINING_NOT_READY` (`MODEL_NOT_TRAINED`).
