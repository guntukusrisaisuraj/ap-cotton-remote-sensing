# Andhra Pradesh Cotton Ground-Truth Data Schema (`ap_cotton_gt_v1`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Schema Version:** `1.0.0` (`ap_cotton_gt_v1`)  
**Machine-Readable Definition:** `ground_truth/ap_cotton_gt_v1/metadata/gt_v1_schema_definition.json`  
**Enforcement Engine:** `ground_truth/ap_cotton_gt_v1/validate_and_prepare_gt_v1.py`

---

## 1. Canonical Crop-Label Classification Schema (9 Classes)

Every ground-truth sample in `ap_cotton_gt_v1` must use one of the **9 canonical crop classes** below. No ad-hoc strings, abbreviations, or unverified binary assumptions are permitted.

| Class Code (`int32`) | Canonical `crop_class` String | Binary Target Mapping (For Verified Training Only) | Target Storage Directory | Governance & Agronomic Definition |
| :---: | :--- | :--- | :--- | :--- |
| **`1`** | **`Cotton`** | `1` (Positive: Cotton) | `verified_cotton/` | Verified cultivated cotton (*Gossypium hirsutum* / *G. arboreum* / Bt hybrids) confirmed inside Andhra Pradesh for the target agricultural year. |
| **`2`** | **`Paddy`** | `0` (Negative: Non-Cotton) | `verified_non_cotton/` | Verified transplanted or direct-seeded rice (*Oryza sativa*) in canal, tank, or borewell commands. |
| **`3`** | **`Maize`** | `0` (Negative: Non-Cotton) | `verified_non_cotton/` | Verified Kharif/Rabi maize (*Zea mays*). |
| **`4`** | **`Chilli`** | `0` (Negative: Non-Cotton) | `verified_non_cotton/` | Verified chilli (*Capsicum annuum*) — primary late-season phenological confuser with cotton in Guntur, Palnadu, Prakasam, Kurnool, and Nandyal. |
| **`5`** | **`Groundnut`** | `0` (Negative: Non-Cotton) | `verified_non_cotton/` | Verified groundnut (*Arachis hypogaea*) — dominant rainfed crop in Rayalaseema (Anantapur, Sri Sathya Sai, Kurnool, YSR Kadapa). |
| **`6`** | **`Redgram`** | `0` (Negative: Non-Cotton) | `verified_non_cotton/` | Verified pigeonpea / redgram (*Cajanus cajan*) — major long-duration rainfed confuser in black and red soils. |
| **`7`** | **`Other crop`** | `0` (Negative: Non-Cotton) | `verified_non_cotton/` | Verified other cultivated crop (e.g., Sorghum/Jowar, Bajra, Castor, Blackgram, Greengram, Sugarcane, Tobacco, Turmeric, Mango/Citrus/Oil Palm orchards). Specify exact crop in `notes_supporting_evidence`. |
| **`8`** | **`Fallow`** | `0` (Negative: Non-Cotton) | `verified_non_cotton/` | Verified uncultivated agricultural fallow land, ploughed bare soil, or permanent non-cropped scrub during the target season. |
| **`0`** | **`Unknown / unverified`** | **EXCLUDED FROM TRAINING & EVAL** | `raw_sources/` or `field_boundaries/` | Mandatory default whenever field/registry evidence is missing, incomplete, or derived solely from spectral screening or visual satellite inspection. |

> **CRITICAL GOVERNANCE RULE:** Do **not** assign `Cotton` (`1`) or any verified non-cotton class (`2–8`) when supporting evidence is insufficient. All such records must be assigned `Unknown / unverified` (`0`) and are automatically blocked by QA Gate G4 from entering `verified_cotton/` or `verified_non_cotton/`.

---

## 2. Ground-Truth Sample Attribute Schema (`verified_cotton/` & `verified_non_cotton/`)

Applies to `ap_verified_cotton_samples_v1.csv/.gpkg` and `ap_verified_non_cotton_samples_v1.csv/.gpkg`:

| # | Column Name | Data Type | Required? | Allowed Values / Format | Description |
| :-: | :--- | :--- | :---: | :--- | :--- |
| 1 | `sample_id` | `string` | **YES** | Unique ID (`AP_GT_<YEAR>_<DIST>_<NNNNNN>`) | Globally unique primary key across all ground-truth tables. Checked for duplicates by Gate G3. |
| 2 | `crop_class` | `string` | **YES** | Exact match to one of the 9 canonical classes | Canonical crop class name (`Cotton`, `Paddy`, `Maize`, `Chilli`, `Groundnut`, `Redgram`, `Other crop`, `Fallow`, `Unknown / unverified`). Checked by Gate G4. |
| 3 | `crop_class_code` | `int32` | **YES** | `0` to `8` | Integer class code matching `crop_class`. |
| 4 | `geometry_type` | `string` | **YES** | `Point`, `Polygon`, `MultiPolygon` | Spatial geometry representation. |
| 5 | `latitude` | `float64` | **YES** | `12.600000` to `19.200000` (WGS84 `EPSG:4326`) | Point latitude or polygon centroid latitude in decimal degrees (`>= 5` decimal places). Checked by Gates G1 & G7. |
| 6 | `longitude` | `float64` | **YES** | `76.750000` to `84.850000` (WGS84 `EPSG:4326`) | Point longitude or polygon centroid longitude in decimal degrees (`>= 5` decimal places). Checked by Gates G1 & G7. |
| 7 | `district_26` | `string` | **YES** | Canonical 26 AP district name | Current Andhra Pradesh district (post-2022 26-district structure). |
| 8 | `historical_district_13` | `string` | **YES** | Parent 13 AP district name | Historical 13-district parent name for backward compatibility with legacy boundary layers. |
| 9 | `mandal` | `string` | **YES** | Official Mandal name | Sub-district revenue mandal name. Used in hierarchical spatial split validation (Gate G8). |
| 10 | `village` | `string` | Optional | Village / RBK secretariat name | Revenue village or Rythu Bharosa Kendra name (`UNKNOWN` if unavailable). |
| 11 | `crop_season` | `string` | **YES** | `KHARIF`, `RABI`, `SUMMER_ZAID`, `ANNUAL` | Agricultural cropping season (`KHARIF` is primary for AP cotton). |
| 12 | `agricultural_year` | `string` | **YES** | `YYYY-YY` (e.g., `2024-25`, `2023-24`) | Agricultural year spanning June of `YYYY` to May of `YY`. Checked by Gate G5. |
| 13 | `sowing_or_observation_date` | `string` | **YES** | ISO-8601 `YYYY-MM-DD` | Exact field observation date or recorded sowing date. Checked by Gates G5 & G9. |
| 14 | `harvest_period` | `string` | Optional | `YYYY-MM` or `YYYY-MM-DD..YYYY-MM-DD` or `UNKNOWN` | Known picking/harvest window (e.g., `2024-11..2025-01` for multi-picking cotton). |
| 15 | `label_source` | `string` | **YES** | Non-empty organization/dataset name | Specific source name (e.g., `AP_Dept_Agri_ePanta`, `DES_AP_GCES_CCE`, `ANGRAU_RARS_Lam`, `DAO_Kurnool_Survey`). Checked by Gate G5. |
| 16 | `source_id` | `string` | **YES** | `AP_SRC_01` .. `AP_SRC_08` | Foreign key to `AP_GROUND_TRUTH_SOURCE_INVENTORY.csv`. |
| 17 | `verification_method` | `string` | **YES** | Non-empty method description | How the label was verified (e.g., `In-field GNSS + 4-dir geo-tagged photo`, `CCE harvest plot weighing`, `Breeder trial log`). Checked by Gate G5. |
| 18 | `verification_status` | `string` | **YES** | Controlled vocabulary (see Section 4) | Must be `VERIFIED_FIELD_SURVEY`, `VERIFIED_GOVT_REGISTRY`, or `VERIFIED_RESEARCH_STATION` to enter `verified_*` folders. Checked by Gate G4. |
| 19 | `confidence_level` | `string` | **YES** | `HIGH`, `MEDIUM`, `LOW`, `UNVERIFIED` | Confidence rating (`HIGH` requires physical in-field GPS `<=5m` + photo/CCE proof). |
| 20 | `sentinel2_tile_id` | `string` | **YES** | MGRS Tile ID (e.g., `T43PHS`, `T44PLA`) | Associated Sentinel-2 L2A tile ID from the 1,872-tile AP statewide grid. Checked by Gate G9. |
| 21 | `acquisition_period_matched` | `string` | **YES** | e.g., `KHARIF_2024_W1_TO_W4 (2024-06-01..2025-01-31)` | Matched V2 4-window seasonal composite cycle. Checked by Gate G9. |
| 22 | `spatial_block_10km_id` | `string` | **YES** | `AP_BLK10K_E####_N####` | Deterministic `10 km × 10 km` `EPSG:6933` spatial block ID computed by `compute_spatial_block_10km_id()`. |
| 23 | `assigned_split` | `string` | **YES** | `TRAIN`, `VAL`, `TEST`, `UNASSIGNED` | Geographically independent split assignment. Checked for `1 km` buffer and block/mandal leakage by Gate G8. |
| 24 | `notes_supporting_evidence` | `string` | **YES** | Free text / photo hash / survey number | Supporting evidence references (photo file IDs, survey numbers, intercrop notes, irrigation status). |

---

## 3. Field-Boundary Polygon Schema (`field_boundaries/ap_field_boundaries_template_v1.gpkg`)

Field-boundary delineation (geometric parcel segmentation) is maintained **strictly separate** from crop-type classification so that accurate agricultural parcel boundaries digitized from high-resolution imagery or cadastral maps can train boundary/edge detectors without polluting crop-type labels:

| # | Column Name | Data Type | Required? | Description |
| :-: | :--- | :--- | :---: | :--- |
| 1 | `field_id` | `string` | **YES** | Unique parcel identifier (`AP_FLD_<DIST>_<NNNNNN>`). |
| 2 | `field_id_int` | `int32` | **YES** | Positive integer (`>= 1`) burned into the 10m instance ID raster (`*_verified_field_instance_id_10m.tif`). |
| 3 | `district_26` | `string` | **YES** | Canonical 26 AP district name. |
| 4 | `mandal` | `string` | **YES** | Revenue mandal name. |
| 5 | `village` | `string` | Optional | Village name. |
| 6 | `annotation_source` | `string` | **YES** | `MANUAL_QGIS_DIGITIZATION`, `CADASTRAL_LP_SURVEY_POLYGON`, or `DGPS_WALKED_BOUNDARY`. |
| 7 | `annotation_date` | `string` | **YES** | ISO-8601 date (`YYYY-MM-DD`) when the boundary was digitized or surveyed. |
| 8 | `digitizer_id` | `string` | **YES** | Analyst or surveyor identifier. |
| 9 | `reference_imagery` | `string` | **YES** | Exact imagery layer used to trace field bunds (e.g., `S2_V2_T43PHS_2024_W3_10m + ESRI_World_Imagery_SubMeter`). |
| 10 | `sentinel2_tile_id` | `string` | **YES** | MGRS tile (`T43PHS`, `T44PLA`, etc.). |
| 11 | `boundary_quality_tier` | `string` | **YES** | `VERIFIED_MANUAL_DIGITIZATION`, `VERIFIED_CADASTRAL_SURVEY`, or `UNVERIFIED_SPECTRAL_CONTOUR`. Only the first two are burned when `verified_only=True`. |
| 12 | `area_m2` | `float64` | **YES** | Projected parcel area in square metres (`EPSG:32643` / `EPSG:32644` or `EPSG:6933`). Must be `>= 100.0 m²` (Gate G2). |
| 13 | `area_ha` | `float64` | **YES** | Projected parcel area in hectares (`area_m2 / 10000.0`). |
| 14 | `perimeter_m` | `float64` | **YES** | Projected parcel perimeter in metres. |
| 15 | `compactness_polsby_popper` | `float64` | **YES** | Shape compactness metric $4\pi \cdot \text{Area} / \text{Perimeter}^2 \in (0, 1]$. |
| 16 | `linked_sample_id` | `string` | Optional | Optional foreign key to `sample_id` if a verified crop sample exists inside this parcel (`NONE` otherwise). |
| 17 | `crop_label_status` | `string` | **YES** | Default `Unknown / unverified` unless linked to a QA-passed verified sample. |
| 18 | `notes` | `string` | Optional | Bund clarity, tree shadow notes, or multi-parcel merge notes. |

---

## 4. Controlled Vocabularies for Verification Status & Rejection Codes

### Allowed `verification_status` Values
- `VERIFIED_FIELD_SURVEY`: Physical in-field GNSS + geo-tagged photo / agronomist inspection. (**Eligible for `verified_*`**)
- `VERIFIED_GOVT_REGISTRY`: Official *e-Panta* or DES AP CCE plot record with verified coordinates and survey provenance. (**Eligible for `verified_*`**)
- `VERIFIED_RESEARCH_STATION`: ANGRAU / ICAR-CICR experimental or frontline demonstration plot log. (**Eligible for `verified_*`**)
- `PRELIMINARY_REQUIRES_FIELD_CHECK`: Field or farmer report awaiting supervisor photo/coordinate QA. (**Quarantined in `raw_sources/`**)
- `UNVERIFIED_CANDIDATE`: Automated spectral threshold or model output without ground verification. (**Quarantined in `raw_sources/` or `rejected_samples/`**)
- `SYNTHETIC_TEMPLATE_FIXTURE`: Schema illustration record. (**Rejected to `rejected_samples/`**)
- `REJECTED_INVALID`: Failed one or more of the 9 QA gates. (**Rejected to `rejected_samples/`**)
