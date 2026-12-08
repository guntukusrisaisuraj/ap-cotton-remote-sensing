# AP Cotton Detection System V2.0 — Phase 15: Real-Data Readiness & Ground-Truth Acquisition Report

## 1. Executive Summary

| Metric / Dimension | Phase 14 Forensic Status | Phase 15 Real-Data Readiness State | Status |
| :--- | :--- | :--- | :--- |
| **System Provenance Mode** | Synthetic Only (`IS_SYNTHETIC=TRUE`) | Strict Multi-tier Separation Enforced | **ENFORCED** |
| **Ground-Truth Dataset** | Xinjiang Fixtures (0.0% AP overlap) | Standardized AP Ground-Truth Schema & Registry | **TEMPLATES_READY** |
| **Verified AP Field Records** | 0 verified samples | 0 verified samples (Register tracks 26 districts) | **GROUND_TRUTH_REQUIRED** |
| **Satellite Imagery** | Synthetic GeoTIFFs (100x100) | EE Specifications & 18-Product Preview Formatted | **READY_FOR_AUTH** |
| **Export Approvals** | 0 approved / 0 submitted | 0 approved / 0 submitted (Checklist intact) | **PRESERVED** |
| **Phase 1E Manifest Hash** | `47bce590...` | `47bce590...` Verified Canonical | **PASS** |
| **V1 Protected Baseline** | 113 / 113 Matched | 113 / 113 Matched | **PASS** |
| **Overall Phase 15 Status** | — | **`GROUND_TRUTH_REQUIRED`** | **BLOCKED_SAFELY** |

Following the Phase 14 Forensic Pilot Audit, Phase 15 establishes the architectural, geospatial, and data integrity safeguards required to transition AP Cotton V2.0 from an offline synthetic algorithm testbed to a genuine Andhra Pradesh cotton detection system.

The system prevents synthetic fixtures from ever being misrepresented as real satellite observations or verified ground truth. Furthermore, the newly implemented [RealDataPilotPipeline](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/pipeline/real_data_pilot_pipeline.py) halts gracefully if executed without genuine satellite observations and authenticated Andhra Pradesh ground-truth records.

---

## 2. Strict Real vs. Synthetic Data Separation

A dedicated provenance governance module has been implemented at [processing/provenance.py](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/provenance.py).

### 2.1 Provenance Taxonomy
The system enforces five mutually exclusive provenance tags:
1. `REAL_SATELLITE_OBSERVATION`: Authenticated, calibrated satellite imagery from official sensors (Sentinel-2 L2A BOA reflectance, Sentinel-1 GRD).
2. `SYNTHETIC_TEST_FIXTURE`: Artificially simulated optical and SAR rasters designed solely for unit tests, geometry edge cases, and CI workflows.
3. `VERIFIED_GROUND_TRUTH`: Field-inspected, GPS-tagged agricultural observations located strictly within the state of Andhra Pradesh.
4. `EXPERIMENTAL_MODEL_OUTPUT`: Pixel probabilities, binary classification masks, and vector field polygons produced by ML models.
5. `UNKNOWN_PROVENANCE`: Legacy or third-party datasets lacking verifiable chain-of-custody metadata.

### 2.2 Strict Real-Data Compliance Gate
In strict real-data mode:
$$\text{Input Raster Provenance} \equiv \text{REAL\_SATELLITE\_OBSERVATION}$$
$$\text{Ground Truth Provenance} \equiv \text{VERIFIED\_GROUND\_TRUTH}$$
Any encounter with `SYNTHETIC_TEST_FIXTURE` or `UNKNOWN_PROVENANCE` raises a fatal `ValueError` or triggers a graceful pipeline shutdown, preventing accidental synthetic contamination of production analytics.

---

## 3. Andhra Pradesh Cotton Ground-Truth Acquisition

### 3.1 Field Survey Schema & Ingestion
Standardized collection templates have been placed in:
- CSV Template: [geospatial/templates/ap_cotton_ground_truth_template.csv](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/templates/ap_cotton_ground_truth_template.csv)
- GeoJSON Template: [geospatial/templates/ap_cotton_ground_truth_template.geojson](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/templates/ap_cotton_ground_truth_template.geojson)

The schema enforces mandatory fields: `sample_id`, `latitude`, `longitude`, `crop_type`, `verification_status`, `survey_date`, `crop_season`, `district_name`, `source_organization`, `license_type`, and `evidence_type`.

### 3.2 Statewide Ground-Truth Register
The register [geospatial/outputs/ap_cotton_ground_truth_register.csv](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/ap_cotton_ground_truth_register.csv) tracks ground-truth readiness across all 26 current Andhra Pradesh districts for Kharif seasons 2020 through 2024:
- Total District-Season Rows: **130 records** ($26\text{ districts} \times 5\text{ seasons}$).
- Current Status: All 26 districts are categorized as `PENDING_FIELD_SURVEY` with $0$ verified AP cotton or non-cotton samples.
- The 2,983 Xinjiang samples remain classified as `SYNTHETIC_TEST_FIXTURE_ONLY` with $0.0\%$ spatial overlap.
- Comprehensive collection guidelines are published in [docs/AP_COTTON_GROUND_TRUTH_COLLECTION_PLAN.md](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/AP_COTTON_GROUND_TRUTH_COLLECTION_PLAN.md).

---

## 4. Real Satellite Acquisition Preview & Safety Gates

The satellite acquisition preview is recorded in [geospatial/outputs/real_satellite_acquisition_preview.json](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/real_satellite_acquisition_preview.json):
- **Earth Engine Status:** `AUTHENTICATION_REQUIRED`. No unauthenticated calls or credential leaks occur in offline execution.
- **Sentinel-2 Collections:** `COPERNICUS/S2_SR_HARMONIZED` with SCL scene classification cloud masking and single $0.0001$ reflectance scaling.
- **Sentinel-1 Collections:** `COPERNICUS/S1_GRD` (VV/VH dual-pol, IW mode) calibrated to backscatter dB.
- **Export Safety Checklist:** Exactly 18 products eligible, 2 Prakasam products marked `REVIEW_REQUIRED`, 0 user approvals granted, 0 Earth Engine tasks submitted.

---

## 5. Scientific Validation Framework

To guarantee scientifically defensible cotton identification before operational statewide deployment:
1. **Spatial Cross-Validation:** $0.5^\circ \times 0.5^\circ$ ($\approx 55\text{ km} \times 55\text{ km}$) block partitioning into 70% Train, 15% Validation, and 15% Test. Random pixel/point splits are prohibited.
2. **Evaluation Metrics:** Mandatory computation of Precision, Recall, F1-Score, ROC-AUC, PR-AUC, Confusion Matrix, and Matthews Correlation Coefficient (MCC).
3. **Class Imbalance Control:** Balanced sampling ratio of Cotton to Non-Cotton between $1:1$ and $1:3$, explicitly sampling competing Kharif crops (chilli, groundnut, maize, paddy, pulses).
4. **District-Level Performance Thresholds:** Models must attain $\text{F1} \ge 0.80$ per major producing district before acceptance.

---

## 6. Verification and Status

- **Phase 1E Manifest SHA-256:** `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576` (Unmodified).
- **V1 Protected Baseline:** 113 / 113 files matched (100% integrity).
- **Final Phase 15 Classification:** **`GROUND_TRUTH_REQUIRED`**.
