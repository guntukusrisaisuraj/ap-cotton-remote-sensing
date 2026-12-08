# Official Source Access & Provenance Audit (`AP_SOURCE_ACCESS_AUDIT.md`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Task:** Task 5 — Phase 2 Official Source Access Investigation  
**Versioned Workspace:** `ground_truth/ap_cotton_gt_v1/task5_acquisition_v1_20261115/`  
**Machine-Readable Companion Table:** `AP_SOURCE_ACCESS_STATUS.csv`  
**Audit Date:** `2026-11-15`

---

## 1. Executive Summary & Strict Non-Fabrication Declaration

An exhaustive investigation was conducted across all six official government, agricultural university, national research institute, district field-survey, and open-access geospatial data sources for Andhra Pradesh.

### Key Findings
- **Actual Independently Verified AP Cotton Records Currently Accessible in Workspace:** **`0`**
- **Actual Independently Verified AP Non-Cotton Records Currently Accessible in Workspace:** **`0`**
- **Actual Independently Verified AP Field-Boundary Polygons Currently Accessible in Workspace:** **`0`**
- **Why Zero Records Are Currently Ingested:**
  1. Field-level georeferenced crop registries in Andhra Pradesh (**e-Panta** and **DES AP Crop Cutting Experiments**) capture GPS coordinates and geo-tagged field photographs internally, but are **restricted government databases** protected by role-based authentication and farmer privacy regulations (Aadhaar Act / DPDP Act 2023). Public portals expose only aggregate district/mandal statistics or require individual farmer Aadhaar/Survey lookup.
  2. Agricultural research station plot logs (**ANGRAU RARS Lam & RARS Nandyal** and **ICAR-CICR**) publish agronomic and pest advisories publicly as PDF bulletins without field-level GPS coordinates; obtaining plot-level GIS coordinates requires a formal inter-institutional Memorandum of Understanding (MoU) or collaborative data request.
  3. Open public remote-sensing datasets (**AgriFieldNet India Competition**, **NRSC Bhuvan**, **ESA WorldCereal**, **MoAFW UPAg/APY**) contain **zero (`0`)** field-verified Andhra Pradesh Kharif Cotton vs. Competing Crop (`Chilli`, `Redgram`, `Groundnut`, `Maize`, `Paddy`) field polygons for 2023–25. Furthermore, the legacy workspace dataset `cotton_samples.geojson` (`2,983` records) is located 100% in **Xinjiang, China** (`0.0%` overlap with Andhra Pradesh).

> **Governance Commitment:** In accordance with Task 5 rules, **no access to restricted databases is claimed**, **no records or coordinates have been fabricated**, and **no aggregate district/mandal acreage statistics have been converted into pixel or field labels**.

---

## 2. Source-by-Source Technical Investigation

### Source 1: *e-Panta* Andhra Pradesh (Digital Crop Booking System / Rythu Bharosa Kendras)
- **Source ID:** `AP_SRC_01`
- **Managing Authority:** Department of Agriculture, Government of Andhra Pradesh (`https://epanta.ap.gov.in/` | `https://karshak.ap.gov.in/`)
- **Georeferenced Observations Included?**
  - **YES (Internal Database):** Village Agriculture Assistants (VAAs) and Village Horticulture Assistants (VHAs) at Rythu Bharosa Kendras (RBKs) walk to each agricultural parcel during the Kharif/Rabi crop booking window (`July–October` for Kharif) and capture an in-field GPS point coordinate (`latitude`, `longitude`) + geo-tagged crop photograph via the *e-Panta* mobile app, linked to the Webland revenue survey/LP number.
  - **NO (Public Web Portal):** Publicly accessible pages do not provide bulk CSV/GeoJSON/Shapefile downloads of field coordinates.
- **Field-Level Crop Labels Available?**
  - **YES (Internal Database):** Captures exact crop name (`Cotton`, `Paddy`, `Maize`, `Chilli`, `Groundnut`, `Redgram`, etc.), variety/hybrid, sowing date, irrigated vs. rainfed status, and booked extent in acres.
- **Only District or Mandal Statistics Publicly Available?**
  - **YES:** Publicly released summaries report only aggregate booked acreage at the District or Mandal level.
- **Relevant Agricultural Years:** Kharif & Rabi `2020-21`, `2021-22`, `2022-23`, `2023-24`, and `2024-25`.
- **Crop Coverage:** All 8 verified crop classes in our schema (`Cotton`, `Paddy`, `Maize`, `Chilli`, `Groundnut`, `Redgram`, `Other crop`, `Fallow`).
- **Access Restrictions:** `RESTRICTED_GOVERNMENT_PORTAL` (Requires state department RBK/MAO/ADA/DAO credentials or State IT Cell database export).
- **Contact / Application Process:** Submit an official institutional request / MoU to the **Special Commissioner of Agriculture, Commissionerate of Agriculture, Old Mirchi Yard, Nallapadu Road, Chuttugunta, Guntur – 522004, Andhra Pradesh**, requesting an anonymized research extract (`sample_id`, `district`, `mandal`, `village`, `survey_no`, `latitude`, `longitude`, `crop_name`, `sowing_date`, `irrigation_status`) for Kharif `2023-24` and `2024-25`.
- **Data-Use & Privacy Limitations:** Under the Digital Personal Data Protection (DPDP) Act 2023 and Aadhaar regulations, farmer names, mobile numbers, Aadhaar numbers/hashes, and bank/pattadar details must be excluded prior to data transfer.
- **Actual Records Acquired to Date:** **`0`**

---

### Source 2: Directorate of Economics and Statistics (DES AP) — Crop Cutting Experiments (CCE)
- **Source ID:** `AP_SRC_02`
- **Managing Authority:** Directorate of Economics and Statistics (DES), Government of Andhra Pradesh (`https://des.ap.gov.in/`) & PMFBY National Crop Insurance Portal (`https://pmfby.gov.in/`)
- **Georeferenced Observations Included?**
  - **YES (Internal CCE Agri App Microdata):** Field officers conducting General Crop Estimation Surveys (GCES) and Pradhan Mantri Fasal Bima Yojana (PMFBY) Crop Cutting Experiments capture the 4 corner GPS coordinates and center point of each `5 m × 5 m` harvest plot along with timestamped photos of plot demarcation and kapas weighing.
  - **NO (Public DES Publications):** Publicly downloadable PDF reports (*Season and Crop Coverage Report*, *Statistical Abstract of Andhra Pradesh*, *Agricultural Statistics at a Glance*) contain zero point coordinates or field polygons.
- **Field-Level Crop Labels Available?**
  - **YES (Internal Microdata):** Confirmed harvested crop identity, picking date (`W4: Dec–Jan` for cotton), and wet/dry yield.
- **Only District or Mandal Statistics Publicly Available?**
  - **YES:** Public DES AP tables provide only aggregate District-level (and selected Mandal-level) sown area (`hectares`), yield (`kg/ha` or `lint bales`), and production.
- **Relevant Agricultural Years:** Kharif `2020-21` through `2024-25`.
- **Crop Coverage:** Major notified crops across AP: `Cotton`, `Paddy`, `Maize`, `Groundnut`, `Redgram`, `Chilli`, `Jowar`, `Bajra`, `Blackgram`.
- **Access Restrictions:** `RESTRICTED_STATISTICAL_MICRODATA` for plot-level GPS records; `OPEN_PUBLIC_REFERENCE` for aggregate district tables (stored in `district_statistics/`).
- **Contact / Application Process:** Formal application to the **Director, Directorate of Economics and Statistics, Government of Andhra Pradesh, Gollapudi / Vijayawada**, under the National Data Sharing and Accessibility Policy (NDSAP) requesting anonymized GCES/CCE plot coordinates for scientific remote-sensing validation.
- **Data-Use & Privacy Limitations:** Published district/mandal statistics must **never** be converted into synthetic pixel or field labels. Plot-level CCE coordinates cannot be redistributed publicly without written DES clearance.
- **Actual Records Acquired to Date:** **`0` field-level records** (`26` aggregate district reference rows stored strictly in `district_statistics/`).

---

### Source 3: ANGRAU Regional Agricultural Research Stations (Including RARS Lam & RARS Nandyal)
- **Source ID:** `AP_SRC_03`
- **Managing Authority:** Acharya N.G. Ranga Agricultural University (ANGRAU), Lam, Guntur (`https://angrau.ac.in/`)
- **Georeferenced Observations Included?**
  - **PARTIAL (Internal Trial & FLD Registers):**
    - **RARS Lam (Guntur District, Krishna Zone)** and **RARS Nandyal (Nandyal District, Scarce Rainfall Zone)** are the two principal All-India Coordinated Research Project (AICRP) on Cotton centers in Andhra Pradesh.
    - Experimental station blocks at Lam (`~16.36°N, 80.43°E`) and Nandyal (`~15.48°N, 78.48°E`) and Frontline Demonstration (FLD) farmer fields have recorded plot histories, but sub-plot GIS boundaries and farmer FLD GPS tables are maintained internally by station scientists and are not published as open GIS files on `angrau.ac.in`.
- **Field-Level Crop Labels Available?**
  - **YES (Internal Station Registers):** Records exact crop (`Cotton` Bt hybrids/HDPS, `Chilli`, `Redgram`, `Bengalgram`, `Sorghum`, `Maize`, `Paddy`), sowing date (`W1`), 50% flowering (`W2`/`W3`), boll bursting/picking (`W4`), and spacing.
- **Only District or Mandal Statistics Publicly Available?**
  - **NO:** Public ANGRAU *Vyavasaya Panchangam* and weekly agro-advisories provide zonal agronomic recommendations and crop calendars, not georeferenced plot tables.
- **Relevant Agricultural Years:** Kharif `2021-22` to `2024-25`.
- **Crop Coverage:** `Cotton`, `Chilli`, `Redgram`, `Groundnut`, `Maize`, `Paddy`, `Other crop` (pulses/millets).
- **Access Restrictions:** `INSTITUTIONAL_RESEARCH_COLLABORATION_REQUIRED`.
- **Contact / Application Process:** Submit a Collaborative Academic Data Request to the **Director of Research, ANGRAU Administrative Office, Lam, Guntur – 522034**, and the **Associate Director of Research (ADR) / Principal Scientist (Cotton)** at RARS Lam and RARS Nandyal.
- **Data-Use & Privacy Limitations:** Requires academic co-authorship/acknowledgment; pre-release breeding trial codes and private farmer identities are restricted.
- **Actual Records Acquired to Date:** **`0`**

---

### Source 4: ICAR – Central Institute for Cotton Research (ICAR-CICR)
- **Source ID:** `AP_SRC_04`
- **Managing Authority:** ICAR – Central Institute for Cotton Research (`https://cicr.icar.gov.in/`)
- **Georeferenced Observations Included?**
  - **NO in Public Weekly Advisories:** Public weekly PDF advisories on `cicr.icar.gov.in` summarize crop phenology stage (`vegetative`, `squaring`, `flowering`, `boll development`, `picking`) and pest incidence (Pink Bollworm, Jassids, Thrips, Whitefly) at the district level for Guntur, Palnadu, Prakasam, Kurnool, and Anantapur.
  - **YES in Internal AICRP/Pest Surveillance Database:** Field scouts log GPS coordinates of fixed and roving survey plots into the internal ICAR surveillance system.
- **Field-Level Crop Labels Available?**
  - **NO in Public Documents; YES in Internal Scouting Database.**
- **Only District or Mandal Statistics Publicly Available?**
  - **YES:** Public advisories report only district-level stage and pest-threshold summaries.
- **Relevant Agricultural Years:** Kharif `2022-23` to `2024-25`.
- **Crop Coverage:** `Cotton` (exclusively).
- **Access Restrictions:** `RESTRICTED_INTERNAL_SCOUTING_DB`.
- **Contact / Application Process:** Written request to the **Director, ICAR-CICR, Shankar Nagar PO, Nagpur – 440010, Maharashtra**, under ICAR Data Management Guidelines.
- **Data-Use & Privacy Limitations:** Public advisories are valuable for verifying seasonal window definitions (`W1..W4`), but cannot be used to infer or synthesize field coordinates.
- **Actual Records Acquired to Date:** **`0`**

---

### Source 5: District Agriculture Officer (DAO) Field-Survey Records & Project Collection Workflow
- **Source ID:** `AP_SRC_05`
- **Managing Authority:** District Agriculture Offices across the 26 AP Districts (Joint Directors of Agriculture / DAOs / Mandal Agricultural Officers) & Project Field Survey Teams
- **Georeferenced Observations Included?**
  - **YES (When Executed via Field Campaign):** Captures high-accuracy (`<= 5 m`) GNSS coordinates at least `20 m` inside the field boundary (`>= 2` Sentinel-2 `10 m` pixels from bund edges) plus 4-directional geo-tagged photographs.
- **Field-Level Crop Labels Available?**
  - **YES:** All 9 canonical classes (`Cotton`, `Paddy`, `Maize`, `Chilli`, `Groundnut`, `Redgram`, `Other crop`, `Fallow`, `Unknown / unverified`).
- **Only District or Mandal Statistics Publicly Available?**
  - **NO:** Direct field surveys collect point and polygon observations at the individual parcel level. However, no external DAO field-survey dataset has been uploaded into this workspace yet.
- **Relevant Agricultural Years:** Kharif `2023-24`, `2024-25`, and ongoing campaigns.
- **Access Restrictions:** `INTERNAL_FIELD_CAMPAIGN_OR_DAO_AUTHORIZATION`.
- **Contact / Application Process:** Deploy the standardized Task 5 collection package (`AP_GROUND_TRUTH_COLLECTION_PROTOCOL.md` and `collection_workflow/ap_26_districts_ground_truth_collection_template_v1.csv`) to field enumerators in P1 districts (`Kurnool`, `Nandyal`, `Palnadu`, `Guntur`, `Prakasam`, `Anantapur`, `YSR Kadapa`, `Bapatla`, `Sri Sathya Sai`), or obtain official Mandal Agricultural Officer (MAO) verified crop verification logs through the District Collectorate / JDA office.
- **Data-Use & Privacy Limitations:** Enumerators must omit farmer PII (names/phone numbers) and record only geospatial, agronomic, and photographic evidence.
- **Actual Records Acquired to Date:** **`0`**

---

### Source 6: Legitimate Public Agricultural Datasets with Potential AP Coverage
- **Source ID:** `AP_SRC_06`
- **Datasets Investigated:**
  1. **AgriFieldNet India Competition Dataset (Radiant Earth MLHub):** Contains `7,081` field polygons across Uttar Pradesh, Bihar, Odisha, Maharashtra, and Rajasthan (`2020–2021`). **Zero (`0`) tiles or polygons intersect Andhra Pradesh**, and Cotton is not among its primary labeled competition classes.
  2. **Legacy Workspace `cotton_samples.geojson` (`2,983` points) & `central_asia_crop_labels_cotton_features.geojson` (`4,029` polygons):** Located 100% in **Xinjiang, China** (`40°N–42°N, 79°E–84°E`). Automatically rejected by Gate G7 (`OUTSIDE_ANDHRA_PRADESH`).
  3. **ESA WorldCereal 10m & NRSC Bhuvan LuluC / Cropland Layers:** Provide general cropland / irrigation masks (`annual cropland` vs `non-cropland`), not verified field-level Kharif Cotton vs. Chilli/Redgram labels for Andhra Pradesh.
  4. **MoAFW UPAg (`https://upag.gov.in/`) & APY Portal (`https://aps.dac.gov.in/`):** Provide official District-level Area, Production, and Yield (APY) statistics across Andhra Pradesh, which contain **no georeferenced field observations** and are restricted to `district_statistics/` for macro validation.
- **Actual Verified AP Field Records Acquired from Public Catalogs:** **`0`**
