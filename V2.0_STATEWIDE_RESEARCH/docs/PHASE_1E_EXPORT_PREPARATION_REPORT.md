# AP COTTON DETECTION SYSTEM V2.0 — PHASE 1E EXPORT PREPARATION & TEMPORAL SUITABILITY REPORT

**Report Version:** `2.0.0-phase1e`  
**Execution Date (UTC):** `2026-11-10T11:41:59Z`  
**Manifest ID:** `PHASE1E_AP_COTTON_V2_PILOT_MANIFEST_001`  
**Manifest Version:** `2.0.0-phase1e`  
**Canonical Manifest SHA-256 Checksum:** `bfe33f2dc9100179f2eb3baa2b50e95ebc70619379f9692b522fa37b38974107`  
**Earth Engine Export Tasks Submitted:** `0` (`AWAITING_APPROVAL`)  
**Google Cloud Billing / Paid Storage Used:** `None` (`GOOGLE_DRIVE` free-tier destination only)

---

## 1. Executive Summary & Scientific Rationale

Phase 1D verified that all five recommended agro-climatic pilot tiles across Andhra Pradesh (`Kurnool`, `Guntur`, `Anantapur`, `Prakasam`, and `Chittoor`) have abundant Sentinel-2 Surface Reflectance (`COPERNICUS/S2_SR_HARMONIZED`) coverage over the full 91-day Kharif cotton boll-development and boll-opening window (`2024-09-01` through `2024-11-30`).

However, reducing a 91-day period into a single static median composite collapses the critical phenological transition between peak vegetative/boll-formation growth (September to mid-October, high NIR / high red-edge / high moisture) and boll opening, defoliation, and harvesting (mid-October to late November, declining chlorophyll / rising SWIR reflectance).

Phase 1E resolves this by splitting the Kharif pilot window into two phenologically distinct 45/46-day subwindows (`WINDOW_A` and `WINDOW_B`), alongside a reference full-window specification (`FULL_WINDOW_REF`), and preparing a deterministic, cryptographically signed 20-product export manifest (`5 tiles × 2 primary subwindows × 2 spatial resolutions [10m, 20m]`).

---

## 2. Authoritative Pilot Tiles & CRS Policy

All five selected tiles are read directly from [`statewide_tile_grid_v2.gpkg`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_grid_v2.gpkg) (`layer='statewide_tiles'`).

- **Grid & Authoritative Acreage CRS:** `EPSG:6933` (WGS 84 / NSIDC EASE-Grid 2.0 Global equal-area cylindrical projection). All official land and crop acreage calculations use the exact clipped polygon area in `EPSG:6933`.
- **Sentinel-2 Native Export CRS:** `EPSG:32644` (WGS 84 / UTM Zone 44N). Used strictly to preserve native `10 m × 10 m` and `20 m × 20 m` pixel grids during Earth Engine export without equal-area pixel stretching. UTM bounding-box dimensions are never used to report state or tile acreage.
- **Deterministic Nested 2:1 Grid Alignment (`20.0 m` Snap):** [`compute_aligned_export_grid_spec`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L226-L302) snaps each tile's `EPSG:32644` bounding box outward to exact integer multiples of `20.0 m`. This guarantees that for every tile:
  - Both `10m` and `20m` products share the exact same top-left origin `(snap_minx, snap_maxy)` and bottom-right corner `(snap_maxx, snap_miny)` in `EPSG:32644`.
  - `width_10m == 2 × width_20m` and `height_10m == 2 × height_20m` exactly.
  - Every `20 m × 20 m` pixel in the `20m` product nests with an exact `2 × 2` block of `10 m × 10 m` pixels in the `10m` product (`nested_2_to_1_alignment_verified = true`).

| Tile ID | District | Authoritative Clipped Area (`EPSG:6933`) | Tile Boundary Status | Snapped `EPSG:32644` Bounds `(minx, miny, maxx, maxy)` | `10m` Grid (`W×H`) | `20m` Grid (`W×H`) |
| :--- | :--- | :---: | :--- | :--- | :---: | :---: |
| `AP_TILE_R0036_C0019` | Kurnool | `10,000.0000 ha` | `FULL_INTERIOR_TILE` (`100.00%`) | `(249360.0, 1711280.0, 260580.0, 1720420.0)` | `1122 × 914` | `561 × 457` |
| `AP_TILE_R0046_C0034` | Guntur | `10,000.0000 ha` | `FULL_INTERIOR_TILE` (`100.00%`) | `(404240.0, 1802680.0, 415380.0, 1811760.0)` | `1114 × 908` | `557 × 454` |
| `AP_TILE_R0025_C0001` | Anantapur | `10,000.0000 ha` | `FULL_INTERIOR_TILE` (`100.00%`) | `(62440.0, 1615400.0, 73820.0, 1624600.0)` | `1138 × 920` | `569 × 460` |
| `AP_TILE_R0037_C0028` | Prakasam | `10,000.0000 ha` | `FULL_INTERIOR_TILE` (`100.00%`) | `(342120.0, 1719480.0, 353300.0, 1728560.0)` | `1118 × 908` | `559 × 454` |
| `AP_TILE_R0001_C0015` | Chittoor | `5,783.9568 ha` | `PARTIAL_BOUNDARY_TILE` (`57.84%`) | `(203960.0, 1396120.0, 215260.0, 1405160.0)` | `1130 × 904` | `565 × 452` |

---

## 3. Temporal Subwindow Suitability Analysis (`WINDOW_A`, `WINDOW_B`, and `FULL_WINDOW_REF`)

- **`WINDOW_A` (Early-to-Mid Kharif Boll Development):** `2024-09-01` through `2024-10-15` inclusive (`ee.Filter.date("2024-09-01", "2024-10-16")`).
- **`WINDOW_B` (Late Kharif Boll Opening & Senescence):** `2024-10-16` through `2024-11-30` inclusive (`ee.Filter.date("2024-10-16", "2024-12-01")`).
- **`FULL_WINDOW_REF` (Reference Full Window):** `2024-09-01` through `2024-11-30` inclusive (`ee.Filter.date("2024-09-01", "2024-12-01")`).

### Scientific Integrity Note on Offline vs. Live Subwindow Pixel Statistics
When executed inside the offline Antigravity sandbox, outbound DNS/HTTPS to `oauth2.googleapis.com` is blocked (`[Errno 11001] getaddrinfo failed`). Rather than extrapolating full-window clear-pixel coverage into `WINDOW_A` and `WINDOW_B` (which is strictly prohibited by Section 4.3), [`prepare_phase1e_exports`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L761-L1192) extracts the exact subwindow scene lists, unique acquisition dates, and consecutive/boundary temporal gaps from the verified Phase 1D live Earth Engine granule inventory ([`phase1d_ee_preflight_recommended_tiles.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1d_ee_preflight_recommended_tiles.json)), leaves subwindow `clear_pixel_coverage` and `mean_usable_observations` as `null` (`clear_stats_measured_live = false`), and classifies the subwindow products as `REVIEW_REQUIRED` until the user runs `phase1e-prepare --enable-live-ee` in their normal authenticated Windows PowerShell session.

| Tile ID | District | Window | Inclusive Dates | Scene Count | Unique Dates | Acquisition Dates | Max Inter-Scene Gap (d) | Leading / Trailing Gap (d) | Clear Coverage | Mean Usable Obs | Current Classification |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| `AP_TILE_R0036_C0019` | Kurnool | `WINDOW_A` | `2024-09-01..2024-10-15` | `5` | `3` | `09-19, 09-29, 10-04` | `10` | `18 / 11` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0036_C0019` | Kurnool | `WINDOW_B` | `2024-10-16..2024-11-30` | `10` | `5` | `10-29, 11-03, 11-08, 11-18, 11-28` | `10` | `13 / 2` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0036_C0019` | Kurnool | `FULL_WINDOW_REF` | `2024-09-01..2024-11-30` | `15` | `8` | `09-19 .. 11-28` | `25` | `18 / 2` | `1.0000` (measured Phase 1D) | `6.1404` | `READY_FOR_EXPORT_PREPARATION` |
| `AP_TILE_R0046_C0034` | Guntur | `WINDOW_A` | `2024-09-01..2024-10-15` | `5` | `5` | `09-19, 09-29, 10-01, 10-04, 10-09` | `10` | `18 / 6` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0046_C0034` | Guntur | `WINDOW_B` | `2024-10-16..2024-11-30` | `11` | `11` | `10-19, 10-21, 10-24, 10-29, 11-03, 11-05, 11-08, 11-10, 11-18, 11-20, 11-28` | `8` | `3 / 2` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0046_C0034` | Guntur | `FULL_WINDOW_REF` | `2024-09-01..2024-11-30` | `16` | `16` | `09-19 .. 11-28` | `10` | `18 / 2` | `1.0000` (measured Phase 1D) | `9.2994` | `READY_FOR_EXPORT_PREPARATION` |
| `AP_TILE_R0025_C0001` | Anantapur | `WINDOW_A` | `2024-09-01..2024-10-15` | `10` | `6` | `09-02, 09-12, 09-17, 10-02, 10-07, 10-12` | `15` | `1 / 3` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0025_C0001` | Anantapur | `WINDOW_B` | `2024-10-16..2024-11-30` | `15` | `8` | `10-22, 10-27, 11-01, 11-06, 11-11, 11-16, 11-21, 11-26` | `5` | `6 / 4` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0025_C0001` | Anantapur | `FULL_WINDOW_REF` | `2024-09-01..2024-11-30` | `25` | `14` | `09-02 .. 11-26` | `15` | `1 / 4` | `1.0000` (measured Phase 1D) | `7.3596` | `READY_FOR_EXPORT_PREPARATION` |
| `AP_TILE_R0037_C0028` | Prakasam | `WINDOW_A` | `2024-09-01..2024-10-15` | `4` | `4` | `09-19, 09-29, 10-04, 10-09` | `10` | `18 / 6` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0037_C0028` | Prakasam | `WINDOW_B` | `2024-10-16..2024-11-30` | `5` | `5` | `10-24, 10-29, 11-03, 11-08, 11-28` | `20` | `8 / 2` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0037_C0028` | Prakasam | `FULL_WINDOW_REF` | `2024-09-01..2024-11-30` | `9` | `9` | `09-19 .. 11-28` | `20` | `18 / 2` | `1.0000` (measured Phase 1D) | `6.1436` | `READY_FOR_EXPORT_PREPARATION` |
| `AP_TILE_R0001_C0015` | Chittoor (Partial) | `WINDOW_A` | `2024-09-01..2024-10-15` | `12` | `5` | `09-19, 09-24, 09-29, 10-04, 10-09` | `5` | `18 / 6` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0001_C0015` | Chittoor (Partial) | `WINDOW_B` | `2024-10-16..2024-11-30` | `11` | `3` | `10-29, 11-03, 11-08` | `5` | `13 / 22` | `null` (live EE pending) | `null` | `REVIEW_REQUIRED` |
| `AP_TILE_R0001_C0015` | Chittoor (Partial) | `FULL_WINDOW_REF` | `2024-09-01..2024-11-30` | `23` | `8` | `09-19 .. 11-08` | `20` | `18 / 22` | `0.9994` (measured Phase 1D) | `3.3292` | `READY_FOR_EXPORT_PREPARATION` |

> **Agro-Climatic Observation on Chittoor (`AP_TILE_R0001_C0015`, `WINDOW_B`):** Because southern Chittoor experiences peak Northeast Monsoon cloud cover in mid-to-late November, `WINDOW_B` contains `11` granules across `3` unique acquisition dates (`2024-10-29`, `2024-11-03`, `2024-11-08`), followed by a `22`-day trailing gap (`Nov 8` to `Nov 30`) with no `<60%` cloudy scene. Running `phase1e-prepare --enable-live-ee` in authenticated PowerShell will measure the exact clear-pixel coverage fraction across those 3 dates inside the `5,783.9568 ha` clipped state-border polygon.

---

## 4. Complete 20-Product Primary Export Inventory & Estimated Volume

All 20 primary export products are written to [`phase1e_export_manifest.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_export_manifest.json) and [`phase1e_export_inventory.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_export_inventory.csv).

- **10m Product Specification (10 exports):** Native `10.0 m` scale in `EPSG:32644`, 4 spectral bands (`B2`, `B3`, `B4`, `B8`), `float32`, Cloud-Optimized GeoTIFF (`COG`), NoData `-9999.0`.
- **20m Product Specification (10 exports):** Native `20.0 m` scale in `EPSG:32644`, 6 red-edge/SWIR bands (`B5`, `B6`, `B7`, `B8A`, `B11`, `B12`), `float32`, Cloud-Optimized GeoTIFF (`COG`), NoData `-9999.0`.
- **Volume Estimate Basis (`ESTIMATED`, not measured from disk):**
  - Total Uncompressed `float32` Volume across 20 products: **`214.87 MB`** (`225,308,336 bytes`)
  - Total Estimated COG Compressed Volume (`~0.65×` ratio): **`140.92 MB`** (`147,761,140 bytes`)

| # | Export ID | Tile ID | District | Window | Res | Spectral Bands | Dimensions (`W×H`) | Scenes / Dates | Est. COG MB | Output Filename |
| :-: | :--- | :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| 1 | `EXP_AP_TILE_R0036_C0019_WINDOW_A_10m` | `AP_TILE_R0036_C0019` | Kurnool | `WINDOW_A` | `10m` | `B2,B3,B4,B8` | `1122×914` | `5 / 3` | `10.234` | `AP_TILE_R0036_C0019_S2_SR_10m_WINDOW_A_20240901_20241015.tif` |
| 2 | `EXP_AP_TILE_R0036_C0019_WINDOW_A_20m` | `AP_TILE_R0036_C0019` | Kurnool | `WINDOW_A` | `20m` | `B5,B6,B7,B8A,B11,B12` | `561×457` | `5 / 3` | `3.877` | `AP_TILE_R0036_C0019_S2_SR_20m_WINDOW_A_20240901_20241015.tif` |
| 3 | `EXP_AP_TILE_R0036_C0019_WINDOW_B_10m` | `AP_TILE_R0036_C0019` | Kurnool | `WINDOW_B` | `10m` | `B2,B3,B4,B8` | `1122×914` | `10 / 5` | `10.234` | `AP_TILE_R0036_C0019_S2_SR_10m_WINDOW_B_20241016_20241130.tif` |
| 4 | `EXP_AP_TILE_R0036_C0019_WINDOW_B_20m` | `AP_TILE_R0036_C0019` | Kurnool | `WINDOW_B` | `20m` | `B5,B6,B7,B8A,B11,B12` | `561×457` | `10 / 5` | `3.877` | `AP_TILE_R0036_C0019_S2_SR_20m_WINDOW_B_20241016_20241130.tif` |
| 5 | `EXP_AP_TILE_R0046_C0034_WINDOW_A_10m` | `AP_TILE_R0046_C0034` | Guntur | `WINDOW_A` | `10m` | `B2,B3,B4,B8` | `1114×908` | `5 / 5` | `10.095` | `AP_TILE_R0046_C0034_S2_SR_10m_WINDOW_A_20240901_20241015.tif` |
| 6 | `EXP_AP_TILE_R0046_C0034_WINDOW_A_20m` | `AP_TILE_R0046_C0034` | Guntur | `WINDOW_A` | `20m` | `B5,B6,B7,B8A,B11,B12` | `557×454` | `5 / 5` | `3.825` | `AP_TILE_R0046_C0034_S2_SR_20m_WINDOW_A_20240901_20241015.tif` |
| 7 | `EXP_AP_TILE_R0046_C0034_WINDOW_B_10m` | `AP_TILE_R0046_C0034` | Guntur | `WINDOW_B` | `10m` | `B2,B3,B4,B8` | `1114×908` | `11 / 11` | `10.095` | `AP_TILE_R0046_C0034_S2_SR_10m_WINDOW_B_20241016_20241130.tif` |
| 8 | `EXP_AP_TILE_R0046_C0034_WINDOW_B_20m` | `AP_TILE_R0046_C0034` | Guntur | `WINDOW_B` | `20m` | `B5,B6,B7,B8A,B11,B12` | `557×454` | `11 / 11` | `3.825` | `AP_TILE_R0046_C0034_S2_SR_20m_WINDOW_B_20241016_20241130.tif` |
| 9 | `EXP_AP_TILE_R0025_C0001_WINDOW_A_10m` | `AP_TILE_R0025_C0001` | Anantapur | `WINDOW_A` | `10m` | `B2,B3,B4,B8` | `1138×920` | `10 / 6` | `10.446` | `AP_TILE_R0025_C0001_S2_SR_10m_WINDOW_A_20240901_20241015.tif` |
| 10 | `EXP_AP_TILE_R0025_C0001_WINDOW_A_20m` | `AP_TILE_R0025_C0001` | Anantapur | `WINDOW_A` | `20m` | `B5,B6,B7,B8A,B11,B12` | `569×460` | `10 / 6` | `3.956` | `AP_TILE_R0025_C0001_S2_SR_20m_WINDOW_A_20240901_20241015.tif` |
| 11 | `EXP_AP_TILE_R0025_C0001_WINDOW_B_10m` | `AP_TILE_R0025_C0001` | Anantapur | `WINDOW_B` | `10m` | `B2,B3,B4,B8` | `1138×920` | `15 / 8` | `10.446` | `AP_TILE_R0025_C0001_S2_SR_10m_WINDOW_B_20241016_20241130.tif` |
| 12 | `EXP_AP_TILE_R0025_C0001_WINDOW_B_20m` | `AP_TILE_R0025_C0001` | Anantapur | `WINDOW_B` | `20m` | `B5,B6,B7,B8A,B11,B12` | `569×460` | `15 / 8` | `3.956` | `AP_TILE_R0025_C0001_S2_SR_20m_WINDOW_B_20241016_20241130.tif` |
| 13 | `EXP_AP_TILE_R0037_C0028_WINDOW_A_10m` | `AP_TILE_R0037_C0028` | Prakasam | `WINDOW_A` | `10m` | `B2,B3,B4,B8` | `1118×908` | `4 / 4` | `10.131` | `AP_TILE_R0037_C0028_S2_SR_10m_WINDOW_A_20240901_20241015.tif` |
| 14 | `EXP_AP_TILE_R0037_C0028_WINDOW_A_20m` | `AP_TILE_R0037_C0028` | Prakasam | `WINDOW_A` | `20m` | `B5,B6,B7,B8A,B11,B12` | `559×454` | `4 / 4` | `3.838` | `AP_TILE_R0037_C0028_S2_SR_20m_WINDOW_A_20240901_20241015.tif` |
| 15 | `EXP_AP_TILE_R0037_C0028_WINDOW_B_10m` | `AP_TILE_R0037_C0028` | Prakasam | `WINDOW_B` | `10m` | `B2,B3,B4,B8` | `1118×908` | `5 / 5` | `10.131` | `AP_TILE_R0037_C0028_S2_SR_10m_WINDOW_B_20241016_20241130.tif` |
| 16 | `EXP_AP_TILE_R0037_C0028_WINDOW_B_20m` | `AP_TILE_R0037_C0028` | Prakasam | `WINDOW_B` | `20m` | `B5,B6,B7,B8A,B11,B12` | `559×454` | `5 / 5` | `3.838` | `AP_TILE_R0037_C0028_S2_SR_20m_WINDOW_B_20241016_20241130.tif` |
| 17 | `EXP_AP_TILE_R0001_C0015_WINDOW_A_10m` | `AP_TILE_R0001_C0015` | Chittoor | `WINDOW_A` | `10m` | `B2,B3,B4,B8` | `1130×904` | `12 / 5` | `10.194` | `AP_TILE_R0001_C0015_S2_SR_10m_WINDOW_A_20240901_20241015.tif` |
| 18 | `EXP_AP_TILE_R0001_C0015_WINDOW_A_20m` | `AP_TILE_R0001_C0015` | Chittoor | `WINDOW_A` | `20m` | `B5,B6,B7,B8A,B11,B12` | `565×452` | `12 / 5` | `3.862` | `AP_TILE_R0001_C0015_S2_SR_20m_WINDOW_A_20240901_20241015.tif` |
| 19 | `EXP_AP_TILE_R0001_C0015_WINDOW_B_10m` | `AP_TILE_R0001_C0015` | Chittoor | `WINDOW_B` | `10m` | `B2,B3,B4,B8` | `1130×904` | `11 / 3` | `10.194` | `AP_TILE_R0001_C0015_S2_SR_10m_WINDOW_B_20241016_20241130.tif` |
| 20 | `EXP_AP_TILE_R0001_C0015_WINDOW_B_20m` | `AP_TILE_R0001_C0015` | Chittoor | `WINDOW_B` | `20m` | `B5,B6,B7,B8A,B11,B12` | `565×452` | `11 / 3` | `3.862` | `AP_TILE_R0001_C0015_S2_SR_20m_WINDOW_B_20241016_20241130.tif` |

---

## 5. Step-by-Step User Commands for Live Subwindow Suitability & Approval

Because outbound Earth Engine calls must run in your normal authenticated Windows PowerShell session:

### Step 1 — Populate Live Subwindow Pixel Coverage (`WINDOW_A` & `WINDOW_B`)
Run in normal Windows PowerShell:
```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\scripts\run_phase1_master_pipeline.py" phase1e-prepare --enable-live-ee
```
This will execute read-only `ee.ImageCollection` and `reduceRegion` queries for `WINDOW_A` and `WINDOW_B` across all 5 tiles, update `clear_pixel_coverage` and `mean_usable_observations`, reclassify eligible products to `READY_FOR_EXPORT_PREPARATION`, and print the updated `manifest_sha256` (still submitting **0 exports**).

### Step 2 — Record Explicit User Approval of the Manifest SHA-256
Once you have reviewed the manifest and its `manifest_sha256`, record your approval:
```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\scripts\run_phase1_master_pipeline.py" phase1f-approve --manifest-sha256 <EXACT_64_CHAR_MANIFEST_SHA256> --approved-by "<YOUR_NAME>"
```
*(See [`PHASE_1F_EXPORT_SUBMISSION_REPORT.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/PHASE_1F_EXPORT_SUBMISSION_REPORT.md) and [`PHASE_1G_RASTER_VALIDATION_REPORT.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/PHASE_1G_RASTER_VALIDATION_REPORT.md) for subsequent Phase 1F submission/polling and Phase 1G validation commands.)*
