# Supporting Material — Project Introduction, GIS Specification, 28-District List & Email Drafts (Task 10)

## 1. One-Page Project Introduction
- **Project Title:** Andhra Pradesh Cotton Detection and Acreage Estimation Using Multi-Temporal Remote Sensing
- **Nature of Work:** Non-commercial academic remote sensing research (no government endorsement implied).
- **Technical Summary:** Uses 10 m Sentinel-2 Level-2A multi-temporal composites across four Kharif windows (`W1` Jun–Jul, `W2` Aug–Sep, `W3` Oct–Nov, `W4` Dec–Jan) to separate Cotton from competing Kharif crops (Chilli, Redgram, Groundnut, Maize, Paddy) and aggregate field-level area estimates to current administrative boundaries.

## 2. GIS Data Requirement Specification
- **Formats:** GeoPackage (`.gpkg`) preferred, or ESRI Shapefile (`.shp`) with `.prj`/`.dbf`/`.cpg`.
- **CRS:** `EPSG:4326` (WGS84) or `EPSG:32643` / `EPSG:32644`.
- **Required Attribute Fields:** `district_code` / `LGD_code`, `district_name`, `mandal_code`, `mandal_name`, `revenue_division`, `state_name`, `effective_date` / `revision_date`.

## 3. List of All 28 Current Districts of Andhra Pradesh (Effective 31-12-2025)
1. Srikakulam (`AP_D01`) | 2. Parvathipuram Manyam (`AP_D02`) | 3. Vizianagaram (`AP_D03`) | 4. Visakhapatnam (`AP_D04`) | 5. Anakapalli (`AP_D05`) | 6. Alluri Sitharama Raju (`AP_D06`) | 7. YSR Kadapa (`AP_D07`) | 8. NTR (`AP_D08`) | 9. Krishna (`AP_D09`) | 10. Prakasam (`AP_D10`) | 11. Guntur (`AP_D11`) | 12. Palnadu (`AP_D12`) | 13. Kurnool (`AP_D13`) | 14. Nandyal (`AP_D14`) | 15. Anantapuramu (`AP_D15`) | 16. Sri Sathya Sai (`AP_D16`) | 17. Sri Potti Sriramulu Nellore (`AP_D17`) | 18. Tirupati (`AP_D18`) | 19. Chittoor (`AP_D19`) | 20. Annamayya (`AP_D20`) | 21. Bapatla (`AP_D21`) | 22. Eluru (`AP_D22`) | 23. West Godavari (`AP_D23`) | 24. East Godavari (`AP_D24`) | 25. Kakinada (`AP_D25`) | 26. Dr. B.R. Ambedkar Konaseema (`AP_D26`) | 27. **Polavaram (`AP_D27`, NEW)** | 28. **Markapuram (`AP_D28`, NEW)**.

## 4. Data-Use & Acknowledgement Statement
All administrative boundary datasets provided will be used exclusively for non-commercial academic research, will not be redistributed to third parties, and will carry full attribution to APSAC / APSDMA / Government of Andhra Pradesh.

## 5. Email Subject Lines & Body Drafts

### Email A (APSAC)
- **Subject:** `Request for Current 28-District & Mandal GIS Boundaries (Post-31 Dec 2025) — Academic Remote Sensing Research`
- **Body:** `Dear Sir/Madam, Please find attached our formal academic data request (Ref: APCOTTON/V2/GIS-REQ/2026/10A) for the current 28-district and mandal GIS boundary layers (GeoPackage/Shapefile) reflecting the 31 December 2025 restructuring. Thank you for your time and consideration. Regards, [PI Name, Institution, Contact].`

### Email B (APSDMA)
- **Subject:** `Request for Current 28-District & Mandal GIS Layers / Custodian Referral — Academic Remote Sensing Research`
- **Body:** `Dear Sir/Madam, Please find attached our formal academic data request (Ref: APCOTTON/V2/GIS-REQ/2026/10B) for the current 28-district and mandal GIS boundary layers effective 31 December 2025, or referral to the designated data custodian. Regards, [PI Name, Institution, Contact].`
