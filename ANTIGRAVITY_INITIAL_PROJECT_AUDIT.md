# ANTIGRAVITY INITIAL PROJECT AUDIT — AP COTTON FIELD DETECTION SYSTEM
**Date:** 2026-11-06  
**Auditor:** Senior AI/ML & Remote Sensing Engineer (Antigravity)  
**Project Root:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`  
**Current Version:** V1.0 Demonstration Prototype

---

## 1. Executive Summary

A comprehensive, non-destructive, local technical inspection of the Andhra Pradesh Cotton Field Detection System has been completed. The project is an operational prototype integrating multi-source Sentinel-2 satellite imagery, vegetation indices, connected-component spatial screening, GIS district boundaries, Candidate Review V1, Ground-Truth V2, and a precomputed Random Forest inference baseline.

All unit and smoke test suites were executed locally:
- **`prototype_v1/tests`:** 14 passed, 0 failed (29.5s)
- **`phase3_research/tests`:** 52 passed, 0 failed (3.1s)
- **Total:** 66 tests passing, 100% pass rate.

No files or protected hashes were altered during this audit.

---

## 2. Project Architecture & Folder Structure

```
ap_cotton_master_system/
├── dashboard/
│   └── app.py                             # Master demonstration Streamlit application (11 tabs, 334 lines)
├── prototype_v1/                          # V1 Prototype demonstration core
│   ├── build_candidates.py                # Candidate GeoPackage/DB -> CSV & validation summary builder
│   ├── map_helpers.py                     # PyDeck interaction selection handlers
│   ├── raster_regions.py                  # Connected-component extraction & polygonizer
│   ├── backups/                           # Baseline pre-V1 dashboard backup
│   ├── outputs/                           # PROTOTYPE_V1_CANDIDATES.csv (386 rows), point validation JSON
│   ├── reports/                           # Audit, completion, diagnostic, limitations, integrity reports
│   └── tests/                             # Unit tests: test_candidates.py, test_dashboard_smoke.py, test_raster_regions.py
├── phase3_research/                       # AP-specific research & model experimentation pipeline
│   ├── area_estimation.py                 # Design-based stratified area estimation
│   ├── build_training_dataset.py          # Zonal feature extractor for verified references
│   ├── cog_window_decoder.py              # Pure-Python tiled TIFF decoder for COG windows
│   ├── evaluate_models.py                 # Independent model evaluation engine
│   ├── model_experiments.py               # Spatial-holdout cross-validation framework
│   ├── readiness_audit.py                 # Automated data readiness auditor
│   ├── validate_references.py             # Reference vector schema validator
│   ├── phase4_acquisition.py              # Metered COG range transport (HTTPS, byte accounting)
│   ├── phase4_audit.py                    # Read-only acquisition artifact inventory
│   ├── phase4_quality.py                  # Quality assurance primitives
│   ├── phase4_scene_processing.py         # SCL masking, 7 spectral indices, masked RF inference
│   ├── phase4_stac_discovery.py           # Earth Search STAC metadata discovery
│   ├── config/feature_schema.json         # Feature definitions and masking rules
│   ├── outputs/                           # Data readiness report & Phase 4 acquisition audit
│   └── tests/                             # 6 test files covering acquisition, decoding, CLI, and masking
├── outputs/                               # pilot_processing_summary.json, pilot_coverage.png
├── build_demo_assets.py                   # Rebuilds pilot summary & coverage quicklook
└── *.md                                   # Historical reports and status trackers
```

### External Local References:
- `fast_training/`: Preserved Central Asian model (`cotton_spectral_random_forest.joblib`), 14-district geoBoundaries (`andhra_pradesh_districts_geoboundaries_2021.geojson`), AP state boundary GeoJSON, and virtual environment `fast_training/.venv`.
- `experimental_sentinel2_detection/`: Pilot imagery windows (`pilot_windows/S2A_T43PHS...`), precomputed indices, temporal stacks (`same_footprint_v4_20261104`), `candidate_review_v1`, and `ground_truth_v2_20261104`.

---

## 3. Main Dashboard Architecture

The entry point is `dashboard/app.py` launched on port **8531**. It organizes the system into 11 tabs:

1. **Pilot Imagery:** Scene selector (June 2024 vs. October 2024), True-Colour (B4/B3/B2) and False-Colour Vegetation (B8/B4/B3) composites, native-grid SCL quality mask visualization (classes 4/5/6 green, shadow purple, cloud red), and band audit metrics.
2. **Indices & Temporal:** 7 computed spectral indices (NDVI, EVI, SAVI, Gao NDWI, McFeeters NDWI, NDRE, NDBI) with min/max/mean stats, comparison charts, and temporal features (mean, trend, n_valid).
3. **RF Inference:** Precomputed Random Forest predictions, metadata inspector (300 trees, features B2/B3/B4/B8), classification raster, and uncalibrated probability surface.
4. **Candidates / Review:** Candidate priority ranking, detailed attribute viewer, and interactive V1 review persistence form linked to SQLite.
5. **Ground Truth V2:** Verified AP reference metrics, candidate matches, and explicit scientific block notices.
6. **District GIS:** Preserved 2021 14-district geoBoundaries metadata, geometry status, and GeoJSON export.
7. **Exports:** Central download repository for CSV candidate inventories, V1 review tables, candidate GeoPackages, and GT V2 inventories.
8. **AP Research Readiness:** Summary of Phase 3 prerequisites (model blocked until reference data available) and Phase 4 STAC/byte-accounting status.
9. **Prototype Overview:** System scope, data lineage, and scientific caveats.
10. **Candidate Map:** Interactive PyDeck map featuring AP state and district boundaries, 128 in-state candidate points (scatterplot), 26 connected spectral candidate regions (GeoJSON polygons), area and connectivity filters, and extent switching (Pilot detail vs. Statewide context).
11. **Candidate Data:** Searchable tabular candidate registry with district filter and filtered CSV download.

---

## 4. Python Environment Diagnosis

- **Issue Discovered:** The virtual environment configuration file at `fast_training/.venv/pyvenv.cfg` points to `C:\Users\User\AppData\Local\Python\pythoncore-3.12-64\python.exe`, which is an obsolete path resulting in `No Python at '...'` when executing `.\.venv\Scripts\python.exe`.
- **Active System Environment:** A fully compatible 64-bit Python 3.12 installation is active at:
  `C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe` (Python 3.12.14).
- **Package Verification:** Coupling this Python interpreter with `fast_training\.venv\Lib\site-packages` successfully imports all required libraries: `streamlit`, `rasterio`, `pydeck`, `numpy`, `pandas`, `scipy`, `joblib`, and `PIL`.
- **Test Execution:** All 66 tests executed cleanly using this verified environment configuration.

---

## 5. Subsystem Workflows & Scientific Facts

### A. Satellite Imagery Pipeline
- Pilot imagery consists of two 64×64 windows:
  1. `S2A_T43PHS_20240616T051417_L2A` (June 16, 2024): 4,096 valid pixels, clear observation.
  2. `S2A_T44QMD_20241004T052234_L2A` (October 04, 2024): 0 valid pixels after SCL masking (fully clouded/nodata).
- Scene composites (True/False colour) enforce strict resolution checks (20m native bands B2, B3, B4, B8) without silent resampling.
- SCL quality masking retains classes [4, 5, 6] (vegetation, bare soil, water) and excludes clouds [8, 9, 10], cirrus, and shadow [3].

### B. Spectral Indices & Screening Pipeline
- Precomputed pilot indices: NDVI, EVI, SAVI, Gao NDWI, McFeeters NDWI, NDRE, NDBI.
- Relative spectral screening applied an 80th-percentile within-pilot cutoff on `spectral_temporal_score.tif`, yielding 819 selected pixels out of 4,096.
- 8-neighbor connectivity extracts **26 connected components** with approximate total pixel area of 32.76 ha (at 20m grid, ~0.04 ha/pixel).
- **Mandatory Scientific Integrity:** These 26 regions are preliminary relative spectral screening candidates; they are NOT confirmed cotton fields, verified parcel boundaries, or true agricultural acreage.

### C. Machine Learning Inference
- The preserved model is a 300-tree Random Forest trained on Central Asian spectral data (`fast_training/model_output/cotton_spectral_random_forest.joblib`).
- Feature contract: strictly 4 bands `[B2, B3, B4, B8]`.
- Pilot evaluation across 4,096 pixels produced **zero class-1 cotton pixels** and 4,096 class-0 pixels at the standard 0.5 probability threshold.
- Maximum pilot probability was ~0.299. The dashboard honestly reports 0 RF cotton regions rather than artificially lowering thresholds.

### D. GIS & Spatial Geometries
- **Candidate Points:** Total 386 unique candidate IDs in `PROTOTYPE_V1_CANDIDATES.csv`.
- **128 points** are geographically inside the 2021 Andhra Pradesh boundary and mapped.
- **258 points** are outside the AP boundary and explicitly flagged `outside_state_excluded_from_AP_map` (never mapped as AP detections).
- **Spatial Separation:** The 128 candidate points and the 26 pilot raster regions are geographically distinct (none of the 128 centroids falls inside the 64×64 pilot footprint). The map correctly handles this separation with extent switching.
- **District Geometry:** Currently backed by 14 AP district polygons from 2021 geoBoundaries (26-district boundary unavailable and tracked as an open blocker).

---

## 6. Identified Bugs, Anomalies & Friction Points

1. **Virtual Environment Interpreter Link:** `fast_training\.venv\pyvenv.cfg` has an outdated system Python path. The dashboard launcher should specify the working Python interpreter or fix `pyvenv.cfg`.
2. **Pandas Deprecation Warning:** Streamlit's built-in chart utility triggers a warning (`inplace keyword in reset_index is deprecated`) during index comparison rendering.
3. **October Pilot Scene Inactive:** The October scene window has zero valid pixels, which can confuse users if not accompanied by a clear explanatory alert.
4. **Hardcoded Scene ID in Raster Helper:** In `prototype_v1/raster_regions.py`, metadata fields for `source_scene` and `acquisition_date` contain hardcoded defaults.
5. **No Ground Truth References:** `Ground-Truth V2` database contains 0 verified AP reference fields, which correctly blocks supervised AP training and accuracy metrics.

---

## 7. Recommended Next Steps for Demonstration Readiness

1. **Launcher Script / Command Standardization:** Provide a one-click PowerShell launch command pointing to the verified Python executable with `PYTHONPATH` properly configured.
2. **Dashboard UI Refinement:** Enhance visual hierarchy with clear explanatory cards, callouts explaining why RF has 0 cotton pixels and why candidate regions are unverified spectral screens.
3. **Demonstration Guide:** Prepare a guided 5-minute walkthrough sequence specifically tailored for a college project guide.
4. **Preserve All Facts:** Ensure all 386 candidates (128 in / 258 out), 26 spectral regions, zero RF pixels, and zero AP references remain strictly preserved.

