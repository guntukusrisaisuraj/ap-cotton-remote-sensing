# AP COTTON DETECTION SYSTEM V2.0 — PHASE 1D: LIVE EARTH ENGINE PREFLIGHT AND SENTINEL-2 DATA AVAILABILITY REPORT

**Report Timestamp (UTC):** `2026-11-10T11:22:17Z`  
**Project Root:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`  
**V2.0 Workspace:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH`  
**Statewide Tile Grid:** [statewide_tile_grid_v2.gpkg](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_grid_v2.gpkg) (`4,362,240` bytes, SHA-256 `a0cd2e6a9f8b7835bfa78734d17225a3113305c3365ca73a248fe109526712a2`)  
**Machine-Readable JSON Report:** [phase1d_ee_preflight_report.json](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1d_ee_preflight_report.json)  
**Preflight Runner Script:** [run_phase1d_ee_preflight.py](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/run_phase1d_ee_preflight.py)  
**Protected V1.0 Manifest Verification:** `113 / 113 VERIFIED` (`Exit Code = 0`)  
**Read-Only Safeguard Compliance:** `0` exports submitted, `0` tasks created, `0` rasters downloaded.

---

## 1. Authentication Result

| Check Item | Measured Value | Status |
| :--- | :--- | :--- |
| **Python Environment** | `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe` | `VERIFIED` |
| **Earth Engine Python API (`earthengine-api`)** | `1.7.51` installed | `VERIFIED` |
| **Local EE Credentials File Presence** | `C:\Users\User\.config\earthengine\credentials` exists (`True`, non-empty; contents never read or printed) | `VERIFIED` |
| **Cloud Project Environment Variable** | `EE_CLOUD_PROJECT` / `GOOGLE_CLOUD_PROJECT` = `None` (uses default credentials project unless `--project` is passed) | `MEASURED` |
| **Live `ee.Initialize()` in Antigravity Sandbox** | `False` (`AUTHENTICATION_FAILED` due to sandbox DNS/network isolation) | `BLOCKED_IN_SANDBOX` |

### Exact Measured Error from `ee.Initialize()`
```text
TransportError: HTTPSConnectionPool(host='oauth2.googleapis.com', port=443): Max retries exceeded with url: /token (Caused by NameResolutionError("HTTPSConnection(host='oauth2.googleapis.com', port=443): Failed to resolve 'oauth2.googleapis.com' ([Errno 11001] getaddrinfo failed)"))
```

---

## 2. Earth Engine API Access Result

- **`ee.Number(1).getInfo() == 1` Probe:** `False` (`None` — could not execute inside the offline Antigravity sandbox because `ee.Initialize()` requires outbound HTTPS access to `oauth2.googleapis.com:443` and `earthengine.googleapis.com:443`).
-Per Section 2 rules (*"Do not attempt to bypass sandbox restrictions... If authentication fails, report the exact error and stop live queries"*), live queries were immediately halted in the sandbox, no scene counts or dates were fabricated, and the standalone read-only script [run_phase1d_ee_preflight.py](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/run_phase1d_ee_preflight.py) was verified so the user can run it in their normal authenticated Windows PowerShell session.

---

## 3. Collection Accessibility (`COPERNICUS/S2_SR_HARMONIZED`)

- **Collection ID:** `COPERNICUS/S2_SR_HARMONIZED`
- **Accessibility in Current Sandbox Session:** `False` (blocked by `TransportError` on `oauth2.googleapis.com` before `ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").limit(1).size().getInfo()` could be reached).

---

## 4. Five Selected Tile Geometry Inspection Results (Measured from `statewide_tile_grid_v2.gpkg`)

All five selected tile IDs (`AP_TILE_R0000_C0015`, `AP_TILE_R0000_C0016`, `AP_TILE_R0000_C0017`, `AP_TILE_R0001_C0014`, `AP_TILE_R0001_C0015`) were inspected directly in `statewide_tile_grid_v2.gpkg` (`layer='statewide_tiles'`). Every tile ID exists **exactly once** (`all_five_exist_uniquely = True`, `missing_tile_ids = []`, `duplicate_tile_ids = []`).

> [!IMPORTANT]
> **Critical Finding on the Five Default Lexicographically Selected Tiles:**
> Because `check_pilot_prerequisites` selects the first 5 tiles in lexicographical `tile_id` order (`AP_TILE_R0000_C0015`..`AP_TILE_R0001_C0015`), all 5 of these tiles lie at the **extreme southern tip of Andhra Pradesh** (`row_idx` `0` and `1`, latitude `12.62°N–12.72°N`, southern Chittoor border with Tamil Nadu/Karnataka). **All 5 are partial state-border tiles (`is_partial_boundary_tile = True`, `fully_contained_in_ap = False`)**, and `AP_TILE_R0000_C0015` is a `0.4872 ha` (`4,872.42 m²`) ADM1-vs-ADM2 border sliver! See Section 11 for evidence-based tile recommendations.

| Tile ID | Row, Col | Geometry Type | Valid | Equal-Area (`EPSG:6933`) | Export Area (`EPSG:32644`) | Nominal Coverage (`%`) | Partial Border Tile | Dominant District (`ADM2`) | WGS84 Bounding Box (`lon_min, lat_min .. lon_max, lat_max`) |
| :--- | :---: | :--- | :---: | ---: | ---: | ---: | :---: | :--- | :--- |
| **`AP_TILE_R0000_C0015`** | `(0, 15)` | `MultiPolygon` | `True` | `0.4872 ha` (`4,872.4 m²`) | `0.4878 ha` (`4,878.5 m²`) | `0.0049%` | `True` | `None` (`ADM1_BORDER_SLIVER_OUTSIDE_ADM2`) | `78.3523°E, 12.6404°N .. 78.3531°E, 12.6414°N` |
| **`AP_TILE_R0000_C0016`** | `(0, 16)` | `MultiPolygon` | `True` | `1,461.7788 ha` (`14,617,787.9 m²`) | `1,463.9038 ha` (`14,639,038.2 m²`) | `14.6178%` | `True` | `Chittoor` (`98.85%`) | `78.3531°E, 12.6251°N .. 78.4568°E, 12.6414°N` |
| **`AP_TILE_R0000_C0017`** | `(0, 17)` | `MultiPolygon` | `True` | `237.8032 ha` (`2,378,031.7 m²`) | `238.0604 ha` (`2,380,604.0 m²`) | `2.3780%` | `True` | `Chittoor` (`95.84%`) | `78.4568°E, 12.6241°N .. 78.4717°E, 12.6414°N` |
| **`AP_TILE_R0001_C0014`** | `(1, 14)` | `MultiPolygon` | `True` | `1,220.5501 ha` (`12,205,500.5 m²`) | `1,222.3143 ha` (`12,223,142.6 m²`) | `12.2055%` | `True` | `Chittoor` (`96.85%`) | `78.1993°E, 12.6858°N .. 78.2495°E, 12.7217°N` |
| **`AP_TILE_R0001_C0015`** | `(1, 15)` | `MultiPolygon` | `True` | `5,783.9568 ha` (`57,839,568.2 m²`) | `5,791.9632 ha` (`57,919,631.7 m²`) | `57.8396%` | `True` | `Chittoor` (`98.57%`) | `78.2495°E, 12.6414°N .. 78.3531°E, 12.7217°N` |

---

## 5. Scene Counts and Unique Acquisition Dates (`2024-09-01` to `2024-11-30`)

* **Measured Results in Sandbox:** `None` (not executed because outbound DNS/HTTPS to `oauth2.googleapis.com` is blocked in the sandbox; zero values were fabricated).
* **How `run_phase1d_ee_preflight.py` Computes Scene vs. Observation Counts in Live PowerShell:**
  - `scene_count`: Total `COPERNICUS/S2_SR_HARMONIZED` granules intersecting the tile geometry with `CLOUDY_PIXEL_PERCENTAGE <= 60.0`. Because Sentinel-2 Military Grid Reference System (MGRS) tiles overlap along orbit swaths and adjacent MGRS tile edges, multiple scenes can share the same acquisition date.
  - `unique_acquisition_date_count`: Distinct `YYYY-MM-DD` dates parsed from `system:index`, ensuring same-day adjacent MGRS granules are never double-counted as separate temporal observations.
  - `earliest_acquisition_date`, `latest_acquisition_date`, and `temporal_gaps_days`: Exact consecutive day intervals between unique acquisition dates.

---

## 6. Cloud Metadata Statistics

* **Measured Results in Sandbox:** `None` (requires external PowerShell execution of `run_phase1d_ee_preflight.py`).
* **Scientific Distinction Enforced in Code:** `CLOUDY_PIXEL_PERCENTAGE` is a granule-level (`110 km × 110 km` MGRS tile) metadata property. A scene with `55%` granule-level cloud cover may be `0%` cloudy or `100%` cloudy over a specific `10 km × 10 km` AP tile. Therefore, `run_phase1d_ee_preflight.py` reports both granule-level cloud metadata (`cloud_pct_min`, `cloud_pct_median`, `cloud_pct_max`) AND tile-level clear-pixel statistics after SCL+QA60 masking (`clear_pixel_coverage_fraction` and `mean_usable_clear_observations_per_pixel`).

---

## 7. SCL and QA60 Availability and Cloud/Quality Masking Review

Code review of [sentinel2_pipeline.py](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/sentinel2_pipeline.py#L35-L193) and [settings.py](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/config/settings.py#L28-L165) verified the following masking and resolution specifications:

1. **Band Group Separation:**
   - **10 m Native Product (`BANDS_10M`):** `("B2", "B3", "B4", "B8")` exported at `scale_meters = 10.0`.
   - **20 m Native Product (`BANDS_20M`):** `("B5", "B6", "B7", "B8A", "B11", "B12")` exported at `scale_meters = 20.0`.
   - Zero silent resampling of 20 m bands to 10 m occurs during export.
2. **SCL Masking Policy (`SCLMaskPolicy`):**
   - **Mandatory Excluded Classes:** `0` (*No Data*), `1` (*Saturated/Defective*), `3` (*Cloud Shadows*), `8` (*Cloud Medium Probability*), `9` (*Cloud High Probability*), `10` (*Thin Cirrus*), `11` (*Snow/Ice*).
   - **Mandatory Retained Classes:** `4` (*Vegetation*), `5` (*Not-vegetated / Bare soils*).
   - **Configurable Classes (Excluded by Default for Spectral Purity):**
     - Class `6` (*Water*): `include_water = False` (configurable; prevents water bodies from biasing phenological cotton medians).
     - Class `2` (*Dark Area Pixels / Topographic Shadows*): `include_dark_area = False` (configurable; prevents cast-shadow reflectance distortion).
     - Class `7` (*Unclassified / Low-Probability Cloud*): `include_unclassified = False` (configurable; prevents residual cloud edge contamination).
3. **QA60 Bitwise Decoding (`decode_qa60_bits_numpy` & `_build_masked_composite_image`):**
   - **Bit 10 (`1 << 10 = 1024`):** Opaque clouds (`bitwiseAnd(1024).eq(0)`).
   - **Bit 11 (`1 << 11 = 2048`):** Cirrus clouds (`bitwiseAnd(2048).eq(0)`).
   - **Availability Guard:** The pipeline explicitly checks `"QA60" in first_bands` (`qa60_verified_in_collection`) before applying QA60 masking and never assumes historical QA60 presence.

---

## 8. Usable Observations After Masking

* **Measured Results in Sandbox:** `None` (pending live execution in the user's authenticated Windows PowerShell session).
* **Live Calculation Implemented in `query_live_ee_tile_availability()`:**
  - Maps the exact V2 SCL (`retained_classes = [4, 5]`) + QA60 (`bit 10`, `bit 11`) mask across all filtered scenes in `COPERNICUS/S2_SR_HARMONIZED`.
  - Computes `clear_pixel_coverage_fraction` via `ee.Reducer.mean()` on `clear_col.max().unmask(0)` over the exact clipped tile geometry (`ee_geom`) at `20 m` scale in `EPSG:32644` (measuring the fraction of the tile area that has at least 1 cloud-free observation for the median composite).
  - Computes `mean_usable_clear_observations_per_pixel` via `ee.Reducer.mean()` on `clear_col.sum()` over `ee_geom` (measuring the average number of cloud-free observations per pixel across the 91-day window).

---

## 9. Temporal Suitability Assessment (`2024-09-01` to `2024-11-30`)

* **Agronomic & Phenological Context (Analytical Assessment):**
  - In Andhra Pradesh, *Kharif* cotton is sown primarily in **June–July** (with onset of the Southwest Monsoon), reaches vegetative/squaring peak in **August–September**, flowers and forms bolls in **September–October**, and undergoes boll bursting and multi-picking harvest from **late October through December/January**.
  - **Strengths of the `2024-09-01` to `2024-11-30` (91-day) Window:** Captures peak canopy closure (September/October) and senescence/boll opening (November), while post-monsoon skies in October–November typically provide lower cloud cover than July–August.
  - **Potential Limitations of a Single 91-Day Median Composite:**
    1. September in Andhra Pradesh still experiences late Southwest Monsoon and early Northeast Monsoon cloudiness (especially in southern/coastal districts like Chittoor and Nellore during October–November).
    2. Collapsing September (peak greenness, high NDVI/red-edge) and late November (senescence/picking, bare soil exposure) into a **single 3-month median composite** blends two distinct phenological stages, or—if September is cloudy and November is clear—biases the median toward post-harvest bare soil.
* **Alternative Date Range Recommendation (For User Review Only — Not Changed Automatically):**
  - Once live clear-pixel counts are inspected, if September–November shows high Northeast Monsoon cloud contamination (particularly in southern Chittoor during October–November) or phenological blending, consider either:
    - **Option A (Full Kharif Multi-Window):** `2024-07-01` to `2025-01-15` split into three 2-month phenological composites (*Vegetative/Flowering*: `Jul–Aug`, *Peak Boll Development*: `Sep–Oct`, *Senescence/Harvest*: `Nov–Dec`).
    - **Option B (Post-Monsoon Clear Window):** `2024-10-01` to `2024-12-31` if targeting a single cloud-free late-Kharif composite in central/northern cotton districts (`Kurnool`, `Guntur`, `Anantapur`).

---

## 10. CRS and Export Geometry Review (`EPSG:6933` → `EPSG:32644` and `EPSG:4326`)

Every selected tile geometry was audited across `EPSG:6933` (grid storage), `EPSG:32644` (projected export CRS), and `EPSG:4326` (Earth Engine `region` GeoJSON):

| Tile ID | `EPSG:6933 -> EPSG:32644 -> EPSG:6933` Centroid Shift (`m`) | `EPSG:6933 -> EPSG:4326 -> EPSG:6933` Centroid Shift (`m`) | Round-Trip Symmetric Diff Area (`m²`) | `EPSG:32644` vs `EPSG:6933` Scale Distortion (`%`) | `10m` Export BBox (`px`) | `20m` Export BBox (`px`) | Displaced or Expanded? |
| :--- | ---: | ---: | ---: | ---: | :---: | :---: | :---: |
| **`AP_TILE_R0000_C0015`** | `9.60 × 10⁻¹⁰ m` | `2.33 × 10⁻¹⁰ m` | `3.58 × 10⁻⁸ m²` | `+0.1246%` | `10 × 12` | `5 × 6` | `False` |
| **`AP_TILE_R0000_C0016`** | `1.92 × 10⁻⁹ m` | `9.31 × 10⁻¹⁰ m` | `5.69 × 10⁻⁶ m²` | `+0.1454%` | `1127 × 185` | `564 × 93` | `False` |
| **`AP_TILE_R0000_C0017`** | `2.79 × 10⁻⁹ m` | `1.04 × 10⁻⁹ m` | `2.86 × 10⁻⁶ m²` | `+0.1082%` | `164 × 194` | `82 × 97` | `False` |
| **`AP_TILE_R0001_C0014`** | `2.83 × 10⁻⁹ m` | `3.73 × 10⁻⁹ m` | `3.56 × 10⁻⁶ m²` | `+0.1445%` | `549 × 398` | `275 × 199` | `False` |
| **`AP_TILE_R0001_C0015`** | `4.66 × 10⁻¹⁰ m` | `2.33 × 10⁻¹⁰ m` | `2.90 × 10⁻⁶ m²` | `+0.1384%` | `1129 × 901` | `565 × 451` | `False` |

### CRS & Export Geometry Findings
1. **Zero Displacement or Expansion:** Round-trip reprojection shift is `< 4 nanometers` (`< 4 × 10⁻⁹ m`), proving `shapely_to_ee_geojson` and `transform_geometry_crs` preserve the exact AP-clipped footprint.
2. **Expected Rectangular Rotation in `EPSG:32644`:** Because grid cells are `10,000 m × 10,000 m` axis-aligned squares in `EPSG:6933` (cylindrical equal-area aligned with WGS84 parallels/meridians), reprojecting a full `10 km × 10 km` `EPSG:6933` cell into `EPSG:32644` (UTM Zone 44N) produces a slightly sheared/wider bounding box in UTM coordinates (`~1,129 × 901` pixels at `10 m` resolution, because `10,000 m` in `EPSG:6933` corresponds to `~11.28 km` east-west and `~9.00 km` north-south at `12.7°N–16.5°N` latitude due to the standard parallel of `EPSG:6933` at `±30°`). Inside that GeoTIFF bounding box, `col.median().clip(ee_geom)` clips valid pixels to the exact `10,000 ha` tile polygon and masks outside pixels as NoData.
3. **Established CRS Policy Preserved:** No changes were made to the established `EPSG:6933` grid / `EPSG:32644` export policy.

---

## 11. Tile Readiness Classifications and Recommended Pilot Tiles

### A. Classification of the Five Currently Selected Tiles

| Tile ID | Phase 1D Classification | Geometry Suitability | Evidence & Explanation |
| :--- | :--- | :--- | :--- |
| **`AP_TILE_R0000_C0015`** | `AUTHENTICATION_FAILED` *(Secondary: `REVIEW_REQUIRED`)* | `REVIEW_REQUIRED` (`0.4872 ha` sliver) | Live EE query blocked in sandbox (`TransportError`). **Critical Geometry Note:** Even when authenticated, this tile is a `0.4872 ha` (`10 × 12` pixel) ADM1-vs-ADM2 southern border sliver (`0.0049%` of a nominal tile) with `dominant_district_name = None`. It is unsuitable as a primary cotton pilot tile. |
| **`AP_TILE_R0000_C0016`** | `AUTHENTICATION_FAILED` *(Secondary: `REVIEW_REQUIRED`)* | `REVIEW_REQUIRED` (`1,461.78 ha` partial border tile) | Live EE query blocked in sandbox (`TransportError`). Tile is a partial southern border tile (`14.62%` of nominal cell area) in southern `Chittoor`. |
| **`AP_TILE_R0000_C0017`** | `AUTHENTICATION_FAILED` *(Secondary: `REVIEW_REQUIRED`)* | `REVIEW_REQUIRED` (`237.80 ha` partial border tile) | Live EE query blocked in sandbox (`TransportError`). Tile is a small partial southern border tile (`2.38%` of nominal cell area, `164 × 194` px at 10m) in `Chittoor`. |
| **`AP_TILE_R0001_C0014`** | `AUTHENTICATION_FAILED` *(Secondary: `REVIEW_REQUIRED`)* | `REVIEW_REQUIRED` (`1,220.55 ha` partial border tile) | Live EE query blocked in sandbox (`TransportError`). Tile is a partial border tile (`12.21%` of nominal cell area) in `Chittoor`. |
| **`AP_TILE_R0001_C0015`** | `AUTHENTICATION_FAILED` *(Secondary: `REVIEW_REQUIRED`)* | `PARTIAL_BORDER_TILE` (`5,783.96 ha`) | Live EE query blocked in sandbox (`TransportError`). Largest of the 5 southern border tiles (`57.84%` of nominal cell area) in `Chittoor`, making it the **only tile among the initial 5** suitable for testing partial-boundary clipping at a meaningful spatial scale (`~5,784 ha`). |

### B. Evidence-Based Recommendation for the First 5-Tile Pilot

1. **Among the five default tiles (`AP_TILE_R0000_C0015`..`AP_TILE_R0001_C0015`):**
   - Rank 1: **`AP_TILE_R0001_C0015`** (`5,783.96 ha`, `Chittoor`) — best border-clipping test tile among the five.
   - Rank 2: **`AP_TILE_R0000_C0016`** (`1,461.78 ha`, `Chittoor`).
   - Rank 3: **`AP_TILE_R0001_C0014`** (`1,220.55 ha`, `Chittoor`).
   - **Not Recommended:** **`AP_TILE_R0000_C0017`** (`237.80 ha`) and especially **`AP_TILE_R0000_C0015`** (`0.4872 ha` sliver outside ADM2).
2. **Recommended Full-Interior Cotton-District Pilot Tiles (from `statewide_tile_grid_v2.gpkg`):**
   Because `check_pilot_prerequisites` defaults to `sorted(tile_ids)[:5]` when `--tile-ids` is not specified, it picks row `0` and row `1` at the southern tip of Chittoor (a low-cotton, heavily forested/hilly border zone). For a scientifically representative Andhra Pradesh cotton pilot, we recommend passing explicit `--tile-ids` comprising **4 full-interior `10,000 ha` tiles in core AP cotton-growing districts + 1 partial border tile (`AP_TILE_R0001_C0015`)** to test both full interior and clipped border behavior:
   - **`AP_TILE_R0036_C0019`** (`Kurnool`, `10,000.0 ha`, `fully_contained_in_ap = True`, `78.66°E–78.77°E, 15.47°N–15.55°N`)
   - **`AP_TILE_R0046_C0034`** (`Guntur`, `10,000.0 ha`, `fully_contained_in_ap = True`, `80.22°E–80.32°E, 16.28°N–16.36°N`)
   - **`AP_TILE_R0025_C0001`** (`Anantapur`, `10,000.0 ha`, `fully_contained_in_ap = True`, `76.80°E–76.90°E, 14.58°N–14.66°N`)
   - **`AP_TILE_R0037_C0028`** (`Prakasam`, `10,000.0 ha`, `fully_contained_in_ap = True`, `79.60°E–79.70°E, 15.55°N–15.63°N`)
   - **`AP_TILE_R0001_C0015`** (`Chittoor`, `5,783.96 ha`, `is_partial_boundary_tile = True`, tests clipped state-boundary export)

---

## 12. Test Execution Results

Executed via `unittest discover -s "$V2\tests" -t "$V2" -v`:

- **Total Tests Discovered:** `30` (including `3` new Phase 1D tests in [test_phase1d_preflight.py](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/tests/unit/test_phase1d_preflight.py))
- **Passed:** `28`
- **Skipped:** `2` (gated live Earth Engine/Drive and real exported GeoTIFF integration checks)
- **Failures / Errors:** `0`
- **Execution Time:** `62.462s` (`Exit Code = 0`)

---

## 13. Protected-File Verification Results

Executed via [verify_protected.py](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/verify_protected.py) before and after Phase 1D preflight inspection:

- **Manifest Path:** [protected_hashes_baseline.tsv](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/deployment/protected_hashes_baseline.tsv)
- **Total Entries Checked:** `113`
- **Matched Files:** `113` (`0` mismatched, `0` missing, `0` malformed)
- **Verification Status:** `VERIFIED` (`Exit Code = 0`)

---

## 14. Exact PowerShell Commands Used & User Live Execution Commands

### Commands Executed in This Session
```powershell
$ROOT = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
$V2 = "$ROOT\V2.0_STATEWIDE_RESEARCH"
$PY = "$V2\.venv_gis\Scripts\python.exe"

# 1. Run Phase 1D read-only preflight inspector
& $PY "$V2\geospatial\scripts\run_phase1d_ee_preflight.py"

# 2. Run full V2.0 test suite (30 tests: 28 passed, 2 skipped, 0 failed)
& $PY -m unittest discover -s "$V2\tests" -t "$V2" -v

# 3. Verify all 113 protected V1.0 files
& $PY "$V2\geospatial\scripts\verify_protected.py"
```

### Commands for the User to Run in Normal Authenticated Windows PowerShell
To populate the live Earth Engine scene counts, unique acquisition dates, and tile-level clear-pixel coverage fractions in `geospatial/outputs/phase1d_ee_preflight_report.json` from your normal internet-connected Windows PowerShell window:

```powershell
$V2 = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH"
$PY = "$V2\.venv_gis\Scripts\python.exe"

# 1. Run read-only live preflight on the 5 default southern border tiles
#    (Pass --project <YOUR_GCP_PROJECT_ID> if your EE credentials require an explicit cloud project)
& $PY "$V2\geospatial\scripts\run_phase1d_ee_preflight.py"

# 2. Optional: Compare read-only live preflight on the 5 recommended cotton-district interior + border tiles
& $PY "$V2\geospatial\scripts\run_phase1d_ee_preflight.py" `
    --tile-ids "AP_TILE_R0036_C0019,AP_TILE_R0046_C0034,AP_TILE_R0025_C0001,AP_TILE_R0037_C0028,AP_TILE_R0001_C0015" `
    --output-json "$V2\geospatial\outputs\phase1d_ee_preflight_recommended_tiles.json"
```

---

## 15. Remaining Blockers

1. **Outbound Network Isolation in Antigravity Sandbox (`TransportError` on `oauth2.googleapis.com`):**
   - While `earthengine-api==1.7.51` and `C:\Users\User\.config\earthengine\credentials` are present locally, the Antigravity sandbox blocks outbound DNS/HTTPS (`[Errno 11001] getaddrinfo failed`). Running `run_phase1d_ee_preflight.py` in your normal Windows PowerShell terminal will execute the live read-only Earth Engine queries and update `geospatial/outputs/phase1d_ee_preflight_report.json`.
2. **Design Review on Pilot Tile Selection (`R0000_C0015`..`R0001_C0015` vs. Interior Cotton District Tiles):**
   - The 5 lexicographically first tiles (`AP_TILE_R0000_C0015`..`AP_TILE_R0001_C0015`) are all partial border slivers at the southern tip of Chittoor (`0.49 ha` to `5,783.96 ha`). Before preparing or submitting exports, please confirm whether you want to keep those 5 tiles or use the 4 full-interior `10,000 ha` cotton-district tiles (`Kurnool`, `Guntur`, `Anantapur`, `Prakasam`) + `AP_TILE_R0001_C0015` (`Chittoor` border tile).
