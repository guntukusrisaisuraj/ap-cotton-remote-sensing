# Andhra Pradesh Cotton Ground-Truth Field Verification Protocol (V2.0)

## 1. Overview & Purpose

This protocol specifies the standard operating procedures (SOP), validation criteria, evidence requirements, and administrative hierarchy for collecting and certifying agricultural ground truth across the 26 districts of Andhra Pradesh for the AP Cotton Detection System V2.0.

To maintain scientific rigor and prevent training contamination:
- **No synthetic data** or simulated coordinates may be labeled as ground truth.
- **Unverified candidate records** remain strictly separated in `PENDING_INSPECTION` or `REJECTED` status until formal verification.
- **Independent verification** by accredited agricultural officers or validated spatial cross-checks is mandatory.

---

## 2. Verification Status Hierarchy & Transition Rules

Observations progress through a strict, non-reversible state machine:

```
[FIELD SURVEY INGESTION]
          │
          ▼
    PENDING_INSPECTION
     ├── Missing required fields / out of AP boundary / duplicate ID ──► REJECTED_INVALID_GEOMETRY
     ├── Unverifiable evidence / photo mismatch / crop conflict ──────► REJECTED_EVIDENCE_INSUFFICIENT
     └── Validated GPS, timestamp, photo evidence, independent sign-off
          │
          ▼
    VERIFIED_COTTON  or  VERIFIED_NON_COTTON
```

### Allowed Statuses:
1. `PENDING_INSPECTION`: Initial submission awaiting automated and agronomist inspection. Cannot be used for model training.
2. `VERIFIED_COTTON`: Independently confirmed cotton field with complete evidence audit trail.
3. `VERIFIED_NON_COTTON`: Independently confirmed non-cotton crop (e.g. chilli, groundnut, maize, paddy, red gram, fallow).
4. `REJECTED_INVALID_GEOMETRY`: Coordinates out of bounds, invalid polygon topology, or outside Andhra Pradesh.
5. `REJECTED_EVIDENCE_INSUFFICIENT`: Missing geotagged photos, absent surveyor ID, or conflicting temporal records.
6. `REJECTED_DUPLICATE`: Spatial collision within 30 meters of an earlier verified record in the same season.

---

## 3. Acceptable Evidence Criteria

Every ground-truth submission must furnish verifiable proof meeting at least one of the following primary evidence tiers:

### Tier 1: Digital Agronomist Field Survey with Geotagged Photos
- Handheld GPS or mobile survey app recording with $\le 5\text{ m}$ horizontal accuracy.
- At least 2 geotagged, timestamped digital photographs:
  1. Crop canopy / plant close-up showing leaves, squares, flowers, or bolls.
  2. Broad field perspective showing the surrounding plot and boundary.
- Embedded EXIF GPS tags matching field survey coordinates within $50\text{ m}$.

### Tier 2: Crop Cutting Experiments (CCE) Official Records
- State Department of Agriculture / Directorate of Economics & Statistics (DES) CCE harvest yield records.
- Signed CCE form with village revenue survey number, plot dimensions, and harvested weight.

### Tier 3: High-Resolution Orthomosaic Drone Surveys
- Sub-decimeter ($<10\text{ cm}$) drone orthophoto acquired within 10 days of ground visit.
- Visual photo-interpretation signed by an accredited remote sensing specialist.

---

## 4. Verification Procedure & Sign-off

Independent certification requires the following checklist:
1. **Spatial Boundary Validation:** Geometries must be strictly contained within the official 26-district AP boundary shapefile (`EPSG:4326`).
2. **Temporal Alignment:** Survey date must fall within the specified Kharif window:
   - Sowing / Vegetative: July 1 – August 31
   - Squaring / Early Flowering (Window A): September 1 – September 30
   - Peak Flowering / Boll Development (Window B): October 15 – November 15
   - Harvest / Picking: December 1 – February 28
3. **Verifier Identity:** Submission must record:
   - `surveyor_name` (field agent)
   - `verifier_name` (independent certifying officer)
   - `verification_date` (timestamp of audit)
   - `source_organization` (e.g., `AP_DEPT_OF_AGRICULTURE`, `ANGRAU`, `ICAR_CICR`)
4. **License & Distribution:** Only open public datasets or explicitly licensed government data (`CC_BY_4_0`, `AP_GOVT_OPEN_DATA`) are permitted for integration.

---

## 5. Storage and Audit Trail

All verified records are persisted in GeoPackage and CSV formats in `geospatial/ground_truth/verified/` with full cryptographic SHA-256 auditing.
