# Task 13 — Agricultural Field-Boundary Dataset Investigation & Segmentation Model Readiness

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task13_field_boundary_dataset_and_model_readiness_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task13_field_boundary_dataset_and_model_readiness_v1_20261115/)
- **Dataset Matrix:** [`field_boundary_dataset_comparison_matrix.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task13_field_boundary_dataset_and_model_readiness_v1_20261115/field_boundary_dataset_comparison_matrix.csv)
- **Architecture Matrix:** [`segmentation_architecture_comparison.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task13_field_boundary_dataset_and_model_readiness_v1_20261115/segmentation_architecture_comparison.csv)
- **Date:** `2026-11-15`
- **Status:** **`READINESS_ASSESSMENT_COMPLETE — NO MODEL TRAINING PERFORMED`**

---

## 1. Dataset Investigation & Availability
- **Fields of The World (FTW):** `CC-BY-4.0`, 24 countries including an India subset, 10 m Sentinel-2 multi-date imagery, semantic + instance + boundary masks, and pretrained **PRUE** weights. **Suitable for pretraining.**
- **10,000 Crop Field Boundaries across India (`zenodo.org/records/7315090`):** `CC-BY-4.0`, 10,000 polygons delineated over Airbus SPOT (1.5 m) + Sentinel-2. Covers sampled Indian regions, but **Andhra Pradesh coverage is not guaranteed without downloading and intersecting the shapefile against AP**.
- **AI4Boundaries, GloCAB, MT4AFE, FieldSeg:** `CC-BY-4.0`/open, but cover Europe, Americas, or non-AP sites; unsuitable as primary AP training data.
- **Global FTW 2024–2025 Predictions:** Available under `CC-BY-4.0` covering India, but **strictly model-generated predictions** — must be quarantined in an experimental candidate layer and never used as verified ground truth.

## 2. Recommended Segmentation Architectures (RTX 3050 Compatible)
1. **Baseline:** **3-Class Boundary-Aware U-Net** (ResNet34 / EfficientNet-B4 encoder, predicting `interior`, `boundary`, `background` on `256 × 256` patches, `3–5 GB` VRAM).
2. **Alternative (Pretrained):** **FTW PRUE (U-Net + EfficientNet-B5)** or **FracTAL ResUNet** (Tanimoto loss, proven on Indian smallholder fields).

## 3. 10 m Sentinel-2 Suitability & Annotation Protocol
- **10 m Suitability:** Sufficient for medium-to-large AP fields (`>= 0.4 ha` / `>= 40` pixels) and `>= 0.04 ha` (`>= 4` interior pixels) minimum mapping unit, **but** cannot cleanly resolve sub-10 m bunds or `< 0.1 ha` fragmented plots without high-resolution basemap reference during annotation.
- **Required Masks:** Binary field/non-field mask, 1-pixel boundary mask, and instance ID mask rasterized to exact `EPSG:32643` / `EPSG:32644` 10 m grid.

## 4. Pilot Readiness & Blockers
- **Kadapa (`T43PHS`) & Nellore (`T44PKU`) Pilot Stacks:** **NOT READY for supervised segmentation training** because **`0` verified AP agricultural field-boundary polygons** currently exist in the repository.
- **Protected Baseline SHA-256 ([`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task13_field_boundary_dataset_and_model_readiness_v1_20261115/protected_baseline_sha256_report.json)):** **`113/113` matched, `0` mismatches.**
