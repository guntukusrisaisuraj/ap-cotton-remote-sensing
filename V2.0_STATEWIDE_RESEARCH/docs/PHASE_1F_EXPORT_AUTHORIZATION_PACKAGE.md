# AP Cotton V2.0 — Phase 1F Export Authorization Package Report

**Final Authorization Package Status:** `AUTHORIZATION_PACKAGE_READY_FOR_USER_REVIEW`  

> [!IMPORTANT]
> **Strict Operational Boundary Notice:**  
> This package prepares and audits the authorization artifacts for user review. **No Earth Engine export tasks were submitted (0 tasks created). No products have been approved in SQLite. No imagery has been downloaded. No paid cloud resources have been provisioned.** The status of all products remains `AWAITING_APPROVAL` pending explicit user authorization.

---

## 1. Source Data & Manifest Verification

All authoritative data sources across Phase 1E and Phase 1F have been cross-checked and verified:

- **Canonical Manifest SHA-256 (recomputed):**  
  `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`
- **Manifest Raw Bytes SHA-256:**  
  `661513256de99710d48ab6fc424de8047076964d4b16451583b09225c4259a82`
- **SQLite Database Record:**  
  Manifest table `phase1e_manifests` matches `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576` with approval status `AWAITING_APPROVAL`.
- **Temporal Suitability JSON & Export Inventory CSV:**  
  Both reference the identical canonical manifest SHA-256 and confirm 20 products total (18 ready, 2 review required, 0 insufficient).
- **Serialization Audit & Pre-Export Readiness:**  
  `phase1e_export_serialization_audit.json` and `phase1f_pre_export_readiness_audit.json` confirm zero discrepancy.

---

## 2. Product Selection Summary

- **Total Primary Products:** 20 ($5\text{ tiles} \times 2\text{ temporal windows} \times 2\text{ resolutions}$)
- **Eligible Products Included in Authorization Package:** **Exactly 18 products** (`READY_FOR_EXPORT_PREPARATION`)
- **Excluded Products Requiring Scientific Review:** **Exactly 2 products** (`REVIEW_REQUIRED`)

### Explicit Exclusion of Prakasam Window A
The two Prakasam `WINDOW_A` products are strictly excluded from this authorization package:
1. `EXP_AP_TILE_R0037_C0028_WINDOW_A_10m`
2. `EXP_AP_TILE_R0037_C0028_WINDOW_A_20m`

**Exclusion Justification:**
The live Earth Engine temporal suitability query measured `mean_usable_clear_observations_per_pixel = 1.44`, which is below the scientific threshold of $\ge 1.50$ usable clear observations per pixel. The window has only 3 unique acquisition dates with a 22-day trailing gap. These products cannot be submitted under standard batch authorization without explicit user override.

---

## 3. Auditable Authorization Package (18 Eligible Products)

Every eligible product has been audited for geometry, spatial grid, spectral configuration, destination settings, and volume estimation:

| Product ID | Tile ID | District | Window | Res | Dimensions | CRS | Transform `[xScale, xShear, xOrigin, yShear, yScale, yOrigin]` | Bands | Dtype / NoData | Est. Size (Uncomp / COG) | Config Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `EXP_AP_TILE_R0036_C0019_WINDOW_A_10m` | AP_TILE_R0036_C0019 | Kurnool | WINDOW_A | 10m | 1122x914 | EPSG:32644 | `[10.0, 0.0, 201720.0, 0.0, -10.0, 1759600.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.65 MB / 10.23 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0036_C0019_WINDOW_A_20m` | AP_TILE_R0036_C0019 | Kurnool | WINDOW_A | 20m | 561x457 | EPSG:32644 | `[20.0, 0.0, 201720.0, 0.0, -20.0, 1759600.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.87 MB / 3.88 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0036_C0019_WINDOW_B_10m` | AP_TILE_R0036_C0019 | Kurnool | WINDOW_B | 10m | 1122x914 | EPSG:32644 | `[10.0, 0.0, 201720.0, 0.0, -10.0, 1759600.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.65 MB / 10.23 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0036_C0019_WINDOW_B_20m` | AP_TILE_R0036_C0019 | Kurnool | WINDOW_B | 20m | 561x457 | EPSG:32644 | `[20.0, 0.0, 201720.0, 0.0, -20.0, 1759600.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.87 MB / 3.88 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0046_C0034_WINDOW_A_10m` | AP_TILE_R0046_C0034 | Guntur | WINDOW_A | 10m | 1114x908 | EPSG:32644 | `[10.0, 0.0, 355080.0, 0.0, -10.0, 1795520.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.43 MB / 10.10 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0046_C0034_WINDOW_A_20m` | AP_TILE_R0046_C0034 | Guntur | WINDOW_A | 20m | 557x454 | EPSG:32644 | `[20.0, 0.0, 355080.0, 0.0, -20.0, 1795520.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.79 MB / 3.83 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0046_C0034_WINDOW_B_10m` | AP_TILE_R0046_C0034 | Guntur | WINDOW_B | 10m | 1114x908 | EPSG:32644 | `[10.0, 0.0, 355080.0, 0.0, -10.0, 1795520.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.43 MB / 10.10 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0046_C0034_WINDOW_B_20m` | AP_TILE_R0046_C0034 | Guntur | WINDOW_B | 20m | 557x454 | EPSG:32644 | `[20.0, 0.0, 355080.0, 0.0, -20.0, 1795520.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.79 MB / 3.83 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0025_C0001_WINDOW_A_10m` | AP_TILE_R0025_C0001 | Anantapur | WINDOW_A | 10m | 1138x920 | EPSG:32644 | `[10.0, 0.0, 715560.0, 0.0, -10.0, 1618640.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.98 MB / 10.45 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0025_C0001_WINDOW_A_20m` | AP_TILE_R0025_C0001 | Anantapur | WINDOW_A | 20m | 569x460 | EPSG:32644 | `[20.0, 0.0, 715560.0, 0.0, -20.0, 1618640.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.99 MB / 3.96 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0025_C0001_WINDOW_B_10m` | AP_TILE_R0025_C0001 | Anantapur | WINDOW_B | 10m | 1138x920 | EPSG:32644 | `[10.0, 0.0, 715560.0, 0.0, -10.0, 1618640.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.98 MB / 10.45 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0025_C0001_WINDOW_B_20m` | AP_TILE_R0025_C0001 | Anantapur | WINDOW_B | 20m | 569x460 | EPSG:32644 | `[20.0, 0.0, 715560.0, 0.0, -20.0, 1618640.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.99 MB / 3.96 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0037_C0028_WINDOW_B_10m` | AP_TILE_R0037_C0028 | Prakasam | WINDOW_B | 10m | 1118x908 | EPSG:32644 | `[10.0, 0.0, 294240.0, 0.0, -10.0, 1735160.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.49 MB / 10.13 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0037_C0028_WINDOW_B_20m` | AP_TILE_R0037_C0028 | Prakasam | WINDOW_B | 20m | 559x454 | EPSG:32644 | `[20.0, 0.0, 294240.0, 0.0, -20.0, 1735160.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.81 MB / 3.84 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0001_C0015_WINDOW_A_10m` | AP_TILE_R0001_C0015 | Chittoor | WINDOW_A | 10m | 1130x904 | EPSG:32644 | `[10.0, 0.0, 201260.0, 0.0, -10.0, 1407960.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.59 MB / 10.19 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0001_C0015_WINDOW_A_20m` | AP_TILE_R0001_C0015 | Chittoor | WINDOW_A | 20m | 565x452 | EPSG:32644 | `[20.0, 0.0, 201260.0, 0.0, -20.0, 1407960.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.85 MB / 3.86 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0001_C0015_WINDOW_B_10m` | AP_TILE_R0001_C0015 | Chittoor | WINDOW_B | 10m | 1130x904 | EPSG:32644 | `[10.0, 0.0, 201260.0, 0.0, -10.0, 1407960.0]` | B2, B3, B4, B8 | float32 / -9999.0 | 15.59 MB / 10.19 MB | VALID_DRIVE |
| `EXP_AP_TILE_R0001_C0015_WINDOW_B_20m` | AP_TILE_R0001_C0015 | Chittoor | WINDOW_B | 20m | 565x452 | EPSG:32644 | `[20.0, 0.0, 201260.0, 0.0, -20.0, 1407960.0]` | B5, B6, B7, B8A, B11, B12 | float32 / -9999.0 | 5.85 MB / 3.86 MB | VALID_DRIVE |

- **Destination Details:** Google Drive folder `AP_Cotton_V2_Sentinel2_Pilot`, Cloud-Optimized GeoTIFF (`cloudOptimized: True`), NoData value `-9999.0`. No paid GCP cloud buckets are configured or requested (`paid_gcp_bucket_used = False`).
- **Cumulative Volume Estimates (18 Products):**
  - Total Uncompressed Volume: **193.30 MB**
  - Total Estimated Cloud-Optimized (DEFLATE) Volume: **126.83 MB**
- **Blockers & Missing Configuration:** **None.** All 18 products have valid transforms, matching grids, non-overlapping names, and verified spatial parameters.

---

## 4. Safety Gates & Enforcement Architecture

The submission entrypoint [`submit_phase1f_approved_exports`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L1534) enforces 8 mandatory safety gates:

1. **Default Dry-Run Lock:**  
   Submissions are blocked unless both `--enable-live-ee` and `--confirm-submit` are explicitly passed.
2. **Explicit Product-Level Authorization:**  
   Only product IDs explicitly present in `approved_export_ids` are submitted. Unapproved products are rejected and skipped.
3. **Scientific Readiness Gating:**  
   Any product classified `REVIEW_REQUIRED` or `INSUFFICIENT_OBSERVATIONS` raises `Phase1PipelineError` and aborts approval.
4. **Manifest Checksum Integrity:**  
   Submissions require matching the verified manifest SHA-256 (`47bce5904b...`). Stale or altered checksums are rejected.
5. **Exact Grid Verification:**  
   Export parameters enforce exact dimensions (`width_px`, `height_px`), CRS (`EPSG:32644`), and affine transform (`crs_transform`).
6. **Explicit Serialization Parameters:**  
   Surface reflectance scale factor `0.0001`, `float32` dtype, and `-9999.0` NoData value are enforced.
7. **Duplicate Task Prevention:**  
   If an export task is already submitted, running, or completed in SQLite, duplicate submission is prevented.
8. **Destination Safety:**  
   Validates Google Drive destination without paid cloud resources.

---

## 5. Verification & Test Suite Execution

All test suites and safety gates were executed in the verified environment:

1. **Phase 1E/1F/1G Suite (`test_phase1e_1f_1g_pipeline.py`):**  
   - Command: `python -m unittest tests.unit.test_phase1e_1f_1g_pipeline`  
   - Result: **29/29 tests PASSED** (includes newly implemented `test_29`).
2. **Full V2 Unit & Integration Suite:**  
   - Command: `python -m unittest discover -s tests -t .`  
   - Result: **59 tests run: 57 passed, 2 skipped** (live EE and real rasters integration gates), **0 failures, 0 errors**.
3. **Protected Baseline Verification:**  
   - Command: `python geospatial/scripts/verify_protected.py`  
   - Result: **113/113 files matched (0 missing, 0 mismatched). Status: `VERIFIED`.**

---

## 6. Deliverables Created

1. **Authorization Package Report:**  
   [`docs/PHASE_1F_EXPORT_AUTHORIZATION_PACKAGE.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/PHASE_1F_EXPORT_AUTHORIZATION_PACKAGE.md) (and copied to [`PHASE_1F_EXPORT_AUTHORIZATION_PACKAGE.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/PHASE_1F_EXPORT_AUTHORIZATION_PACKAGE.md)).
2. **Machine-Readable Package JSON:**  
   [`geospatial/outputs/phase1f_export_authorization_package.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1f_export_authorization_package.json) (and copied to [`phase1f_export_authorization_package.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/phase1f_export_authorization_package.json)).
3. **Automated Unit Tests:**  
   [`tests/unit/test_phase1e_1f_1g_pipeline.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/tests/unit/test_phase1e_1f_1g_pipeline.py#L1506) updated with `test_29` validating the 18/2 selection, exclusion enforcement, dry-run locking, stale checksum rejection, and duplicate suppression.
4. **Re-runnable Generator Script:**  
   [`geospatial/scripts/generate_phase1f_authorization_package.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/generate_phase1f_authorization_package.py).
