# AP Cotton V2.0 — Satellite Acquisition & Preprocessing Report (Phase 17)

## 1. Executive Summary

This report evaluates satellite imagery specifications, Earth Engine authentication, preflight radiometric and cloud-masking conventions, and controlled pilot area selection for Phase 17.

In accordance with Phase 17 invariants:
- **Zero fake satellite scenes were generated.**
- **Zero Earth Engine export tasks were submitted.**
- **Zero paid billing was enabled.**
- **Earth Engine status is verified as `AUTHENTICATION_REQUIRED` (offline sandbox safe).**

---

## 2. Satellite Sensor Specifications & Radiometric Verification

### 2.1 Sentinel-2 MSI Level-2A (Surface Reflectance)
Previous offline specifications were cross-checked against the official ESA Copernicus S2-PDGS Level-2A Product Specification (Issue 14.9):
- **Reflectance Scaling Factor:** Exactly $0.0001$ ($1\text{ DN} = 0.0001\text{ reflectance}$). Values are scaled once into the range $[0.0, 1.0]$.
- **Export Data Type:** Single-precision floating point (`float32`).
- **NoData Value:** Explicitly $-9999.0$.
- **Band Groupings:**
  - $10\text{ m}$ Spatial Resolution: Band 2 (Blue, 490 nm), Band 3 (Green, 560 nm), Band 4 (Red, 665 nm), Band 8 (NIR broad, 842 nm).
  - $20\text{ m}$ Spatial Resolution: Band 5 (RedEdge-1, 705 nm), Band 6 (RedEdge-2, 740 nm), Band 7 (RedEdge-3, 783 nm), Band 8A (Narrow NIR, 865 nm), Band 11 (SWIR-1, 1610 nm), Band 12 (SWIR-2, 2190 nm).
- **Scene Classification Layer (SCL) Cloud Masking:**
  The SCL pixel classification provides a discrete integer mask ($0-11$):
  - *Masked as Cloud/Invalid:* Class 3 (Cloud Shadow), Class 7 (Low Probability Cloud), Class 8 (Medium Probability Cloud), Class 9 (High Probability Cloud), Class 10 (Thin Cirrus), Class 11 (Snow/Ice).
  - *Retained as Valid Land:* Class 4 (Vegetation), Class 5 (Bare Soil), Class 6 (Water).
  - *QA60 Fallback:* If SCL is corrupted or unavailable, bit 10 (Opaque Cloud) and bit 11 (Cirrus) in QA60 are decoded.

### 2.2 Sentinel-1 C-SAR Level-1 GRD (Interferometric Wide Swath)
- **Polarizations:** Dual-polarization VV (vertical transmit / vertical receive) and VH (vertical transmit / horizontal receive).
- **Spatial Resolution:** $10\text{ m}$ pixel spacing after range/azimuth multi-looking.
- **Preprocessing Workflow:**
  1. Border noise removal (removes invalid antenna pattern roll-off artifacts).
  2. Thermal noise removal (corrects for background additive thermal noise across sub-swaths).
  3. Radiometric calibration to backscatter sigma-naught ($\sigma^0$) in decibels (dB):
     $$\sigma^0 (\text{dB}) = 10 \cdot \log_{10} (\text{DN}^2 / A_i)$$
  4. Range Doppler Terrain Correction using SRTM $30\text{ m}$ DEM to correct for foreshortening and layover in undulating Andhra Pradesh terrain.

---

## 3. Earth Engine Authentication Status

- **Status Code:** `AUTHENTICATION_REQUIRED`.
- **Diagnostics:** Execution is running inside a secure, offline local sandbox. No local OAuth token or service account key is pre-injected into `.config/earthengine/credentials`.
- **Safety Compliance:** System suppresses live calls gracefully, avoiding timeouts or billing requests, and preserves all 18 export-eligible products in an unapproved state.

---

## 4. Controlled AP Pilot Selection

In Phase 17, prospective pilot regions were inspected against real ground-truth availability, boundary validity, and satellite coverage:

| Prospective Region | Tile ID / District | Ground-Truth Available | Real Satellite Imagery | Pilot Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **Kurnool Western Cluster** | `AP_TILE_R0036_C0019` (Kurnool) | 0 verified AP records | 0 real scenes (Synthetic fixtures only) | `NO_REAL_DATA_PILOT_REGION_AVAILABLE` |
| **Guntur Amaravati Tract** | `AP_TILE_R0036_C0028` (Guntur) | 0 verified AP records | 0 real scenes | `NO_REAL_DATA_PILOT_REGION_AVAILABLE` |
| **Anantapur Drylands** | `AP_TILE_R0039_C0018` (Anantapur) | 0 verified AP records | 0 real scenes | `NO_REAL_DATA_PILOT_REGION_AVAILABLE` |
| **Prakasam Coastal Zone** | `AP_TILE_R0037_C0028` (Prakasam) | 0 verified AP records | 0 real scenes (Window A review required) | `NO_REAL_DATA_PILOT_REGION_AVAILABLE` |

### Official Verdict:
$$\mathbf{NO\_REAL\_DATA\_PILOT\_REGION\_AVAILABLE}$$
In strict conformance with Part 6 of Phase 17:
> *"Do not select a region merely because it has synthetic data or existing test fixtures. If no region meets the requirements, produce `NO_REAL_DATA_PILOT_REGION_AVAILABLE`."*

The Kurnool pilot tile (`AP_TILE_R0036_C0019`) remains the designated operational target for Phase 1F/1G dry-runs and software testing, but cannot be claimed as a validated real-data pilot until authentic satellite rasters and field-certified ground truth are supplied.
