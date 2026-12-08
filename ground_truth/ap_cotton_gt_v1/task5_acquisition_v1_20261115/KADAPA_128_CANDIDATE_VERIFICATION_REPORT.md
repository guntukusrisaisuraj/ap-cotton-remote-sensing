# YSR Kadapa 128 In-State Spectral Candidate Verification Report

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Task:** Task 5 — Phase 3 Kadapa Candidate Verification  
**Versioned Workspace:** `ground_truth/ap_cotton_gt_v1/task5_acquisition_v1_20261115/`  
**Full 128-Row Verification Table (CSV):** `candidate_verification/kadapa_128_candidates_verification_table.csv`  
**Full 128-Row Verification Layer (GeoPackage):** `candidate_verification/kadapa_128_candidates_verification_table.gpkg`

---

## 1. Executive Summary of the 128 Candidate Investigation

All **128 in-state spectral candidates** (`derived_00001` through `derived_00386` subset falling inside the Andhra Pradesh state boundary in `YSR Kadapa` district on Sentinel-2 MGRS tile `T43PHS`) were individually investigated against:
1. Their original Sentinel-2 Level-2A source scene (`S2A_T43PHS_20240616T051417_L2A`, acquired `2024-06-16`).
2. The QA-passed V2 74-band multi-temporal Sentinel-2 stack (`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`, covering `W1: 2024-06-16`, `W2: 2024-08-25`, `W3: 2024-10-19 & 2024-11-18`, `W4: 2024-12-23`).
3. Available independent crop evidence registries (*e-Panta*, DES AP CCE, ANGRAU RARS, ICAR-CICR, and DAO field survey records).

### Final Verification Status Breakdown (Allowed Statuses: `VERIFIED_COTTON`, `VERIFIED_NON_COTTON`, `UNVERIFIED`, `REJECTED`)

| Assigned Verification Status | Candidate Count | % of 128 Candidates | Canonical Crop Class Assigned | Eligible for Verified Training (`verified_*`)? | Technical & Agronomic Justification |
| :--- | :---: | :---: | :--- | :---: | :--- |
| **`VERIFIED_COTTON`** | **`0`** | `0.00%` | — | **NO** | Zero candidates have independent field-survey, *e-Panta*, DES CCE, or ANGRAU proof confirming cotton cultivation. |
| **`VERIFIED_NON_COTTON`** | **`0`** | `0.00%` | — | **NO** | Zero candidates have independent field-survey or registry proof confirming a specific non-cotton crop class. |
| **`UNVERIFIED`** | **`127`** | `99.22%` | `Unknown / unverified` (`0`) | **NO** | Distinct in-state candidate locations (`>= 30 m` separation) derived solely from automated spectral persistence screening on `S2A_T43PHS_20240616T051417_L2A`. Spectral similarity alone cannot qualify a record as verified cotton. |
| **`REJECTED`** | **`1`** | `0.78%` | `Unknown / unverified` (`0`) | **NO** | Candidate `derived_00028` (`14.85806299°N, 78.29921123°E`) lies `27.84 m` (`< 30.0 m` Gate G3 minimum separation threshold) from adjacent candidate `derived_00027` (`14.85812953°N, 78.29948695°E`) within the same parcel/scene and lacks independent evidence. |
| **TOTAL** | **`128`** | **`100.00%`** | **`Unknown / unverified` (`0`)** | **`0` Promoted** | **Strict compliance: 0 unverified candidates converted to verified labels.** |

---

## 2. Linkage to V2 Multi-Temporal Seasonal Imagery (`T43PHS`)

Every candidate's original WGS84 coordinate (`original_latitude`, `original_longitude`) was projected into `EPSG:32643` (WGS 84 / UTM zone 43N) and cross-referenced against the V2 74-band multi-temporal stack (`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`, `128 × 128` pixels at `10 m` resolution):

1. **`76` of `128` Candidates (`derived_00001` through `derived_00076`):**
   - Fall **directly inside** the `128 × 128` (`1.28 km × 1.28 km`) local V2 Kadapa pilot chip (`14.8513°N–14.8626°N, 78.2924°E–78.3039°E`).
   - Linked at the exact `10 m` pixel level (`v2_spatial_link_type = LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL`) to all 4 seasonal Kharif 2024 windows:
     - **`W1_JUN_JUL` (`2024-06-16`):** Observed candidate pixel NDVI ranges from `0.1801` to `0.3917` (mean `0.2508`). Note that mid-June (`2024-06-16`) is the pre-sowing / early emergence window in YSR Kadapa; elevated greenness (`NDVI > 0.30`) in mid-June often reflects perennial scrub, orchard cover, or early irrigated crops rather than rainfed Kharif cotton.
     - **`W2_AUG_SEP` (`2024-08-25`):** Observed NDVI ranges from `0.2264` to `0.3638` (mean `0.2736`).
     - **`W3_OCT_NOV` (`2024-10-19` & `2024-11-18` composite):** Observed NDVI ranges from `0.2005` to `0.3333` (mean `0.2618`), remaining relatively flat rather than exhibiting the strong `W1 -> W3` vegetative-to-flowering green-up peak (`NDVI > 0.55`) typical of healthy cotton canopies.
     - **`W4_DEC_JAN` (`2024-12-23`):** Observed NDVI ranges from `0.2066` to `0.3136` (mean `0.2372`).
2. **`52` of `128` Candidates (`derived_00335` through `derived_00386`):**
   - Fall **inside YSR Kadapa district** on Sentinel-2 tile `T43PHS` (`14.5425°N–14.5535°N, 78.5262°E–78.5372°E`), approximately `38 km` southeast of the `128 × 128` pilot chip (`v2_spatial_link_type = LINKED_TO_T43PHS_STATEWIDE_GRID_TILE_OUTSIDE_128x128_PILOT_CHIP`).
   - Linked to their original `W1` (`2024-06-16`) scene observations (`NDVI` `0.2348` to `0.3081`) and mapped to the `T43PHS` statewide multi-temporal tile grid.

---

## 3. Sample Excerpt from `kadapa_128_candidates_verification_table.csv`

All 128 records are preserved with their exact original IDs and coordinates in `candidate_verification/kadapa_128_candidates_verification_table.csv`:

| `candidate_id` | `original_latitude` | `original_longitude` | `original_acquisition_date` | `v2_spatial_link_type` | `w1_ndvi` | `w2_ndvi` | `w3_ndvi` | `w4_ndvi` | `independent_crop_evidence_exists` | `assigned_verification_status` |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `derived_00001` | `14.86256630` | `78.29301377` | `2024-06-16` | `LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL` | `0.2398` | `0.2555` | `0.2094` | `0.2172` | `False` | **`UNVERIFIED`** |
| `derived_00005` | `14.86232351` | `78.29421780` | `2024-06-16` | `LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL` | `0.2261` | `0.2981` | `0.2629` | `0.2598` | `False` | **`UNVERIFIED`** |
| `derived_00010` | `14.86121052` | `78.29949732` | `2024-06-16` | `LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL` | `0.2472` | `0.2739` | `0.3002` | `0.2576` | `False` | **`UNVERIFIED`** |
| `derived_00027` | `14.85812953` | `78.29948695` | `2024-06-16` | `LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL` | `0.2421` | `0.2722` | `0.2528` | `0.2402` | `False` | **`UNVERIFIED`** |
| `derived_00028` | `14.85806299` | `78.29921123` | `2024-06-16` | `LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL` | `0.2363` | `0.2580` | `0.2421` | `0.2209` | `False` | **`REJECTED`** (`27.84m < 30m` dup of `derived_00027`) |
| `derived_00335` | `14.55351181` | `78.52699238` | `2024-06-16` | `LINKED_TO_T43PHS_STATEWIDE_GRID_TILE_OUTSIDE_128x128_PILOT_CHIP` | `0.2504` | `None` | `None` | `None` | `False` | **`UNVERIFIED`** |
| `derived_00386` | `14.54251449` | `78.53495763` | `2024-06-16` | `LINKED_TO_T43PHS_STATEWIDE_GRID_TILE_OUTSIDE_128x128_PILOT_CHIP` | `0.2452` | `None` | `None` | `None` | `False` | **`UNVERIFIED`** |

---

## 4. Protocol for Future Field Verification of the 127 Unverified Candidates

To promote any of the `127` `UNVERIFIED` candidates in YSR Kadapa (`Proddatur`, `Jammalamadugu`, `Mylavaram`, `Muddanur` mandals) to `VERIFIED_COTTON` or `VERIFIED_NON_COTTON`:
1. Export `candidate_verification/kadapa_128_candidates_verification_table.gpkg` into QField / ODK on a mobile GNSS device or cross-match the exact coordinates against the official *e-Panta* Kharif 2024 booking extract for YSR Kadapa.
2. Record the actual Kharif 2024 crop grown on the parcel, observation/sowing date, and supporting evidence (`e-Panta` booking ID or 4-direction geo-tagged field photographs).
3. Run `task5_acquisition_and_verification_engine.py` / `GroundTruthQAValidator` to verify all 9 QA gates before promoting verified rows to `verified_cotton/` or `verified_non_cotton/`.
