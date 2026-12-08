# Task 14 — Field-Boundary Dataset Acquisition & Andhra Pradesh Coverage Report

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task14_dataset_acquisition_ap_coverage_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task14_dataset_acquisition_ap_coverage_v1_20261115/)
- **Coverage JSON:** [`zenodo_7315090_ap_coverage_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task14_dataset_acquisition_ap_coverage_v1_20261115/zenodo_7315090_ap_coverage_report.json)
- **Date:** `2026-11-15`

---

## 1. Separated Dataset Directories Created
- `V2.0_STATEWIDE_RESEARCH/datasets/external_pretraining/` (Zenodo 7315090 `india_10k_fields.shp` stored here)
- `V2.0_STATEWIDE_RESEARCH/datasets/ap_reference_candidates/`
- `V2.0_STATEWIDE_RESEARCH/datasets/experimental_model_predictions/`
- `V2.0_STATEWIDE_RESEARCH/datasets/dataset_metadata/`

## 2. Zenodo 7315090 ("10,000 Crop Field Boundaries across India", `CC-BY-4.0`)
- **Downloaded Files:** `india_10k_fields.shp` (`15.0 MB`), `.dbf`, `.shx`, `.prj`, `.cpg`, `.fix` (SHA-256 recorded in `zenodo_7315090_ap_coverage_report.json`).
- **Total Polygons:** **`10,013`** (`10,013` valid geometries, `100%` valid).
- **Polygons Intersecting Andhra Pradesh:** **`549`** polygons fall inside the Andhra Pradesh state boundary.

## 3. FTW India Samples & Global 2024–2025 Predictions
- **FTW India Benchmark (`CC-BY-4.0`):** Suitable for pretraining `3-class` boundary-aware U-Net / PRUE models on 10 m Sentinel-2.
- **FTW Global 2024–2025 Predictions (`CC-BY-4.0`):** Available for India/AP as experimental candidate polygons only; must never be mixed with verified field-boundary ground truth.
- **Genuine AP Annotation Necessity:** **YES** — local 10 m-aligned annotations in YSR Kadapa (`T43PHS`) and SPSR Nellore (`T44PKU`) remain necessary for independent validation and local fine-tuning.

## 4. Protected Baseline SHA-256 Verification
- **Report:** [`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task14_dataset_acquisition_ap_coverage_v1_20261115/protected_baseline_sha256_report.json) — **`113/113` matched, `0` mismatches.**
