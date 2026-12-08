# Andhra Pradesh 26-District Ground-Truth Collection Protocol (`AP_GROUND_TRUTH_COLLECTION_PROTOCOL.md`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Task:** Task 5 — Phase 4 Ground-Truth Collection Workflow  
**Versioned Workspace:** `ground_truth/ap_cotton_gt_v1/task5_acquisition_v1_20261115/`  
**Collection Template CSV:** `collection_workflow/ap_26_districts_ground_truth_collection_template_v1.csv`  
**Acquisition Progress Tracker:** `AP_GROUND_TRUTH_ACQUISITION_PROGRESS.csv`

---

## 1. District Prioritization & Stratified Collection Targets

Ground-truth acquisition across all **26 Andhra Pradesh districts** is executed in three priority waves (`P1 -> P2 -> P3`), prioritizing the 9 high-production districts (`P1`) that account for ~`88%` of Andhra Pradesh's cotton acreage:

### Wave 1 — Priority `P1` Districts (9 Core Cotton Districts: `250` Cotton + `250` Non-Cotton + `120` Field Polygons per District)
1. **Kurnool (`AP_D01`):** Adoni, Yemmiganur, Mantralayam, Kosigi, Pedda Kadubur, Pattikonda, Alur, Aspari, Holagunda, Kallur (`T43PGP, T43PHP, T43PHQ`).
2. **Palnadu (`AP_D03`):** Narasaraopet, Gurazala, Macherla, Dachepalle, Piduguralla, Sattenapalle, Krosuru, Atchampet, Karempudi (`T44PKB, T44PKC, T44PLC`).
3. **Nandyal (`AP_D02`):** Nandyal, Nandikotkur, Atmakur, Banaganapalle, Dhone, Bethamcherla, Jupadu Bungalow, Koilkuntla (`T43PHP, T43PHS, T44PKB`).
4. **Anantapur (`AP_D06`):** Guntakal, Uravakonda, Vidapanakal, Vajrakarur, Tadipatri, Peddavadugur, Yellanur, Rayadurg (`T43PGP, T43PGN, T43PHN`).
5. **Prakasam (`AP_D05`):** Markapur, Yerragondapalem, Tripuranthakam, Pullalacheruvu, Darsi, Parchur, Martur, Addanki, Chimakurthy (`T44PKB, T44PLB, T44PLA`).
6. **Guntur (`AP_D04`):** Tadikonda, Phirangipuram, Medikonduru, Prathipadu, Pedakurapadu, Thullur, Vatticherukuru (`T44PLC, T44PMB`).
7. **YSR Kadapa (`AP_D07`):** Proddatur, Jammalamadugu, Mylavaram, Muddanur, Pulivendula, Vempalle, Kamalapuram, Yerraguntla (`T43PHS, T43PHT, T44PKA`) — **Local V2 74-band pilot stack ready (`KADAPA_PILOT_T43PHS`)**.
8. **Bapatla (`AP_D08`):** Parchur, Inkollu, Karamchedu, J.Panguluru, Santhamaguluru, Ballikurava, Addanki (`T44PLB, T44PLC`).
9. **Sri Sathya Sai (`AP_D09`):** Dharmavaram, Kadiri, Penukonda, Hindupur, Kanaganapalle, Chennekothapalle, Ramagiri (`T43PGN, T43PHN, T43PHT`).

### Wave 2 — Priority `P2` Districts (8 Medium/Transitional Districts: `125` Cotton + `125` Non-Cotton + `60` Field Polygons per District)
- **NTR (`AP_D10`)**, **SPSR Nellore (`AP_D11` — Local V2 74-band pilot stack ready `NELLORE_PILOT_T44PLA`)**, **Eluru (`AP_D12`)**, **Krishna (`AP_D13`)**, **East Godavari (`AP_D15`)**, **Annamayya (`AP_D14`)**, **Anakapalli (`AP_D16`)**, and **Chittoor (`AP_D17`)**.

### Wave 3 — Priority `P3` Districts (9 Low-Production & Delta Negative-Control Districts: `75` Cotton + `75` Non-Cotton + `30` Field Polygons per District)
- **Parvathipuram Manyam (`AP_D18`)**, **Alluri Sitharama Raju (`AP_D19`)**, **Srikakulam (`AP_D20`)**, **Kakinada (`AP_D22`)**, **Vizianagaram (`AP_D21`)**, **Tirupati (`AP_D23`)**, **West Godavari (`AP_D24`)**, **Visakhapatnam (`AP_D26`)**, and **Dr. B.R. Ambedkar Konaseema (`AP_D25`)**.

---

## 2. Mandatory Field Observation & Competing-Crop Sampling Protocol

To prevent spectral confusion between Cotton and phenologically similar Kharif crops in Andhra Pradesh, every mandal survey cluster must collect a **1:1 balanced ratio of Cotton to Non-Cotton**, explicitly sampling competing crops in the same village/mandal:

| Canonical Class | Code | Target Share of Non-Cotton Samples | Key Phenological & Spectral Signatures to Document in Field |
| :--- | :---: | :---: | :--- |
| **`Cotton`** | `1` | *(Positive Target — 50% of total)* | Record sowing window (`Jun–Aug`), row spacing (`90×60 cm` vs HDPS), irrigation mode, squaring/flowering stage (`Oct–Nov`), and boll opening/picking (`Dec–Jan`). |
| **`Chilli`** | `4` | `20%` of Non-Cotton | Primary confuser in Guntur, Palnadu, Prakasam, Kurnool, Nandyal. Transplanted `Jul–Aug`; stays green through `Dec–Jan`. Record irrigation and canopy height. |
| **`Redgram`** | `6` | `20%` of Non-Cotton | Primary rainfed confuser in Kurnool, Anantapur, Palnadu, Prakasam. Note whether sole crop or intercropped with cotton/groundnut (intercropped fields must note exact row ratio). |
| **`Groundnut`** | `5` | `15%` of Non-Cotton | Dominant in Anantapur, Sri Sathya Sai, Kurnool, YSR Kadapa. Harvested `Sep–Oct` (`W2`/`W3`). |
| **`Maize`** | `3` | `15%` of Non-Cotton | Rapid vegetative peak in `W1`/`W2` (`Jul–Sep`), harvested by `Oct`. |
| **`Paddy`** | `2` | `15%` of Non-Cotton | Flooded/transplanted signature in canal and tank commands (`W1`/`W2` high LSWI/NDWI). |
| **`Other crop`** | `7` | `10%` of Non-Cotton | Record exact crop species in `notes` (Sorghum/Jowar, Bajra, Castor, Blackgram, Sugarcane, Turmeric, Tobacco, Mango/Citrus/Oil Palm orchard). |
| **`Fallow`** | `8` | `5%` of Non-Cotton | Confirm parcel remained uncultivated throughout Kharif (`Jun–Jan`). |
| **`Unknown / unverified`** | `0` | *Quarantined (0% of training)* | Assigned whenever crop identity cannot be independently verified. |

---

## 3. Mandatory Attributes Captured for Every Collected Record

Every record entered into `collection_workflow/ap_26_districts_ground_truth_collection_template_v1.csv` must capture:
1. **`sample_id`:** Globally unique ID (`AP_GT_<YEAR>_<DISTCODE>_<NNNNNN>`, e.g., `AP_GT_2024_D01_000001`).
2. **`crop_class` & `crop_class_code`:** Exact match to one of the 9 canonical classes (`1..8` for verified, `0` for `Unknown / unverified`).
3. **`sowing_or_observation_date`:** ISO-8601 date (`YYYY-MM-DD`) of field visit or verified *e-Panta* sowing date.
4. **`crop_season` & `agricultural_year`:** e.g., `KHARIF` and `2024-25`.
5. **`latitude` & `longitude` (or Verified Polygon Geometry):**
   - Must be captured in WGS84 (`EPSG:4326`) with `>= 6` decimal places.
   - **In-Field Setback Rule:** Point must be captured **`>= 20.0 metres` inside the parcel boundary** (`>= 2` Sentinel-2 `10 m` pixels away from bunds, trees, or adjacent fields) with GNSS horizontal accuracy **`<= 5.0 metres`**.
   - **Minimum Inter-Sample Separation:** At least **`30.0 metres`** from any other sample point in the same season (enforced by QA Gate G3).
6. **`district_26`, `historical_district_13`, `mandal`, `village`:** Administrative hierarchy.
7. **`source_id`, `label_source`, `verification_method`:** Provenance metadata (`AP_SRC_01`..`AP_SRC_05`).
8. **`supporting_evidence_reference`:** SHA-256 hash or filename of the 4-cardinal-direction geo-tagged field photographs (`N, E, S, W` + close-up of bolls/leaves) or official *e-Panta* / CCE survey record ID.
9. **`confidence_level` & `verification_status`:**
   - Only records with `confidence_level in {'HIGH', 'MEDIUM'}` and `verification_status in {'VERIFIED_FIELD_SURVEY', 'VERIFIED_GOVT_REGISTRY', 'VERIFIED_RESEARCH_STATION'}` can pass QA Gate G4.

> **Strict Prohibition:** District-level or mandal-level acreage statistics (`district_statistics/`) must **never** be entered into the collection template or treated as individual field labels.
