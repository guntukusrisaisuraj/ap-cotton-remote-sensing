# AP Cotton V2.0 — Phase 1E Final Review and Phase 1F Pre-Export Readiness Report

**Phase 1E Final Review Status:** `PHASE_1E_FINAL_REVIEW_PASSED`  
**Phase 1F Pre-Export Readiness Status:** `PHASE_1F_PRE_EXPORT_READY`  

> [!IMPORTANT]
> Pre-export readiness is strictly an operational and scientific verification of export readiness. **It is NOT export approval.** Zero (0) Earth Engine tasks have been submitted, no imagery has been downloaded, no export approval records have been set, and no paid cloud resources have been provisioned.

---

## 1. Phase 1E Export Serialization Implementation Verification

Inspection of the actual source code across the pipeline confirms full compliance with the scientific and technical specification:

1. **Normalized Surface Reflectance Scaled Exactly Once:**
   - In [`pilot_workflow.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/pilot_workflow.py#L485-L515), `_build_masked_composite_image` maps `_mask_scene` over the filtered collection, aggregates with `.median()`, applies `.multiply(0.0001)` **exactly once** on the resulting composite, casts via `.toFloat()`, and clips to the true tile polygon via `.clip(ee_geom)`.
   - Automated unit test [`test_25`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/tests/unit/test_phase1e_1f_1g_pipeline.py) verifies the mock Earth Engine call graph: exactly one `multiply(0.0001)` operation occurs across the entire pipeline.
2. **Explicit Data Type:**
   - Server-side cast to `float32` via `.toFloat()`; enforced by validator expecting `"float32"`.
3. **Explicit NoData Semantics:**
   - NoData value is `-9999.0`.
   - Export parameters pass `formatOptions={"cloudOptimized": True, "noData": -9999.0}`.
   - Scene masking is applied via `.updateMask(combined_mask)` **prior to median aggregation**; `.unmask()` is never called before median aggregation or on the composite image, ensuring NoData values never pollute the composite or expand valid land footprint.
4. **Phase 1G Validation Agreement:**
   - [`raster_validator.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/raster/raster_validator.py) checks that all bands are `float32`, NoData metadata matches `-9999.0`, and valid reflectance falls strictly within `[0.0, 1.0]`. Rasters with unscaled DN values (`> 1.0`) or doubly-scaled values (`max <= 0.0005`) are rejected.
5. **Partial-Border Tile Footprint Preservation:**
   - In [`phase1_master_pipeline.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L2240-L2255), Phase 1G validation computes clipped polygon pixel coverage and explicitly fails any partial boundary tile where valid pixels exist outside the clipped Andhra Pradesh boundary (`valid_pixels_outside_tile_polygon > 0`). Tested and verified in `test_27`.
6. **Invariance of Geometric, Spatial, and Scientific Specifications:**
   - Product IDs, band lists and ordering, CRS (`EPSG:32644`), affine transforms (`crs_transform`), pixel dimensions, and temporal windows remain 100% identical.
   - The two Prakasam `WINDOW_A` products (`EXP_AP_TILE_R0037_C0028_WINDOW_A_10m` and `EXP_AP_TILE_R0037_C0028_WINDOW_A_20m`) remain strictly `REVIEW_REQUIRED` (`mean_usable_observations = 1.44 < 1.50`).

---

## 2. Investigation and Resolution of the Dimension Tolerance Deviation

### Investigation Findings
The function `calculate_expected_dimensions` in [`raster_validator.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/raster/raster_validator.py) estimates pixel dimensions directly from the raw bounding box of an arbitrary Shapely tile geometry in the target CRS:
$$\text{span}_y = \text{maxy} - \text{miny}$$
For the partial Chittoor tile [`AP_TILE_R0001_C0015`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_grid_v2.gpkg), $\text{span}_y = 9004.79\text{ m}$. At $10.0\text{ m}$ resolution, the naive geometric estimate is:
$$\text{round}(9004.79 / 10.0) = 900\text{ px}$$
With the original $\pm 2\text{ px}$ tolerance:
$$\text{allowed\_height\_range} = [898, 903]\text{ px}$$
However, the authoritative export grid is computed by [`compute_aligned_export_grid_spec`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L231-L308), which snaps tile bounding boxes outward to integer multiples of $20.0\text{ m}$ to guarantee that $10\text{ m}$ and $20\text{ m}$ products share identical origins, identical corners, and exact $2:1$ integer pixel nesting without sub-pixel shifts:
- Snapped bounding box for Chittoor: $\text{snap\_maxy} = 1407960.0$, $\text{snap\_miny} = 1398920.0 \implies \text{span} = 9040.0\text{ m}$.
- Snapped 20m height: $9040.0 / 20.0 = 452\text{ px}$.
- Nested 10m height: $452 \times 2 = 904\text{ px}$.

Because the outward snap to $20\text{ m}$ alignment can expand bounding extents by up to $20\text{ m}$ at each boundary ($40\text{ m}$ total $= 4$ pixels at $10\text{ m}$ resolution), any raster generated on the snapped grid could exceed a raw un-snapped $\pm 2\text{ px}$ envelope.

### Resolution Implemented
1. **Separation of Concerns:**
   - `calculate_expected_dimensions` retains its strict **$\pm 2\text{ px}$** tolerance for preliminary geometry-only heuristics.
   - For real raster recovery and Phase 1G validation, [`validate_raster_product`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/raster/raster_validator.py#L95) and [`DownloadAdapter.recover_product`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/raster/download_adapter.py#L84) accept `expected_width_px`, `expected_height_px`, and `expected_crs_transform` from the approved manifest.
2. **Strict Manifest Grid Enforcement:**
   - In exact manifest grid mode, rasters must match the approved manifest dimensions **to the exact pixel** ($0\text{ px}$ tolerance) and the affine transform within $1\times 10^{-6}$.
   - Regression test `test_28` proves that off-by-one rasters ($903\text{ px}$ or $905\text{ px}$) or shifted affine origins are strictly rejected.
3. **Preservation of 10m/20m Nesting:**
   - For all 5 tiles and both windows, `width_10m == 2 * width_20m`, `height_10m == 2 * height_20m`, and the origin offsets match identically.

---

## 3. Verification of Generated Artifacts and Checksums

All Phase 1E artifacts exist, are self-consistent, and cross-reference the canonical manifest checksum:

| Artifact | Path | Verification Check |
|---|---|---|
| Manifest (Canonical SHA-256) | [`geospatial/outputs/phase1e_export_manifest.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_export_manifest.json) | `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576` |
| Manifest Raw File (Bytes SHA-256) | [`geospatial/outputs/phase1e_export_manifest.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_export_manifest.json) | `661513256de99710d48ab6fc424de8047076964d4b16451583b09225c4259a82` |
| SQLite Manifest Record | [`database/processing_status.db`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/database/processing_status.db) (`phase1e_manifests`) | Matches canonical SHA-256; status `AWAITING_APPROVAL` |
| Temporal Suitability JSON | [`geospatial/outputs/phase1e_temporal_suitability.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_temporal_suitability.json) | References canonical SHA-256; live EE metrics preserved |
| Export Inventory CSV | [`geospatial/outputs/phase1e_export_inventory.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_export_inventory.csv) | 20 products matching JSON exactly |
| Serialization Audit JSON | [`geospatial/outputs/phase1e_export_serialization_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_export_serialization_audit.json) | All 11 verification checks PASSED |
| Pre-Export Readiness JSON | [`geospatial/outputs/phase1f_pre_export_readiness_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1f_pre_export_readiness_audit.json) | All 14 verification checks PASSED |

---

## 4. Final Regression Test and Protection Suite Results

1. **Phase 1E, 1F, and 1G Automated Suite:**
   - Command: `python -m unittest tests.unit.test_phase1e_1f_1g_pipeline`
   - Results: **28 tests run, 28 passed, 0 failures, 0 errors**.
2. **Full V2 Repository Test Suite:**
   - Command: `python -m unittest discover -s tests -t .`
   - Results: **58 tests run, 56 passed, 2 skipped** (live network Earth Engine and real rasters integration gates), **0 failures, 0 errors**.
3. **Protected V1.0 File Baseline Verification:**
   - Command: `python geospatial/scripts/verify_protected.py`
   - Results: **113/113 files matched, 0 mismatched, 0 missing, 0 malformed**. Status: **`VERIFIED`**.

---

## 5. Phase 1F Pre-Export Readiness Inventory (20 Products)

Scientific classification across the 20 primary products ($5\text{ tiles} \times 2\text{ temporal windows} \times 2\text{ resolutions}$):
- **Eligible for Future User-Authorized Export:** **18 products** (`READY_FOR_EXPORT_PREPARATION`)
- **Requires Scientific Review Before Export:** **2 products** (`REVIEW_REQUIRED`)
- **Insufficient Observations:** **0 products**

| Export ID | Res | Tile ID | District | Window | Dimensions | CRS | Bands | Clear Cov | Mean Obs | Readiness Classification |
|---|---|---|---|---|---|---|---|---|---|---|
| `EXP_AP_TILE_R0036_C0019_WINDOW_A_10m` | 10m | AP_TILE_R0036_C0019 | Kurnool | WINDOW_A | 1122x914 | EPSG:32644 | B2,B3,B4,B8 | 0.9999 | 2.11 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0036_C0019_WINDOW_A_20m` | 20m | AP_TILE_R0036_C0019 | Kurnool | WINDOW_A | 561x457 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9999 | 2.11 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0036_C0019_WINDOW_B_10m` | 10m | AP_TILE_R0036_C0019 | Kurnool | WINDOW_B | 1122x914 | EPSG:32644 | B2,B3,B4,B8 | 1.0000 | 6.39 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0036_C0019_WINDOW_B_20m` | 20m | AP_TILE_R0036_C0019 | Kurnool | WINDOW_B | 561x457 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 1.0000 | 6.39 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0046_C0034_WINDOW_A_10m` | 10m | AP_TILE_R0046_C0034 | Guntur | WINDOW_A | 1114x908 | EPSG:32644 | B2,B3,B4,B8 | 0.9929 | 2.43 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0046_C0034_WINDOW_A_20m` | 20m | AP_TILE_R0046_C0034 | Guntur | WINDOW_A | 557x454 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9929 | 2.43 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0046_C0034_WINDOW_B_10m` | 10m | AP_TILE_R0046_C0034 | Guntur | WINDOW_B | 1114x908 | EPSG:32644 | B2,B3,B4,B8 | 0.9990 | 6.10 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0046_C0034_WINDOW_B_20m` | 20m | AP_TILE_R0046_C0034 | Guntur | WINDOW_B | 557x454 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9990 | 6.10 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0025_C0001_WINDOW_A_10m` | 10m | AP_TILE_R0025_C0001 | Anantapur | WINDOW_A | 1138x920 | EPSG:32644 | B2,B3,B4,B8 | 0.9818 | 3.93 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0025_C0001_WINDOW_A_20m` | 20m | AP_TILE_R0025_C0001 | Anantapur | WINDOW_A | 569x460 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9818 | 3.93 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0025_C0001_WINDOW_B_10m` | 10m | AP_TILE_R0025_C0001 | Anantapur | WINDOW_B | 1138x920 | EPSG:32644 | B2,B3,B4,B8 | 0.9808 | 4.38 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0025_C0001_WINDOW_B_20m` | 20m | AP_TILE_R0025_C0001 | Anantapur | WINDOW_B | 569x460 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9808 | 4.38 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0037_C0028_WINDOW_A_10m` | 10m | AP_TILE_R0037_C0028 | Prakasam | WINDOW_A | 1118x908 | EPSG:32644 | B2,B3,B4,B8 | 0.9964 | 1.44 | **REVIEW_REQUIRED** |
| `EXP_AP_TILE_R0037_C0028_WINDOW_A_20m` | 20m | AP_TILE_R0037_C0028 | Prakasam | WINDOW_A | 559x454 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9964 | 1.44 | **REVIEW_REQUIRED** |
| `EXP_AP_TILE_R0037_C0028_WINDOW_B_10m` | 10m | AP_TILE_R0037_C0028 | Prakasam | WINDOW_B | 1118x908 | EPSG:32644 | B2,B3,B4,B8 | 0.9991 | 4.39 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0037_C0028_WINDOW_B_20m` | 20m | AP_TILE_R0037_C0028 | Prakasam | WINDOW_B | 559x454 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9991 | 4.39 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0001_C0015_WINDOW_A_10m` | 10m | AP_TILE_R0001_C0015 | Chittoor | WINDOW_A | 1130x904 | EPSG:32644 | B2,B3,B4,B8 | 0.8124 | 2.04 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0001_C0015_WINDOW_A_20m` | 20m | AP_TILE_R0001_C0015 | Chittoor | WINDOW_A | 565x452 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.8124 | 2.04 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0001_C0015_WINDOW_B_10m` | 10m | AP_TILE_R0001_C0015 | Chittoor | WINDOW_B | 1130x904 | EPSG:32644 | B2,B3,B4,B8 | 0.9377 | 3.67 | READY_FOR_EXPORT_PREPARATION |
| `EXP_AP_TILE_R0001_C0015_WINDOW_B_20m` | 20m | AP_TILE_R0001_C0015 | Chittoor | WINDOW_B | 565x452 | EPSG:32644 | B5,B6,B7,B8A,B11,B12 | 0.9377 | 3.67 | READY_FOR_EXPORT_PREPARATION |

### Scientific Review Detail
- **Prakasam `WINDOW_A` Products (`EXP_AP_TILE_R0037_C0028_WINDOW_A_10m` and `_20m`):**
  - **Metric:** `mean_usable_clear_observations_per_pixel = 1.44` (threshold $\ge 1.50$).
  - **Reason:** Only 3 unique acquisition dates exist in this subwindow with a 22-day trailing gap. Clear pixel coverage is high (99.64%), but average observation depth per pixel falls slightly below the 1.50 threshold.
  - **Handling:** These products **cannot** be submitted under standard automated batch execution. They require explicit scientific sign-off or user decision during Phase 1F approval.
