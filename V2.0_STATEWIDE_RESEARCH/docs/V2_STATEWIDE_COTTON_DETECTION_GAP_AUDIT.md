# AP Cotton Detection System V2.0 — Statewide Cotton Detection Gap Audit

## 1. Executive Summary & Root-Cause Diagnosis

This audit was conducted in direct response to the urgent issue:
> *"The current React prototype is not displaying cotton fields across several Andhra Pradesh districts where cotton cultivation may exist."*

### Immediate Findings:
1. **The React Prototype is Not "Missing" Detections Due to Algorithmic Suppression:**
   The absence of cotton fields across 24 of the 26 Andhra Pradesh districts is **not** caused by overly strict probability thresholds, broken polygonization, or UI rendering bugs.
2. **Primary Root Cause:**
   The backend serving the React prototype ([`backend_api/server.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/backend_api/server.py)) exclusively queries the V1 candidate dataset ([`PROTOTYPE_V1_CANDIDATES.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/prototype_v1/outputs/PROTOTYPE_V1_CANDIDATES.csv) and [`candidate_review.gpkg`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/experimental_sentinel2_detection/candidate_review_v1/outputs/exports/candidate_review.gpkg)). That legacy database contains only **128 in-state candidate polygons** spanning exactly two districts:
   - **Kadapa (YSR):** 76 candidate polygons + 26 pilot spectral screening regions ($71.96\text{ ha}$)
   - **Sri Potti Sriramulu Nellore:** 52 candidate polygons ($39.96\text{ ha}$)
3. **Administrative Boundary Mismatch:**
   [`backend_api/server.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/backend_api/server.py#L180-L227) loads the 2021 geoBoundaries file containing only **13 historical districts + Yanam enclave**. The 26 current districts created during the 2022 Andhra Pradesh reorganization are cataloged in the V2 crosswalk, but have not been mounted into the prototype API.
4. **V2 Pipeline Separation:**
   The statewide V2 pipeline (which created the 1,872-tile grid and executed the Kurnool `AP_TILE_R0036_C0019` pilot in `V2.0_STATEWIDE_RESEARCH/geospatial/outputs/pipeline_run/`) operates in a separate research workspace and is not wired into the `backend_api/server.py` endpoint on port 8005.

---

## 2. District-by-District Coverage Audit (All 26 Districts)

The full dataset has been compiled to [`geospatial/outputs/v2_district_detection_coverage.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/v2_district_detection_coverage.csv):

| District Name | Parent Historical District | Tiles | Satellite Imagery Status | Preprocessing | Inference Run | Candidate Pixels | Polygons Count | Displayed in UI | Coverage Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Alluri Sitharama Raju** | Visakhapatnam | 160 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Anakapalli** | Visakhapatnam | 160 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Anantapur** | Anantapur | 256 | `SYNTHETIC_DATA_ONLY` | True | False | 0 | 0 | False | `INFERENCE_NOT_RUN` |
| **Annamayya** | Kadapa(YSR) | 193 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Bapatla** | Guntur | 159 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Chittoor** | Chittoor | 207 | `SYNTHETIC_DATA_ONLY` | True | False | 0 | 0 | False | `INFERENCE_NOT_RUN` |
| **Dr. B.R. Ambedkar Konaseema** | East Godavari | 147 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **East Godavari** | East Godavari | 147 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Eluru** | West Godavari | 106 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Guntur** | Guntur | 159 | `SYNTHETIC_DATA_ONLY` | True | False | 0 | 0 | False | `INFERENCE_NOT_RUN` |
| **Kakinada** | East Godavari | 147 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Krishna** | Krishna | 126 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Kurnool** | Kurnool | 224 | `SYNTHETIC_DATA_ONLY` | True | False | 0 | 0 | False | `INFERENCE_NOT_RUN` |
| **NTR** | Krishna | 126 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Nandyal** | Kurnool | 224 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Palnadu** | Guntur | 159 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Parvathipuram Manyam** | Srikakulam | 91 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Prakasam** | Prakasam | 220 | `SYNTHETIC_DATA_ONLY` | True | False | 0 | 0 | False | `INFERENCE_NOT_RUN` |
| **Sri Potti Sriramulu Nellore** | Nellore | 168 | `SYNTHETIC_DATA_ONLY` | True | True | 880 | 52 | **True** | `SYNTHETIC_DATA_ONLY` |
| **Sri Sathya Sai** | Anantapur | 256 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Srikakulam** | Srikakulam | 91 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Tirupati** | Chittoor | 207 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Visakhapatnam** | Visakhapatnam | 160 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **Vizianagaram** | Vizianagaram | 100 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **West Godavari** | West Godavari | 106 | `NO_SATELLITE_DATA` | False | False | 0 | 0 | False | `NO_SATELLITE_DATA` |
| **YSR** | Kadapa(YSR) | 193 | `SYNTHETIC_DATA_ONLY` | True | True | 3,200 | 102 | **True** | `SYNTHETIC_DATA_ONLY` |

*Note: Yanam (5 tiles) is strictly excluded as a Puducherry Union Territory enclave.*

---

## 3. Pipeline Trace & Breakdown Points

Tracing the pipeline from satellite ingestion to React map rendering:

```
[Satellite Acquisition]
    ├── Only 2 scenes downloaded in V1: S2A_T43PHS (Kadapa) & S2B_T44PLA (Nellore).
    └── Zero satellite imagery acquired for the other 24 districts.
             │
             ▼
[Feature Extraction & Model Inference]
    ├── Fast Training RF model trained on Xinjiang/Central Asia points (40°-42° N).
    ├── Out-of-domain model produced 0 cotton pixels in AP pilot inference.
    └── Fallback: Multi-date NDVI persistence filtering extracted 128 candidate polygons.
             │
             ▼
[Polygon Storage]
    └── Written to candidate_review.gpkg (Kadapa: 76, Nellore: 52).
             │
             ▼
[Backend API Layer (backend_api/server.py)]
    ├── /api/locations loads 2021 14-entity GeoJSON (omitting 26 current districts).
    └── /api/detect filters candidates by selected district name.
             │
             ▼
[React Map Rendering (web_app/src/App.tsx)]
    ├── District selector requests /api/detect?district=<Name>.
    └── If district is anything other than Kadapa or Nellore, API returns 0 features.
    └── Map shows an empty district with no candidate overlays.
```

---

## 4. Model Limitations & Distributional Audit

1. **Training Distribution:**
   As audited in Phase 14, the model in `fast_training/model_output/cotton_spectral_random_forest.joblib` was fitted against candidate coordinates located in Aksu / Alaer, Xinjiang, China (latitudes $40^\circ\text{N}-42^\circ\text{N}$, longitudes $80^\circ\text{E}-82^\circ\text{E}$).
2. **Spectral Mismatch:**
   Applying this Central Asian model to South Indian Kharif crops resulted in $0$ cotton pixels because spectral reflectance profiles of irrigated Xinjiang monoculture cotton differ fundamentally from intercropped rainfed/black-soil Andhra Pradesh cotton.
3. **Threshold Warning:**
   **Do NOT lower the classification threshold.** Lowering the threshold would merely introduce false-positive speckle noise (classifying barren soil, weeds, or water bodies as cotton) without creating valid agricultural detections.

---

## 5. Safest Recommended Implementation Fix

To resolve this issue cleanly without violating scientific integrity or breaking V1 protected baselines:

1. **Unify District Selector (Backend):**
   Update [`backend_api/server.py`](file:///D:/AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\backend_api\server.py) to incorporate the 26-district crosswalk. In `api_locations` and `api_detect`, map each of the 26 current districts to its parent historical geometry so the user can select any of the 26 districts.
2. **Clear UI Zero-State Display (Frontend):**
   In the React web application, when a district with 0 detections is queried, replace the empty map view with an informative banner:
   > *"Status: SATELLITE_DATA_PENDING. No authentic satellite rasters or verified field ground-truth have been ingested for [District Name]. Data acquisition request in progress."*
3. **Mount V2 Pilot Outputs (Optional UI Layer):**
   Mount the V2 Kurnool pilot outputs (`AP_TILE_R0036_C0019`) into the API under an explicit `layer_type: "experimental_test_fixture"` so Kurnool candidate fields can be visualized with clear synthetic provenance labelling.
4. **Preserve Invariants:**
   Keep Phase 1E canonical manifest SHA-256 (`47bce590...`) and the V1 protected baseline (`113/113`) untouched.
