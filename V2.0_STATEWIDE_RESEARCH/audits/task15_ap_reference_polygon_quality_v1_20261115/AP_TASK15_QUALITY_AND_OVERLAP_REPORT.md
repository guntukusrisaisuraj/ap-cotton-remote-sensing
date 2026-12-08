# Task 15 — AP 549 Reference Polygon Quality & Pilot Overlap Report

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task15_ap_reference_polygon_quality_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task15_ap_reference_polygon_quality_v1_20261115/)
- **Quality JSON:** [`ap_549_polygon_quality_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task15_ap_reference_polygon_quality_v1_20261115/ap_549_polygon_quality_report.json)
- **Manual Review Queue:** [`manual_review_queue.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task15_ap_reference_polygon_quality_v1_20261115/manual_review_queue.csv) (`549` candidates)
- **Date:** `2026-11-15`

---

## 1. Summary of Findings
- **AP Polygons Passing Geometry Checks:** **`549 / 549`** (`100%` valid).
- **Geographic Distribution:** Dispersed across **`109`** `10 km × 10 km` equal-area grid cells (`EPSG:6933`) in Andhra Pradesh.
- **Pilot Stack Overlap:** **`0`** polygons overlap `KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif` and **`0`** polygons overlap `NELLORE_PILOT_T44PKU_multitemporal_10m_stack.tif`.
- **Temporal Compatibility:** `POTENTIALLY_COMPATIBLE_REQUIRES_MANUAL_QGIS_CHECK` (Airbus SPOT 1.5 m pre-2022 archive vs. 2024–2025 Sentinel-2).
- **Local Annotation Readiness:** Because `0` of the `549` polygons fall inside the existing Kadapa and Nellore `128 × 128` pilot chips, **genuine local field-boundary annotations in QGIS (`kadapa_pilot_annotation_project_v1.qgs`) are still required** for pilot model development, while the `549` AP polygons can be reviewed in QGIS (`manual_review_queue.csv`) for future statewide/grid-cell validation once GEE exports are approved.
- **Protected Baseline SHA-256 ([`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task15_ap_reference_polygon_quality_v1_20261115/protected_baseline_sha256_report.json)):** **`113/113` matched, `0` mismatches.**
