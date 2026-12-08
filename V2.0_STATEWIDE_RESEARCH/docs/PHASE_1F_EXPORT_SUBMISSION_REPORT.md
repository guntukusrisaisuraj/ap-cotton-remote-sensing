# AP COTTON DETECTION SYSTEM V2.0 — PHASE 1F EXPORT SUBMISSION & TASK REGISTRY REPORT

**Report Version:** `2.0.0-phase1f`  
**Implementation Status:** `IMPLEMENTED_AND_UNIT_TESTED — LOCKED AWAITING USER APPROVAL`  
**Current Submitted Tasks:** `0`  
**Registry Output Path:** [`geospatial/outputs/phase1f_export_task_registry.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1f_export_task_registry.json)  
**History CSV Output Path:** [`geospatial/outputs/phase1f_export_task_history.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1f_export_task_history.csv)

---

## 1. Phase 1F Architecture & 10-Point Approval Gate Enforcement

Phase 1F is implemented in [`phase1_master_pipeline.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L1312-L1863) (`record_manifest_user_approval`, `submit_phase1f_approved_exports`, `poll_phase1f_tasks`) and exposed via [`run_phase1_master_pipeline.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/run_phase1_master_pipeline.py).

Before any `ee.batch.Export.image.toDrive` task can be created or started, `submit_phase1f_approved_exports` enforces all 10 mandatory safeguards:
1. **Reads the exact Phase 1E manifest** (`geospatial/outputs/phase1e_export_manifest.json`).
2. **Verifies the canonical 64-character SHA-256 checksum** (`verify_manifest_integrity`) against `--manifest-sha256`.
3. **Verifies the cryptographic approval record** in both the manifest JSON (`approval_record.approval_status == 'APPROVED'`, matching `approved_manifest_sha256` and `approval_token_sha256`) and SQLite (`phase1e_manifests` table). CLI flags alone (`--enable-live-ee --confirm-submit`) cannot bypass a missing or mismatched approval record.
4. **Rejects tampered or altered manifests** (`Phase1PipelineError` raised if any product parameter, resolution, CRS, transform, or band list was modified after signing).
5. **Rejects products not explicitly listed in `approved_export_ids`**.
6. **Rejects products classified as `INSUFFICIENT_OBSERVATIONS`, `REVIEW_REQUIRED`, or `FAILED`** (only `READY_FOR_EXPORT_PREPARATION` products can be approved and submitted).
7. **Requires dual execution flags** (`--enable-live-ee` AND `--confirm-submit`) and revalidates live Earth Engine authentication (`ee.Initialize()`).
8. **Revalidates `COPERNICUS/S2_SR_HARMONIZED` collection accessibility** and exact subwindow date filters (`ee.Filter.date(date_start, date_end_exclusive_ee_filterDate)`).
9. **Enforces exact snapped `crsTransform` and `dimensions`** in [`LiveEarthEngineBackendAdapter.submit_export_task`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/pilot_workflow.py#L285-L410) so `10m` and `20m` exports share identical UTM Zone 44N (`EPSG:32644`) grid origins and 2:1 nested pixel dimensions.
10. **Prevents duplicate task submissions** on restart or repeated invocation: if a product already has an `ee_task_id` in `EXPORT_SUBMITTED`, `EXPORT_RUNNING`, `EXPORT_COMPLETED`, `DOWNLOAD_PENDING`, `DOWNLOADED`, `VALIDATING`, or `VALIDATED` (and its EE task state is not `FAILED` or `CANCELLED`), it is automatically skipped and logged under `skipped_duplicates`.

---

## 2. Task Polling & Retry / Recovery Semantics

[`poll_phase1f_tasks`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L1704-L1821) queries `ee.batch.Task.list()` via `LiveEarthEngineBackendAdapter.poll_tasks_by_id` and enforces strict state mapping:
- `READY` → `lifecycle_state = 'EXPORT_SUBMITTED'`, `ee_task_state = 'READY'`
- `RUNNING` → `lifecycle_state = 'EXPORT_RUNNING'`, `ee_task_state = 'RUNNING'`
- `COMPLETED` → `lifecycle_state = 'EXPORT_COMPLETED'`, `ee_task_state = 'COMPLETED'` (**never** marks a product `DOWNLOADED` or `VALIDATED` upon export completion)
- `FAILED` / `CANCELLED` → records `ee_task_state = 'FAILED'` (or `'CANCELLED'`) and the exact Earth Engine `error_message`, and reverts `lifecycle_state` to `'APPROVED'` so that re-running `phase1f-submit` cleanly submits a replacement task and increments `retry_count` (`retry_count + 1`) while preserving all prior task IDs in the append-only `phase1f_task_history` table and [`phase1f_export_task_history.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1f_export_task_history.csv).
- `UNKNOWN` → keeps current `lifecycle_state`, records `ee_task_state = 'UNKNOWN'`, and **never** converts `UNKNOWN` into `COMPLETED`.

---

## 3. Exact Commands for Phase 1F Execution (After User Approval)

### Step 1 — Approve the Verified Phase 1E Manifest Checksum
```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\scripts\run_phase1_master_pipeline.py" phase1f-approve --manifest-sha256 <APPROVED_MANIFEST_SHA256> --approved-by "<YOUR_NAME>"
```

### Step 2 — Submit Approved Export Tasks to Google Earth Engine
```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\scripts\run_phase1_master_pipeline.py" phase1f-submit --manifest-sha256 <APPROVED_MANIFEST_SHA256> --enable-live-ee --confirm-submit
```

### Step 3 — Poll Live Earth Engine Export Task Progress
```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\scripts\run_phase1_master_pipeline.py" phase1f-poll --enable-live-ee
```
