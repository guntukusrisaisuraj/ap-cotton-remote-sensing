# Task 9 — Official AP GIS Boundary Acquisition & Blocker Report

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task9_official_gis_acquisition_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task9_official_gis_acquisition_v1_20261115/)
- **Source Diagnostics CSV:** [`source_investigation_and_endpoint_diagnostics.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task9_official_gis_acquisition_v1_20261115/source_investigation_and_endpoint_diagnostics.csv)
- **Draft Requests:** [`AP_APSAC_APSDMA_GIS_DATA_REQUEST_DRAFTS.md`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task9_official_gis_acquisition_v1_20261115/AP_APSAC_APSDMA_GIS_DATA_REQUEST_DRAFTS.md)
- **Date:** `2026-11-15`
- **Status:** **`BLOCKED — NO USABLE OFFICIAL 28-DISTRICT VECTOR DATASET PUBLICLY ACQUIRABLE`**

---

## 1. Download Inventory & Administrative Currency Verification

- **Downloaded Vector Files:** **`0`** (No authoritative post-31-Dec-2025 28-district vector dataset is publicly downloadable without institutional access).
- **Geometry Validation:** Skipped (`0` files acquired; zero synthetic boundaries fabricated).
- **Protected Baseline SHA-256 Verification ([`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task9_official_gis_acquisition_v1_20261115/protected_baseline_sha256_report.json)):** **`113/113` matched, `0` mismatches, `0` missing.**

---

## 2. Exact Blocker & Next-Action Report

1. **Blocker:** APSAC's published GeoServer WFS/WMS endpoints (`gatishakti1/wfs`, `Andhra-DistrictBnd`, `Andhra-MandalBnd`, `Andhra-VillageBnd`) all return **`HTTP 404`**, while APSDMA and NIC State GIS (`stategisportal.nic.in`) require departmental/authorized login for bulk vector export.
2. **Next Action:** Review and approve transmission of the draft requests in [`AP_APSAC_APSDMA_GIS_DATA_REQUEST_DRAFTS.md`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task9_official_gis_acquisition_v1_20261115/AP_APSAC_APSDMA_GIS_DATA_REQUEST_DRAFTS.md) to **APSAC** and **APSDMA**.
