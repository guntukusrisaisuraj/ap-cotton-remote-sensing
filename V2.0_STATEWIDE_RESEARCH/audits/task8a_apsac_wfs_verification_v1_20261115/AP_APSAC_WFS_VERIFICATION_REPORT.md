# Task 8A — APSAC/APSSDI Live WFS Connectivity & 28-District Layer Verification Report

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task8a_apsac_wfs_verification_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8a_apsac_wfs_verification_v1_20261115/)
- **Connectivity JSON:** [`wfs_connectivity_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8a_apsac_wfs_verification_v1_20261115/wfs_connectivity_report.json)
- **FeatureType Inventory CSV:** [`published_feature_type_inventory.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8a_apsac_wfs_verification_v1_20261115/published_feature_type_inventory.csv) (`0` layers — blocked by HTTP 404)
- **Date:** `2026-11-15`
- **Status:** **`ENDPOINT_HTTP_404 — SAMPLE ACQUISITION SKIPPED`**

---

## 1. Phase 1 — Live Connectivity Diagnostics (`https://apsac.ap.gov.in/geoserver/gatishakti1/wfs`)

| Diagnostic Check | Result | Details |
| :--- | :--- | :--- |
| **DNS Resolution (`apsac.ap.gov.in`)** | **PASS (`SUCCESS`)** | Hostname resolves to public IPv4 address(es). |
| **HTTPS / TLS Handshake (Port 443)** | **PASS (`SUCCESS`)** | Valid TLS handshake completed. |
| **WFS `1.0.0` `GetCapabilities`** | **FAIL (`HTTP 404`)** | `HTTP Error 404` — endpoint/workspace `/geoserver/gatishakti1/wfs` not found on server. |
| **WFS `1.1.0` `GetCapabilities`** | **FAIL (`HTTP 404`)** | `HTTP Error 404` — endpoint/workspace `/geoserver/gatishakti1/wfs` not found on server. |
| **WFS `2.0.0` `GetCapabilities`** | **FAIL (`HTTP 404`)** | `HTTP Error 404` — endpoint/workspace `/geoserver/gatishakti1/wfs` not found on server. |

---

## 2. Phases 2–4 — FeatureType Discovery, District Verification & Sample Acquisition

Because `GetCapabilities` returned **HTTP 404** for all three WFS versions (`1.0.0`, `1.1.0`, `2.0.0`):
- **Published FeatureTypes:** `0` extracted (`published_feature_type_inventory.csv` is empty).
- **Polavaram & Markapuram Verification / Sample Acquisition:** **Blocked** — cannot query or download sample features from a `404` endpoint.

---

## 3. Required Access & Remediation Procedure

1. **Formal Request to APSAC (Andhra Pradesh Space Applications Centre, Vijayawada):**
   - Request the current active **OGC WFS endpoint URL** or direct **28-district + mandal GeoPackage/Shapefile** reflecting the **31 December 2025** restructuring (G.O.Ms.No.517–532).
2. **Alternative Official Channels:**
   - **APSDMA (`https://apsdma.ap.gov.in/`)** or **AP State GIS Portal (`https://stategisportal.nic.in/`)** via authorized institutional login.

---

## 4. Protected Baseline SHA-256 Verification

- **Report:** [`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8a_apsac_wfs_verification_v1_20261115/protected_baseline_sha256_report.json)
- **Result:** **`113/113` protected files matched (`0` mismatches, `0` missing).** Tasks 7, 7A, 7B, and 8 outputs remain untouched.
