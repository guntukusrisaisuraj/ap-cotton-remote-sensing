# Andhra Pradesh Cotton V2.0 — Real-World Data Source Register (Phase 17)

## 1. Executive Summary

This register audits and catalogues authoritative external sources of ground-truth agricultural observations, crop survey statistics, and satellite remote-sensing datasets for the state of Andhra Pradesh.

In strict compliance with Phase 17 scientific and governance rules:
- **Zero data fabrication:** An organization is listed as an identified legitimate candidate source. It is never marked as having supplied verified ground-truth data until actual signed records are received, validated, and ingested.
- **Verification suitability:** Every prospective data source is evaluated against the 3-tier evidence hierarchy (Tier 1 GPS survey with photos, Tier 2 CCE harvest yields, Tier 3 drone orthomosaics).

---

## 2. Identified Andhra Pradesh Agricultural Ground-Truth Sources

### Source 1: Andhra Pradesh Department of Agriculture (Rythu Bharosa Kendras / e-Panta)
- **Organization:** Department of Agriculture, Government of Andhra Pradesh.
- **Data System:** *e-Panta* (Digital Crop Booking System) integrated with Rythu Bharosa Kendras (RBKs) at the village level.
- **Data Type:** Digital field-level crop booking with cadastral survey numbers, village revenue records, farmer details, crop name (cotton, chilli, groundnut, etc.), sowing dates, and mobile GPS capture.
- **Geographic Coverage:** Statewide (All 26 current districts, ~10,000+ villages).
- **Temporal Coverage:** Kharif and Rabi seasons annually (2019–present).
- **Access Method:** Official data-sharing requisition via Commissioner of Agriculture / e-Governance cell. Public portal: `https://epanta.ap.gov.in/` (Restricted field-level authentication).
- **Field Coordinates Availability:** Point GPS captured during village agricultural assistant (VAA) field visits; village survey numbers mapped to cadastral maps.
- **Permission Requirements:** Formal Memorandum of Understanding (MoU) or Inter-Departmental Data Access Agreement.
- **Data-Sharing Restrictions:** Contains sensitive Farmer Identity (Aadhaar/Phone) requiring anonymization and hashing before ingestion.
- **Verification Suitability:** **Tier 1 & Tier 2 candidate**. High spatial coverage, requires field spot-checking to resolve self-reported crop changes.
- **Actual Status in Workspace:** `PROSPECTIVE_IDENTIFIED` (Zero field records ingested to date).

### Source 2: Directorate of Economics and Statistics (DES), AP — Crop Cutting Experiments (CCE)
- **Organization:** Directorate of Economics and Statistics (DES), Government of Andhra Pradesh.
- **Data System:** General Crop Estimation Survey (GCES) / Pradhan Mantri Fasal Bima Yojana (PMFBY) CCE Portal.
- **Data Type:** Physical harvest crop cutting experiments with measured plot cuts ($5\text{ m} \times 5\text{ m}$), green/dry weight yields, village survey numbers, and GPS coordinates of plot corners.
- **Geographic Coverage:** Stratified random sampling across all cotton-growing mandals in Kurnool, Nandyal, Guntur, Palnadu, Prakasam, Anantapur, and YSR Kadapa.
- **Temporal Coverage:** Kharif seasons annually (harvest window: November–January).
- **Access Method:** Official request to DES AP, Vijayawada. Portal: `https://des.ap.gov.in/` and national CCE Agri app.
- **Field Coordinates Availability:** GPS coordinates captured at the experiment plot corner via mobile app.
- **Permission Requirements:** Government research authorization / Statistical data release approval.
- **Data-Sharing Restrictions:** Aggregated published freely; plot-level raw logs restricted to research collaborations.
- **Verification Suitability:** **Tier 2 Gold Standard**. Highest reliability for ground-truth yield and confirmed crop presence.
- **Actual Status in Workspace:** `PROSPECTIVE_IDENTIFIED` (Zero field records ingested to date).

### Source 3: Acharya N.G. Ranga Agricultural University (ANGRAU)
- **Organization:** ANGRAU, Regional Agricultural Research Stations (RARS) at Nandyal, Lam (Guntur), and Tirupati.
- **Data System:** University AICRP (All India Coordinated Research Project) on Cotton and Krishi Vigyan Kendras (KVKs).
- **Data Type:** Agronomic trial plots, frontline demonstrations (FLD), farmer-participatory trial coordinates, pest surveillance logs, phenological stage monitoring.
- **Geographic Coverage:** Concentrated in major cotton tracts (Lam Farm Guntur, RARS Nandyal, Kurnool KVK).
- **Temporal Coverage:** Multi-year experimental records (2018–present).
- **Access Method:** Academic collaboration agreement / Director of Research clearance. Portal: `https://angrau.ac.in/`.
- **Field Coordinates Availability:** Exact research farm GPS bounds and georeferenced demonstration farmer fields.
- **Permission Requirements:** Research Data Agreement.
- **Data-Sharing Restrictions:** Institutional research use only.
- **Verification Suitability:** **Tier 1 High Precision**. Rigorous botanical identification of cotton varieties (Bt hybrids, Desi cotton).
- **Actual Status in Workspace:** `PROSPECTIVE_IDENTIFIED` (Zero field records ingested to date).

### Source 4: ICAR - Central Institute for Cotton Research (CICR)
- **Organization:** Indian Council of Agricultural Research — CICR, Nagpur / Regional Station Coimbatore.
- **Data System:** National Cotton Pest Surveillance and Advisory System.
- **Data Type:** Weekly field scouting observations of cotton fields across Kurnool, Guntur, and Prakasam.
- **Geographic Coverage:** Key cotton clusters in Andhra Pradesh.
- **Temporal Coverage:** Weekly Kharif monitoring (July to January).
- **Access Method:** ICAR data sharing protocol / Open access pest bulletins. Portal: `https://cicr.icar.gov.in/`.
- **Field Coordinates Availability:** Village-level clusters; select field coordinates.
- **Permission Requirements:** Formal request to Director, ICAR-CICR.
- **Verification Suitability:** **Tier 1 Agronomist Verified**. Excellent for phenological stage validation.
- **Actual Status in Workspace:** `PROSPECTIVE_IDENTIFIED` (Zero field records ingested to date).

---

## 3. Remote Sensing Satellite Data Sources

### Source 5: Copernicus European Space Agency (ESA) Sentinel-2 MSI
- **Product:** Sentinel-2 Level-2A Bottom-Of-Atmosphere (BOA) Surface Reflectance.
- **Access Method:** Copernicus Data Space Ecosystem (CDSE) / Google Earth Engine `COPERNICUS/S2_SR_HARMONIZED`.
- **License:** Open Access (Copernicus Sentinel data terms).
- **Spatial / Temporal Resolution:** $10\text{ m}$ / $20\text{ m}$, 5-day revisit.
- **Verification Suitability:** Primary optical sensor for AP Cotton V2.0.

### Source 6: Copernicus ESA Sentinel-1 C-SAR
- **Product:** Sentinel-1 Level-1 Ground Range Detected (GRD), IW Mode, VV+VH.
- **Access Method:** CDSE / Google Earth Engine `COPERNICUS/S1_GRD`.
- **License:** Open Access.
- **Spatial / Temporal Resolution:** $10\text{ m}$, 12-day revisit.
- **Verification Suitability:** Primary synthetic aperture radar sensor for monsoon vegetation penetration and roughness.

---

## 4. Current Workspace Data Holding Summary

| Source Name | Category | Real Records Received | Verified Samples In Workspace | Status |
| :--- | :--- | :--- | :--- | :--- |
| **AP Dept of Agriculture (e-Panta)** | Field Registry | 0 | 0 | `PROSPECTIVE_IDENTIFIED` |
| **AP DES (Crop Cutting Experiments)**| Official Harvest | 0 | 0 | `PROSPECTIVE_IDENTIFIED` |
| **ANGRAU Research / KVKs** | Agronomic Trials | 0 | 0 | `PROSPECTIVE_IDENTIFIED` |
| **ICAR-CICR Surveillance** | Pest / Phenology | 0 | 0 | `PROSPECTIVE_IDENTIFIED` |
| **Copernicus Sentinel-2 MSI** | Optical BOA | 0 live scenes | 0 live scenes | `SPECIFIED_AWAITING_AUTH` |
| **Copernicus Sentinel-1 C-SAR** | Radar Backscatter| 0 live scenes | 0 live scenes | `SPECIFIED_AWAITING_AUTH` |

*Conclusion:* The data source ecosystem is documented with explicit access conditions. In strict adherence to scientific integrity, **no fake records have been fabricated**; data collection remains officially `IN_PROGRESS`.
