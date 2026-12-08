# Phase 1I: Administrative Boundary Reconciliation & Spatial Grid Integrity Audit Report

**Status:** `PHASE_1I_SPATIAL_INTEGRITY_PARTIALLY_VERIFIED`  
**Timestamp (UTC):** `2026-11-10T14:40:00Z`  
**Workspace:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH`  
**Execution Environment:** `.venv_gis` (Python 3.12.10, GDAL 3.10.2, GeoPandas 1.0.1, Shapely 2.0.7)  

---

## Executive Summary

Phase 1I performs a scientific, mathematical, and spatial audit of the statewide geospatial expansion architecture developed in Phase 1H. It reconciles administrative boundary discrepancies across datasets, executes exact geometry accounting in equal-area projection `EPSG:6933`, audits all 1,872 statewide tiles and 2,162 district-tile intersections, validates sub-pixel raster nesting between 10m and 20m export grids, and preserves the Phase 1E pilot canonical manifest checksum and V1.0 protected baseline (`113/113` files).

Because official spatial vector boundaries for the 26 post-April 2022 districts are not yet present in the local repository, this audit formally maps the 13 historical districts and Yanam enclave to the 26 current districts via an authoritative crosswalk while explicitly designating current 26-district spatial vector coverage as **`UNVERIFIED_PENDING_EXTERNAL_SOURCE`**. Consequently, the statewide spatial integrity verdict is **`PHASE_1I_SPATIAL_INTEGRITY_PARTIALLY_VERIFIED`**.

---

## 1. Boundary Source Verification & Provenance

Authoritative boundary sources analyzed:

| Boundary Dataset | Feature Count | Native CRS | Source SHA-256 | Description / Source |
| :--- | :--- | :--- | :--- | :--- |
| **State Boundary** | 1 | `EPSG:4326` | `3c2913c29b8c30c66eea0b02aead1bf0eec63bc762f2b6d78136cb4fa8c06106` | `fast_training/data/reference_boundaries/andhra_pradesh_state_geoboundaries_2021.geojson` (`geoBoundaries-IND-ADM1_2021`) |
| **District Boundary** | 14 | `EPSG:4326` | `7fc9e015f2aec71b8634d34b10c62b78a3986c18eb74b60b24e9e653d80436c9` | `fast_training/data/reference_boundaries/andhra_pradesh_districts_geoboundaries_2021.geojson` (`geoBoundaries-IND-ADM2_2021`) |

Audit JSON: [`phase1i_boundary_source_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_boundary_source_audit.json)

---

## 2. Administrative Boundary Reconciliation & Crosswalk

In April 2022 (G.O.Ms.No.31-56, effective 04-04-2022), the Government of Andhra Pradesh restructured its 13 historical districts into 26 districts. In addition, the 2021 `geoBoundaries-IND-ADM2` file contains 14 features due to the inclusion of **Yanam**, a Union Territory enclave of Puducherry geographically enclosed within East Godavari.

### Historical (13 + Yanam) to Current (26) District Mapping

The crosswalk is saved in [`phase1i_historical_current_district_crosswalk.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_historical_current_district_crosswalk.csv).

| Historical District (2021) | Pilot District? | Current District(s) Formed (2022) | Bifurcation Relationship | Spatial Vector Status |
| :--- | :--- | :--- | :--- | :--- |
| **Anantapur** | **Yes** | Anantapur, Sri Sathya Sai | Retained North / Formed South | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Chittoor** | **Yes** | Chittoor, Tirupati, Annamayya (part) | Retained South / Formed East & North-West | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **East Godavari** | No | East Godavari (Rajahmundry), Kakinada, Dr. B.R. Ambedkar Konaseema, Alluri Sitharama Raju (part) | Formed Plains, Coastal Delta, Island Delta, Agency | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Guntur** | **Yes** | Guntur, Bapatla (part), Palnadu | Retained Core / Formed Coastal & Western Plateau | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Kadapa(YSR)** | No | YSR (Kadapa), Annamayya (part) | Retained Core / Formed Southern Rayachoti Division | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Krishna** | No | Krishna (Machilipatnam), NTR (Vijayawada), Eluru (part) | Retained Delta / Formed Urban Metropolitan & Upland | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Kurnool** | **Yes** | Kurnool, Nandyal | Retained West / Formed East Division | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Prakasam** | **Yes** | Prakasam (Ongole), Bapatla (part) | Retained Core / Ceded Chirala to Bapatla | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Srikakulam** | No | Srikakulam, Parvathipuram Manyam (part) | Retained Core Coast / Ceded Tribal Division | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Sri Potti Sriramulu Nellore** | No | Sri Potti Sriramulu Nellore, Tirupati (part) | Retained Core / Ceded Gudur & Sullurpeta | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Visakhapatnam** | No | Visakhapatnam (Urban), Anakapalli, Alluri Sitharama Raju (part) | Retained Urban / Formed Plains & Agency | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Vizianagaram** | No | Vizianagaram, Parvathipuram Manyam (part) | Retained Plains / Ceded Parvathipuram Division | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **West Godavari** | No | West Godavari (Bhimavaram), Eluru (part) | Retained Coastal Delta / Ceded Eluru Division | `UNVERIFIED_PENDING_EXTERNAL_SOURCE` |
| **Yanam** | No | Yanam (Union Territory of Puducherry) | `NOT_APPLICABLE_UNION_TERRITORY_ENCLAVE` | `VERIFIED_EXTERNAL_POLYGON_EXCLUDED_FROM_AP_STATE` |

---

## 3. Equal-Area Geometry Accounting (`EPSG:6933`)

All areas computed in equal-area cylindrical projection `EPSG:6933` (saved in [`phase1i_geometry_accounting.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_geometry_accounting.csv)):

| Metric ID | Description | Area (ha) | Area ($km^2$) | % of State Boundary |
| :--- | :--- | :--- | :--- | :--- |
| **STATE_TOTAL_AREA** | Total AP state polygon (geoBoundaries ADM1) | $16,315,384.40$ | $163,153.84$ | $100.00\%$ |
| **DISTRICT_SUM_AREA** | Arithmetic sum of all 14 district polygons | $16,038,552.70$ | $160,385.53$ | $98.30\%$ |
| **DISTRICT_UNION_AREA** | Unary union of all 14 district polygons | $16,038,552.70$ | $160,385.53$ | $98.30\%$ |
| **COVERED_STATE_AREA** | State area covered by district union | $15,971,619.02$ | $159,716.19$ | $97.89\%$ |
| **UNCOVERED_STATE_AREA** | State area not covered by any district (coastal/estuarine) | $343,765.37$ | $3,437.65$ | $2.11\%$ |
| **DISTRICT_OUTSIDE_STATE_AREA** | District area projecting beyond state polygon | $66,933.67$ | $669.34$ | $0.41\%$ |
| **OVERLAPPING_DISTRICT_AREA** | Overlap between adjacent districts | $0.00$ | $0.00$ | $0.00\%$ |
| **YANAM_ENCLAVE_AREA** | Yanam enclave polygon | $5,854.49$ | $58.54$ | $0.036\%$ |
| **COASTAL_DISCREPANCY_TILES** | Authoritative clipped area of 35 coastal discrepancy tiles | $220,467.36$ | $2,204.67$ | $1.35\%$ |

---

## 4. Tile Grid Integrity Audit

Audit of all 1,872 tiles in [`statewide_tile_grid_v2.gpkg`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_grid_v2.gpkg) and [`phase1i_tile_integrity_audit.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_tile_integrity_audit.csv):

- **Total Tile Count:** $1,872$
- **Unique Tile IDs:** $1,872$ (Zero duplicate IDs)
- **Geometry Validity:** $1,872 / 1,872$ ($100\%$ valid Shapely polygons)
- **Interior Full Tiles:** $1,397$ ($10,000.00\text{ ha}$ nominal equal-area cells)
- **Border Partial Tiles:** $475$ (Clipped exactly to AP state boundary, $\le 10,000\text{ ha}$)
- **Nominal Size Violations:** $0$
- **Multi-District Boundary Crossing Tiles:** $317$ tiles intersect $>1$ district
- **Coastal/Discrepancy Zone Tiles:** $35$ tiles lie along the marine/estuarine boundary outside the 2021 district polygons (`dominant_district_name = 'COASTAL_OR_DISCREPANCY_ZONE'`)
- **Cotton Monitoring Status:** $1,872 / 1,872$ preserved as `UNASSESSED_PENDING_OBSERVATIONS`

---

## 5. Raster Alignment & 20m Snapping Audit

Audit of raster export specifications across all statewide tiles and pilot products (saved in [`phase1i_raster_alignment_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_raster_alignment_audit.json)):

- **Origin Alignment:** $1,872 / 1,872$ statewide tiles and $10 / 10$ pilot product pairs have **identical affine origin coordinates** ($x_{\text{origin}}, y_{\text{origin}}$).
- **Sub-Pixel Shifts:** $0$ sub-pixel shifts detected across all 1,872 tiles.
- **Pixel Nesting:** Exact $2:1$ integer ratio maintained ($W_{10\text{m}} = 2 \times W_{20\text{m}}$, $H_{10\text{m}} = 2 \times H_{20\text{m}}$).
- **Outward Snapping Policy:** `floor(min_x, 20)`, `floor(min_y, 20)`, `ceil(max_x, 20)`, `ceil(max_y, 20)`. Snapping to outward multiples of 20 meters guarantees that 10m and 20m rasters enclose identical extents without fractional boundary clipping.
- **Synthetic Rejection Tests:** Validated that the raster validator rejects:
  1. Half-pixel shifts ($+5\text{m}$ in X origin).
  2. One-pixel shifts ($-10\text{m}$ in Y origin).
  3. Dimension discrepancies ($1121 \times 914$ vs. expected $1122 \times 914$).
  4. Non-standard pixel resolutions ($9.5\text{m}$ vs. $10.0\text{m}$).
  5. Incorrect CRS (`EPSG:4326` vs. `EPSG:32644`).

---

## 6. District-Tile Intersection Reconciliation

Audit of [`phase1i_intersection_reconciliation.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_intersection_reconciliation.csv) against [`statewide_district_tile_intersections.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_district_tile_intersections.csv):

- **Total Records:** $2,162$ geometric intersection polygons.
- **Unique Intersecting Tiles:** $1,837$ (1,872 total minus 35 coastal discrepancy tiles).
- **Total Intersection Area:** $15,971,619.03\text{ ha}$, exactly matching the `COVERED_STATE_AREA` metric.
- **District Coverage Percentage:** Across all 14 entities, district coverage inside the statewide grid ranges from $98.15\%$ (Nellore coastal discrepancy) to $99.98\%$ (interior Kurnool/Kadapa).

---

## 7. Baseline Immutability Verification

- **Phase 1E Canonical Manifest SHA-256:**
  - Expected: `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`
  - Computed: `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`
  - **Status: VERIFIED_UNCHANGED**
- **Prakasam Window A Products:** Preserved as `REVIEW_REQUIRED`.
- **V1.0 Protected Baseline Hashes:**
  - `Total Entries: 113`
  - `Matched Files: 113`
  - `Mismatched: 0`
  - **Status: VERIFIED**
- **Unit Test Suite:**
  - Ran **74 tests** (including 9 new Phase 1I tests): **72 passed, 2 skipped (live EE gates), 0 failures**.

---

## 8. Summary of Phase 1I Deliverables

1. Audit Report: [`PHASE_1I_BOUNDARY_RECONCILIATION_AND_GRID_INTEGRITY.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/PHASE_1I_BOUNDARY_RECONCILIATION_AND_GRID_INTEGRITY.md)
2. Boundary Source Audit JSON: [`phase1i_boundary_source_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_boundary_source_audit.json)
3. Historical-to-Current District Crosswalk CSV: [`phase1i_historical_current_district_crosswalk.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_historical_current_district_crosswalk.csv)
4. Equal-Area Geometry Accounting CSV: [`phase1i_geometry_accounting.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_geometry_accounting.csv)
5. Tile Integrity Audit CSV: [`phase1i_tile_integrity_audit.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_tile_integrity_audit.csv)
6. Raster Alignment Audit JSON: [`phase1i_raster_alignment_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_raster_alignment_audit.json)
7. District-Tile Intersection Reconciliation CSV: [`phase1i_intersection_reconciliation.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1i_intersection_reconciliation.csv)
8. Audit Script: [`run_phase1i_integrity_audit.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/run_phase1i_integrity_audit.py)
9. Unit Test Suite: [`test_phase1i_spatial_integrity.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/tests/unit/test_phase1i_spatial_integrity.py)
