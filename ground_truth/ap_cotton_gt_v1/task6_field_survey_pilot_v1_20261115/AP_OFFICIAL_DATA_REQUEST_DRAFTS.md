# AP Official Data Request Drafts — Task 6 Institutional Outreach Package

- **Workspace:** [`ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/)
- **Source Inventory Reference:** [`AP_RECONCILED_8_SOURCE_INVENTORY_V6.csv`](file:///d:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/ground_truth/ap_cotton_gt_v1/task6_field_survey_pilot_v1_20261115/AP_RECONCILED_8_SOURCE_INVENTORY_V6.csv)
- **Date Prepared:** `2026-11-15`
- **Status:** **`DRAFT_ONLY — NO REQUESTS SENT AND NO RESTRICTED ACCESS CLAIMED`**

> [!IMPORTANT]
> **Explicit Integrity & Status Declaration:**
> 1. **Draft Status Only:** The five letters and data-request schedules below are **prepared draft templates** ready for review, institutional letterhead formatting, and signature by the Principal Investigator / Project Director. **No external communication has been transmitted, and no restricted government or university dataset is claimed to be in our possession.**
> 2. **Clear Separation of Public vs. Restricted Data:** Each draft explicitly distinguishes between publicly available publications (which require no approval) and restricted plot/field-level geospatial records (which require formal departmental authorization).
> 3. **Zero PII Request Policy:** Every draft explicitly instructs the providing agency to **strip all farmer Aadhaar numbers, mobile phone numbers, Pattadar names, and bank details** before sharing any anonymized crop-location records.

---

## Draft 1 — Request for Anonymized *e-Panta* (`Karshak`) Geo-Tagged Crop Booking Extract (`AP_SRC_01`)

- **Target Authority:** Special Commissioner of Agriculture, Commissionerate of Agriculture, Government of Andhra Pradesh, Old Mirchi Yard, Chuttugunta, Guntur – 522004, Andhra Pradesh.
- **Public vs. Restricted Distinction:**
  - *Publicly Available:* Portal home page (`https://karshak.ap.gov.in/epanta/`) and aggregate press summaries.
  - *Restricted (Requested Here):* Anonymized, non-PII field-level crop booking coordinates (`latitude`, `longitude`), verified crop code, sowing window, and VAA/VRO photo-verification status flag.

```text
DRAFT LETTER — DO NOT TRANSMIT WITHOUT PI SIGNATURE & INSTITUTIONAL LETTERHEAD

Ref No.: APCOTTON/V2/GT-REQ/2026/01
Date: [Insert Date]

To
The Special Commissioner of Agriculture,
Commissionerate of Agriculture, Government of Andhra Pradesh,
Old Mirchi Yard, Nallapadu Road, Chuttugunta,
Guntur – 522 004, Andhra Pradesh.

Subject: Request for Anonymized, Non-PII Geo-Tagged Crop Verification Extract from e-Panta (Karshak) for Kharif 2024–2025 / 2025–2026 to Support Sentinel-2 Remote Sensing Research on Cotton Acreage Estimation in Andhra Pradesh.

Respected Sir / Madam,

We are conducting an applied satellite remote sensing research project titled "Andhra Pradesh Statewide Cotton Detection and Acreage Estimation Using Multi-Temporal 10 m Sentinel-2 Imagery." The objective of this study is to develop an open, rigorously validated multi-temporal crop classification framework capable of distinguishing Cotton from competing Kharif crops (Chilli, Redgram, Groundnut, Maize, and Paddy) across all 26 districts of Andhra Pradesh, beginning with a pilot validation in YSR Kadapa, Kurnool, Nandyal, and Guntur districts.

To calibrate and independently validate our 10 m satellite crop masks against ground truth without collecting or storing any personal farmer data, we respectfully request permission to receive a strictly anonymized research extract of VAA/VRO-verified e-Panta crop booking records for Kharif 2024–2025 (and/or Kharif 2025–2026) covering the following Priority-1 cotton districts:
  1. YSR Kadapa ( specifically Jammalamadugu, Mylavaram, Proddatur, and Muddanur mandals)
  2. Kurnool (Adoni, Yemmiganur, Mantralayam, and Pattikonda mandals)
  3. Nandyal (Nandyal, Banaganapalle, and Koilkuntla mandals)
  4. Guntur & Palnadu (Tadikonda, Prathipadu, Sattenapalle, and Narasaraopet mandals)

Requested Non-PII Data Fields Only:
  - Anonymized Record / Survey Parcel Hash ID (non-reversible)
  - District Name and Mandal Name
  - Village Name (optional)
  - Crop Season (Kharif) and Crop Year (2024-25 / 2025-26)
  - Recorded Crop Name / Crop Variety Category (Cotton, Chilli, Redgram, Groundnut, Maize, Paddy, Other)
  - Irrigation Type (Rainfed / Irrigated) and Approximate Sowing Week/Month
  - Geo-Tag Latitude and Longitude (WGS84 / EPSG:4326) and GNSS Accuracy (m), if logged
  - VAA / MAO e-Panta Verification Status Flag (Verified / Pending)

Strict Privacy & Data Protection Undertaking:
We explicitly request that ALL Personally Identifiable Information (PII)—including Farmer Name, Father's Name, Aadhaar Number, Mobile Phone Number, Bank Account Details, and Khata/Passbook Numbers—be completely excluded prior to export. Our research team will use the anonymized coordinates solely for non-commercial scientific calibration of Sentinel-2 crop classification models and will share all resulting district-level accuracy reports and technical findings with the Commissionerate of Agriculture.

We would be grateful for an opportunity to present our multi-temporal validation methodology in person or via video conference at your convenience.

Yours faithfully,

[Signature]
[Name & Designation of Principal Investigator]
[Institution / Organization Name & Address]
[Contact Email & Official Telephone]
```

---

## Draft 2 — Request for DES AP Crop Cutting Experiment (CCE) Plot Microdata & Mandal Acreage Tables (`AP_SRC_02`)

- **Target Authority:** Director, Directorate of Economics and Statistics (DES), Government of Andhra Pradesh, Gollapudi, Vijayawada – 521225, Andhra Pradesh.
- **Public vs. Restricted Distinction:**
  - *Publicly Available:* Annual *Season and Crop Coverage Report* and *Statistical Abstract of Andhra Pradesh* (district-level aggregate area, production, and yield tables, which we use strictly for macro acreage sanity checks).
  - *Restricted (Requested Here):* Anonymized primary worker `5 m × 5 m` CCE plot center coordinates and verified crop labels for Cotton and major Kharif crops, plus mandal-wise finalized Kharif crop area tables.

```text
DRAFT LETTER — DO NOT TRANSMIT WITHOUT PI SIGNATURE & INSTITUTIONAL LETTERHEAD

Ref No.: APCOTTON/V2/GT-REQ/2026/02
Date: [Insert Date]

To
The Director,
Directorate of Economics and Statistics (DES),
Government of Andhra Pradesh,
Gollapudi, Vijayawada – 521 225, Andhra Pradesh.

Subject: Request for (1) Mandal-Wise Kharif Cotton & Competing Crop Area Tables and (2) Anonymized Non-PII Crop Cutting Experiment (CCE) Plot Coordinates for Remote Sensing Validation.

Respected Sir / Madam,

Our research team is developing a multi-temporal Sentinel-2 (10 m resolution) cotton detection and acreage estimation system covering Andhra Pradesh. While the publicly published DES "Season and Crop Coverage Reports" provide invaluable district-level benchmark totals for macro-scale comparison, validating 10 m satellite predictions requires spatially explicit ground-truth plots and mandal-level reference totals.

We respectfully request the support of the Directorate of Economics and Statistics in providing the following non-confidential, strictly anonymized research datasets for Kharif 2023–24 and Kharif 2024–25:

1. Mandal-Wise Finalized Kharif Crop Area Tables (CSV/Excel):
   - Mandal-level sown area (hectares) for Cotton, Chilli, Redgram, Groundnut, Maize, and Paddy across the 26 districts of Andhra Pradesh (for sub-district acreage aggregation benchmarking).

2. Anonymized Primary Worker CCE Plot Microdata (Strictly Non-PII) for YSR Kadapa, Kurnool, Nandyal, and Guntur:
   - Anonymized CCE Plot Code, District, Mandal, Crop Year, and Season (Kharif)
   - Verified Crop Name and Harvest / Observation Date
   - Plot Center GNSS Coordinates (Latitude, Longitude in WGS84) and Total Parcel Area (ha)
   - [Explicit Exclusion]: Please exclude all cultivator names, Aadhaar numbers, mobile numbers, and revenue ownership identifiers.

All data provided will be used exclusively for scientific accuracy assessment of satellite crop maps, and full attribution to DES Andhra Pradesh will be maintained in all technical reports shared with the Department.

Yours faithfully,

[Signature]
[Name & Designation of Principal Investigator]
[Institution / Organization Name & Address]
```

---

## Draft 3 — Request for ANGRAU Research Collaboration & Research-Plot Boundary Sharing (`AP_SRC_03`)

- **Target Authority:** Director of Research, Acharya N.G. Ranga Agricultural University (ANGRAU), Administrative Office, Lam, Guntur – 522034, with copies to the Associate Directors of Research at **RARS Lam (Guntur)** and **RARS Nandyal**, and the Head/Programme Coordinator at **ARS / KVK Utukur (YSR Kadapa)**.
- **Public vs. Restricted Distinction:**
  - *Publicly Available:* ANGRAU *Vyavasaya Panchangam*, zonal agronomic recommendations, and published extension bulletins.
  - *Restricted (Requested Here):* GIS field boundaries (`.shp` / `.gpkg`) and seasonal crop-rotation logs (`Kharif 2024` and `Kharif 2025`) for experimental and breeder-seed plots of Cotton, Chilli, Redgram, Chickpea/Groundnut, Maize, and Paddy on ANGRAU research farms, plus technical guidance for our YSR Kadapa pilot survey.

```text
DRAFT LETTER — DO NOT TRANSMIT WITHOUT PI SIGNATURE & INSTITUTIONAL LETTERHEAD

Ref No.: APCOTTON/V2/GT-REQ/2026/03
Date: [Insert Date]

To
The Director of Research,
Acharya N.G. Ranga Agricultural University (ANGRAU),
Administrative Office, Lam,
Guntur – 522 034, Andhra Pradesh.

Copy to:
1. Associate Director of Research, RARS Lam, Guntur.
2. Associate Director of Research, RARS Nandyal, Nandyal District.
3. Head / Senior Scientist, Agricultural Research Station (ARS) & KVK Utukur, YSR Kadapa District.

Subject: Proposal for Scientific Collaboration and Request for Research-Station Field Plot Boundaries & Crop Logs (Kharif 2024 / 2025) at RARS Lam, RARS Nandyal, and ARS/KVK Utukur for Sentinel-2 Cotton Remote Sensing Calibration.

Respected Sir,

We are executing a multi-temporal Sentinel-2 (10 m) remote sensing research study focused on accurate cotton field delineation and spectral discrimination against competing Kharif crops (Chilli, Redgram, Groundnut, Maize, and Paddy) across Rayalaseema and Coastal Andhra Pradesh.

Because university experimental farms maintain meticulously documented sowing dates, cultivar records, irrigation schedules, and weed-free canopies, research-station blocks represent the gold-standard reference sites for calibrating multi-temporal vegetation index trajectories (NDVI, EVI, NDRE, and LSWI across June–January).

We respectfully seek a collaborative research arrangement with ANGRAU covering:
1. Research-Farm Plot Boundaries & Seasonal Crop Logs:
   - Farm block boundary maps or corner GNSS coordinates (for plots >= 0.04 ha / 400 m^2) and seasonal crop assignment logs (Crop, Hybrid/Variety, Sowing Date, Picking/Harvest Dates) for Kharif 2024 and Kharif 2025 at:
     (a) RARS Lam, Guntur (Cotton, Chilli, Redgram blocks)
     (b) RARS Nandyal (Cotton, Redgram, Groundnut, Sorghum/Maize blocks)
     (c) ARS & KVK Utukur, YSR Kadapa (local demonstration and seed production plots)

2. Agronomic Consultation for the YSR Kadapa Pilot Field Campaign:
   - Technical advice from KVK/ARS Utukur and RARS Nandyal scientists on local sowing window variations and intercropping ratios across Jammalamadugu, Mylavaram, Proddatur, and Muddanur mandals.

Our team will gladly share the pre-processed 74-band 10 m Sentinel-2 multi-temporal feature stacks and resulting spectral profiles with participating ANGRAU scientists for joint academic publication and research use.

Yours faithfully,

[Signature]
[Name & Designation of Principal Investigator]
[Institution / Organization Name & Address]
```

---

## Draft 4 — Request for ICAR-CICR Scouting Information & Phenological Calibration Data (`AP_SRC_04`)

- **Target Authority:** The Director, ICAR – Central Institute for Cotton Research (ICAR-CICR), Post Bag No. 2, Shankar Nagar P.O., Nagpur – 440010, Maharashtra (and Project Coordinator, AICRP on Cotton, Coimbatore).
- **Public vs. Restricted Distinction:**
  - *Publicly Available:* Weekly ICAR-CICR Cotton Advisories (PDFs for Andhra Pradesh covering crop stage and pest alerts at district level).
  - *Restricted (Requested Here):* Anonymized geo-referenced pest/phenology scouting observation dates and growth-stage logs collected under AICRP on Cotton / IRM projects in Andhra Pradesh.

```text
DRAFT LETTER — DO NOT TRANSMIT WITHOUT PI SIGNATURE & INSTITUTIONAL LETTERHEAD

Ref No.: APCOTTON/V2/GT-REQ/2026/04
Date: [Insert Date]

To
The Director,
ICAR – Central Institute for Cotton Research (ICAR-CICR),
Post Bag No. 2, Shankar Nagar P.O.,
Nagpur – 440 010, Maharashtra.

Subject: Request for Anonymized Geo-Referenced Cotton Phenology & Scouting Observation Logs in Andhra Pradesh (Kharif 2024 / 2025) for Multi-Temporal Sentinel-2 Validation.

Respected Sir / Madam,

We are developing a multi-temporal Sentinel-2 (10 m) remote sensing pipeline to map cotton cultivation across Andhra Pradesh using four seasonal Kharif composites (W1: June–July sowing/emergence, W2: August–September vegetative/squaring, W3: October–November flowering/boll development, and W4: December–January senescence/picking).

While we currently utilize the publicly available weekly ICAR-CICR Cotton Advisories for Andhra Pradesh to verify district-level phenological timelines, access to anonymized, geo-referenced field scouting records from AICRP on Cotton or IRM monitoring villages in Andhra Pradesh (particularly in Kurnool, Nandyal, YSR Kadapa, Anantapuramu, Guntur, and Palnadu) would significantly strengthen our independent validation set.

We respectfully request:
  1. Anonymized field scouting observation records (Latitude, Longitude in WGS84, District, Mandal, Observation Date, Cotton Growth Stage, and Canopy Vigour / Boll Opening Status) for Kharif 2024–25 and/or 2025–26.
  2. Strict exclusion of all personal farmer identifiers (names, phone numbers, and Aadhaar numbers).

We commit to full scientific citation of ICAR-CICR and AICRP on Cotton and will share our validated phenological index trajectories with your institute.

Yours faithfully,

[Signature]
[Name & Designation of Principal Investigator]
[Institution / Organization Name & Address]
```

---

## Draft 5 — Request to District Agriculture Officer (DAO) for Field-Survey Support (`AP_SRC_05`)

- **Target Authority:** District Agriculture Officer (DAO), YSR Kadapa District, Department of Agriculture, Collectorate Complex, Kadapa – 516002, Andhra Pradesh (with adaptable copies for DAO Kurnool, DAO Nandyal, and DAO Guntur).
- **Public vs. Restricted Distinction:**
  - *Direct Field Survey (`AP_SRC_05`):* Conducted by our own project enumerators using GNSS and 4-direction photography on public roads and consenting farms.
  - *Requested Support:* Administrative intimation and optional local coordination with Mandal Agriculture Officers (MAOs) and Rythu Seva Kendra (RSK / RBK) Village Agriculture Assistants in Jammalamadugu, Mylavaram, Proddatur, and Muddanur mandals during the pilot field survey.

```text
DRAFT LETTER — DO NOT TRANSMIT WITHOUT PI SIGNATURE & INSTITUTIONAL LETTERHEAD

Ref No.: APCOTTON/V2/GT-REQ/2026/05
Date: [Insert Date]

To
The District Agriculture Officer (DAO),
Department of Agriculture, YSR Kadapa District,
New Collectorate Complex,
Kadapa – 516 002, Andhra Pradesh.

Subject: Intimation of Academic Remote Sensing Field Survey Pilot for Kharif Cotton & Competing Crops in Jammalamadugu, Mylavaram, Proddatur, and Muddanur Mandals — Request for Local MAO / RSK Intimation.

Respected Sir / Madam,

We are writing to inform your office that our research team is preparing a pilot ground-truth field survey in YSR Kadapa District to validate a 10 m resolution Sentinel-2 satellite mapping system for Cotton and major competing Kharif crops (Chilli, Redgram, Groundnut, Maize, and Paddy). YSR Kadapa has been selected as the primary pilot district because high-resolution multi-temporal satellite composites (Sentinel-2 tile T43PHS) have already passed technical quality assurance over the Kundu–Penna black-cotton soil corridor.

Survey Scope & Strict Privacy Protocol:
  - Target Mandals: Jammalamadugu, Mylavaram, Proddatur (including Rajupalem), and Muddanur (including Kondapuram).
  - Target Sample Size: Minimum 110 agricultural parcels (40 Cotton parcels and 70 non-cotton comparison parcels across Chilli, Redgram, Groundnut, Maize, Paddy, and Fallow).
  - Field Procedure: Recording handheld GNSS coordinates (<= 5 m accuracy), crop growth stage, and 5 directional crop canopy photographs per parcel.
  - Strict Privacy Guarantee: Our field enumerators DO NOT collect farmer names, Aadhaar numbers, mobile phone numbers, or Pattadar passbook details. Field entry occurs strictly with voluntary verbal consent of the cultivator, or observations are logged from public rural roadways.

Request for Local Support:
  1. We respectfully request your office to issue a brief intimation to the Mandal Agriculture Officers (MAOs) of Jammalamadugu, Mylavaram, Proddatur, and Muddanur mandals regarding this scientific survey.
  2. Where convenient, brief guidance from local Rythu Seva Kendra (RSK) Village Agriculture Assistants on representative Cotton, Chilli, and Redgram blocks within their clusters would greatly assist our field teams.

Upon completion of the pilot campaign, we will provide the District Agriculture Office with the validated QGIS field-boundary dataset and multi-temporal satellite crop maps for YSR Kadapa.

Yours faithfully,

[Signature]
[Name & Designation of Principal Investigator]
[Institution / Organization Name & Address]
[Enclosures: 1. AP_FIELD_SURVEY_PILOT_PLAN.md Summary; 2. Blank AP_FIELD_COLLECTION_FORM.csv]
```
