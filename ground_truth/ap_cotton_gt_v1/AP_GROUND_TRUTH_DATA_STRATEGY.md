# Andhra Pradesh Cotton Ground-Truth Data Strategy (`ap_cotton_gt_v1`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Version:** `ap_cotton_gt_v1` (Task 4 — Pre-Training Ground-Truth Preparation & Governance)  
**Target Directory:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\ground_truth\ap_cotton_gt_v1`  
**Status:** Active Governance & Acquisition Framework (`0` Verified AP Samples Currently Ingested; Multi-Temporal V2 Satellite Pipeline Validated at `20 PASS, 0 WARNING, 0 FAIL`)

---

## 1. Executive Summary & Scientific Rationale

The V2 multi-temporal Sentinel-2 Level-2A acquisition and 74-band feature pipeline covering the four Andhra Pradesh Kharif cotton phenological windows (`W1: Jun–Jul`, `W2: Aug–Sep`, `W3: Oct–Nov`, `W4: Dec–Jan`) has passed independent quality assurance (`20 PASS, 0 WARNING, 0 FAIL`).

However, a rigorous forensic audit of all existing datasets in the workspace confirms:
1. **Zero (`0`) verified Andhra Pradesh cotton samples** and **zero (`0`) verified Andhra Pradesh non-cotton samples** exist in the repository.
2. The legacy baseline training dataset (`cotton_samples.geojson`, `2,983` samples) originates entirely from **Aksu / Alaer, Xinjiang, China** (`40°N–42°N, 80°E–84°E`) — an arid temperate irrigated desert agro-ecosystem with `0.0%` spatial overlap with Andhra Pradesh.
3. The legacy candidate dataset (`PROTOTYPE_V1_CANDIDATES.csv`, `386` records) consists of automated spectral screening components (`128` inside AP in YSR Kadapa on `S2A_T43PHS_20240616T051417_L2A`, and `258` outside AP) with zero field verification.
4. The `49` experimental V2 model output polygons (`20` in YSR Kadapa totaling `2.7971 ha`, `29` in SPSR Nellore totaling `46.3600 ha`, combined `49.1571 ha`) are unvalidated model predictions tagged `EXPERIMENTAL_MODEL_OUTPUT` and `MODEL_NOT_VALIDATED_FOR_AP`.

**Core Scientific Principle:** No machine learning or deep learning model for Andhra Pradesh cotton detection may be trained, tuned, or claimed as validated using out-of-state samples, unverified spectral candidates, or aggregate district acreage statistics converted into synthetic pixel labels.

---

## 2. Versioned Directory Architecture (`ground_truth/ap_cotton_gt_v1/`)

All ground-truth assets are strictly segregated by verification tier and data role inside `ground_truth/ap_cotton_gt_v1/`:

```text
ground_truth/ap_cotton_gt_v1/
├── raw_sources/          # Unverified in-state candidate sets & raw external drops prior to QA promotion
├── verified_cotton/      # QA-passed (9/9 gates) verified Andhra Pradesh Cotton point & polygon labels
├── verified_non_cotton/  # QA-passed (9/9 gates) verified AP Non-Cotton labels (Paddy, Maize, Chilli, Groundnut, Redgram, Other crop, Fallow)
├── field_boundaries/     # Standardized GeoPackage field parcels & 10m V2-aligned binary/instance raster masks (separate from crop labels)
├── district_statistics/  # Official DES AP / MoAFW district & mandal acreage tables (MACRO VALIDATION ONLY — never pixel labels)
├── metadata/             # Canonical JSON schema definitions, source inventory, and 26-district coverage tables
├── quality_reports/      # Machine-readable 9-gate QA validation logs (JSON & CSV)
└── rejected_samples/     # Quarantined out-of-state records (2,983 Xinjiang + 258 out-of-state candidates + 2 synthetic templates)
```

---

## 3. Authoritative Ground-Truth Sources for Andhra Pradesh

All potential ground-truth sources are inventoried in `AP_GROUND_TRUTH_SOURCE_INVENTORY.csv` and categorized into four operational tiers:

### Tier 1: Primary Field-Level Government Crop Registries
1. **`AP_SRC_01` — AP Department of Agriculture *e-Panta* (Digital Crop Booking System / Rythu Bharosa Kendras):**
   - **Coverage:** All 26 districts, every village secretariat / RBK.
   - **Data Captured:** Village Agriculture Assistant (VAA) in-field mobile app GPS coordinate inside the parcel, survey/LP number, crop name, variety, sowing date, irrigation mode, and geo-tagged field photograph.
   - **Role:** Primary high-volume source for both verified `Cotton` and verified `Non-Cotton` (`Paddy`, `Maize`, `Chilli`, `Groundnut`, `Redgram`, `Other crop`) across all agro-climatic zones.
2. **`AP_SRC_02` — Directorate of Economics & Statistics (DES AP) GCES & PMFBY Crop Cutting Experiments (CCE):**
   - **Coverage:** Major cotton-producing mandals in Kurnool, Nandyal, Palnadu, Guntur, Prakasam, Anantapur, YSR Kadapa, and Bapatla.
   - **Data Captured:** `5 m × 5 m` harvest plot corner GPS coordinates, exact picking dates (`W4: Dec–Jan`), and weighed kapas yields.
   - **Role:** Gold-standard independent `TEST` split benchmark.

### Tier 2: Agricultural University & ICAR Research Trials
3. **`AP_SRC_03` — Acharya N.G. Ranga Agricultural University (ANGRAU) — RARS Lam (Guntur) & RARS Nandyal (AICRP on Cotton):**
   - **Coverage:** Experimental farm plots and Frontline Demonstration (FLD) farmer fields in Guntur, Palnadu, Kurnool, and Nandyal.
   - **Data Captured:** Exact plot boundary polygons, sowing date (`W1`), 50% squaring/flowering date (`W2`/`W3`), boll bursting and picking dates (`W4`), and cultivar metadata.
4. **`AP_SRC_04` — ICAR – Central Institute for Cotton Research (CICR) Pest & Phenology Surveillance:**
   - **Coverage:** Fixed weekly scouting fields across Kurnool, Guntur, and Prakasam.

### Tier 3: Dedicated Project Field Campaigns & Manual Boundary Digitization
5. **`AP_SRC_05` — District Agriculture Office (DAO) / Project Field Survey Protocol (QField / ODK):**
   - **Protocol:** Field enumerators capture GNSS points (`<= 5 m` horizontal error) at least `20 m` inside the field boundary (`>= 2` Sentinel-2 `10 m` pixels away from mixed-pixel field edges), accompanied by 4 cardinal-direction geo-tagged photos showing cotton bolls/foliage or competing crop canopies.
6. **`AP_SRC_08` — High-Resolution Reference Imagery + V2 Multi-Temporal Composites (Boundary Delineation Only):**
   - **Protocol:** Used in QGIS (`QGIS_FIELD_BOUNDARY_ANNOTATION_GUIDE.md`) to digitize physical agricultural parcel boundaries (`field_boundaries/`). Visual satellite interpretation alone **cannot** assign a `VERIFIED` crop class without corroborating field/registry evidence; unverified parcels must carry `crop_label_status = Unknown / unverified`.

### Tier 4: Macro-Level Statistical Benchmarks (Non-Spatial / Non-Pixel)
7. **`AP_SRC_06` — DES AP Season & Crop Coverage Reports & MoAFW UPAg District Acreage Statistics:**
   - **Strict Governance Rule:** Stored exclusively in `district_statistics/`. Used solely to stratify sampling targets and benchmark aggregated post-classification district acreage totals. **Never** disaggregated or converted into pixel/polygon training labels.

---

## 4. Stratified 26-District Sampling Strategy & Agro-Climatic Balancing

Andhra Pradesh's cotton cultivation (~`6.5 to 7.3 lakh hectares` annually in Kharif) spans diverse soil types (rainfed black cotton vertisols vs. red alfisols vs. coastal alluvial delta) and rainfall regimes. To prevent regional overfitting, ground-truth collection is stratified across all **26 current districts** in three priority tiers (`AP_GROUND_TRUTH_COVERAGE_REPORT.csv`):

| Priority Tier | Districts Included (Count) | Target Per District (Cotton / Non-Cotton / Polygons) | Key Agronomic & Spectral Characteristics |
| :--- | :--- | :--- | :--- |
| **P1 — High Cotton Production Core (9 Districts)** | Kurnool, Nandyal, Palnadu, Guntur, Prakasam, Anantapur, YSR Kadapa, Bapatla, Sri Sathya Sai | `250` Cotton / `250` Non-Cotton / `120` Field Polygons | Core rainfed & Nagarjuna Sagar / Tungabhadra canal-irrigated cotton belt (~`88%` of AP cotton area). Critical spectral confusion with **Chilli**, **Redgram (Pigeonpea)**, **Groundnut**, and **Maize**. |
| **P2 — Medium / Transitional Production (8 Districts)** | NTR, SPSR Nellore, Eluru, Krishna, Annamayya, East Godavari, Anakapalli, Chittoor | `125` Cotton / `125` Non-Cotton / `60` Field Polygons | Uplands and transitional red/black soils (~`10%` of AP cotton area). Includes the validated V2 pilot tile in **SPSR Nellore (`T44PLA`)**. Critical confusion with **Paddy**, **Maize**, **Groundnut**, and **Horticulture/Orchards**. |
| **P3 — Low Production & Negative Controls (9 Districts)** | Parvathipuram Manyam, Alluri Sitharama Raju, Srikakulam, Vizianagaram, Kakinada, Tirupati, West Godavari, Dr. B.R. Ambedkar Konaseema, Visakhapatnam | `75` Cotton / `75` Non-Cotton / `30` Field Polygons | Tribal agency uplands (rainfed cotton pockets in Manyam/ASR) + Godavari/North-Coastal delta negative controls dominated by **Paddy**, **Coconut/Plantation**, **Sugarcane**, and **Aquaculture** to suppress false positives statewide. |

### Mandatory Competing-Crop Representation in `verified_non_cotton/`
In Andhra Pradesh, a binary classifier trained only on Cotton vs. generic background fails because **Chilli**, **Redgram**, and **Maize** share overlapping Kharif planting windows (`Jun–Aug`) and canopy closure (`Sep–Nov`). Therefore, `verified_non_cotton/` must explicitly sample all seven non-cotton classes:
- **`Chilli`** (`crop_class_code = 4`): Crucial in Guntur, Palnadu, Prakasam, Kurnool, Nandyal (transplanted Jul–Aug, green canopy through Dec–Jan).
- **`Redgram`** (`crop_class_code = 6`): Crucial in Kurnool, Anantapur, Palnadu, Prakasam (often intercropped or grown adjacent to cotton; flowers Nov–Dec).
- **`Groundnut`** (`crop_class_code = 5`): Crucial in Anantapur, Sri Sathya Sai, Kurnool, YSR Kadapa, Chittoor (harvester-pulled Sep–Oct, leaving bare soil in `W3`/`W4`).
- **`Maize`** (`crop_class_code = 3`): Crucial in Kurnool, Nandyal, NTR, Eluru, Vizianagaram (rapid early `W1`/`W2` NDVI spike, harvested by Oct).
- **`Paddy`** (`crop_class_code = 2`): Dominant across Godavari/Krishna/Penna deltas and tank commands (distinct low `NDWI`/`LSWI` waterlogged signature in `W1`/`W2`).
- **`Other crop`** (`crop_class_code = 7`): Castor, Sorghum (Jowar), Bajra, Sugarcane, Turmeric, Tobacco, Orchards.
- **`Fallow`** (`crop_class_code = 8`): Current Kharif fallow / weed-covered uncultivated black cotton soil and barren scrub.

---

## 5. Strict Anti-Leakage Spatial Split Protocol (`TRAIN` / `VAL` / `TEST`)

Random point-level or pixel-level splitting (`train_test_split`) in remote sensing causes severe spatial autocorrelation leakage (adjacent pixels or points from the same village fall in both train and test sets, inflating accuracy by `10–25%`).

To guarantee geographically independent evaluation, `ap_cotton_gt_v1` enforces a **three-level hierarchical spatial block split** (Gate G8 in `validate_and_prepare_gt_v1.py`):
1. **Primary Grouping Unit — Mandal & `10 km × 10 km` Equal-Area Block (`EPSG:6933`):**
   - Every sample is deterministically assigned a `spatial_block_10km_id` (`AP_BLK10K_E####_N####`) in `EPSG:6933` alongside its administrative `mandal`.
   - Entire `10 km × 10 km` spatial blocks and entire mandals are assigned atomically to `TRAIN` (`70%`), `VAL` (`15%`), or `TEST` (`15%`), stratified by Agro-Climatic Zone and Production Tier (`P1/P2/P3`).
2. **Zero Shared Field / Village / Mandal Rule:**
   - Multiple samples from the same agricultural field parcel, village, or `10 km` block **never** cross between `TRAIN`, `VAL`, and `TEST`.
3. **Mandatory `1,000 m` (`1 km`) Inter-Split Buffer Zone:**
   - Gate G8 builds a `cKDTree` in `EPSG:6933` metres and rejects/quarantines any `TRAIN`, `VAL`, or `TEST` sample located within `1,000 m` of a sample belonging to a different split.
4. **Intra-Season Minimum Point Separation (`30 m`):**
   - Gate G3 flags duplicate or near-duplicate point observations closer than `30 m` (`3` Sentinel-2 `10 m` pixels) within the same agricultural season.
