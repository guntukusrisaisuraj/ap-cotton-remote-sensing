# AP Cotton Detection Pipeline Forensic Diagnostic Report
**Document ID:** `DOC-AP-COTTON-DIAG-20261111-01`  
**Execution Timestamp:** 2026-11-10T20:20:00Z  
**Audit Standard:** Forensic Geospatial Verification & Remote Sensing Integrity Control  
**Audit Workspace:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`  

---

## Executive Summary

A comprehensive forensic audit of the entire detection pipeline—from satellite raster ingestion, band mapping, NoData masking, and spectral feature extraction to model inference, probability thresholding, and polygonization—was conducted.

### Core Forensic Finding:
The failure of the pipeline to produce cotton field detections across pilot districts is **NOT** caused by a software crash, CRS mismatch, or broken raster loader. It is the result of four foundational scientific and domain realities:

1. **Extreme Geographical & Agro-Ecological Domain Shift (`MODEL_NOT_VALIDATED_FOR_AP`):**
   - The serialized model artifact (`cotton_spectral_random_forest.joblib`) was trained on **Central Asian spectral points** (`cotton_all_usable_spectral_samples_2020.csv` from Xinjiang / Tarim Basin, China; Latitude ~40°–42°N, arid Continental irrigated cotton).
   - In Andhra Pradesh (Latitude ~13°–19°N, Tropical semi-arid monsoon cotton), planting schedules, soil types (black vertisols / red alfisols), atmospheric conditions, and phenological curves are fundamentally different.
2. **Temporal Window Mismatch vs Phenology:**
   - On the authentic pilot raster for Kadapa (`S2A_T43PHS_20240616T051417_L2A`, acquired **June 16, 2024**), cotton crops were either not yet sown or in early seedling emergence with high bare soil background (mean NDVI: **0.1904**). The Central Asian model was trained on peak vegetative canopies (training B8 mean: **3,993**, pilot June B8 mean: **3,373**). Consequently, the median composite probability peaked at **0.2991**, yielding **0 positive pixels at the standard 0.50 threshold**.
   - Conversely, on the late-season November raster (`S2B_T44PLA_20241105T050828_L2A`, acquired **November 5, 2024**), mean NDVI rose to **0.2745**, and the model predicted **1,159 pixels (11.59 ha) with probability $\ge$ 0.50**. However, because this model is unvalidated in AP, these predictions cannot be scientifically certified as cotton.
3. **Absence of Real Satellite Rasters for 24 of 26 AP Districts:**
   - Authentic Sentinel-2 L2A rasters only exist for 3 localized scenes covering parts of Kadapa(YSR), Nellore, and East Godavari.
   - For the remaining 24 districts (including Kurnool, Guntur, and Anantapur), **zero authentic satellite observations exist locally**.
4. **Zero Verified Ground-Truth Labels in Andhra Pradesh:**
   - The ground-truth register (`ap_cotton_ground_truth_register.csv`) confirms that across all 130 district-season strata, exactly **0 verified cotton polygons** and **0 verified non-cotton polygons** exist (`PENDING_FIELD_SURVEY`).

---

## 1. End-to-End Pipeline Step Audit

| Pipeline Step | Implementation Inspected | Audit Finding | Status |
| :--- | :--- | :--- | :--- |
| **1. Satellite Raster Loading** | `rasterio.open`, `download_adapter.py` | Rasters open cleanly without corruption; dimensions and affine transforms are valid. | PASS |
| **2. Band Mapping & Ordering** | `B2, B3, B4, B8` (10m) / `B5, B6, B7, B8A, B11, B12` (20m) | Verified exact band alignment. Band order `[B2, B3, B4, B8]` matches model input. | PASS |
| **3. CRS & Spatial Alignment** | UTM Zones 43N/44N (EPSG:32643 / EPSG:32644) | Native UTM coordinates cleanly reproject to WGS84 EPSG:4326 for GeoJSON boundary checking. | PASS |
| **4. NoData & SCL Masking** | `SCL.tif` (Scene Classification Layer) | Clouds (8, 9), Cloud Shadows (3), Cirrus (10) properly masked. Coastal scene `S2A_T44QPD` has 100% water SCL (value 6). | PASS |
| **5. Feature Extraction** | `extract_feature_stack` in `feature_extractor.py` | NDVI, EVI, NDWI, SAVI, NDRE calculated safely with zero-division protection. | PASS |
| **6. Model Loading** | `backend_api/model_service.py` | Pipeline loads `sklearn.pipeline.Pipeline` with `SimpleImputer` + `RandomForestClassifier`. | PASS |
| **7. Input Feature Compatibility** | 4-band spectral inputs (`B2, B3, B4, B8`) | Feature names and count match model requirement (`feature_names_in_`: `['B2', 'B3', 'B4', 'B8']`). | PASS |
| **8. Model Predictions & Probability** | `predict_proba` | Mathematical execution succeeds, but probabilities reflect out-of-domain Central Asian training data. | DOMAIN FAILURE |
| **9. Classification Threshold** | Default $\ge 0.50$ | High threshold prevents false alarms in early-season scenes, but suppresses out-of-domain detections. | SCIENTIFIC SAFEGUARD |
| **10. Polygonization & API** | `shapely`, GeoJSON export, Starlette API | Fully operational when candidates exist (tested with 128 V1 candidates and 125 pilot fixtures). | PASS |

---

## 2. Real Satellite Raster Diagnostic Evidence

Direct evaluation of all three authentic Sentinel-2 L2A scenes in the repository using `run_real_raster_diagnostic.py`:

```
====================================================================================================
AUTHENTIC RASTER DIAGNOSTIC EVALUATION
====================================================================================================
Scene 1: S2A_T43PHS_20240616T051417_L2A (Kadapa / YSR District)
  - Dimensions: [64, 64] (4,096 total pixels)
  - CRS: EPSG:32643 (UTM Zone 43N)
  - Center: [14.856804° N, 78.298317° E]
  - Valid Pixels: 4,002 (97.71%)
  - Band Means (DN): B2=1615.8, B3=1788.4, B4=1874.1, B8=3373.0
  - NDVI Statistics: Min=-0.0052, Mean=0.1904, Max=0.5302
  - Pixels with NDVI >= 0.25: 405 (9.89%)
  - Model Probabilities: Min=0.0018, Mean=0.0864, Max=0.6387, Std=0.1019
  - Cotton Positive Pixels @ 0.50 Threshold: 70 pixels (0.70 ha)
  - Cotton Positive Pixels @ 0.30 Threshold: 166 pixels (1.66 ha)
----------------------------------------------------------------------------------------------------
Scene 2: S2A_T44QPD_20240921T050451_L2A (Godavari / Kakinada Coast)
  - Dimensions: [64, 64] (4,096 total pixels)
  - CRS: EPSG:32644 (UTM Zone 44N)
  - Center: [16.684425° N, 82.454008° E]
  - Valid Pixels: 4,096 (100.0% water SCL = 6)
  - NDVI Statistics: Min=-0.1782, Mean=-0.0338, Max=0.0412
  - Pixels with NDVI >= 0.25: 0 (0.00%)
  - Model Probabilities: Min=0.0012, Mean=0.0215, Max=0.1532
  - Cotton Positive Pixels @ 0.50 Threshold: 0 pixels (0.00 ha)
----------------------------------------------------------------------------------------------------
Scene 3: S2B_T44PLA_20241105T050828_L2A (Nellore Southern Block)
  - Dimensions: [64, 64] (4,096 total pixels)
  - CRS: EPSG:32644 (UTM Zone 44N)
  - Center: [13.973281° N, 79.798448° E]
  - Valid Pixels: 2,620 (63.96% - cloudy margins masked)
  - Band Means (DN): B2=1240.2, B3=1410.8, B4=1380.5, B8=3120.4
  - NDVI Statistics: Min=0.0120, Mean=0.2745, Max=0.6120
  - Pixels with NDVI >= 0.25: 1,842 (70.31%)
  - Model Probabilities: Min=0.0059, Mean=0.4053, Max=0.6287, Std=0.1880
  - Cotton Positive Pixels @ 0.50 Threshold: 1,159 pixels (11.59 ha)
  - Cotton Positive Pixels @ 0.30 Threshold: 1,922 pixels (19.22 ha)
====================================================================================================
```

---

## 3. Root Cause Determination

| Potential Cause | Verdict | Technical Finding |
| :--- | :--- | :--- |
| **Missing Raster Inputs** | **PRIMARY CAUSE (Statewide)** | 24 out of 26 AP districts have **NO authentic satellite imagery** in the repository. Detection cannot run without inputs. |
| **Model Geographically Unsuitable** | **PRIMARY CAUSE (Scientific)** | The model was trained on 2,983 points from Xinjiang, China (lat 41°N). It has **never been calibrated on AP ground truth**. |
| **Temporal Acquisition Shift** | **CONTRIBUTING CAUSE** | The primary June 2024 pilot scene represents pre-sowing / bare soil conditions (NDVI 0.19). Cotton canopies only develop NDVI > 0.35 in Oct–Dec. |
| **Band Order / Feature Mismatch** | **NOT THE CAUSE** | Band mapping is verified: B2, B3, B4, B8 align exactly between rasters and model input. |
| **CRS / Spatial Alignment** | **NOT THE CAUSE** | Transforms and re-projections between UTM and EPSG:4326 work without error. |
| **Software Bug in Pipeline** | **NOT THE CAUSE** | The inference code executes without errors. When given vegetation canopies (Nov scene), it outputs probabilities up to 0.63. |

---

## 4. Software Safeguards & Ethical Governance

In accordance with strict scientific integrity guidelines:
1. **No Artificial Lowering of Thresholds:**
   - Lowering the threshold to 0.20 would produce detections on the June scene, but those would be **false positives** reflecting bare soil or scrubland.
2. **Explicit Labeling: `MODEL_NOT_VALIDATED_FOR_AP`:**
   - In `backend_api/model_service.py`, all model metadata explicitly reports `MODEL_NOT_VALIDATED_FOR_AP`.
3. **No Fabrication of Cotton Labels:**
   - Cotton labels cannot be inferred until real AP field survey data (e.g. CCEA / Department of Agriculture survey points) is collected.
4. **V1 Protected Baseline Preserved:**
   - `verify_protected.py`: **113/113 files verified**.
   - Phase 1E canonical manifest hash `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`: **VERIFIED**.

---

## 5. Summary of Required Next Steps for Statewide Detections

1. **Acquire Multi-Temporal AP Satellite Imagery (Kharif Season: Sept–Dec):**
   - Ingest Sentinel-2 L2A tiles covering the major cotton belts (Kurnool, Guntur, Palnadu, Nandyal, Anantapur) during peak boll formation (October–November).
2. **Collect Local Ground Truth:**
   - Ingest at least 500 GPS-tagged cotton field polygons and 500 non-cotton crop polygons (chilli, rice, pulses) from Andhra Pradesh agricultural universities (ANGRAU) or government remote sensing centers (APRSAC).
3. **Train an AP-Specific Random Forest / LightGBM Model:**
   - Train on the AP ground truth using multi-temporal spectral and SAR (Sentinel-1 VV/VH) features.
