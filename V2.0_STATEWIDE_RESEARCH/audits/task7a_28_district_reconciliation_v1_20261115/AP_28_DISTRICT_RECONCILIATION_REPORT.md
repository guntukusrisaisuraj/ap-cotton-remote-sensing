# Andhra Pradesh Current 28-District Administrative Boundary Reconciliation (Task 7A)

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/)
- **Reconciliation Script:** [`run_task7a_28_district_reconciliation.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/run_task7a_28_district_reconciliation.py)
- **Preserved Task 7 Audit:** [`V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7_statewide_field_detection_audit_v1_20261115/)
- **Date:** `2026-11-15`
- **Status:** **`RECONCILIATION_COMPLETE — STOPPED FOR REVIEW`**

---

## 1. Official Notification Review (Phase 1)

1. **G.O.Ms.No.517, Revenue (Lands-IV), dated 30-12-2025 — Polavaram District (`AP_D27`):**
   - **Effective Date:** `31-12-2025`
   - **Headquarters:** Rampachodavaram
   - **Jurisdiction:** Carved out of **Alluri Sitharama Raju** district, comprising **12 mandals** across **2 revenue divisions**:
     - *Rampachodavaram Division (8 mandals):* Rampachodavaram, Devipatnam, Y. Ramavaram, Gurtedu, Addateegala, Gangavaram, Maredumilli, Rajavommangi.
     - *Chinturu Division (4 mandals):* Chinturu, Kunavaram, Vararamachandrapuram, Yetapaka.
2. **G.O.Ms.No.524, Revenue (Lands-IV), dated 30-12-2025 — Markapuram District (`AP_D28`):**
   - **Effective Date:** `31-12-2025`
   - **Headquarters:** Markapuram
   - **Jurisdiction:** Carved out of **Prakasam** district under the Andhra Pradesh Districts (Formation) Act, 1974, incorporating western upland mandals from the erstwhile Markapuram and Kanigiri revenue divisions (including Markapuram, Yerragondapalem, Giddaluru, and Kanigiri).

---

## 2. Administrative Boundary Source Comparison & Geometry Validation (Phases 2 & 4)

| Boundary Source | Districts Represented | Post-31-Dec-2025 Current? | Availability in Repo | Geometry Validation Status |
| :--- | :---: | :---: | :--- | :--- |
| **Local `ap_districts_13_parent.geojson`** | `13` (pre-2022) | **NO** | Present (`EPSG:4326`) | Validated as `13` historical parent polygons only; **not** subdivided synthetically. |
| **Local `ap_state_boundary_26.geojson`** | `1` (state outer) | State outer boundary valid | Present (`EPSG:4326`) | Valid state outer polygon. |
| **APSAC WFS/WMS / APSDMA GIS / Survey of India** | `28` (target) | **External Authoritative Source** | **Not yet downloaded into repo** | `0` authoritative 28-district polygons in repo; must be ingested before district-level vector clipping for Polavaram, Markapuram, ASR, and Prakasam. |

---

## 3. Current 28-District Inventory, Mandal Mapping & Readiness Matrix (Phases 3 & 5)

- **28-District Inventory:** [`district_28_inventory.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/district_28_inventory.csv) (`28` rows: `AP_D01`–`AP_D26` + `AP_D27` Polavaram + `AP_D28` Markapuram).
- **Mandal-to-28-District Mapping:** [`mandal_to_28_district_mapping.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/mandal_to_28_district_mapping.csv) (`16` key restructured mandals documented).
- **Corrected 28-District Readiness Matrix:** [`district_28_field_detection_readiness_matrix.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/district_28_field_detection_readiness_matrix.csv) — preserves all satellite & field findings (`0` verified field polygons, `0` verified cotton GT, `0` verified non-cotton GT across all `28` districts; `NOT_READY` for supervised training).

---

## 4. Independent QA & Protected Baseline SHA-256 Report

- **Protected Baseline Verification ([`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/protected_baseline_sha256_report.json)):** **`113/113` matched, `0` mismatches, `0` missing.**
- **Original Task 7 Audit:** Preserved unchanged.
