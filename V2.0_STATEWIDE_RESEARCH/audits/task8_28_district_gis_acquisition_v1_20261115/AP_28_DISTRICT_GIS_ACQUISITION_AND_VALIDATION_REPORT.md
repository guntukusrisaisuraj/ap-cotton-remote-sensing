# Task 8 — Andhra Pradesh Authoritative 28-District GIS Boundary Acquisition & Validation Report

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task8_28_district_gis_acquisition_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8_28_district_gis_acquisition_v1_20261115/)
- **Source Comparison CSV:** [`gis_source_comparison.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8_28_district_gis_acquisition_v1_20261115/gis_source_comparison.csv)
- **Reference Task 7B Reconciliation:** [`task7b_complete_mandal_reconciliation_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task7b_complete_mandal_reconciliation_v1_20261115/)
- **Date:** `2026-11-15`
- **Status:** **`ACQUISITION_HALTED_PENDING_AUTHORITATIVE_WFS_OR_PORTAL_DOWNLOAD — ZERO BOUNDARIES FABRICATED`**

---

## 1. GIS Source Discovery & Validation (Phases 1 & 2)

Five authoritative government GIS sources were investigated for current **28-district** and **mandal** polygons reflecting the **31 December 2025** restructuring (G.O.Ms.No.517–532):

1. **Andhra Pradesh Space Applications Centre (APSAC) — PM Gati Shakti / APSSDI GeoServer:**
   - **Endpoints:** `https://apsac.ap.gov.in/geoserver/gatishakti1/wfs?service=WFS` (State, District, Mandal, Village layers) and `https://apsac.ap.gov.in/geoserver/Andhra-DistrictBnd/wms?service=WMS`.
   - **Status:** Primary authoritative Govt. of AP vector source; requires live network WFS `GetCapabilities` / `GetFeature` query (or QGIS WFS export) to verify post-31-Dec-2025 28-district schema and download.
2. **Andhra Pradesh State Disaster Management Authority (APSDMA):**
   - **Portal:** `https://apsdma.ap.gov.in/` — bulk vector download requires departmental request.
3. **AP State GIS Portal (BharatMaps / NIC):**
   - **Portal:** `https://stategisportal.nic.in/` — requires authorized login for bulk shapefile export.
4. **Survey of India (SoI) Online Maps Portal:**
   - **Portal:** `https://onlinemaps.surveyofindia.gov.in/` — requires user registration and often lags recent state-level district bifurcations.
5. **Open Government Data (`data.gov.in`):**
   - Existing public uploads reflect legacy 13- or 26-district structures and are **rejected** as outdated.

---

## 2. Data Acquisition & Spatial Validation Status (Phases 3 & 4)

In strict compliance with Task 8 rules (*"If no suitable dataset is publicly available, document the exact access requirements and stop. Do not fabricate missing boundaries."*):
- **No synthetic 28-district or mandal polygons were fabricated.**
- **Exact Access Requirements to Complete Acquisition:**
  1. Connect to `https://apsac.ap.gov.in/geoserver/gatishakti1/wfs?service=WFS` via QGIS (**Layer -> Add WFS Layer**) or an authorized network session, verify `28` district features (including **Polavaram** and **Markapuram**), and export the original `EPSG:4326` GeoPackage/Shapefile.
  2. Record SHA-256 checksums of the downloaded files, reproject an analysis copy to `EPSG:6933`, and run topology/overlap/gap/mandal-consistency validation against Task 7B's `final_mandal_to_28_district_mapping.csv`.

---

## 3. Pilot Geographic Validation (Phase 5) & Protected Baseline QA

- **Kadapa Pilot (`T43PHS`):** Unmodified; remains inside YSR Kadapa.
- **Nellore Pilot (`T44PKU`):** Unmodified; remains inside SPSR Nellore.
- **49 Experimental Polygons & Scouting Waypoints:** Unmodified; scouting waypoints remain explicitly `UNVERIFIED`.
- **Protected Baseline SHA-256 Verification ([`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8_28_district_gis_acquisition_v1_20261115/protected_baseline_sha256_report.json)):** **`113/113` matched, `0` mismatches, `0` missing.**
