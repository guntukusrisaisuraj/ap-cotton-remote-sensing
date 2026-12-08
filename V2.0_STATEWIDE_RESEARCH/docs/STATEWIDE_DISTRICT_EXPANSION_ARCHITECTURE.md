# AP Cotton Detection System V2.0 — Statewide District Expansion Architecture (Phase 1H)

**Final Operational Status:** `STATEWIDE_EXPANSION_ARCHITECTURE_READY`  

> [!IMPORTANT]
> **Strict Phase 1H Non-Submission & Non-Invention Policy:**  
> Phase 1H establishes the statewide administrative boundary inventory, geospatial tiling, district-tile intersection topology, and processing architecture. **No Earth Engine satellite exports have been submitted. No imagery downloads were attempted. No products were approved. No paid GCP cloud resources were provisioned. No cotton-positive labels were fabricated.** All tiles and districts remain classified as `UNASSESSED_PENDING_OBSERVATIONS`.

---

## 1. Andhra Pradesh Administrative Boundary Verification & Audit

### Boundary Dataset Provenance & Cryptographic Hashes
- **State Boundary File:**  
  `fast_training/data/reference_boundaries/andhra_pradesh_state_geoboundaries_2021.geojson`  
  - SHA-256 Checksum: `3c2913c29b8c30c66eea0b02aead1bf0eec63bc762f2b6d78136cb4fa8c06106`  
  - Feature Count: 1 state geometry (MultiPolygon)  
  - Geographic Extent: Longitude $[76.7606^\circ\text{ E}, 84.7647^\circ\text{ E}]$, Latitude $[12.6241^\circ\text{ N}, 19.1678^\circ\text{ N}]$  
  - Total Area (EPSG:6933 Equal-Area): **16,315,384.40 ha** ($163,153.84\text{ km}^2$)
- **District Boundary File:**  
  `fast_training/data/reference_boundaries/andhra_pradesh_districts_geoboundaries_2021.geojson`  
  - SHA-256 Checksum: `7fc9e015f2aec71b8634d34b10c62b78a3986c18eb74b60b24e9e653d80436c9`  
  - Feature Count: 14 district features dynamically discovered (ADM2)  
  - Total District Sum Area (EPSG:6933): **16,038,552.70 ha** ($160,385.53\text{ km}^2$)

### Dynamic District Discovery & Representation Breakdown
The district inventory was discovered dynamically without hardcoding:

| District Name | shapeID | Total Area (ha, EPSG:6933) | Pilot Status | Representation Status | Intersecting Tiles | Dominant Tiles | Tile Grid Coverage % |
|---|---|---|---|---|---|---|---|
| **Kurnool** | `76128533B28294794137747` | 1,779,237.27 | **Pilot** | PILOT_DISTRICT_VERIFIED | 224 | 195 | 99.22% |
| **Guntur** | `76128533B72541188260561` | 1,152,469.93 | **Pilot** | PILOT_DISTRICT_VERIFIED | 159 | 128 | 99.44% |
| **Anantapur** | `76128533B52664671961643` | 1,926,787.94 | **Pilot** | PILOT_DISTRICT_VERIFIED | 256 | 239 | 99.67% |
| **Prakasam** | `76128533B95075104846315` | 1,773,841.00 | **Pilot** | PILOT_DISTRICT_VERIFIED | 220 | 189 | 99.69% |
| **Chittoor** | `76128533B22471914548132` | 1,517,592.69 | **Pilot** | PILOT_DISTRICT_VERIFIED | 207 | 187 | 99.39% |
| **East Godavari** | `76128533B29138015770556` | 1,065,085.68 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 147 | 126 | 99.69% |
| **Kadapa(YSR)** | `76128533B72109128179340` | 1,501,575.92 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 193 | 147 | 100.00% |
| **Krishna** | `76128533B4481773749911` | 863,635.95 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 126 | 106 | 99.09% |
| **Sri Potti Sriramulu Nellore** | `76128533B55622097933343` | 1,323,117.93 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 168 | 145 | 99.90% |
| **Srikakulam** | `76128533B59405966069108` | 590,944.37 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 91 | 81 | 99.46% |
| **Visakhapatnam** | `76128533B71485440235524` | 1,135,716.24 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 160 | 134 | 99.75% |
| **Vizianagaram** | `76128533B36164606132718` | 615,839.92 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 100 | 77 | 99.71% |
| **West Godavari** | `76128533B19792346411952` | 786,853.37 | Non-Pilot | EXPANSION_DISTRICT_PENDING | 106 | 83 | 99.57% |
| **Yanam** | `76128533B83105693975079` | 5,854.49 | Non-Pilot | PUDUCHERRY_ENCLAVE_DISCREPANCY | 5 | 0 | 70.07% |

### Explicit Administrative Discrepancy Disclosures
1. **Puducherry Enclave Ingestion (Yanam):**
   - The authoritative `geoBoundaries-IND-ADM2` file contains 14 features, including `Yanam` (5,854.49 ha).
   - Yanam is geographically embedded within East Godavari district but is constitutionally an enclave of the Union Territory of Puducherry.
   - The architecture flags Yanam with `administrative_status = 'PUDUCHERRY_ENCLAVE_DISCREPANCY'`. In the statewide grid, 5 tiles intersect Yanam; all 5 have East Godavari as their dominant administrative district.
2. **State vs. District Boundary Vector Misalignment:**
   - The state boundary polygon area is $16,315,384\text{ ha}$, while the sum of district polygons is $16,038,553\text{ ha}$ (an apparent delta of $\sim 276,832\text{ ha}$).
   - Spatial overlay confirms this delta represents estuarine water bodies, coastal buffer strips, and inter-district boundary slivers. Exactly 35 coastal/border tiles in the state grid have no single dominant district (`dominant_district_name = 'COASTAL_OR_DISCREPANCY_ZONE'`), ensuring zero spatial data loss.
3. **2021 (13 Districts) vs. Post-2022 (26 Districts) Reorganization:**
   - In April 2022, the Government of Andhra Pradesh restructured the 13 historical districts into 26 districts.
   - The authoritative reference boundary dataset available in the codebase represents the 2021 pre-bifurcation boundaries.
   - The statewide tiling architecture records permanent, immutable $10\text{ km} \times 10\text{ km}$ equal-area tile geometries in EPSG:6933. Because tiles are indexed geometrically, they can be re-aggregated hierarchically into the 26 new districts via spatial intersection without re-tiling or re-exporting satellite imagery.

---

## 2. Coordinate Reference System (CRS) Statewide Investigation

### Geographic Extent & UTM Limitations
- Andhra Pradesh spans from **$76.7606^\circ\text{ E}$ to $84.7647^\circ\text{ E}$** ($\Delta\text{lon} \approx 8.00^\circ$) and **$12.6241^\circ\text{ N}$ to $19.1678^\circ\text{ N}$** ($\Delta\text{lat} \approx 6.54^\circ$).
- Standard UTM zones are $6^\circ$ wide:
  - **UTM Zone 43N ($72^\circ\text{E}$ to $78^\circ\text{E}$):** Covers western Anantapur, western Kurnool, and western Kadapa.
  - **UTM Zone 44N ($78^\circ\text{E}$ to $84^\circ\text{E}$):** Covers central Andhra Pradesh (all 5 pilot districts are centered here).
  - **UTM Zone 45N ($84^\circ\text{E}$ to $90^\circ\text{E}$):** Covers eastern Srikakulam.
- **Scientific Determination:**  
  A single UTM zone (such as `EPSG:32644`) produces significant areal distortion ($> 1\%$) when extrapolated across western Anantapur or eastern Srikakulam. Therefore, **a single UTM zone is scientifically inappropriate for statewide acreage calculations.**

### Dual-CRS Architecture Recommendation
1. **Authoritative Statewide Acreage & Tiling CRS:**  
   **`EPSG:6933` (WGS 84 / Cylindrical Equal Area)**
   - Used for the master statewide tile grid, boundary clipping, and all official cotton area/hectare calculations.
   - Preserves true area across all latitudes with zero areal distortion across the state.
2. **Local Processing & Rasterization CRS Policy:**  
   - **Pilot Phase (Preserved):** All 5 pilot districts continue using `EPSG:32644` without modification.
   - **Statewide Raster Expansion Strategy:** For satellite raster exports and field boundary detection, two viable paths are supported:
     - **Option A (Multi-UTM):** Assign each tile to its native UTM zone (`EPSG:32643` for Zone 43N, `EPSG:32644` for Zone 44N, `EPSG:32645` for Zone 45N).
     - **Option B (Pan-State Conformal):** Project raster data into **`EPSG:7761` (WGS 84 / India Zone 4)** (Lambert Conformal Conic), which covers southern India with low scale distortion.

---

## 3. Statewide Tiling Architecture & Deterministic Grids

The statewide tile grid [`geospatial/outputs/statewide_tile_grid_v2.gpkg`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_grid_v2.gpkg) generates:
- **Total Statewide Tiles:** **1,872 tiles**
- **Nominal Cell Geometry:** $10\text{ km} \times 10\text{ km}$ ($10,000\text{ ha}$) in `EPSG:6933`.
- **Full Interior Tiles:** **1,397 tiles** ($74.6\%$).
- **State Border Tiles (Clipped):** **475 tiles** ($25.4\%$).
- **Multi-District Tiles:** **512 tiles** intersecting district boundaries.
- **Deterministic Tile ID Schema:** `AP_TILE_R{row:04d}_C{col:04d}` (resumable, immutable, coordinate-based).

### Exact 2:1 Integer Pixel Nesting Across Resolutions
Every tile supports dual $10\text{ m}$ and $20\text{ m}$ grids computed via `compute_aligned_export_grid_spec`:
- The tile bounding box is snapped outward to integer multiples of $20.0\text{ m}$.
- $\text{width}_{10\text{m}} = 2 \times \text{width}_{20\text{m}}$ and $\text{height}_{10\text{m}} = 2 \times \text{height}_{20\text{m}}$ exactly.
- Affine transform origin coordinates $(x_0, y_0)$ match identically between $10\text{ m}$ and $20\text{ m}$ rasters.
- Zero sub-pixel shift or interpolation resampling artifacts.

---

## 4. Statewide Inventories Summary

Three authoritative inventory CSVs and an audit JSON have been generated under `geospatial/outputs/`:

1. [`statewide_district_inventory.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_district_inventory.csv) (14 rows):
   - Records district IDs, names, pilot status, total area in EPSG:6933, tile counts, and discrepancy flags.
2. [`statewide_tile_inventory.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_inventory.csv) (1,872 rows):
   - Records tile IDs, row/column indices, partial border status, authoritative EPSG:6933 area, dominant district, intersecting districts JSON, $10\text{ m}$/$20\text{ m}$ dimensions, affine transforms, dtype (`float32`), NoData (`-9999.0`), and processing readiness.
3. [`statewide_district_tile_intersections.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_district_tile_intersections.csv) (2,162 rows):
   - Records the exact geometric intersection area in hectares for every `(district_id, tile_id)` pair, guaranteeing complete, non-overlapping spatial accounting across administrative boundaries.
4. [`statewide_expansion_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_expansion_audit.json):
   - Machine-readable audit encoding boundary hashes, CRS evaluation, tile counts, and safety verifications.

---

## 5. Statewide Processing Architecture & Technical Blueprint

### Satellite Data Streams
1. **Optical (Sentinel-2 L2A / `COPERNICUS/S2_SR_HARMONIZED`):**
   - Core spectral data for cotton phenology.
   - SCL classification masking (`[4, 5]` retained: vegetation and bare soil; cloud, shadow, snow, water excluded).
   - QA60 cloud bitmasking (bits 10 and 11) applied per scene pre-median.
   - Normalization factor $\times 0.0001$ applied once to median composite; output as `float32` with `-9999.0` NoData.
2. **SAR Complement (Sentinel-1 GRD / `COPERNICUS/S1_GRD`):**
   - Justified for cloudy Kharif vegetative stages (August–September) when optical cloud cover exceeds $60\%$.
   - Dual polarization (VV, VH) in IW mode; calibrated to $\sigma^\circ$ and converted to decibels.
   - Provides cloud-penetrating structural and soil moisture sensitivity to complement optical vegetation indices.

### Execution Engine Architecture
- **Tile-Level Checkpointing & Resumability:**
  - Processing is tracked per `tile_id` in SQLite database `processing_status.db`. Completed tiles are idempotent; interrupted runs resume without duplicate work.
- **Memory-Aware Local Processing:**
  - Rasterio windowed reading/writing processes rasters in $512 \times 512$ pixel blocks, capping RAM usage at $< 1.5\text{ GB}$ per tile regardless of statewide tile volume.
- **District Progress Monitoring:**
  - Progress is aggregated in real time via `statewide_district_tile_intersections.csv` to report acreage and percent completion per district.
- **Future Cloud Portability:**
  - All tile specifications and manifests use standard STAC/GeoTIFF metadata, ready for execution in Cloud Run, Batch, or Earth Engine without modifying the underlying data structures.

---

## 6. Pilot Preservation & Protection Verification

- **Phase 1E Canonical Pilot Manifest:**  
  [`geospatial/outputs/phase1e_export_manifest.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1e_export_manifest.json) remains 100% untouched.
  - Recomputed canonical SHA-256: `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`.
  - Exactly 18 products eligible, 2 products `REVIEW_REQUIRED` (Prakasam Window A).
- **V1.0 Protected Baseline:**  
  `python geospatial/scripts/verify_protected.py` executed: **113/113 files matched (0 modified, 0 missing). Status: `VERIFIED`.**

---

## 7. Automated Tests & Verification Suite

Added [`tests/unit/test_phase1h_statewide_expansion.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/tests/unit/test_phase1h_statewide_expansion.py) with 6 comprehensive test cases:
1. Dynamic district discovery, metadata completeness, and Yanam enclave detection.
2. Statewide CRS extent and multi-UTM span verification ($76.76^\circ\text{E}$ to $84.76^\circ\text{E}$).
3. Statewide tile grid inventory integrity (1,872 unique tiles, determinism, pilot tile preservation).
4. District-tile intersection topology and multi-district overlap handling (2,162 intersection records).
5. Exact 2:1 integer pixel nesting between $10\text{ m}$ and $20\text{ m}$ grids across statewide tiles.
6. Phase 1E canonical pilot manifest and SHA-256 preservation.

**Full Test Suite Execution:**
- Command: `python -m unittest discover -s tests -t .`
- Result: **65 tests run: 63 passed, 2 skipped** (live integration network gates), **0 failures, 0 errors**.
- Execution Time: $96.67\text{ s}$.

---

## 8. Summary of Deliverables Created

1. Architectural Report: [`docs/STATEWIDE_DISTRICT_EXPANSION_ARCHITECTURE.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/STATEWIDE_DISTRICT_EXPANSION_ARCHITECTURE.md) (and copied to [`STATEWIDE_DISTRICT_EXPANSION_ARCHITECTURE.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/STATEWIDE_DISTRICT_EXPANSION_ARCHITECTURE.md)).
2. District Inventory CSV: [`geospatial/outputs/statewide_district_inventory.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_district_inventory.csv).
3. Tile Inventory CSV: [`geospatial/outputs/statewide_tile_inventory.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_inventory.csv).
4. District-Tile Intersections CSV: [`geospatial/outputs/statewide_district_tile_intersections.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_district_tile_intersections.csv).
5. Expansion Audit JSON: [`geospatial/outputs/statewide_expansion_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_expansion_audit.json).
6. Automated Test Suite: [`tests/unit/test_phase1h_statewide_expansion.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/tests/unit/test_phase1h_statewide_expansion.py).
7. Re-runnable Inventory Script: [`geospatial/scripts/generate_statewide_expansion_inventories.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/generate_statewide_expansion_inventories.py).
