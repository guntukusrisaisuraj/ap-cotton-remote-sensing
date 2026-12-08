# AP Cotton V2.0 — Official Data Requirements Specification (Phase 18)

## 1. Scope & Target Scope

This document specifies the exact dataset structure, schema attributes, geographic extents, and quality constraints required for authentic agricultural ground-truth ingestion into the AP Cotton Detection Platform V2.0.

### 1.1 Priority Target Districts
- **Priority 1 (Pilot Focus):** Kurnool & Guntur (representing Rayalaseema black-soil tracts and Krishna-Godavari alluvial tracts).
- **Priority 2 (Expansion Districts):** Nandyal, Palnadu, Prakasam, Anantapur, YSR Kadapa, Bapatla.

### 1.2 Target Crop Seasons & Years
- **Retrospective Kharif:** Kharif 2020, Kharif 2021, Kharif 2022, Kharif 2023, Kharif 2024.
- **Prospective Kharif:** Kharif 2025 onwards.

---

## 2. Requested Data Attributes & Format Specifications

Datasets should ideally be supplied in standard GIS or tabular formats (CSV, XLSX, GeoJSON, Shapefile, or GeoPackage) conforming to the following fields:

| Field Name | Description | Requirement | Acceptable Values / Formats |
| :--- | :--- | :--- | :--- |
| `field_id` | Unique plot or survey number identifier | Mandatory | e.g., `AP_KRN_KLR_001` or Village Survey No. |
| `district_name` | Administrative district | Mandatory | 26 current AP district names (e.g. `Kurnool`, `Guntur`) |
| `mandal_name` | Sub-district administrative unit | Mandatory | e.g. `Kallur`, `Tadikonda` |
| `village_name` | Revenue village | Mandatory | e.g. `Ulchala`, `Kanaparthi` |
| `latitude` | Field centroid or plot coordinate | Mandatory | Decimal degrees, WGS84 ($12.5^\circ\text{N}-19.5^\circ\text{N}$) |
| `longitude` | Field centroid or plot coordinate | Mandatory | Decimal degrees, WGS84 ($76.5^\circ\text{E}-84.5^\circ\text{E}$) |
| `crop_name` | Confirmed crop species | Mandatory | `Cotton`, `Chilli`, `Groundnut`, `Maize`, `Paddy`, `Red gram` |
| `crop_category` | Crop grouping | Mandatory | `Fiber`, `Spices`, `Oilseeds`, `Cereals`, `Pulses`, `Fallow` |
| `crop_season` | Season of observation | Mandatory | `KHARIF_2020` ... `KHARIF_2024` |
| `sowing_date` | Date of crop sowing / transplanting | Recommended | `YYYY-MM-DD` |
| `observation_date` | Date of field inspection / survey | Mandatory | `YYYY-MM-DD` |
| `harvest_date` | Date of first picking or CCE cut | Recommended | `YYYY-MM-DD` |
| `evidence_type` | Nature of supporting evidence | Mandatory | `FIELD_SURVEY_GPS`, `CCE_HARVEST`, `DRONE_SURVEY` |
| `verification_authority`| Certifying agency or officer | Mandatory | e.g. `AP_DEPT_OF_AGRI`, `DES_AP`, `ANGRAU` |
| `field_boundary` | Spatial polygon boundary geometry | Recommended | WKT Polygon or GeoJSON geometry |

---

## 3. Data Protection, Privacy & Sharing Conditions

1. **Farmer Privacy:** Farmer name, phone number, and Aadhaar numbers must be purged or cryptographically salted/hashed before transmission.
2. **Data Custody:** All incoming official datasets are stored in read-only encrypted local storage.
3. **Usage Restriction:** Data is utilized solely for training and evaluating open remote-sensing cotton area estimation models.
