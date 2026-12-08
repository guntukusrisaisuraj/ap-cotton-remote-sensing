# AP Cotton V2.0 — Phase 1G Kurnool Pilot Export Dry-Run Report

**Final Operational Status:** `PILOT_DRY_RUN_PASSED`  

> [!IMPORTANT]
> **Strict Operational Boundary Notice:**  
> This dry-run was executed locally in dry-run mode. **Zero (0) Earth Engine tasks were submitted. Zero (0) raster downloads were attempted. No SQLite approval records were created or modified. All product statuses remain strictly `AWAITING_APPROVAL`.**

---

## 1. Authorization Package & Source Manifest Verification

- **Canonical Manifest SHA-256 (recomputed):**  
  `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`
- **Manifest Raw Bytes SHA-256:**  
  `661513256de99710d48ab6fc424de8047076964d4b16451583b09225c4259a82`
- **Target Products:**
  1. `EXP_AP_TILE_R0036_C0019_WINDOW_A_10m`
  2. `EXP_AP_TILE_R0036_C0019_WINDOW_A_20m`
- **Readiness Classification:**  
  Both products are strictly classified as **`READY_FOR_EXPORT_PREPARATION`** in both the manifest JSON and the machine-readable authorization package (`phase1f_export_authorization_package.json`).
- **Current Approval State:**  
  Confirmed that **neither product has been approved**. Both records in SQLite table `phase1_export_products` remain in lifecycle state `AWAITING_APPROVAL` with `approval_status = 'AWAITING_APPROVAL'`.

---

## 2. Earth Engine Export Configuration Audit

Both Kurnool Window A product configurations were inspected and verified against the canonical specification:

| Field | 10m Product (`..._10m`) | 20m Product (`..._20m`) | Status |
|---|---|---|---|
| **Product ID** | `EXP_AP_TILE_R0036_C0019_WINDOW_A_10m` | `EXP_AP_TILE_R0036_C0019_WINDOW_A_20m` | VERIFIED |
| **Tile ID / District** | `AP_TILE_R0036_C0019` / Kurnool | `AP_TILE_R0036_C0019` / Kurnool | VERIFIED |
| **Temporal Window** | `WINDOW_A` (`2021-09-01` to `2021-10-15`) | `WINDOW_A` (`2021-09-01` to `2021-10-15`) | VERIFIED |
| **Dimensions (`width` x `height`)** | `1122 x 914` px | `561 x 457` px | VERIFIED ($2:1$ exact integer nesting) |
| **CRS** | `EPSG:32644` | `EPSG:32644` | VERIFIED |
| **Affine `crsTransform`** | `[10.0, 0.0, 249360.0, 0.0, -10.0, 1720420.0]` | `[20.0, 0.0, 249360.0, 0.0, -20.0, 1720420.0]` | VERIFIED (shared origin `249360.0, 1720420.0`) |
| **Spectral Bands** | `B2, B3, B4, B8` (4 bands) | `B5, B6, B7, B8A, B11, B12` (6 bands) | VERIFIED |
| **Export Data Type** | `float32` (`.toFloat()`) | `float32` (`.toFloat()`) | VERIFIED |
| **NoData Value** | `-9999.0` | `-9999.0` | VERIFIED |
| **Reflectance Normalization** | $\times 0.0001$ applied **once** on median composite | $\times 0.0001$ applied **once** on median composite | VERIFIED |
| **Masking Policy** | SCL `[4, 5]`, QA60 bits 10, 11 applied pre-median | SCL `[4, 5]`, QA60 bits 10, 11 applied pre-median | VERIFIED |
| **Destination Folder** | `AP_Cotton_V2_Sentinel2_Pilot` (Google Drive) | `AP_Cotton_V2_Sentinel2_Pilot` (Google Drive) | VERIFIED |
| **Format Options** | `{"cloudOptimized": True, "noData": -9999.0}` | `{"cloudOptimized": True, "noData": -9999.0}` | VERIFIED |
| **Paid GCP Resources** | `False` | `False` | VERIFIED |

---

## 3. Duplicate Submissions & Earth Engine Task Inspection

1. **Local SQLite Duplicate Check:**  
   - SQLite table `phase1_export_products` shows `ee_task_id = None` for both products.
   - Table `phase1f_task_history` contains only the initial manifest preparation records (`MANIFEST_PREPARED` $\to$ `AWAITING_APPROVAL`).
   - Zero local active, submitted, or running tasks exist.
2. **Live Earth Engine Task History Inspection:**  
   - Attempted live query against `ee.batch.Task.list()`.
   - **Environment Limitation Reported:** The offline sandbox has no network access (`oauth2.googleapis.com` could not be resolved due to DNS sandbox boundary: `[Errno 11001] getaddrinfo failed`).
   - **Finding:** Because live EE cannot be contacted from within the sandbox, the live task queue could not be read directly from Google's servers. **We do NOT assume that no duplicate exists on the cloud side.** Live task history must be queried in the user's external authenticated PowerShell session before initial task submission.

---

## 4. Dry-Run Execution & Safety Gate Verification

The local dry-run path was executed through the pipeline functions with live adapter safety controls enabled:

| Safety Gate | Verification Result | Detail |
|---|---|---|
| **Gate 1: Unconfirmed Dry-Run Lock** | **PASSED** | Invoking `submit_phase1f_approved_exports` with `confirm_submit=False` raised `Phase1PipelineError: Phase 1F submission is locked: BOTH --enable-live-ee and --confirm-submit are required.` |
| **Gate 2: Missing Approval Lock** | **PASSED** | Invoking with `confirm_submit=True` without prior user approval raised `Phase1PipelineError: Manifest does not contain a valid approval_record.` |
| **Gate 3: Stale Checksum Protection** | **PASSED** | Invoking with a modified or mismatched manifest SHA-256 raised `Phase1PipelineError` detecting checksum mismatch. |
| **Gate 4: Adapter Submission Guard** | **PASSED** | `LiveEarthEngineBackendAdapter(allow_export_submission=False).submit_export_task(...)` returned `status='BLOCKED'`, `task_submitted_live=False`, and submitted zero tasks. |
| **Gate 5: Zero EE Tasks Submitted** | **PASSED** | Exactly 0 Earth Engine tasks were created or staged. |
| **Gate 6: Zero Downloads** | **PASSED** | No file download requests were dispatched. |
| **Gate 7: Zero SQLite Mutations** | **PASSED** | Verified SQLite database before and after dry-run; approval status remains `AWAITING_APPROVAL`. |

---

## 5. Automated Tests & Protection Verification

1. **Phase 1E/1F/1G Test Suite:**  
   `python -m unittest tests.unit.test_phase1e_1f_1g_pipeline`  
   **29 tests run, 29 passed, 0 failures, 0 errors.**
2. **Full V2 Repository Test Suite:**  
   `python -m unittest discover -s tests -t .`  
   **59 tests run: 57 passed, 2 skipped** (live integration network gates), **0 failures, 0 errors.**
3. **Protected Baseline Verification:**  
   `python geospatial/scripts/verify_protected.py`  
   **113/113 files matched (0 missing, 0 mismatched, 0 malformed). Status: `VERIFIED`.**

---

## 6. Deliverables Created

1. **Dry-Run Report:**  
   [`docs/PHASE_1G_KURNOOL_PILOT_DRY_RUN_REPORT.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/PHASE_1G_KURNOOL_PILOT_DRY_RUN_REPORT.md) (and [`PHASE_1G_KURNOOL_PILOT_DRY_RUN_REPORT.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/PHASE_1G_KURNOOL_PILOT_DRY_RUN_REPORT.md)).
2. **Machine-Readable Dry-Run JSON:**  
   [`geospatial/outputs/phase1g_kurnool_pilot_dry_run.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1g_kurnool_pilot_dry_run.json) (and [`phase1g_kurnool_pilot_dry_run.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/phase1g_kurnool_pilot_dry_run.json)).
3. **Re-runnable Execution Script:**  
   [`geospatial/scripts/execute_phase1g_kurnool_dry_run.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/execute_phase1g_kurnool_dry_run.py).
