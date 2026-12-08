# Andhra Pradesh Cotton Ground-Truth Collection Plan & Protocol (V2.0)

## 1. Executive Summary

A forensic audit of the AP Cotton Detection System V2.0 established that current experimental classification models were trained against candidate points located in Aksu / Alaer, Xinjiang, China (latitudes $40^\circ\text{N}-42^\circ\text{N}$, longitudes $80^\circ\text{E}-82^\circ\text{E}$), exhibiting $0.0\%$ spatial overlap with Andhra Pradesh. Consequently, all existing training records are reclassified as `SYNTHETIC_TEST_FIXTURE_ONLY`.

To transition AP Cotton V2.0 to a scientifically defensible operational platform, this document defines the standardized ground-truth collection protocol, data schema, sampling strategy, and quality assurance framework required across all 26 administrative districts of Andhra Pradesh.

---

## 2. Target Sampling Strategy & Statistical Design

### 2.1 Geographic Scope
- **Target Region:** All 26 administrative districts of Andhra Pradesh (covering Coastal AP, Rayalaseema, and North Coastal AP).
- **Enclave Exclusions:** Yanam (Union Territory of Puducherry) is strictly excluded from AP state totals.
- **Priority Districts (Major Cotton Producers):**
  1. Kurnool
  2. Nandyal
  3. Guntur
  4. Palnadu
  5. Prakasam
  6. Bapatla
  7. Anantapur
  8. Sri Sathya Sai
  9. YSR (Kadapa)

### 2.2 Target Sample Sizes
- **Per-District Minimum:** $\ge 100$ ground-truth points (or field polygons) per crop season.
- **High-Production District Target:** $\ge 300-500$ points per season.
- **Statewide Total Target:** $\ge 5,000$ validated points per season ($2,500$ cotton, $2,500$ non-cotton).
- **Target Seasons:** Kharif 2020 through Kharif 2024 (retrospective CCE records) and Kharif 2025 onwards (prospective digital surveys).

### 2.3 Class Balance Requirement
- Models must not be trained on cotton-only points.
- Balanced ratio required: Cotton : Non-Cotton between **1:1 and 1:3**.
- Non-cotton classes must include major regional Kharif crops:
  - Chilli / Pepper
  - Groundnut (Peanut)
  - Maize / Corn
  - Paddy (Rice)
  - Pulses (Red gram / Pigeonpea, Black gram)
  - Fallow / Barren Land / Built-up

---

## 3. Standardized Ground-Truth Schema

Every survey record must conform to the template schema (`ap_cotton_ground_truth_template.csv` / `ap_cotton_ground_truth_template.geojson`):

| Column Name | Data Type | Requirement | Description / Allowed Values |
| :--- | :--- | :--- | :--- |
| `sample_id` | String | Mandatory | Unique ID: `AP_GT_<DISTRICT>_<YEAR>_<SEQ>` |
| `latitude` | Float (WGS84) | Mandatory | Decimal degrees (e.g. `15.828125`) |
| `longitude` | Float (WGS84) | Mandatory | Decimal degrees (e.g. `78.037109`) |
| `crop_type` | String | Mandatory | `COTTON`, `NON_COTTON_CHILLI`, `NON_COTTON_PADDY`, etc. |
| `verification_status` | String | Mandatory | `VERIFIED_COTTON`, `VERIFIED_NON_COTTON`, `PRELIMINARY_CANDIDATE` |
| `survey_date` | ISO Date | Mandatory | `YYYY-MM-DD` |
| `crop_season` | String | Mandatory | `KHARIF_2020` ... `KHARIF_2025` |
| `district_name` | String | Mandatory | Standardized AP current district name (26 districts) |
| `mandal_name` | String | Recommended | Sub-district revenue unit |
| `village_name` | String | Recommended | Revenue village name |
| `surveyor_name` | String | Mandatory | Field agent ID or Department surveyor |
| `source_organization`| String | Mandatory | e.g. `AP_DEPT_OF_AGRICULTURE`, `DES_CCE`, `ANGRAU` |
| `license_type` | String | Mandatory | e.g. `GOVERNMENT_OPEN_DATA`, `CC_BY_4_0`, `INTERNAL_USE` |
| `evidence_type` | String | Mandatory | `FIELD_SURVEY_GPS`, `CCE_HARVEST`, `DRONE_SURVEY` |
| `confidence` | Float | Mandatory | `1.0` for field-verified, `0.5` for unverified |
| `geometry_wkt` | String (WKT) | Optional | `POINT (lon lat)` or `POLYGON (...)` |

---

## 4. Quality Control & Validation Protocols

### 4.1 Spatial Boundary Validation
- All points must fall strictly inside the authoritative Andhra Pradesh state boundary.
- Any point falling outside or in neighboring states (Telangana, Karnataka, Tamil Nadu, Odisha) is automatically rejected.

### 4.2 Spatial Deduplication & Minimum Spacing
- Points closer than $30\text{ m}$ (within the same Sentinel-2 $3 \times 3$ pixel window) must be deduplicated to avoid over-representation.
- Centroid coordinates of field polygons must be used when points are extracted from cadastral records.

### 4.3 Spatial Block Cross-Validation
- Random train/test splitting is strictly forbidden to eliminate spatial auto-correlation bias.
- Ground truth must be partitioned into spatial blocks of $0.5^\circ \times 0.5^\circ$ ($\approx 55\text{ km} \times 55\text{ km}$).
- Whole blocks are assigned to `TRAIN` (70%), `VAL` (15%), or `TEST` (15%).

---

## 5. Ingestion Workflow & Integration

1. Field surveys submitted as CSV or GeoJSON into `geospatial/ground_truth/incoming/`.
2. `GroundTruthManager.ingest_csv()` or `ingest_geojson()` validates schema and executes AP boundary filtering.
3. Cleaned records are written to `geospatial/ground_truth/verified/` with metadata provenance tag `VERIFIED_GROUND_TRUTH`.
4. Register `geospatial/outputs/ap_cotton_ground_truth_register.csv` and status `ap_cotton_ground_truth_status.json` are updated automatically.
