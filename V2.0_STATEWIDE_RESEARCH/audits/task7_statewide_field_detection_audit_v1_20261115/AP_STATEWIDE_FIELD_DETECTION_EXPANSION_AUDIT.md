# Andhra Pradesh Statewide Field Detection Expansion Audit (Task 7)

- **Audit Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/)
- **Audit Script:** [`run_task7_statewide_audit.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/run_task7_statewide_audit.py)
- **Date:** `2026-11-15`
- **Status:** **`AUDIT_COMPLETE — STOPPED FOR REVIEW BEFORE STATEWIDE EXPORTS, MODEL TRAINING, OR AUTOMATED POLYGON GENERATION`**

---

## 1. Exact List of the Three Currently Implemented Districts (Phase 1)

Machine-readable audit: [`phase1_existing_3_district_audit.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/phase1_existing_3_district_audit.json).

1. **YSR Kadapa:**
   - V1 experimental model output polygons (`13` polygons in [`real_raster_experimental_model_polygons.geojson`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/real_raster_experimental_model_polygons.geojson)).
   - V2 74-band `10 m` multi-temporal Sentinel-2 pilot stack ([`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif), `EPSG:32643`, `128 × 128` pixels, `Float32`, `20 PASS / 0 WARNING / 0 FAIL`).
   - `127` unverified in-state scouting waypoints (`76` inside the `128 × 128` chip).
2. **Sri Potti Sriramulu Nellore:**
   - V1 experimental model output polygons (`36` polygons in [`real_raster_experimental_model_polygons.geojson`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/real_raster_experimental_model_polygons.geojson)).
   - V2 74-band `10 m` multi-temporal Sentinel-2 pilot stack ([`NELLORE_PILOT_T44PKU_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/NELLORE_PILOT_T44PKU_multitemporal_10m_stack.tif), `128 × 128` pixels, `74` bands).
   - `26` unverified in-state scouting waypoints (`13` inside the `128 × 128` chip).
3. **Kurnool:**
   - V2 Phase 1G dry-run workflow ([`execute_phase1g_kurnool_dry_run.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/scripts/execute_phase1g_kurnool_dry_run.py)) — pre-export dry-run only; `0` local GeoTIFFs and `0` field polygons.

### Polygon Layer Classification (Zero Confusion Between Admin, Tile, Field & Model Outputs)
- **Administrative District Boundaries:** `13` historical parent-district polygons (`ap_districts_13_parent.geojson`) + AP state boundary (`ap_state_boundary_26.geojson`).
- **Satellite Tile Footprints:** Statewide Sentinel-2 tile grid (`ap_statewide_tile_grid.geojson`) + `pilot_stack_footprint_bbox` (`1.28 km × 1.28 km` in `kadapa_pilot_field_boundaries_v1.gpkg`).
- **Actual Agricultural Field Boundaries:** **`0` verified agricultural field-boundary polygons** in Andhra Pradesh (`pilot_verified_field_boundaries` is an empty template awaiting real-world digitization).
- **Cotton Classification Results:** **`49` unverified experimental model output polygons** (`36` in Nellore, `13` in YSR Kadapa) in `real_raster_experimental_model_polygons.geojson`.

---

## 2. Current Authoritative 26-District Boundary Inventory (Phase 2)

Machine-readable inventory: [`district_26_administrative_boundary_inventory.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/district_26_administrative_boundary_inventory.csv).

- **Finding:** All `26` current districts of Andhra Pradesh (`AP_D01` through `AP_D26`) are canonically cataloged in metadata (`AP_GROUND_TRUTH_COVERAGE_REPORT.csv`), mapped to their `13` historical parent districts, agro-climatic zones, and `P1`/`P2`/`P3` priorities.
- **Critical Gap:** The repository currently stores only the **13 historical parent-district polygons** (`EPSG:4326`) and **does not yet contain an authoritative 26-district polygon shapefile/GeoJSON** (e.g., from APSAC / Survey of India / Census 2022–2026). Historical parent polygons are **not** subdivided synthetically.

---

## 3. District-Wise Satellite Coverage Report (Phase 3)

Machine-readable report: [`district_26_satellite_coverage_audit.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/district_26_satellite_coverage_audit.csv).

- **74-Band Pipeline Compatibility:** All `26` districts are compatible with the QA-certified 74-band Sentinel-2 L2A pipeline (`W1` Jun–Jul, `W2` Aug–Sep, `W3` Oct–Nov, `W4` Dec–Jan; SCL + optional QA60 cloud masking; `20 PASS / 0 WARNING / 0 FAIL` in Task 3).
- **Local Imagery Availability:** Only **YSR Kadapa** (`T43PHS`) and **SPSR Nellore** (`T44PKU`) have local `128 × 128` (`1.28 km × 1.28 km`) 74-band pilot stacks. All `26` districts require full-district Google Earth Engine exports (currently pending approval).

---

## 4. District-Wise Field Detection Readiness Matrix (Phase 4)

Machine-readable matrix: [`district_26_field_detection_readiness_matrix.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/district_26_field_detection_readiness_matrix.csv).

- **Verified Ground Truth Across All 26 Districts:**
  - Verified agricultural field-boundary polygons: **`0`**
  - Verified cotton ground-truth records: **`0`**
  - Verified non-cotton ground-truth records: **`0`**
  - Field segmentation training readiness: **`NOT_READY`** across all `26` districts
  - Cotton classification training readiness: **`NOT_READY`** across all `26` districts

---

## 5. Missing Data & Technical Dependencies

1. **Authoritative 26-District Administrative Boundary Polygons:** Obtain official 26-district GeoJSON/Shapefile from APSAC / Govt. of AP (to replace 13-parent fallback).
2. **Statewide Google Earth Engine Exports:** Export 74-band `10 m` Sentinel-2 L2A seasonal stacks (`W1`–`W4`) across all `26` districts (prioritizing `P1` districts first).
3. **Verified Ground-Truth Data (`AP_SRC_01`–`AP_SRC_06`):** Execute the Task 6 YSR Kadapa pilot field survey (`AP_FIELD_COLLECTION_FORM.csv` + `kadapa_pilot_field_boundaries_v1.gpkg`) and process official *e-Panta* / DES CCE / ANGRAU requests.

---

## 6. Proposed Statewide Processing Architecture & Reusable District Plan (Phase 5)

Every district executes the exact same decoupled, modular pipeline:

```text
Authoritative District Boundary (EPSG:4326 -> UTM 43N/44N)
  └─> Satellite Tile Selection (intersecting Sentinel-2 MGRS tiles)
        └─> Multi-Temporal Image Processing (W1..W4 Sentinel-2 L2A, SCL + optional QA60)
              └─> 74-Band Feature Generation (10m bands + NDVI/EVI/NDRE/LSWI + temporal metrics)
                    ├─> [Component A] Agricultural Field Boundary Detection (U-Net / Edge-Aware Segmentation)
                    │     └─> Field Polygonization (Vectorization + >= 400 m^2 area & topology QA)
                    └─> [Component B] Cotton Classification (Multi-Temporal Classifier on Field/Pixel Features)
                          └─> Field-Wise Area Estimation (EPSG:6933 equal-area ha)
                                └─> District-Wise Aggregation (26-district summary + DES macro QA)
```

- **Strict Decoupling:** **Component A (Agricultural Field Boundary Segmentation)** and **Component B (Cotton vs. Non-Cotton Classification)** are kept strictly separate so that field boundaries are delineated purely from multi-temporal structural/edge cues and crop labels are assigned per-field using verified ground-truth training data.

---

## 7. Independent QA & Protected Baseline SHA-256 Verification

- **Protected Baseline Verification ([`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/protected_baseline_sha256_report.json)):**
  - Total protected entries: **`113`**
  - Matched files: **`113`**
  - Mismatches: **`0`**
  - Missing files: **`0`**
- **No-Fabrication & Protection Compliance:** Zero synthetic field polygons created, zero V1/V2/Task 4/Task 5/Task 6 outputs modified, zero GEE exports launched, and zero models retrained.
