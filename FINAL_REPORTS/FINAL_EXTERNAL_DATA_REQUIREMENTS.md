# FINAL EXTERNAL DATA REQUIREMENTS

- **Generated:** `2026-12-08T23:41+05:30`

To transition from `82.08%` (software-ready) to `>= 95%` (trained, validated, production-ready), the following genuine external inputs are required:

1. **M06 Verified Field-Boundary Reference Data (`EXT-01`):**
   - Authorized `<= 3 m` VHR GeoTIFF imagery OR `1–5 m` GPS field-boundary survey polygons across Andhra Pradesh (`EPSG:6933` compatible) with `provenance.json` and `human_reviewers.json` in `pilot_workspace/`.
   - Independent two-reviewer verification (`review_status=VERIFIED`, `training_eligible=True`).
2. **M08 Genuine Cotton Ground-Truth Labels (`EXT-02`):**
   - Minimum `30` independently verified `COTTON` fields and `30` independently verified `NON_COTTON` fields (plus `FALLOW` where present) across at least `4` distinct `10 km` spatial blocks (`>= 5 km` separation buffer).
   - Must carry authoritative field evidence (not `NDVI_ONLY` or `SAR_ONLY`), observation dates, seasonal metadata, `EPSG:6933` centroids, and two distinct human reviewer approvals.
3. **M11 Independent Spatial Validation Set:**
   - Held-out `10 km` spatial blocks separated by `>= 5 km` from all training blocks to compute genuine confusion matrices, precision, recall, F1, IoU/Dice, and 95% Wilson confidence intervals.
4. **Post-Acquisition System Actions (Awaiting Completion / Approval):**
   - Completion of `task-11819` (`1,343` `RETRY_PENDING`), remaining `1,854` `PENDING` jobs, and `task377_global_reconciliation_and_qa.py`.
   - Installation of PyTorch/CUDA in `.venv_gis` after acquisition finishes.
   - Explicit authorization to clean up duplicate port-8000 API listeners (`PID 20264`, `PID 35780`).
