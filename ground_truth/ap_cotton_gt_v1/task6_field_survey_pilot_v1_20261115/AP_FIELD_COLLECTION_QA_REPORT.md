# AP Field Collection & Spatial Split Quality Assurance Report (Task 6)

- **Workspace:** [`ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/)
- **Validation Engine:** [`task6_pilot_and_qc_engine.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/task6_pilot_and_qc_engine.py)
- **Phase 1 Split Audit Report JSON:** [`spatial_split_audit/phase1_connected_components_and_split_audit.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/spatial_split_audit/phase1_connected_components_and_split_audit.json)
- **Phase 6 10-Case QC Report JSON:** [`quality_reports/task6_10_case_qc_stress_test_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/quality_reports/task6_10_case_qc_stress_test_report.json)
- **Synthetic QC Fixture File (Isolated):** [`qc_test_fixtures/SYNTHETIC_QC_TEST_FIXTURE_10_CASES_DO_NOT_USE_FOR_TRAINING.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/qc_test_fixtures/SYNTHETIC_QC_TEST_FIXTURE_10_CASES_DO_NOT_USE_FOR_TRAINING.csv)
- **Date:** `2026-11-15`

---

## 1. Executive QA Summary

| QA Verification Module | Checks Executed | Result | Details |
| :--- | :---: | :---: | :--- |
| **Phase 1: Connected-Component & Spatial Split Audit** | `6` invariants | **PASS (`6/6`)** | Refined `10 km` equal-area block + `field_id` + `1 km` buffer forms `12` balanced components (`max_share = 8.33% <= 35%`), `8/8` crop classes in `TRAIN`/`VAL`/`TEST`, `0` leakage, `min_inter_split_distance = 11,404.68 m >= 1,000 m`. |
| **Phase 1: 8-Source Inventory Reconciliation (`AP_SRC_01`..`AP_SRC_08`)** | `8` sources | **PASS (`8/8`)** | All 8 sources documented with explicit public vs. restricted status and `0` fabricated verified records. |
| **Phase 5: QGIS Pilot Project & GeoPackage Readiness** | `4` layers + `.qgs` | **PASS (`5/5`)** | `kadapa_pilot_field_boundaries_v1.gpkg` and `kadapa_pilot_annotation_project_v1.qgs` aligned to `KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif` (`EPSG:32643`). |
| **Phase 6: 10-Case Field Collection QC Stress Test** | `10` failure cases + `1` control | **PASS (`10/10` caught)** | Every mandatory failure mode (`Cases 1–10`) deterministically intercepted and rejected before entering the verified dataset. |
| **Protected Baseline File Integrity (`verify_protected.py`)** | `113` SHA-256 hashes | **PASS (`113/113`)** | Zero modifications to V1, V2 pilot stacks, Task 4 deliverables (`18` files), or Task 5 deliverables (`13` files). |

---

## 2. Phase 6 Quality Control Stress Test — All 10 Failure Cases Verified

To test the complete field-to-GeoPackage-to-rasterization validation pipeline without contaminating production directories, clearly labeled synthetic test fixtures were isolated inside [`qc_test_fixtures/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/qc_test_fixtures/). Every synthetic row carries `survey_campaign_id = SYNTHETIC_QC_TEST_FIXTURE_ONLY` and is strictly excluded from all training/validation/test registries.

Full machine-readable output: [`quality_reports/task6_10_case_qc_stress_test_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/quality_reports/task6_10_case_qc_stress_test_report.json).

| Case # | Failure Mode Tested | Synthetic Fixture Sample ID / Input | Injected Defect | Expected QC Flag | Observed QC Flags | Caught & Blocked? |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: |
| **Control** | Valid Reference Record | `SYNTH_QC_CTRL_VALID_000001` | None (valid YSR Kadapa coordinate, `2.4 m` GPS accuracy, `35 m` from bund, all 5 photos, valid `900 m^2` polygon in `EPSG:32643`, zero PII) | `PASS` | `[]` (`qa_status = PASS`) | **PASS (Accepted)** |
| **Case 1** | **Invalid Coordinates** | `SYNTH_QC_CASE01_BAD_COORD` | `latitude = 95.123456` (`> 90°`), `longitude = 195.654321` (`> 180°`), `gps_horizontal_accuracy_m = 14.5 m` (`> 5 m`) | `FAIL_CASE_01_INVALID_COORDINATES` | `FAIL_CASE_01_INVALID_COORDINATES`, `FAIL_CASE_01_POOR_GPS_ACCURACY` | **YES (`PASS`)** |
| **Case 2** | **Duplicate Records** | `SYNTH_QC_CTRL_VALID_000001` (2nd row) | Duplicate `sample_id` AND identical `(latitude, longitude)` within `< 5 m` for same crop year | `FAIL_CASE_02_DUPLICATE_SAMPLE_ID` / `COORDINATE` | `FAIL_CASE_02_DUPLICATE_SAMPLE_ID`, `FAIL_CASE_02_DUPLICATE_COORDINATE` | **YES (`PASS`)** |
| **Case 3** | **Missing Photographs** | `SYNTH_QC_CASE03_MISSING_PHOTOS` | `photo_east_filename = ""`, `photo_west_filename = ""`, `photo_canopy_closeup_filename = ""` on a record claiming `VERIFIED` | `FAIL_CASE_03_MISSING_PHOTOGRAPHS` | `FAIL_CASE_03_MISSING_PHOTOGRAPHS` | **YES (`PASS`)** |
| **Case 4** | **Unknown Crop Labels** | `SYNTH_QC_CASE04_UNKNOWN_CROP` | `crop_label = "DragonFruit_Unknown"`, `crop_code = 99` (outside schema `{0..8}`) | `FAIL_CASE_04_UNKNOWN_CROP_LABEL` | `FAIL_CASE_04_UNKNOWN_CROP_LABEL`, `FAIL_CASE_04_INVALID_CROP_CODE` | **YES (`PASS`)** |
| **Case 5** | **Invalid Polygons** | `SYNTH_QC_CASE05_INVALID_POLYGON` | Self-intersecting bow-tie polygon (`POLYGON((0 0, 10 10, 10 0, 0 10, 0 0))`) AND sub-minimum area polygon (`100 m^2 < 400 m^2`) | `FAIL_CASE_05_INVALID_POLYGON_GEOMETRY` | `FAIL_CASE_05_INVALID_POLYGON_GEOMETRY`, `FAIL_CASE_05_POLYGON_TOO_SMALL_LT_400M2` | **YES (`PASS`)** |
| **Case 6** | **Wrong CRS** | `SYNTH_QC_CASE06_WRONG_CRS` | `crs_epsg = "EPSG:3857"` (Web Mercator instead of `EPSG:4326` for field points or `EPSG:32643` for Kadapa polygons) | `FAIL_CASE_06_WRONG_CRS` | `FAIL_CASE_06_WRONG_CRS`, `FAIL_CASE_06_POLYGON_CRS_MISMATCH` | **YES (`PASS`)** |
| **Case 7** | **Samples Outside Andhra Pradesh** | `SYNTH_QC_CASE07_OUTSIDE_AP` | Coordinate `(21.145800, 79.088200)` located in Nagpur, Maharashtra (outside the official 26-district AP boundary polygon) | `FAIL_CASE_07_OUTSIDE_ANDHRA_PRADESH` | `FAIL_CASE_07_OUTSIDE_ANDHRA_PRADESH` | **YES (`PASS`)** |
| **Case 8** | **Incorrect Observation Dates** | `SYNTH_QC_CASE08_BAD_DATE` | `observation_date = "2025-04-15"` (mid-summer April outside the Kharif `Jun 01 – Feb 15` window for `crop_year = 2025`) | `FAIL_CASE_08_INCORRECT_OBSERVATION_DATE` | `FAIL_CASE_08_INCORRECT_OBSERVATION_DATE_OUTSIDE_KHARIF_WINDOW` | **YES (`PASS`)** |
| **Case 9** | **Unverified Records Entering Verified Dataset** | `SYNTH_QC_CASE09_UNVERIFIED_INFILTRATION` | Record with `source_id = AP_SRC_08`, `crop_code = 0` (`Unverified_Candidate`), `confidence_score = 0.35`, and `verification_method = SPECTRAL_CANDIDATE_ONLY` attempting to enter the verified registry | `FAIL_CASE_09_UNVERIFIED_ENTERING_VERIFIED_DATASET` | `FAIL_CASE_09_UNVERIFIED_CROP_CODE_0_IN_VERIFIED`, `FAIL_CASE_09_UNVERIFIED_SOURCE_AP_SRC_08_IN_VERIFIED`, `FAIL_CASE_09_LOW_CONFIDENCE_LT_080`, `FAIL_CASE_09_SPECTRAL_CANDIDATE_MARKED_VERIFIED` | **YES (`PASS`)** |
| **Case 10** | **Misaligned Field-Boundary Masks** | `SYNTHETIC_QC_CASE10_MISALIGNED_MASK_DO_NOT_USE.tif` | Raster mask with wrong resolution (`20 m` instead of `10 m`), shifted origin (`600005.0, 1599995.0` instead of `600000.0, 1600000.0`), wrong shape (`64 × 64` instead of `128 × 128`), and wrong CRS (`EPSG:32644` instead of `EPSG:32643`) | `FAIL_CASE_10_MISALIGNED_FIELD_BOUNDARY_MASK` | `FAIL_CASE_10_MASK_CRS_MISMATCH`, `FAIL_CASE_10_MASK_SHAPE_MISMATCH`, `FAIL_CASE_10_MASK_AFFINE_TRANSFORM_MISALIGNED` | **YES (`PASS`)** |

---

## 3. Current Verified vs. Unverified Ground-Truth Inventory Accounting

In strict compliance with project data-integrity rules, all counts below reflect the **actual verified and unverified records** currently stored in the workspace:

| Dataset Category | Record Count | Supervised ML Status | Storage Location |
| :--- | :---: | :--- | :--- |
| **Verified AP Cotton & Non-Cotton Ground-Truth Records (`Classes 1–8`)** | **`0`** | **Awaiting real-world field collection (`AP_SRC_05` + `AP_SRC_06`) or official data release (`AP_SRC_01`–`AP_SRC_04`)** | `kadapa_pilot_field_boundaries_v1.gpkg` (`0` rows in verified layers) & `AP_FIELD_COLLECTION_FORM.csv` (`0` rows) |
| **In-State Unverified Spectral Scouting Candidates (`Class 0`) — YSR Kadapa (`T43PHS`)** | **`127`** (`76` in pilot chip + `51` across tile) | **QUARANTINED FROM SUPERVISED ML (`EXCLUDED_UNVERIFIED_CLASS_0`)** — used strictly as field navigation waypoints | `kadapa_pilot_field_boundaries_v1.gpkg` (`pilot_unverified_scouting_waypoints_76`) & `in_state_unverified_candidates_tier_b.geojson` |
| **In-State Unverified Spectral Scouting Candidates (`Class 0`) — SPSR Nellore (`T44PKU`)** | **`26`** (`13` in pilot chip + `13` across tile) | **QUARANTINED FROM SUPERVISED ML (`EXCLUDED_UNVERIFIED_CLASS_0`)** | `in_state_unverified_candidates_tier_b.geojson` |
| **Historical Out-of-State / Synthetic Legacy V1 Records (`AP_SRC_07`)** | **`3,572`** (`2,983` legacy CSV + `589` synthetic polygons) | **PERMANENTLY QUARANTINED (`QUARANTINED_DO_NOT_USE_FOR_AP_TRAINING`)** | `quarantine_non_ap_or_synthetic_tier_c.csv` |
| **Task 6 Isolated Synthetic QC Test Fixtures (`Cases 1–10` + `1` Control)** | **`12` CSV rows + `1` misaligned `.tif`** | **ISOLATED IN `qc_test_fixtures/` (`SYNTHETIC_QC_TEST_FIXTURE_ONLY`) — NEVER USED FOR TRAINING** | `qc_test_fixtures/SYNTHETIC_QC_TEST_FIXTURE_10_CASES_DO_NOT_USE_FOR_TRAINING.csv` |
