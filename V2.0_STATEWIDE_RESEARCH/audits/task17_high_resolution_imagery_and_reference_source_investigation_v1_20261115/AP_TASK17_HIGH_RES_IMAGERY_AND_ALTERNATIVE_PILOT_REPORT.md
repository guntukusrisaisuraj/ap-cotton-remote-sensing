# Task 17 — High-Resolution Imagery & Local Field-Boundary Source Investigation Report

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task17_high_resolution_imagery_and_reference_source_investigation_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task17_high_resolution_imagery_and_reference_source_investigation_v1_20261115/)
- **Imagery Inventory:** [`imagery_source_inventory.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task17_high_resolution_imagery_and_reference_source_investigation_v1_20261115/imagery_source_inventory.csv)
- **Date:** `2026-11-15`

---

## 1. High-Resolution Imagery & Reference Polygon Findings
- **Downloadable Open High-Res (`<= 3 m`) Imagery for Kadapa `T43PHS` & Nellore `T44PKU`:** Currently **`0`** local `<= 3 m` rasters are downloaded. **Planet Education & Research (`3.0 m` PlanetScope)** and **ISRO Bhuvan/NRSC (`1.0–5.8 m`)** are the primary legal pathways.
- **Usable Reference Polygons Inside Existing `128 × 128` Pilot Chips:** **`0`** (all `549` Zenodo 7315090 AP polygons fall outside the two `128 × 128` chips).

## 2. Manual Digitization Feasibility
- On `10 m` Sentinel-2 alone, medium-to-large fields (`>= 0.4 ha`) can be sketched, but narrow earthen bunds and `< 0.1 ha` plots cannot be reliably delineated without `<= 3 m` reference imagery.

## 3. Alternative Pilot Recommendations
- **Option A (Immediate):** Export `10 m` Sentinel-2 stacks for a subset of the **`109` `10 km × 10 km` AP grid cells** (Task 15) that already contain the **`549` Zenodo 7315090 polygons**, and manually verify them in QGIS.
- **Option B (Existing Pilots):** Apply for **Planet Education & Research (`3.0 m`)** access over Kadapa `T43PHS` and Nellore `T44PKU` to support high-confidence manual digitization.

## 4. Protected Baseline SHA-256 Verification
- **Report:** [`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task17_high_resolution_imagery_and_reference_source_investigation_v1_20261115/protected_baseline_sha256_report.json) — **`113/113` matched, `0` mismatches.**
