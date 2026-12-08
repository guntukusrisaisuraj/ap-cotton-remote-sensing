# AP Pilot District Selection — Task 6 Ground-Truth Collection Campaign

- **Workspace:** [`ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/)
- **Source Matrix:** [`pilot_selection/p1_districts_pilot_suitability_matrix.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/pilot_selection/p1_districts_pilot_suitability_matrix.csv)
- **Baseline Coverage Inventory:** [`AP_GROUND_TRUTH_COVERAGE_REPORT.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/AP_GROUND_TRUTH_COVERAGE_REPORT.csv)
- **Date:** `2026-11-15`

---

## 1. Executive Summary

To launch the first real-world Andhra Pradesh cotton and non-cotton ground-truth collection campaign under Task 6, all **9 Priority-1 (`P1_CORE_COTTON`)** districts from [`AP_GROUND_TRUTH_COVERAGE_REPORT.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/AP_GROUND_TRUTH_COVERAGE_REPORT.csv) were evaluated across five operational criteria:

1. **Availability of accessible cotton fields** (`20%` weight)
2. **Availability of major competing non-cotton crops** (`20%` weight — Chilli, Redgram, Groundnut, Maize, Paddy, and Fallow)
3. **Overlap with existing V2 multi-temporal pilot imagery** (`30%` weight — immediate `10 m` 74-band rasterization and alignment readiness without requiring new statewide GEE exports)
4. **Proximity to agricultural offices or research stations** (`15%` weight — ANGRAU RARS/ARS/KVK and District Agriculture Officer support)
5. **Ability to collect geographically separated mandals/blocks** (`15%` weight — supporting the `10 km` equal-area block + `1 km` inter-split buffer protocol)

### Primary Immediate Pilot District Selection
- **Selected Primary Immediate Pilot District:** **YSR Kadapa (`AP_D07`, Composite Score: `94/100`)**
  - **Why YSR Kadapa is Selected First:** YSR Kadapa is the **only P1 Core Cotton district** that currently possesses both:
    1. A locally generated, independently QA-certified **V2 74-band `10 m` Sentinel-2 multi-temporal feature stack** ([`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif), `EPSG:32643`, `20 PASS / 0 WARNING / 0 FAIL` in Task 3), enabling immediate field-boundary digitization (`>= 4` interior `10 m` pixels) and exact-grid raster alignment testing (`128 × 128` chip at `(600000.0, 1598720.0, 601280.0, 1600000.0)` in `EPSG:32643`).
    2. **`127` pre-identified unverified in-state candidate coordinates** (`76` directly inside the `T43PHS` pilot chip and `51` distributed across the wider `T43PHS` tile in Proddatur, Jammalamadugu, Mylavaram, and Muddanur mandals), which serve strictly as **Class `0` navigation waypoints** for physical field verification.

### Co-Primary Expansion & Research-Station Anchor Districts
- **Kurnool (`AP_D13`, Score: `89/100`):** Highest cotton acreage in Andhra Pradesh (`~2.35 lakh ha` in Adoni, Yemmiganur, Mantralayam, Pattikonda, and Alur mandals); selected as the primary high-density expansion district once `T43PGS`/`T43PGT` V2 stacks are exported.
- **Nandyal (`AP_D14`, Score: `88/100`):** Home to **ANGRAU Regional Agricultural Research Station (RARS) Nandyal** (state leader in cotton and pulse agronomy) and shares Sentinel-2 tile **`T43PHS`** along its southern border (Koilkuntla / Banaganapalle corridor) with YSR Kadapa.
- **Guntur (`AP_D11`, Score: `88/100`):** Home to **ANGRAU RARS Lam (Guntur)** and the **Commissionerate of Agriculture (Guntur)**, offering the richest Cotton vs. Chilli vs. Redgram spectral confusion testbed in Central Coastal AP.

---

## 2. Multi-Criteria Evaluation Matrix (All 9 P1 Core Cotton Districts)

Full machine-readable table: [`pilot_selection/p1_districts_pilot_suitability_matrix.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/pilot_selection/p1_districts_pilot_suitability_matrix.csv).

| District ID | District Name | Agro-Climatic Zone | Sentinel-2 Tiles | Local V2 74-Band Stack Ready? | Pre-Identified Waypoints (`Class 0`) | Access Score | Competing Crop Score | V2 Overlap Score | Institutional Score | Spatial Separation Score | **Weighted Composite (`/100`)** | Pilot Role Designation |
| :--- | :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`AP_D07`** | **YSR Kadapa** | Rayalaseema | `T43PHS`, `T44PKV` | **YES (`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`)** | **`127`** (`76` in chip + `51` tile) | `88` | `92` | **`100`** | `90` | `95` | **`94.0`** | **PRIMARY_IMMEDIATE_PILOT_DISTRICT** |
| **`AP_D13`** | **Kurnool** | Rayalaseema | `T43PGS`, `T43PGT`, `T43PHS` | Partial (`T43PHS` border; main tiles pending export) | `0` | **`98`** | **`96`** | `75` | `92` | **`98`** | **`89.8`** | **CO_PRIMARY_EXPANSION_DISTRICT_HIGHEST_ACREAGE** |
| **`AP_D14`** | **Nandyal** | Rayalaseema | `T43PGT`, `T43PHS`, `T44PKV` | Shares `T43PHS` tile footprint | `0` | `94` | `95` | `78` | **`96`** | `95` | **`88.8`** | **CO_PRIMARY_RESEARCH_STATION_ANCHOR_RARS_NANDYAL** |
| **`AP_D11`** | **Guntur** | Central Coastal | `T44QKE`, `T44QKF` | Pending `T44QKE`/`T44QKF` export | `0` | `95` | **`98`** | `70` | **`100`** | `92` | **`88.4`** | **CO_PRIMARY_RESEARCH_STATION_ANCHOR_RARS_LAM** |
| `AP_D12` | Palnadu | Central Coastal | `T44QKE`, `T43PHT` | Pending export | `0` | `96` | `96` | `68` | `88` | `94` | `86.1` | `SECONDARY_P1_EXPANSION` |
| `AP_D15` | Anantapuramu | Rayalaseema | `T43PGR`, `T43PGS`, `T43PHR` | Pending export | `0` | `92` | `94` | `65` | `92` | `96` | `84.9` | `SECONDARY_P1_EXPANSION` |
| `AP_D10` | Prakasam | Central Coastal | `T44PKV`, `T44QKE` | Pending export | `0` | `90` | `93` | `65` | `86` | `94` | `83.1` | `SECONDARY_P1_EXPANSION` |
| `AP_D08` | NTR | Central Coastal | `T44QKE`, `T44QKF` | Pending export | `0` | `91` | `92` | `65` | `85` | `90` | `82.4` | `SECONDARY_P1_EXPANSION` |
| `AP_D09` | Krishna | Central Coastal | `T44QKE`, `T44QKF` | Pending export | `0` | `86` | `90` | `65` | `85` | `88` | `80.7` | `SECONDARY_P1_EXPANSION` |

> [!NOTE]
> **Role of SPSR Nellore (`AP_D17`, `P2_SECONDARY`):** SPSR Nellore also has a local V2 74-band pilot stack ([`NELLORE_PILOT_T44PKU_multitemporal_10m_stack.tif`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/data/gee_multitemporal_v2/composites/NELLORE_PILOT_T44PKU_multitemporal_10m_stack.tif)) and `26` unverified candidate coordinates (`13` inside the `T44PKU` chip and `13` across the tile). Because Nellore is a `P2_SECONDARY` coastal district, it is designated as a **Supplementary Coastal Non-Cotton & Irrigated Rice/Aquaculture Control Site**, while **YSR Kadapa (`AP_D07`)** serves as the **P1 Core Cotton Pilot District**.

---

## 3. Target Mandals, Crop Calendar, and Competing Crops in YSR Kadapa (`AP_D07`)

### 3.1 Geographically Separated Target Mandals (`>= 10 km` Inter-Block Separation)
To satisfy the Phase 1 refined spatial split design (`10 km` equal-area blocks + `1 km` inter-split buffer), field collection in YSR Kadapa is organized across four distinct mandal clusters along the Kundu and Penna river black-cotton soil belt (`Sentinel-2 Tile T43PHS`):

1. **Cluster A — Jammalamadugu Mandal (`Block JMD`, NW Corridor):**
   - **Agro-Ecology:** Deep black vertisols along the Penna–Kundu confluence; rainfed and canal-supplemented Bt Cotton, Redgram, Groundnut, and Bengalgram (Rabi follow-on).
   - **Target Allocation:** `12` Cotton fields + `20` Non-Cotton fields across `4` distinct `10 km` spatial blocks.
2. **Cluster B — Mylavaram Mandal (`Block MYL`, North-Central Corridor):**
   - **Agro-Ecology:** Black and mixed red-black soils around Mylavaram reservoir; contains the **`128 × 128` (`1.28 km × 1.28 km`) V2 pilot chip (`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`)** and `76` pre-identified unverified waypoints.
   - **Target Allocation:** `12` Cotton fields + `20` Non-Cotton fields.
3. **Cluster C — Proddatur & Rajupalem Mandals (`Block PRD`, East Corridor):**
   - **Agro-Ecology:** High-input irrigated and rainfed cropping belt with Cotton, Chilli, Maize, Turmeric, and Paddy.
   - **Target Allocation:** `10` Cotton fields + `16` Non-Cotton fields.
4. **Cluster D — Muddanur & Kondapuram Mandals (`Block MDN`, South-West Corridor):**
   - **Agro-Ecology:** Dryland rainfed Cotton, Groundnut, Redgram, and Bare/Kharif Fallow control plots.
   - **Target Allocation:** `6` Cotton fields + `14` Non-Cotton fields.

### 3.2 Pilot Sample Quota (`110` Verified Fields Minimum for Initial Pilot Campaign)
Matches the exact 8-class schema (`0` unverified excluded from supervised sets; classes `1`–`8` verified):

| Class Code | Class Name | Minimum Verified Pilot Fields (YSR Kadapa) | Primary Target Mandals | Spectral & Phenological Role |
| :---: | :--- | :---: | :--- | :--- |
| **`1`** | `Cotton` | **`40` fields** (`>= 25` polygons) | Jammalamadugu, Mylavaram, Proddatur, Muddanur | Target class: June–July sowing (`W1`), Aug–Sep squaring (`W2`), Oct–Nov peak flowering/bolls (`W3`), Dec–Jan senescence/picking (`W4`) |
| **`2`** | `Chilli` | **`12` fields** (`>= 8` polygons) | Proddatur, Mylavaram | Primary late-Kharif spectral confuser (stays green through Dec–Jan `W4` unlike Cotton) |
| **`3`** | `Redgram` | **`12` fields** (`>= 8` polygons) | Jammalamadugu, Muddanur | Long-duration pulse confuser (`160–180` days; woody erect branching canopy) |
| **`4`** | `Groundnut` | **`12` fields** (`>= 8` polygons) | Muddanur, Jammalamadugu | Early Kharif low-canopy oilseed (`100–110` days; harvested by Oct `W3`) |
| **`5`** | `Maize` | **`10` fields** (`>= 6` polygons) | Proddatur, Rajupalem | C4 cereal with steep `W2` red-edge peak and early harvest (`Sep–Oct`) |
| **`6`** | `Paddy` | **`10` fields** (`>= 6` polygons) | Penna/Kundu canal command (Proddatur/Mylavaram) | Flooded transplanting signature (low `W1/W2` SWIR `B11/B12`, high LSWI) |
| **`7`** | `Other_Crop` | **`7` fields** (`>= 4` polygons) | All 4 clusters (Sorghum/Jowar, Bajra, Sunflower, Castor) | Regional secondary crop controls |
| **`8`** | `Fallow_NonCrop` | **`7` fields** (`>= 4` polygons) | All 4 clusters (Kharif fallow, scrub, farm ponds, rock outcrops) | Bare soil and non-agricultural background control |
| **Total** | **All 8 Verified Classes** | **`110` verified fields** (`>= 65` digitized polygons) | **4 Mandal Clusters (`>= 12` `10 km` blocks)** | **Full 8-class representation across `TRAIN`, `VAL`, and `TEST`** |

---

## 4. Expected Access Pathways & Institutional Anchors (Zero Assumed Restricted Access)

> [!IMPORTANT]
> **Strict Data Integrity Disclosure:**
> No restricted official records (*e-Panta* farmer booking databases, DES CCE plot-level schedules, or unpublished ANGRAU/ICAR station maps) are assumed to be available in advance. The YSR Kadapa pilot campaign is designed to execute **100% independently via public-roadside and consenting-farmer GNSS field surveys (`AP_SRC_05`)** paired with **QGIS `10 m` field-boundary digitization (`AP_SRC_06`)**, while formal institutional requests (see [`AP_OFFICIAL_DATA_REQUEST_DRAFTS.md`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_OFFICIAL_DATA_REQUEST_DRAFTS.md)) are processed in parallel.

1. **Direct Field Survey Pathway (`AP_SRC_05`, Immediately Executable):**
   - Field enumerators navigate public rural roads across Jammalamadugu, Mylavaram, Proddatur, and Muddanur mandals using the `76` in-chip (`pilot_unverified_scouting_waypoints_76`) and `51` tile-wide waypoints as navigation targets, collecting GNSS coordinates (`<= 5 m` accuracy), 5 geo-tagged photos per field, and in-person crop verification.
2. **ANGRAU Local Research & Extension Anchors (`AP_SRC_03`, Formal Request Prepared):**
   - **Krishi Vigyan Kendra (KVK) Utukur, Kadapa** and **Agricultural Research Station (ARS) Utukur, Kadapa** for local agronomic calendar verification.
   - **ANGRAU RARS Nandyal** (located immediately north along NH-40 within the same `T43PHS` Sentinel-2 tile footprint) for research-plot boundary sharing.
3. **District Agriculture Officer (DAO) YSR Kadapa (`AP_SRC_05`, Formal Request Prepared):**
   - Optional introductory letter to Mandal Agriculture Officers (MAOs) and Rythu Seva Kendra (RSK / RBK) Village Agriculture Assistants in Jammalamadugu, Mylavaram, Proddatur, and Muddanur to accompany field teams during survey walks.
