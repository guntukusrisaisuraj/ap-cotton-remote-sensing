# Task 8B — APSAC Alternative WMS/WFS Endpoint Discovery Report

- **Workspace:** [`V2.0_STATEWIDE_RESEARCH/audits/task8b_apsac_alternative_services_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8b_apsac_alternative_services_v1_20261115/)
- **Endpoint Diagnostics CSV:** [`endpoint_diagnostics.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8b_apsac_alternative_services_v1_20261115/endpoint_diagnostics.csv)
- **Layer Inventory CSV:** [`layer_inventory.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8b_apsac_alternative_services_v1_20261115/layer_inventory.csv) (`0` layers)
- **Date:** `2026-11-15`
- **Status:** **`ALL_6_ENDPOINTS_HTTP_404 — VECTOR_AND_WMS_UNAVAILABLE_PUBLICLY`**

---

## 1. Endpoint Diagnostics

| Workspace | Service | Endpoint | HTTP Status | Valid XML? |
| :--- | :---: | :--- | :---: | :---: |
| `Andhra-DistrictBnd` | `WMS` | `https://apsac.ap.gov.in/geoserver/Andhra-DistrictBnd/wms` | **`404`** | `False` |
| `Andhra-DistrictBnd` | `WFS` | `https://apsac.ap.gov.in/geoserver/Andhra-DistrictBnd/wfs` | **`404`** | `False` |
| `Andhra-MandalBnd` | `WMS` | `https://apsac.ap.gov.in/geoserver/Andhra-MandalBnd/wms` | **`404`** | `False` |
| `Andhra-MandalBnd` | `WFS` | `https://apsac.ap.gov.in/geoserver/Andhra-MandalBnd/wfs` | **`404`** | `False` |
| `Andhra-VillageBnd` | `WMS` | `https://apsac.ap.gov.in/geoserver/Andhra-VillageBnd/wms` | **`404`** | `False` |
| `Andhra-VillageBnd` | `WFS` | `https://apsac.ap.gov.in/geoserver/Andhra-VillageBnd/wfs` | **`404`** | `False` |

---

## 2. Validation & Protected Baseline SHA-256

- **Reachability & Vector Download:** None of the 6 APSSDI GeoServer WMS/WFS endpoints are publicly reachable (`HTTP 404`). Consequently, district counts, Polavaram/Markapuram presence, and mandal geometries could not be queried from these endpoints, and no vector geometry was inferred or fabricated.
- **Protected Baseline SHA-256 ([`protected_baseline_sha256_report.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/audits/task8b_apsac_alternative_services_v1_20261115/protected_baseline_sha256_report.json)):** **`113/113` matched (`0` mismatches, `0` missing).**
