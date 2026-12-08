# AP QGIS Pilot Project & Field-Boundary Digitization Guide (Task 6)

- **Workspace:** [`ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/)
- **QGIS Project File (`.qgs`):** [`qgis_pilot_project/kadapa_pilot_annotation_project_v1.qgs`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/qgis_pilot_project/kadapa_pilot_annotation_project_v1.qgs)
- **Pilot GeoPackage (`.gpkg`):** [`field_boundaries/kadapa_pilot_field_boundaries_v1.gpkg`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/field_boundaries/kadapa_pilot_field_boundaries_v1.gpkg)
- **Reference V2 74-Band Stack:** [`V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif)
- **Date:** `2026-11-15`

---

## 1. Overview of the Pre-Built QGIS Pilot Package

A ready-to-open QGIS 3.44 project ([`kadapa_pilot_annotation_project_v1.qgs`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/qgis_pilot_project/kadapa_pilot_annotation_project_v1.qgs)) and multi-layer GeoPackage ([`kadapa_pilot_field_boundaries_v1.gpkg`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/field_boundaries/kadapa_pilot_field_boundaries_v1.gpkg)) have been generated and verified for the **YSR Kadapa (`T43PHS`)** pilot district.

### Layers Pre-Configured in `kadapa_pilot_field_boundaries_v1.gpkg`:

| Layer Name | Geometry Type | Native CRS | Initial Feature Count | Operational Purpose |
| :--- | :--- | :--- | :---: | :--- |
| **`pilot_verified_field_boundaries`** | `Polygon` | **`EPSG:32643`** (WGS 84 / UTM zone 43N — exact match to raster) | **`0` (Empty Template)** | Target layer for digitizing verified parcel boundaries (`>= 400 m^2`, `>= 4` interior `10 m` pixels). |
| **`pilot_verified_field_observations`** | `Point` | **`EPSG:4326`** (WGS 84 decimal degrees — matches handheld GNSS) | **`0` (Empty Template)** | Target layer for importing verified GNSS field observation points from `AP_FIELD_COLLECTION_FORM.csv`. |
| **`pilot_unverified_scouting_waypoints_76`** | `Point` | **`EPSG:32643`** | **`76` (`Class 0` Unverified)** | Navigation waypoints inside the `128 × 128` pilot chip (`status = UNVERIFIED_SPECTRAL_CANDIDATE_DO_NOT_USE_FOR_TRAINING`). |
| **`pilot_stack_footprint_bbox`** | `Polygon` | **`EPSG:32643`** | **`1`** (`1.28 km × 1.28 km`) | Exact bounding box of `KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif` (`600000.0, 1598720.0` to `601280.0, 1600000.0`). |

---

## 2. Seasonal Imagery Layers & Band Combinations in `KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`

The QGIS project automatically loads [`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif) (`74` bands, `Float32`, `NoData = -9999.0`, `10 m` pixel grid in `EPSG:32643`). When digitizing field boundaries, analysts must inspect all four seasonal windows (`W1` through `W4`) to ensure the parcel boundary remains agricultural and homogeneous across the entire Kharif cycle:

| Seasonal Window | Date Range | True-Color RGB (`B4, B3, B2`) Band Numbers | False-Color NIR/Red/Green (`B8, B4, B3`) Band Numbers | SWIR Agricultural (`B11, B8, B4`) Band Numbers | Seasonal NDVI Band | Agronomic Appearance of Cotton |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`W1` (Jun–Jul)** | `01 Jun – 31 Jul` | Bands `3, 2, 1` | Bands `7, 3, 2` | Bands `9, 7, 3` | Band `11` (`W1_NDVI`) | Bare ploughed dark vertisol or early emergence (`NDVI ~ 0.12–0.25`). |
| **`W2` (Aug–Sep)** | `01 Aug – 30 Sep` | Bands `20, 19, 18` | Bands `24, 20, 19` | Bands `26, 24, 20` | Band `28` (`W2_NDVI`) | Rapid vegetative & squaring canopy expansion (`NDVI ~ 0.45–0.68`). |
| **`W3` (Oct–Nov)** | `01 Oct – 30 Nov` | Bands `37, 36, 35` | **Bands `41, 37, 36` (Default Display)** | Bands `43, 41, 37` | Band `45` (`W3_NDVI`) | Peak flowering & boll development (`NDVI ~ 0.60–0.82`; bright red in FCC). |
| **`W4` (Dec–Jan)** | `01 Dec – 31 Jan` | Bands `54, 53, 52` | Bands `58, 54, 53` | Bands `60, 58, 54` | Band `62` (`W4_NDVI`) | Senescence, defoliation & picking (`NDVI` drops by `0.20–0.35`, unlike Chilli which stays bright red). |
| **Temporal Summary** | Multi-Window (`W1–W4`) | — | — | — | Bands `69–74` (`TEMP_NDVI_MAX`, `AMPLITUDE`, `SLOPE_TREND`) | High `TEMP_NDVI_AMPLITUDE` (Band `71`) and negative `W3->W4` senescence slope. |

---

## 3. Attribute Schema of `pilot_verified_field_boundaries`

Every polygon digitized in `pilot_verified_field_boundaries` must populate the following attributes:

| Field Name | Data Type | Required? | Valid Values / Format | Description |
| :--- | :--- | :---: | :--- | :--- |
| `sample_id` | `String` | **YES** | `AP_GT_<YYYY>_<DIST4>_<MANDAL3>_<SEQ6>` | Unique sample identifier matching `AP_FIELD_COLLECTION_FORM.csv`. |
| `field_id` | `String` | **YES** | `AP_FLD_<YYYY>_<DIST4>_<MANDAL3>_<FSEQ5>` | Unique physical parcel identifier used for field-level leakage prevention. |
| `district_id` | `String` | **YES** | `AP_D07` (YSR Kadapa) | Canonical 26-district identifier. |
| `district_name` | `String` | **YES** | `YSR Kadapa` | Canonical district name. |
| `mandal_name` | `String` | **YES** | e.g., `Jammalamadugu`, `Mylavaram`, `Proddatur`, `Muddanur` | Mandal name. |
| `village_name` | `String` | **YES** | Village name | Revenue village name. |
| `crop_year` | `Integer` | **YES** | `2024`, `2025`, or `2026` | Kharif crop year. |
| `season` | `String` | **YES** | `Kharif` | Agricultural season. |
| `crop_label` | `String` | **YES** | `Cotton`, `Chilli`, `Redgram`, `Groundnut`, `Maize`, `Paddy`, `Other_Crop`, `Fallow_NonCrop` | Verified 8-class crop name. |
| `crop_code` | `Integer` | **YES** | `1` to `8` (`0` prohibited in verified layer) | Numeric rasterization burn value (`1=Cotton`, `2..8=Non-Cotton`, `255=NoData`). |
| `growth_stage` | `String` | **YES** | e.g., `FLOWERING`, `BOLL_DEVELOPMENT` | Growth stage observed during field visit. |
| `irrigation_regime` | `String` | **YES** | `RAINFED`, `IRRIGATED_CANAL`, `IRRIGATED_BOREWELL`, `DRIP` | Field water regime. |
| `source_id` | `String` | **YES** | `AP_SRC_06` (paired with `AP_SRC_05`) | Reconciled source inventory code. |
| `verification_method` | `String` | **YES** | `FIELD_GNSS_AND_5_PHOTO_WITH_QGIS_POLYGON` | Verification protocol code. |
| `verification_status` | `String` | **YES** | `VERIFIED` | Must be `VERIFIED` after photo and GNSS cross-check. |
| `observation_date` | `String` | **YES** | `YYYY-MM-DD` (within `Jun 01` – `Feb 15` Kharif window) | Date of physical field observation. |
| `confidence_score` | `Real` | **YES** | `0.85` to `1.00` (`>= 0.80` required) | Confidence weight. |
| `annotator_id` | `String` | **YES** | e.g., `GIS_ANALYST_01` | Operator code. |
| `area_m2` | `Real` | **YES** | **`>= 400.0`** (`$area` in `EPSG:32643`) | Interior polygon area in square meters. |
| `interior_10m_pixels` | `Integer` | **YES** | **`>= 4`** (`floor($area / 100.0)`) | Count of `10 m × 10 m` pixels inside polygon. |
| `qa_status` | `String` | **YES** | `PASS` | Post-validation status. |
| `notes` | `String` | Optional | Free text (strictly zero PII) | Agronomic or boundary notes. |

---

## 4. Step-by-Step Digitization & Raster Alignment Rules

### Step 1: Import Verified Field Points & Inspect 5 Field Photos
1. Open [`kadapa_pilot_annotation_project_v1.qgs`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/qgis_pilot_project/kadapa_pilot_annotation_project_v1.qgs) in QGIS.
2. Import the QC-passed rows from `AP_FIELD_COLLECTION_FORM.csv` into `pilot_verified_field_observations`.
3. Open the 5 directional photos (`_N.jpg`, `_E.jpg`, `_S.jpg`, `_W.jpg`, `_CLOSEUP.jpg`) for the target `sample_id` to confirm crop identity and visually note the distance to surrounding bunds or tree lines.

### Step 2: Inner-Buffer Vertex Placement (Preventing Mixed-Pixel Edge Contamination)
1. Toggle `pilot_verified_field_boundaries` into **Editing Mode** and select **Add Polygon Feature**.
2. Zoom to **`1:1,500` or `1:2,000`** scale so individual `10 m × 10 m` Sentinel-2 pixels are clearly visible.
3. Place polygon vertices **`10 m to 15 m` (`1` to `1.5` pixels) INSIDE** the visible field bund, road verge, canal bank, or hedgerow.
4. **Exclude In-Field Anomalies:** Never include farm ponds, threshing floors, isolated neem/banyan trees, pump houses, or rock outcrops inside a crop polygon. Carve around them or stop the polygon short of the anomaly.

### Step 3: Geometry Validity & Minimum Area Checks (`>= 400 m^2`)
1. Run **Vector -> Geometry Tools -> Check Validity** (or let the Task 6 automated QC validator inspect `is_valid`). Self-intersecting bow-tie polygons (`QC Failure Case 5`) are automatically rejected.
2. Calculate `area_m2 = $area` and `interior_10m_pixels = floor($area / 100.0)` in the QGIS Field Calculator. Any polygon with `area_m2 < 400.0` (`< 4` pixels) is rejected as sub-pixel/mixed.

### Step 4: Exact Raster Grid Alignment Verification (`EPSG:32643`)
When rasterizing `pilot_verified_field_boundaries` onto [`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif) using `rasterize_gt_to_reference_stack()`, the output mask is verified to match:
- **CRS:** `EPSG:32643`
- **Affine Transform:** `(10.0, 0.0, 600000.0, 0.0, -10.0, 1600000.0)`
- **Dimensions:** `128 × 128` pixels
- **Burn Values:** `1` (`Cotton`), `2..8` (`Non-Cotton` classes), `255` (`NoData` background; `Class 0` unverified records are never burned).
Any CRS mismatch (`QC Failure Case 6`) or affine/shape misalignment (`QC Failure Case 10`) raises a hard `FAIL`.
