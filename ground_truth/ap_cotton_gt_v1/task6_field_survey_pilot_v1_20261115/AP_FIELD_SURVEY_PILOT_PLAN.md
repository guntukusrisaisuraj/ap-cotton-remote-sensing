# AP Cotton Field Survey Pilot Plan & Operational Protocol (Task 6)

- **Workspace:** [`ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/)
- **Field Collection Form Template:** [`AP_FIELD_COLLECTION_FORM.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_FIELD_COLLECTION_FORM.csv)
- **Reconciled 8-Source Inventory:** [`AP_RECONCILED_8_SOURCE_INVENTORY_V6.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_RECONCILED_8_SOURCE_INVENTORY_V6.csv)
- **Phase 1 Spatial Split Audit JSON:** [`spatial_split_audit/phase1_connected_components_and_split_audit.json`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/spatial_split_audit/phase1_connected_components_and_split_audit.json)
- **Date:** `2026-11-15`

---

## 1. Phase 1 Resolution — Spatial Split Engine Audit & Source Reconciliation

### 1.1 Connected-Component Audit of the Hierarchical Spatial Split Engine
In Task 5, the spatial split engine grouped observations by `(mandal_name, spatial_block_id, field_id, <= 1,000 m buffer)`. To verify whether mandal-level grouping creates oversized connected components on realistic pilot survey layouts (`3` mandals × `4` `10 km` spatial blocks × `8` crop classes = `96` verified samples + `4` Class `0` unverified records), [`task6_pilot_and_qc_engine.py`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/task6_pilot_and_qc_engine.py) benchmarked both configurations:

| Split Engine Mode | Connected Components Formed | Component Sizes | Max Component Share (`<= 35%` Ceiling) | Resulting Split Counts (`TRAIN / VAL / TEST`) | Classes Represented (`TRAIN / VAL / TEST`) | Shared-Field Leakage | `< 1,000 m` Buffer Violations | Assessment |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Naive Mandal Union (`enforce_mandal_union=True`)** | **`3`** | `[40, 32, 24]` | **`41.67%` (OVERSIZED)** | `24 / 32 / 40` (`25% / 33% / 42%` — inverted!) | `8 / 8 / 8` (fragile if 1 mandal lacks a rare crop) | `0` | `0` | **FAILS component size ceiling (`> 35%`)** |
| **Refined 10 km Spatial Block + Field ID + 1 km Buffer (`enforce_mandal_union=False`)** | **`12`** | `[8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8]` | **`8.33%` (PASS)** | **`64 / 16 / 16` (`66.7% / 16.7% / 16.7%`)** | **`8 / 8 / 8` (`8` per class in `TRAIN`, `2` in `VAL`, `2` in `TEST`)** | **`0`** | **`0` (`min = 11,404.68 m`)** | **PASS — Production Default** |

**Key Architectural Refinements Implemented in [`run_refined_hierarchical_spatial_split()`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/task6_pilot_and_qc_engine.py#L223-L450):**
1. **10 km Equal-Area Block Grouping (`EPSG:6933`):** Replaces monolithic mandal-wide unioning with deterministic `10 km × 10 km` equal-area grid blocks (`AP_BLK10K_E<XXXX>_N<YYYY>`), preventing an entire mandal from collapsing into a single giant connected component while still tracking `mandal_name` as metadata.
2. **Strict `1,000 m` Inter-Split Buffer Preserved (`buffer_m=1000.0`):** Any two observations or polygons across different `10 km` blocks that lie within `1,000 m` of each other are automatically merged into the same connected component via `STRtree` spatial indexing, guaranteeing `0` inter-split buffer violations (`min_observed_inter_split_distance_m = 11,404.68 m >= 1,000.0 m`).
3. **Strict Field-Level Leakage Prevention Preserved:** All observations sharing a `field_id` are hard-linked into the same connected component (`shared_field_leakage_count = 0`).
4. **Multi-Class Iterative Stratification:** Connected components are assigned to `TRAIN` (`70%`), `VAL` (`15%`), and `TEST` (`15%`) using a rarity-weighted multi-class stratification score that ensures every verified crop class (`1` through `8`) is represented across all three splits without weakening spatial independence.
5. **Automatic Unverified Quarantine:** All records with `crop_code == 0` or `verification_status != 'VERIFIED'` are assigned `split = EXCLUDED_UNVERIFIED_CLASS_0` prior to graph construction.

---

### 1.2 Reconciled 8-Source Inventory (`AP_SRC_01` through `AP_SRC_08`)
Task 4 defined `AP_SRC_01` through `AP_SRC_08`, while Task 5 focused its deep-dive matrix on `AP_SRC_01` through `AP_SRC_07`. Task 6 formally reconciles all **8 sources** in [`AP_RECONCILED_8_SOURCE_INVENTORY_V6.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_RECONCILED_8_SOURCE_INVENTORY_V6.csv):

| Source ID | Source Name | Public vs. Restricted Status | Supervised ML Eligibility | Verified Records Currently in Repo | Role in Task 6 Pilot |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **`AP_SRC_01`** | **e-Panta (Karshak) Crop Booking Portal** | Restricted API/Bulk (`PARTIALLY_ACCESSIBLE_RESTRICTED_API`) | Eligible **ONLY AFTER** official extract + GNSS QC | `0` | Draft request prepared in `AP_OFFICIAL_DATA_REQUEST_DRAFTS.md` |
| **`AP_SRC_02`** | **DES AP — CCE Plot Microdata & Season/Crop Reports** | District aggregates public; plot coordinates restricted | Plot microdata eligible after authorization; district tables for **Macro Acreage QA ONLY** | `0` | Draft request prepared in `AP_OFFICIAL_DATA_REQUEST_DRAFTS.md` |
| **`AP_SRC_03`** | **ANGRAU Research Stations (RARS Lam, RARS Nandyal, ARS/KVK Utukur)** | Bulletins public; research plot boundaries require MoU | Eligible after station scientist endorsement (`CONFIDENCE >= 0.90`) | `0` | Draft collaboration request prepared for ANGRAU Lam, Nandyal & Utukur |
| **`AP_SRC_04`** | **ICAR-CICR Weekly Advisory & Pest Scouting Reports** | Weekly district PDF advisories public; GPS logs restricted | Advisories for phenology timing only; GPS logs require ICAR-CICR release | `0` | Draft request prepared for ICAR-CICR Nagpur |
| **`AP_SRC_05`** | **Dedicated Field GNSS + 4-Direction Photo Campaign** | **Project-Collected Primary Data (`DIRECTLY_EXECUTABLE`)** | **PRIMARY SUPERVISED ML SOURCE (`CONFIDENCE >= 0.90`)** | `0` | **Ready to execute in YSR Kadapa (`AP_FIELD_COLLECTION_FORM.csv`)** |
| **`AP_SRC_06`** | **QGIS Multi-Temporal 10 m Field Boundary Digitization** | **Project-Collected Primary Polygon Data (`DIRECTLY_EXECUTABLE`)** | **PRIMARY POLYGON SOURCE WHEN PAIRED WITH `AP_SRC_05` (`CONFIDENCE >= 0.85`)** | `0` | **Ready in `kadapa_pilot_annotation_project_v1.qgs`** |
| **`AP_SRC_07`** | **NRSC Bhuvan / Legacy AgriFieldNet Archive** | Public WMS (`250 m`) / Legacy V1 points out-of-state or synthetic | **PROHIBITED FROM SUPERVISED ML (`CONFIDENCE = 0.00`)** | `0` | Quarantined (`QUARANTINED_DO_NOT_USE_FOR_AP_TRAINING`) |
| **`AP_SRC_08`** | **V2 Multi-Temporal Unverified Spectral Scouting Candidates** | **Internal Unverified Waypoints (`153` records: `127` Kadapa + `26` Nellore)** | **PROHIBITED UNTIL FIELD-VERIFIED (`Class 0`, `CONFIDENCE = 0.35`)** | `0` (`153` unverified waypoints) | Pre-loaded as navigation layer `pilot_unverified_scouting_waypoints_76` |

---

## 2. Mobile-Friendly Field Observation Form (`AP_FIELD_COLLECTION_FORM.csv`)

The standardized 33-column mobile data collection template is saved at [`AP_FIELD_COLLECTION_FORM.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_FIELD_COLLECTION_FORM.csv) (compatible with QField, Mergin Maps, ODK Collect, and Epicollect5). It contains **header columns only (`0` fabricated rows)** and enforces strict schema alignment with Task 4 and Task 5:

1. **Identifiers & Administrative Location:** `sample_id`, `field_id`, `survey_campaign_id`, `state_name`, `district_id`, `district_name`, `mandal_name`, `village_name`, `sentinel2_tile_id`, `spatial_block_id`.
2. **Temporal Metadata:** `crop_year`, `season`, `observation_date`, `observation_time_ist`.
3. **GNSS & Interior Positioning:** `latitude`, `longitude`, `crs_epsg`, `gps_horizontal_accuracy_m`, `observer_position_type`, `distance_from_bund_m`, `nearest_other_sample_distance_m`.
4. **Agronomic & Phenological Attributes:** `crop_label`, `crop_code`, `growth_stage`, `irrigation_regime`, `sowing_period_estimate`, `canopy_cover_pct`, `estimated_field_size_ha`, `intercrop_details`.
5. **Photographic Evidence (5 Mandatory Geo-Tagged Photos):** `photo_north_filename`, `photo_east_filename`, `photo_south_filename`, `photo_west_filename`, `photo_canopy_closeup_filename`.
6. **Consent, Privacy & Verification QA:** `farmer_verbal_consent_obtained`, `pii_zero_aadhaar_phone_confirmed`, `collector_team_code`, `verification_method`, `verification_status`, `confidence_score`, `qa_status`, `field_notes`.

---

## 3. GNSS Coordinate Collection Protocol

1. **Coordinate Reference System:** Always record raw GNSS coordinates in **`EPSG:4326` (WGS84 decimal degrees)** with at least **6 decimal places** (`~0.11 m` precision, e.g., `14.462815, 78.431920`).
2. **GNSS Horizontal Accuracy Ceiling (`<= 5.0 m`):**
   - Enable dual-frequency GNSS (`L1 + L5` GPS/NavIC/Galileo) on the field device and wait `30–60 seconds` in open sky until reported horizontal accuracy (`gps_horizontal_accuracy_m`) settles to **`<= 5.0 m`** (target `<= 3.0 m`).
   - Do **not** capture coordinates while inside a vehicle, under dense roadside trees, or when `gps_horizontal_accuracy_m > 5.0 m`.
3. **Interior Field Positioning (`>= 20 m` Inside Field Bund):**
   - Whenever verbal consent is granted for field entry (`observer_position_type = INTERIOR_WALK_20M_PLUS`), walk at least **`20 m` inside the homogeneous crop parcel** away from all earthen bunds, tree lines, canals, and neighboring crop borders (`distance_from_bund_m >= 20.0`). This ensures the `10 m × 10 m` Sentinel-2 pixel at `(latitude, longitude)` and its `3 × 3` neighborhood are 100% free of boundary mixed-pixel contamination.
   - **Roadside Offset Protocol (`ROADSIDE_OFFSET_WITH_POLYGON_DIGITIZATION`):** If physical entry into the field interior is not possible (e.g., wet black soil after rain or fencing), record the roadside observation point, record compass bearing and estimated distance (`m`) to the field center in `field_notes`, and **digitize the interior polygon (`>= 20 m` inset from the road/bund)** in QGIS so that the centroid is relocated into the pure interior canopy before validation.
4. **Minimum Inter-Sample Spacing (`>= 30 m` Between Independent Points):**
   - Maintain at least **`30.0 m`** (`>= 3` Sentinel-2 `10 m` pixels) between any two point samples (`nearest_other_sample_distance_m >= 30.0`).
   - Multiple observations collected within the same agricultural parcel **must** be assigned the exact same `field_id` so the spatial split engine binds them into a single non-leaking unit.

---

## 4. Crop Identification & Verification Checklist (8-Class Protocol)

Enumerators must visually inspect the plant stem, leaf morphology, flower/fruiting structures, and row spacing using the checklist below before recording `crop_label` and `crop_code`:

| `crop_code` | `crop_label` | Diagnostic Field Identification Markers (Kharif Season: Aug–Jan) | Key Distinction from Cotton |
| :---: | :--- | :--- | :--- |
| **`1`** | **`Cotton`** | Palmately 3–5 lobed leaves with dark green/reddish petioles; cream/yellow-to-pink flowers (`W2/W3`), green pointed bolls splitting to expose white lint (`W3/W4`); wide row spacing (`90–120 cm`). | Presence of sympodial branches, square bracts, and cotton bolls/lint. |
| **`2`** | **`Chilli`** | Glossy simple lanceolate leaves; small white nodding flowers; green-to-bright-red pendant/erect pods; compact bushy height (`60–90 cm`); remains bright green in `W4` (Dec–Jan). | Simple unlobed leaves and pungent capsicum pods; no bolls. |
| **`3`** | **`Redgram`** | Trifoliate narrow oblong leaflets with silvery-green underside; yellow papilionaceous flowers (`Oct–Nov`); hairy green-to-brown constricted seed pods; tall woody erect stem (`1.5–2.5 m`). | Trifoliate legume leaves and pea-like flowers/pods. |
| **`4`** | **`Groundnut`** | Low prostate/bunch canopy (`< 40 cm` height) with tetrafoliate oval leaflets; yellow flowers at lower nodes with gynophores (pegs) penetrating soil; harvested by `Oct–Nov`. | Low carpet-like legume canopy; no tall branching stem. |
| **`5`** | **`Maize`** | Tall C4 grass (`1.8–2.5 m`) with broad parallel-veined clasping leaves, terminal tassel, and lateral silk-bearing cobs; harvested by `Sep–Oct`. | Monocot grass stem and tassel/cob architecture. |
| **`6`** | **`Paddy`** | Bunded level basins with standing water or saturated puddled mud; dense tillering grass blades and panicles. | Flooded basin hydrology and dense grass tillers. |
| **`7`** | **`Other_Crop`** | Document exact crop species in `field_notes` (e.g., Jowar/Sorghum, Bajra, Castor, Sunflower, Turmeric, Onion). | Any cultivated crop outside codes `1`–`6`. |
| **`8`** | **`Fallow_NonCrop`** | Unploughed or ploughed bare black/red soil with `< 15%` weed cover across Kharif (`W1–W4`), permanent scrub, or water body. | Absence of sown agricultural crop across the Kharif window. |

- **Intercropping Rule:** If a field is intercropped (e.g., `Cotton + Redgram` in `6:1` or `8:1` rows), record the dominant canopy crop (`> 75%` area share) as `crop_label` and record the exact row ratio in `intercrop_details` (e.g., `Cotton_Redgram_6_to_1`). If neither crop exceeds `70%` canopy share, record `intercrop_details = MIXED_CANOPY_EXCLUDE_PURE_TRAINING` and flag for separate evaluation.

---

## 5. Field-Boundary Digitization Instructions Summary

Full QGIS step-by-step instructions are provided in [`AP_QGIS_PILOT_PROJECT_GUIDE.md`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_QGIS_PILOT_PROJECT_GUIDE.md):
1. Load [`qgis_pilot_project/kadapa_pilot_annotation_project_v1.qgs`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/qgis_pilot_project/kadapa_pilot_annotation_project_v1.qgs).
2. Overlay the verified GNSS point (`pilot_verified_field_observations`) and inspect all four seasonal windows (`W1` Jun–Jul, `W2` Aug–Sep, `W3` Oct–Nov, `W4` Dec–Jan) on [`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif).
3. Digitize the homogeneous parcel interior in `pilot_verified_field_boundaries` (`EPSG:32643`), snapping vertices **`10–15 m` (`1–1.5` pixels) inside** the visible field bund so that edge pixels are excluded.
4. Every verified polygon must have an interior area **`>= 400 m^2` (`>= 0.04 ha`, at least `4` pure `10 m × 10 m` pixels)**, valid non-self-intersecting geometry, and a `1:1` matching `field_id` and `sample_id`.

---

## 6. Field Survey Consent & Privacy Checklist (Zero PII Policy)

Every field team member must comply with the following mandatory privacy and ethics rules on every observation:
- [ ] **1. Public Roadway / Voluntary Verbal Consent:** Before stepping onto any private agricultural parcel, explain the academic/remote-sensing crop mapping purpose in Telugu to the cultivator or caretaker and obtain explicit verbal consent (`farmer_verbal_consent_obtained = YES`). If no cultivator is present, observe strictly from the public right-of-way (`observer_position_type = ROADSIDE_OFFSET_WITH_POLYGON_DIGITIZATION`).
- [ ] **2. Strictly Zero Aadhaar Numbers:** Never ask for, view, photograph, or write down any Aadhaar number or government ID number.
- [ ] **3. Strictly Zero Phone Numbers or Farmer Names:** Never record farmer names, mobile phone numbers, bank account details, or land passbook (*Pattadar Passbook*) numbers in `AP_FIELD_COLLECTION_FORM.csv`, `field_notes`, or photo filenames (`pii_zero_aadhaar_phone_confirmed = YES`).
- [ ] **4. Automated QC PII Gate:** The Task 6 validation pipeline scans every text column in `AP_FIELD_COLLECTION_FORM.csv` using regex patterns for 10-digit mobile numbers and 12-digit Aadhaar patterns and immediately rejects any record containing PII.
- [ ] **5. Photograph Privacy:** Never include human faces, vehicle license plates, or house nameplates in any of the 5 field photographs.

---

## 7. Deterministic Sample ID, Field ID & Spatial Block ID Generation Procedure

To prevent duplicate IDs across multiple field teams and guarantee traceability:

1. **`sample_id` Format:**
   $$\texttt{AP\_GT\_<YYYY>\_<DIST4>\_<MANDAL3>\_<SEQ6>}$$
   - `<YYYY>`: Kharif crop year (e.g., `2025` or `2026`)
   - `<DIST4>`: 4-letter uppercase district code (`KADP` = YSR Kadapa, `KRNL` = Kurnool, `NNDL` = Nandyal, `GNTR` = Guntur)
   - `<MANDAL3>`: 3-letter uppercase mandal code (`JMD` = Jammalamadugu, `MYL` = Mylavaram, `PRD` = Proddatur, `MDN` = Muddanur)
   - `<SEQ6>`: Zero-padded 6-digit sequential number (`000001` to `999999`), where each field team is allocated a non-overlapping block (Team `T01`: `000001–009999`, Team `T02`: `010001–019999`).
   - *Example:* `AP_GT_2025_KADP_JMD_000001`

2. **`field_id` Format:**
   $$\texttt{AP\_FLD\_<YYYY>\_<DIST4>\_<MANDAL3>\_<FSEQ5>}$$
   - *Example:* `AP_FLD_2025_KADP_JMD_00001`
   - **Rule:** If two or more point observations are taken inside the same physical parcel, they receive distinct `sample_id` values (`..._000001`, `..._000002`) but the **exact same `field_id`** (`AP_FLD_2025_KADP_JMD_00001`).

3. **`spatial_block_id` Format (Auto-Computed in `EPSG:6933`):**
   $$\texttt{AP\_BLK10K\_E<XXXX>\_N<YYYY>}$$
   - Computed automatically from the integer floor of `EPSG:6933` Easting and Northing divided by `10,000 m`.
