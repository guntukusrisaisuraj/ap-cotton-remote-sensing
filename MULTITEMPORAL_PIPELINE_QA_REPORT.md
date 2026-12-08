# Independent Quality Assurance Report: Andhra Pradesh Multi-Temporal Sentinel-2 Data Pipeline (`multitemporal_v2_20261115` — Task 3 QA Warnings Resolved)

- **QA Review Date (UTC):** `2026-11-15T11:41:25Z`
- **Role:** Senior Geospatial Data Validation Engineer
- **Project Root:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`
- **Audited Modules:**
  - [`processing/satellite/stac_multitemporal_fetcher.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/satellite/stac_multitemporal_fetcher.py)
  - [`processing/features/multitemporal_feature_builder.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/features/multitemporal_feature_builder.py)
- **Preserved Task 1 Baseline Outputs (Untouched):** [`geospatial/outputs/multitemporal_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v1_20261115)
- **New Task 3 V2 Outputs:** [`geospatial/outputs/multitemporal_v2_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115)
- **Independent V2 Verification Script:** [`run_independent_qa_v2.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115/run_independent_qa_v2.py)
- **QA Summary Results CSV:** [`MULTITEMPORAL_PIPELINE_QA_RESULTS.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/MULTITEMPORAL_PIPELINE_QA_RESULTS.csv)
- **Overall QA Verdict:** **`20 PASS, 0 WARNING, 0 FAIL`** — **All 6 Task 2 QA warnings have been resolved and independently verified. Zero (`0`) statewide Google Earth Engine exports have been submitted; pipeline is ready for user review and approval.**

---

## Executive Summary

Following the initial Task 2 QA audit (`14 PASS, 6 WARNING, 0 FAIL`), all six engineering warnings (`QA_1_04`, `QA_2_03`, `QA_2_04`, `QA_3_03`, `QA_3_04`, and `QA_4_02`) were resolved and re-verified in a versioned output directory ([`geospatial/outputs/multitemporal_v2_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115)) without modifying [`multitemporal_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v1_20261115), [`same_footprint_v4_20261104/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/experimental_sentinel2_detection/same_footprint_v4_20261104), or any of the `113` protected baseline files.

1. **Resolution of All 6 QA Warnings (`20 PASS, 0 WARNING, 0 FAIL`):**
   - **`QA_1_04` (QA60 Compatibility):** [`build_gee_server_side_image()`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/satellite/stac_multitemporal_fetcher.py#L383-L430) now checks `img.bandNames().contains("QA60")` before selecting `QA60`, supports `use_qa60_mask: bool = True` (optional), and continues `SCL` cloud/shadow masking (`SCL in {4, 5}`) independently when `QA60` is absent.
   - **`QA_2_03` (EVI Numerical Stability):** [`compute_evi_with_diagnostics()`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/features/multitemporal_feature_builder.py#L229-L315) and GEE server-side code now enforce zero-denominator protection (`|B8 + 6*B4 - 7.5*B2 + 1| > 1e-6`), input reflectance validation (`0.0 < rho <= 1.5`), and a non-clamping physical range filter (`[-1.0, 2.0]`) that preserves high-biomass dense canopy values in `(1.0, 2.0]` without blindly clamping to `[-1, 1]`, while masking instability spikes (such as `1` bright soil pixel at `(94, 37)` in Kadapa `W1` where `B2 = 0.4632` caused `denom = 0.0840` and `raw_EVI = 2.4643`) to `NoData (-9999.0)`.
   - **`QA_2_04` (Temporal Slope Correction):** [`compute_temporal_phenology_features()`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/features/multitemporal_feature_builder.py#L365-L450) now uses documented representative seasonal window midpoint dates (`W1=30.0d [07-01]`, `W2=91.0d [08-31]`, `W3=152.0d [10-31]`, `W4=213.0d [12-31]` from June 1 epoch) consistently across all locations and requires a valid `W4_DEC_JAN` observation plus `>= 2` earlier windows (`valid_count >= 3` and `t_span >= 120.0` days). If `W4_DEC_JAN` is missing at a pixel, `TEMP_NDVI_SLOPE_TREND` strictly evaluates to `NoData (-9999.0)` rather than producing a misleading vegetative-only (`W1..W3`) green-up slope.
   - **`QA_4_02` (Nellore W4 Investigation & Recovery):** Searching the complete `W4_DEC_JAN` (`2024-12-01` to `2025-01-31`) window over the Nellore pilot footprint identified `14` STAC candidate scenes ([`nellore_w4_dec2024_jan2025_candidate_scenes.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115/nellore_w4_dec2024_jan2025_candidate_scenes.csv)), of which `3` scenes pass the `<= 40%` cloud filter and intersect the footprint with valid clear land pixels: `S2B_T44PLA_20241215T051453_L2A` (`2024-12-15`, `78.32%` clear), `S2B_T44PLA_20250104T051321_L2A` (`2025-01-04`, `97.17%` clear), and `S2B_T44PLA_20250107T051747_L2A` (`2025-01-07`, `7.42%` clear). Compositing these `3` scenes recovered **`97.17%` (`15,920 / 16,384` 10m pixels)** of `W4_DEC_JAN` in Nellore, while the `464` water/cloud-masked pixels (`2.83%`) are strictly preserved as `NoData (-9999.0)`.
   - **`QA_3_03` (`B6` & `B7` + Native-Resolution Source Cache):** All `13` pilot scenes (`5` Kadapa + `8` Nellore, `143` GeoTIFFs total) were staged into [`geospatial/outputs/multitemporal_v2_20261115/pilot_source_cache_native/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115/pilot_source_cache_native) with true native `10m` (`128×128`) rasters for `B2, B3, B4, B8` and true native `20m` (`64×64`) rasters for `B5, B6, B7, B8A, B11, B12, SCL`. All `10` spectral bands (including `B6` and `B7`) are now `100%` populated across all `8/8` pilot seasonal windows (`missing_or_unacquired_bands = []`).
   - **`QA_3_04` (Explicit Reflectance Scaling):** Removed the `if median_val > 2.0:` heuristic from [`multitemporal_feature_builder.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/features/multitemporal_feature_builder.py#L94-L220) and replaced it with `ReflectanceScalingConfig` (`source_reflectance_scale=10000.0`, `scale_factor=0.0001`, `output_reflectance_scale=1.0`, `output_dtype="float32"`, `nodata_value=-9999.0`) and `CANONICAL_BAND_METADATA`.
2. **Independent Mathematical Verification (`2.980e-07` Max Float32 Error, `100%` Exact Match):** Independent first-principles recalculation of all `74` bands across both V2 pilot GeoTIFFs (`2,424,832` band-pixels) matched with `max_abs_error = 2.980e-07` (single-ULP `float32`/`float64` rounding) and `100%` identical `NoData (-9999.0)` masks.
3. **Protected Baseline Integrity (`113/113` Verified):** All `113` protected files in [`deployment/protected_hashes_baseline.tsv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/deployment/protected_hashes_baseline.tsv) match their exact SHA-256 digests (`0` modifications, `0` overwrites).

---

## 1. Summary of QA Checks (`20 PASS, 0 WARNING, 0 FAIL`)

All `20` checks are recorded in [`MULTITEMPORAL_PIPELINE_QA_RESULTS.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/MULTITEMPORAL_PIPELINE_QA_RESULTS.csv):

| Check ID | Verification Domain | QA Check Description | Task 2 Status | Task 3 V2 Status | Summary of Observed V2 Evidence |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `QA_1_01` | 1. Seasonal Window Verification | Four Kharif window date bounds (`W1..W4`) & representative midpoint dates | `PASS` | **`PASS`** | Exact calendar bounds and representative dates (`07-01/d30`, `08-31/d91`, `10-31/d152`, `12-31/d213`) verified across all `7,488` manifest rows. |
| `QA_1_02` | 1. Seasonal Window Verification | No cross-season substitution & accurate date logging | `PASS` | **`PASS`** | All `12/12` composited pilot scene dates (`5` Kadapa + `7` Nellore) fall strictly within their seasonal window bounds. |
| `QA_1_03` | 1. Seasonal Window Verification | Multi-scene seasonal compositing (`nanmedian`) | `PASS` | **`PASS`** | `W3_OCT_NOV` composites `2` scenes in Kadapa (`100%` clear) & Nellore (`99.88%` clear); `W4_DEC_JAN` in Nellore composites `3` scenes (`2024-12-15`, `2025-01-04`, `2025-01-07`, `97.17%` clear). |
| `QA_1_04` | 1. Seasonal Window Verification | **QA60 existence check & optional QA60 masking in GEE builder** | `WARNING` | **`PASS`** | Verified via mock `ee` harness across 3 scenarios: (1) With `QA60` present (`PASS`), (2) Without `QA60` present (`PASS`, no failure), (3) `use_qa60_mask=False` (`PASS`). |
| `QA_2_01` | 2. Spectral & Temporal Features | Independent recalculation of all `60` seasonal bands (`B2..B12` + `5` indices) | `PASS` | **`PASS`** | **`2.980e-07` max abs error** (`float32` machine epsilon) and `100%` identical `NoData` masks across all `60` seasonal bands (including `B6, B7`) in both V2 pilot stacks. |
| `QA_2_02` | 2. Spectral & Temporal Features | Independent recalculation of `14` temporal phenology bands | `PASS` | **`PASS`** | **`2.980e-07` max abs error** and `100%` identical `NoData (-9999.0)` masks across all `14` temporal bands in both V2 pilot stacks. |
| `QA_2_03` | 2. Spectral & Temporal Features | **EVI numerical stability, zero-denominator guard, and non-clamping validation** | `WARNING` | **`PASS`** | Guards `|denom| > 1e-6`, preserves high-biomass `EVI = 1.1232` (`> 1.0`) without blind `[-1, 1]` clipping, and masks instability spikes outside `[-1.0, 2.0]` to `-9999.0` in both NumPy and GEE code. |
| `QA_2_04` | 2. Spectral & Temporal Features | **Temporal slope correction (`TEMP_NDVI_SLOPE_TREND`) & missing-`W4` rule** | `WARNING` | **`PASS`** | Uses consistent representative dates `[30, 91, 152, 213]` and requires valid `W4_DEC_JAN` + `>= 2` earlier windows; all `464` `W4`-masked pixels in Nellore strictly evaluate to `-9999.0`. |
| `QA_3_01` | 3. Raster Validation | CRS, affine transform, `10m` grid, `74` band descriptions, and alignment | `PASS` | **`PASS`** | Verified `10/10` V2 GeoTIFFs (`EPSG:32643` Kadapa, `EPSG:32644` Nellore, `128×128` at `10.0m`, `float32`, `NoData = -9999.0`, `0` alignment mismatches). |
| `QA_3_02` | 3. Raster Validation | Resampling (`native 10m` direct read, `20m` reflectance `bilinear`, `20m SCL` `nearest`) | `PASS` | **`PASS`** | Native `10m` bands (`B2,B3,B4,B8`) read directly without re-interpolation; `20m` reflectance (`B5,B6,B7,B8A,B11,B12`) resampled via `bilinear`; `20m SCL` resampled via `nearest`. |
| `QA_3_03` | 3. Raster Validation | **Native `10m`/`20m` source cache refresh & full `B6, B7` population** | `WARNING` | **`PASS`** | Verified `52/52` native `10m` rasters (`128×128`) and `91/91` native `20m` rasters (`64×64`) in `pilot_source_cache_native`; `0` missing bands across all `8/8` pilot windows. |
| `QA_3_04` | 3. Raster Validation | **Explicit reflectance scaling configuration replacing median heuristic** | `WARNING` | **`PASS`** | `median_val > 2.0` heuristic removed; replaced by `ReflectanceScalingConfig` (`10000 -> 1.0`, `0.0001`, `float32`, `-9999.0`) and `CANONICAL_BAND_METADATA`. |
| `QA_4_01` | 4. Missing Seasonal Data | Forensic root cause of rejected Nellore `W4` scene `S2A_T44PLA_20241223T052219_L2A` | `PASS` | **`PASS`** | `2024-12-23` (`R019` western swath edge, `0%` footprint pixels) is automatically rejected (`ZERO_CLEAR_LAND_PIXELS_AFTER_SCL_MASK`) and logged in `rejected_scenes`. |
| `QA_4_02` | 4. Missing Seasonal Data | **Complete `W4_DEC_JAN` (`2024-12-01..2025-01-31`) search & composite recovery in Nellore** | `WARNING` | **`PASS`** | Audited all `14` STAC scenes in `Dec 2024–Jan 2025`; composited `3` eligible scenes (`2024-12-15`, `2025-01-04`, `2025-01-07`), recovering `15,920 / 16,384` pixels (`97.17%`). |
| `QA_4_03` | 4. Missing Seasonal Data | Missing-data propagation on masked pixels (`464` `W4`-masked pixels in Nellore) | `PASS` | **`PASS`** | All `464` `W4`-masked pixels in Nellore strictly propagate `-9999.0` to `W4_*`, `TEMP_NDVI_DIFF_W4_MINUS_W3`, `TEMP_SWIR_BOLL_INDEX_W4_W3`, and `TEMP_NDVI_SLOPE_TREND`. |
| `QA_5_01` | 5. Statewide Tile-Grid Validation | Complete AP state coverage, equal-area (`EPSG:6933`) sum, `0` gaps, `0` overlaps | `PASS` | **`PASS`** | `1,872` unique tiles, `0` outside AP, `0.0000 m²` gap, `16,315,384.3982 ha` clipped equal-area sum (`0.000000 ha` diff vs. AP state boundary). |
| `QA_5_02` | 5. Statewide Tile-Grid Validation | Tile-window record completeness (`1,872 × 4 = 7,488`) | `PASS` | **`PASS`** | `7,488` unique `acquisition_unit_id` rows (`7,480` planned + `8/8` `ACQUIRED_LOCAL_PILOT_VERIFIED` across Kadapa and Nellore). |
| `QA_5_03` | 5. Statewide Tile-Grid Validation | 26-district support & historical 13-parent polygon provenance warning | `PASS` | **`PASS`** | All `26` current AP districts supported (`Yanam` excluded); `100%` of manifest and district rows carry explicit boundary provenance warnings. |
| `QA_6_01` | 6. Export Safety & Baseline Integrity | Zero (`0`) statewide GEE exports submitted & dual-flag lock | `PASS` | **`PASS`** | `0` GEE export tasks submitted (`enable_live_ee=False`, `confirm_submit=False`). |
| `QA_6_02` | 6. Export Safety & Baseline Integrity | Protected baseline (`113/113`) & V1 pilot outputs integrity | `PASS` | **`PASS`** | `113/113` protected files in `deployment/protected_hashes_baseline.tsv` verified (`0` mismatches); `multitemporal_v1_20261115/` and `same_footprint_v4_20261104/` untouched. |

---

## 2. Detailed Verification of the Six Resolved QA Warnings

### Resolution 1: `QA60` Compatibility in GEE Image Builder (`QA_1_04` — `PASS`)

- **Code Updated:** [`processing/satellite/stac_multitemporal_fetcher.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/satellite/stac_multitemporal_fetcher.py#L383-L435) (`build_gee_server_side_image` and `build_gee_tile_window_export_spec`).
- **Engineering Implementation:**
  1. Added `use_qa60_mask: bool = True` (configurable on both the pipeline instance and per-call in `build_gee_server_side_image()`).
  2. When `use_qa60_mask=True`, checks server-side band existence via `has_qa60 = img.bandNames().contains("QA60")`, constructs a safe fallback band `img.addBands(ee.Image.constant(0).rename("QA60").toUint16(), overwrite=False)` so `select(["QA60"])` never fails even if evaluated eagerly by the Python client, and uses `ee.Algorithms.If(has_qa60, scl_mask.And(qa60_clear), scl_mask)` so scenes without `QA60` seamlessly fall back to `SCL` cloud/shadow masking (`retained_scl_classes = (4, 5)`).
- **Independent Verification (`test_gee_qa60_compatibility_and_server_side_builder`):**
  - **Scenario 1 (Scene WITH `QA60`, `use_qa60_mask=True`):** Verified `bandNames().contains("QA60")` is checked, `QA60` bits `10` and `11` are masked, and all `15` output bands are produced (`PASS`).
  - **Scenario 2 (Scene WITHOUT `QA60`, `use_qa60_mask=True`):** Verified no `KeyError` or band selection failure occurs when `QA60` is absent from `img.bandNames()`, and `SCL` masking continues independently (`PASS`).
  - **Scenario 3 (Scene WITHOUT `QA60`, `use_qa60_mask=False`):** Verified `QA60` logic is bypassed completely and `SCL` masking operates standalone (`PASS`).

---

### Resolution 2: `EVI` Numerical Stability & Physical Range Rules (`QA_2_03` — `PASS`)

- **Code Updated:** [`processing/features/multitemporal_feature_builder.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/features/multitemporal_feature_builder.py#L229-L315) (`compute_evi_with_diagnostics`) and [`processing/satellite/stac_multitemporal_fetcher.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/satellite/stac_multitemporal_fetcher.py#L440-L465).
- **Documented EVI Validity Rules:**
  1. **Input Reflectance Validity:** `B8`, `B4`, and `B2` must be finite, `!= -9999.0`, and within `(0.0, 1.5]`.
  2. **Zero-Denominator Protection:** `|B8 + 6.0*B4 - 7.5*B2 + 1.0| > 1e-6`. Pixels failing this guard are set to `NoData (-9999.0)`.
  3. **Non-Clamping Physical Validity Filter (`[-1.0, 2.0]`):** Unlike `NDVI` (which is mathematically bounded by `[-1, 1]`), the `EVI` formula `2.5 * (B8 - B4) / (B8 + 6*B4 - 7.5*B2 + 1)` is not bounded by `1.0` and can legitimately reach `1.0 < EVI <= 1.25` in very dense, high-chlorophyll canopies, whereas bright blue reflectance (`B2`) on soil/cloud edges where `7.5 * B2 > B8 + 6*B4 + 1 - eps` drives the denominator toward zero and creates unphysical spikes (`> 2.0` or `< -1.0`). Therefore, `EVI` is **never blindly clamped to `[-1, 1]`**; values within `[-1.0, 2.0]` are preserved unmodified, while instability outliers outside `[-1.0, 2.0]` are masked to `NoData (-9999.0)`.
- **Forensic Outlier Investigation in Pilot Rasters:**
  - Across all `8` pilot windows (`131,072` total pixel-windows), `0` pixels had `|denom| <= 1e-6`, `0` pixels fell below `-1.0`, and **exactly `1` pixel** exceeded `2.0`:
    - **Location:** `KADAPA_PILOT_T43PHS`, window `W1_JUN_JUL` (`2024-06-16`), pixel `(row=94, col=37)` (native `10m` bright bare-soil/building edge).
    - **Observed Reflectances:** `B2 = 0.4632`, `B4 = 0.3536`, `B8 = 0.4364`.
    - **Denominator:** `0.4364 + 6.0*(0.3536) - 7.5*(0.4632) + 1.0 = 0.0840`.
    - **Unfiltered Raw EVI:** `2.5 * (0.4364 - 0.3536) / 0.0840 = 2.4643` (an unphysical aerosol-correction denominator spike on bright bare ground with `NDVI = 0.1048`).
    - **V2 Resolution:** Properly detected and masked to `NoData (-9999.0)`, and logged in `evi_numerical_diagnostics` (`outlier_above_max_masked_pixels = 1`, `final_valid_evi_pixels = 16383`).
- **Independent Unit Test Verification (`test_evi_numerical_stability_unit_cases`):**
  - Normal cotton canopy (`B8=0.42, B4=0.08, B2=0.05`) -> `EVI = 0.557377` (`PASS`).
  - Dense high-biomass canopy (`B8=0.65, B4=0.03, B2=0.06`) -> **`EVI = 1.123188` preserved unmodified (`> 1.0`, not clamped to `1.0`)** (`PASS`).
  - Exact zero denominator (`B8=0.20, B4=0.05, B2=0.20`, `denom = 0.0`) -> `-9999.0` (`PASS`).
  - Positive denominator spike (`EVI = +100.0`) & negative spike (`EVI = -10.0`) -> `-9999.0` (`PASS`).

---

### Resolution 3: Temporal Slope Correction (`QA_2_04` — `PASS`)

- **Code Updated:** [`processing/features/multitemporal_feature_builder.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/features/multitemporal_feature_builder.py#L365-L450).
- **Documented Temporal Slope Specification:**
  1. **Consistent Representative Seasonal Dates:** Because each seasonal composite combines multiple Sentinel-2 passes across a 61–62 day window, `TEMP_NDVI_SLOPE_TREND` uses documented representative midpoint dates consistently across all `1,872` tiles (never an arbitrary single-scene acquisition date):
     - `W1_JUN_JUL`: `07-01` -> **`30.0` days** from `June 1` (`06-01 = Day 0.0`)
     - `W2_AUG_SEP`: `08-31` -> **`91.0` days** from `June 1`
     - `W3_OCT_NOV`: `10-31` -> **`152.0` days** from `June 1`
     - `W4_DEC_JAN`: `12-31` -> **`213.0` days** from `June 1`
  2. **Missing-Window Protection (`W4_DEC_JAN` Required):** A valid full-season trend requires `valid_count >= 3`, `t_span >= 120.0` days, **and** a valid observation in `W4_DEC_JAN` (`has_w4 = True`). If `W4_DEC_JAN` is `NoData (-9999.0)` at a pixel, `TEMP_NDVI_SLOPE_TREND` returns `NoData (-9999.0)` so that a missing late-season window never produces a misleading positive vegetative-only (`W1..W3`) slope.
- **Independent Verification (`test_temporal_slope_unit_cases` & Nellore V2 Stack):**
  - Synthetic 4-window trajectory `[0.20, 0.35, 0.45, 0.25]` at `[30, 91, 152, 213]` -> `0.040984 / 100d` (`EXACT_MATCH`).
  - Same trajectory with missing `W4` (`[0.20, 0.35, 0.45, -9999.0]`) -> **`-9999.0`** (whereas `v1` returned `+0.204918 / 100d`).
  - In `NELLORE_PILOT_T44PLA` V2: for the `15,916` pixels with valid `W4` + `>= 2` earlier windows, mean `TEMP_NDVI_SLOPE_TREND` is **`0.016328 / 100d`** (reflecting the full Kharif growth + senescence cycle, compared to `0.097987 / 100d` in `v1` when `W4` was missing), and for all `464` `W4`-masked pixels plus `4` pixels with only `2` valid windows (`W2` and `W4`), `TEMP_NDVI_SLOPE_TREND` is strictly `-9999.0`.

---

### Resolution 4: Nellore `W4_DEC_JAN` (`2024-12-01`..`2025-01-31`) Investigation & Recovery (`QA_4_02` — `PASS`)

All `14` Sentinel-2 L2A scenes in Element84 STAC intersecting the Nellore pilot footprint (`EPSG:32644` `[369580, 1544460, 370860, 1545740]`, `EPSG:4326` `[79.792493, 13.967466, 79.804402, 13.979096]`) between **December 1, 2024 and January 31, 2025** were audited by [`investigate_nellore_w4.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115/investigate_nellore_w4.py) and saved to [`nellore_w4_dec2024_jan2025_candidate_scenes.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115/nellore_w4_dec2024_jan2025_candidate_scenes.csv) (plus the local `2024-12-23` swath-edge scene = `15` total records):

| Scene ID | Acquisition Date | Tile ID | Footprint Valid Data (%) | Scene Cloud (%) | `SCL in {4,5}` Pixels (`20m`) | `SCL` Valid (%) | Required Bands (`11`) | QA Selection Decision |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `S2A_T44PLA_20241210T051439_L2A` | `2024-12-10` | `T44PLA` | `100.0%` | `91.99%` | `526 / 4096` | `12.84%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2C_T44PLA_20241210T051408_L2A` | `2024-12-10` | `T44PLA` | `100.0%` | `92.93%` | `322 / 4096` | `7.86%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| **`S2B_T44PLA_20241215T051453_L2A`** | **`2024-12-15`** | **`T44PLA`** | **`100.0%`** | **`29.31%`** | **`3208 / 4096`** | **`78.32%`** | **`All 11 (B2..B12,SCL)`** | **`ELIGIBLE_VALID_W4_OBSERVATION`** |
| `S2A_T44PLA_20241220T050952_L2A` | `2024-12-20` | `T44PLA` | `100.0%` | `99.62%` | `0 / 4096` | `0.00%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2A_T44PLA_20241223T052219_L2A` *(local v4)* | `2024-12-23` | `T44PLA` | `0.0%` *(R019 swath edge)* | `10.44%` | `0 / 4096` | `0.00%` | `All 11 (B2..B12,SCL)` | `REJECTED_ZERO_CLEAR_LAND_PIXELS` |
| `S2B_T44PLA_20241225T050853_L2A` | `2024-12-25` | `T44PLA` | `100.0%` | `100.00%` | `0 / 4096` | `0.00%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2A_T44PLA_20241230T051135_L2A` | `2024-12-30` | `T44PLA` | `100.0%` | `64.99%` | `3259 / 4096` | `79.57%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| **`S2B_T44PLA_20250104T051321_L2A`** | **`2025-01-04`** | **`T44PLA`** | **`100.0%`** | **`28.83%`** | **`3980 / 4096`** | **`97.17%`** | **`All 11 (B2..B12,SCL)`** | **`ELIGIBLE_VALID_W4_OBSERVATION`** |
| **`S2B_T44PLA_20250107T051747_L2A`** | **`2025-01-07`** | **`T44PLA`** | **`7.64%`** | **`3.88%`** | **`304 / 4096`** | **`7.42%`** | **`All 11 (B2..B12,SCL)`** | **`ELIGIBLE_VALID_W4_OBSERVATION`** |
| `S2A_T44PLA_20250112T052421_L2A` | `2025-01-12` | `T44PLA` | `98.12%` | `43.63%` | `3184 / 4096` | `77.73%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2B_T44PLA_20250114T050648_L2A` | `2025-01-14` | `T44PLA` | `100.0%` | `68.45%` | `0 / 4096` | `0.00%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2B_T44PLA_20250117T052047_L2A` | `2025-01-17` | `T44PLA` | `76.64%` | `82.56%` | `2002 / 4096` | `48.88%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2A_T44PLA_20250119T051350_L2A` | `2025-01-19` | `T44PLA` | `100.0%` | `99.96%` | `0 / 4096` | `0.00%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2B_T44PLA_20250124T051138_L2A` | `2025-01-24` | `T44PLA` | `100.0%` | `59.27%` | `258 / 4096` | `6.30%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |
| `S2C_T44PLA_20250129T051439_L2A` | `2025-01-29` | `T44PLA` | `100.0%` | `41.33%` | `727 / 4096` | `17.75%` | `All 11 (B2..B12,SCL)` | `REJECTED_SCENE_CLOUD_GT_40PCT` |

- **Composite Recovery:** Combining the `3` eligible `W4_DEC_JAN` scenes (`2024-12-15`, `2025-01-04`, and `2025-01-07`) via pixel-wise `nanmedian` populates **`15,920 / 16,384` pixels (`97.17%`)** in `NELLORE_PILOT_T44PLA` `W4_DEC_JAN` (`mean W4_NDVI = 0.2532`, `mean W4_EVI = 0.3411`, `mean TEMP_NDVI_DIFF_W4_MINUS_W3 = -0.0818`), while the `464` pixels (`2.83%`, primarily `SCL = 6` water pixels in `2025-01-04` that were cloudy in `2024-12-15`) remain strictly `NoData (-9999.0)`.

---

### Resolution 5 & 6: Native `10m`/`20m` Cache (`B6` & `B7`) and Explicit Reflectance Scaling (`QA_3_03` & `QA_3_04` — `PASS`)

- **Native-Resolution Pilot Cache ([`geospatial/outputs/multitemporal_v2_20261115/pilot_source_cache_native/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115/pilot_source_cache_native)):**
  - Staged `5` scenes for `KADAPA_PILOT_T43PHS` and `8` scenes for `NELLORE_PILOT_T44PLA` (`13 × 11 = 143` GeoTIFFs).
  - Verified `52/52` rasters for `B2, B3, B4, B8` are at true native **`10.0 m × 10.0 m`** (`128 × 128` pixels).
  - Verified `91/91` rasters for `B5, B6, B7, B8A, B11, B12, SCL` are at true native **`20.0 m × 20.0 m`** (`64 × 64` pixels).
  - `B6` (`740 nm`) and `B7` (`783 nm`) are now `100%` populated across all `8` pilot windows (`W1_B6..W4_B7`).
- **Explicit Reflectance Scaling ([`ReflectanceScalingConfig`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/processing/features/multitemporal_feature_builder.py#L94-L220)):**
  - `source_reflectance_scale = 10000.0`, `scale_factor = 0.0001`, `output_reflectance_scale = 1.0`, `output_dtype = "float32"`, `nodata_value = -9999.0`.

---

## 3. Quantitative Comparison of Old (`v1`) vs. New (`v2`) Feature Outputs

Full 148-band comparisons (`74` Kadapa + `74` Nellore) between [`multitemporal_v1_20261115`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v1_20261115) and [`multitemporal_v2_20261115`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115) are saved in [`qa_v1_vs_v2_feature_comparison.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115/qa_v1_vs_v2_feature_comparison.csv). Key highlights:

| Pilot Location | Band / Feature | `v1` Valid Pixels | `v2` Valid Pixels | `v1` Mean | `v2` Mean | Mean `|v2 - v1|` | Technical Reason for Difference |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `KADAPA_PILOT_T43PHS` | `W1_B4` (`10m` Red) | `16,384` | `16,384` | `0.230190` | `0.230182` | `0.008081` | True native `10m` (`v2`) vs. `20m`-upsampled (`v1`); identical scene mean, sharper field edges. |
| `KADAPA_PILOT_T43PHS` | `W1_B5` (`20m` Red-Edge 1) | `16,384` | `16,384` | `0.275449` | `0.275449` | **`0.000000`** | Native `20m` band bilinearly resampled to `10m` in both `v1` and `v2` (`0.0` change). |
| `KADAPA_PILOT_T43PHS` | `W1_B6` / `W1_B7` | `0` *(NoData)* | **`16,384`** | `NoData` | `0.330983 / 0.346893` | `N/A` | Newly populated `20m` Red-Edge 2 (`740nm`) & Red-Edge 3 (`783nm`) bands. |
| `KADAPA_PILOT_T43PHS` | `W1_EVI` | `16,384` | **`16,383`** | `0.179650` | `0.180544` | `0.019620` | Native `10m` `B2, B4, B8` + `1` bare-soil outlier pixel `(94,37)` (`raw_EVI=2.4643`) masked to `-9999.0`. |
| `KADAPA_PILOT_T43PHS` | `TEMP_NDVI_SLOPE_TREND` | `16,384` | `16,384` | `0.005704` | `0.005528` | `0.007343` | Native `10m` `NDVI` + updated representative dates `[30, 91, 152, 213]`. |
| `NELLORE_PILOT_T44PLA` | `W1_B6` / `W1_B7` | `0` *(NoData)* | **`16,064`** | `NoData` | `0.359819 / 0.387057` | `N/A` | Newly populated `20m` Red-Edge 2 & 3 bands. |
| `NELLORE_PILOT_T44PLA` | `W4_B2..W4_SAVI` (`15` bands) | `0` *(NoData)* | **`15,920` (`97.17%`)** | `NoData` | `W4_NDVI = 0.253205` | `N/A` | Recovered `W4_DEC_JAN` from `2024-12-15`, `2025-01-04`, and `2025-01-07` STAC scenes. |
| `NELLORE_PILOT_T44PLA` | `TEMP_NDVI_DIFF_W4_MINUS_W3` | `0` *(NoData)* | **`15,920` (`97.17%`)** | `NoData` | **`-0.081834`** | `N/A` | Captures late-season senescence/picking drop (`W4 - W3`) across `97.17%` of footprint. |
| `NELLORE_PILOT_T44PLA` | `TEMP_SWIR_BOLL_INDEX_W4_W3` | `0` *(NoData)* | **`15,920` (`97.17%`)** | `NoData` | **`-0.004945`** | `N/A` | Populated late-season `SWIR` boll index change (`W4 - W3`). |
| `NELLORE_PILOT_T44PLA` | `TEMP_NDVI_SLOPE_TREND` | `16,380` *(3-win)* | **`15,916` (`4/3-win w/ W4`)** | `0.097987` | **`0.016328`** | `0.082329` | In `v1`, missing `W4` produced a `W1..W3` green-up slope (`+0.0980`); `v2` includes `W4` (`+0.0163`) and masks the `464` `W4`-missing pixels to `-9999.0`. |
| `NELLORE_PILOT_T44PLA` | `TEMP_VALID_WINDOW_COUNT` | `16,384` | `16,384` | `2.978760` | **`3.950439`** | `0.971680` | Increases from `max=3.0` (`v1`) to `max=4.0` (`15,596` pixels with all `4` windows valid in `v2`). |

---

## 4. Final Readiness Assessment

- **QA Status:** **`20 PASS, 0 WARNING, 0 FAIL`**
- **Protected Baseline Integrity:** **`113/113` SHA-256 hashes verified (`0` modifications)**
- **Versioned Output Isolation:**
  - `v1` baseline preserved untouched at [`geospatial/outputs/multitemporal_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v1_20261115)
  - `v2` QA-resolved outputs written to [`geospatial/outputs/multitemporal_v2_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/multitemporal_v2_20261115)
- **Statewide GEE Export Status:** **`0` live GEE export tasks submitted — awaiting user approval.**
