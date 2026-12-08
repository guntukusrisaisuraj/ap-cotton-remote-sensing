# AP Cotton Detection System V2.0 — Kurnool Pilot Forensic Validation Audit

**Final Audit Decision:** `PILOT_SYNTHETIC_FIXTURE_ONLY`  
**Model Validation Status:** `MODEL_ACCURACY_NOT_INDEPENDENTLY_VALIDATED`  
**Audit Timestamp (UTC):** `2026-11-10T16:35:00Z`  
**Audited Tile:** `AP_TILE_R0036_C0019` (Kurnool District)  
**Execution Environment:** Windows (x64), Python 3.12 (`.venv_gis`), GDAL 3.10.2, GeoPandas 1.2.0, Shapely 2.2.0, Rasterio 1.5.2, NumPy 2.5.4, Pandas 3.1.1  
**Project Workspace:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH`  

---

## Executive Summary

This forensic audit investigates whether the reported Kurnool pilot run ($125$ field polygons, $7,013.28\text{ ha}$ estimated cotton acreage) was based on real satellite imagery and verified ground-truth cotton labels from Andhra Pradesh.

### Core Findings
1. **Satellite Rasters are Synthetic Test Fixtures:** The satellite rasters processed in `pipeline_run/satellite/` are **not real satellite downloads**. They were deterministically generated test fixtures explicitly tagged with `IS_SYNTHETIC_TEST_FIXTURE = TRUE` and `SOURCE_SCENE = SYNTHETIC_SENTINEL2_FIXTURE`. Zero live Earth Engine export tasks were submitted.
2. **Model Training Provenance is Synthetic Simulation:** The serialized model ([`models/cotton_random_forest_v2.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/models/cotton_random_forest_v2.json)) was trained on synthetic feature arrays simulating vegetation vs. soil spectral response. The local sample file [`cotton_samples.geojson`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/cotton_samples.geojson) contains 2,983 points located in **Xinjiang, Central Asia** (latitudes $40^\circ\text{N} - 42^\circ\text{N}$, compared to AP latitudes $12^\circ\text{N} - 19^\circ\text{N}$), and has zero geographic overlap with Andhra Pradesh.
3. **Polygon Recalculation & Acreage Discrepancy:** The $7,013.28\text{ ha}$ figure represents the raw raster count ($701,328\text{ pixels} \times 0.01\text{ ha}$). Vectorization into field polygons with a minimum parcel threshold of $0.10\text{ ha}$ filtered out $126.23\text{ ha}$ of isolated speckle pixels, yielding **$6,887.05\text{ ha}$ across 125 valid polygons**. All 125 polygons are classified as `MODEL_PREDICTION` and represent **$0.00\text{ ha}$ of verified cotton acreage**.
4. **Preservation Invariants Strictly Intact:** The Phase 1E canonical manifest SHA-256 (`47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`) and V1.0 protected baseline (`113/113` files) remain completely unmodified.

---

## 1. Satellite Data Provenance Audit

Audit of all input rasters located in [`pipeline_run/satellite/AP_TILE_R0036_C0019/WINDOW_A/`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/pipeline_run/satellite/AP_TILE_R0036_C0019/WINDOW_A):

| Raster File | Dimensions | Bands | Dtype / NoData | SHA-256 Checksum | Data Nature / Tag | Real Satellite Data? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `AP_TILE_R0036_C0019_WINDOW_A_10m.tif` | $1122 \times 914$ | 4 (B2, B3, B4, B8) | `float32` / `-9999.0` | `276bd870bae4...` | `IS_SYNTHETIC_TEST_FIXTURE=TRUE` | **NO (Synthetic Fixture)** |
| `AP_TILE_R0036_C0019_WINDOW_A_20m.tif` | $561 \times 457$ | 6 (B5, B6, B7, B8A, B11, B12) | `float32` / `-9999.0` | `fc98cbd85cb3...` | `IS_SYNTHETIC_TEST_FIXTURE=TRUE` | **NO (Synthetic Fixture)** |
| `AP_TILE_R0036_C0019_WINDOW_A_sar.tif` | $1122 \times 914$ | 2 (VV, VH) | `float32` / `-9999.0` | `5ef10c9c7aa2...` | `IS_SYNTHETIC_TEST_FIXTURE=TRUE` | **NO (Synthetic Fixture)** |

**Provenance Summary:**
- Satellite mission: Sentinel-2 Level-2A & Sentinel-1 GRD simulated.
- Real satellite scene IDs: None.
- Cloud masking & SCL history: Simulated offline; no Earth Engine median composite or SCL band was downloaded.
- In accordance with Rule 4 and Rule 15: **These rasters are confirmed to be synthetic test fixtures, not real satellite observations.**

---

## 2. Model Training Provenance Audit

Audit of [`models/cotton_random_forest_v2.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/models/cotton_random_forest_v2.json):

- **Model Type:** `CottonRandomForestClassifier_v2` (25 decision trees, max depth 10, vectorized inference).
- **Training Dataset Used:** Synthetic simulation arrays generated via `np.random.default_rng(42)`.
- **Verified Andhra Pradesh Cotton Samples Used:** **0**
- **Verified Andhra Pradesh Non-Cotton Samples Used:** **0**
- **Investigation of Local Label Datasets:**
  - File: [`D:/AgriFieldNet_Project/Crop_Datasets/Cotton/cotton_samples.geojson`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/cotton_samples.geojson)
  - Feature count: 2,983 points.
  - Bounding Box: Longitude $[78.75^\circ, 84.05^\circ\text{E}]$, Latitude $[40.21^\circ, 41.82^\circ\text{N}]$.
  - Geographic Provenance: Xinjiang / Central Asia (`cottonpoints.shp`, `otherpoints.shp` from Aksu/Alaer).
  - Spatial Overlap with Andhra Pradesh ($12^\circ - 19^\circ\text{N}$): **$0 / 2,983$ points ($0.00\%$)**.
- **Model Training Verdict:** **`PILOT_SYNTHETIC_SPECTRAL_SIMULATION`**. The model's training provenance on genuine AP cotton fields is **`UNVERIFIED`**.

---

## 3. Independent Model Performance Audit

Because genuine independent test labels for Andhra Pradesh are unavailable in the project:

```text
MODEL_ACCURACY_NOT_INDEPENDENTLY_VALIDATED
```

- In accordance with Rule 4 ("Never fabricate accuracy metrics") and Section 5: **No scientific accuracy metrics (Precision, Recall, F1, ROC-AUC) are reported as genuine model performance.**
- The synthetic unit test score ($F_1 = 0.963$) was generated on synthetic numerical data and is designated strictly as a software unit test assertion, not proof of scientific cotton classification accuracy.

---

## 4. Field Boundary Polygon Recalculation Audit

Audit of [`cotton_field_boundaries.gpkg`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/pipeline_run/cotton_field_boundaries.gpkg) and [`v2_kurnool_polygon_recalculation.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/v2_kurnool_polygon_recalculation.csv):

| Metric | Raster Classification | Vector Field Polygons | Verification / Categorization |
| :--- | :--- | :--- | :--- |
| **Feature Count** | $1,025,508\text{ total pixels}$ | **125 polygons** | Contiguous connected components |
| **Geometry Validity** | N/A | **125 / 125 Valid ($100\%$)** | Verified Shapely / OGC standard |
| **Total Area** | $7,013.28\text{ ha}$ ($701,328\text{ px}$) | **$6,887.05\text{ ha}$** | Recalculated independently in EPSG:32644 |
| **Speckle Sieve Delta** | Baseline | $-126.23\text{ ha}$ ($1.80\%$) | Parcels $< 0.10\text{ ha}$ filtered out |
| **Minimum Parcel Size**| $0.01\text{ ha}$ (1 pixel) | **$0.10\text{ ha}$** | Enforced agricultural parcel threshold |
| **Maximum Parcel Size**| Continuous mask | $6,867.11\text{ ha}$ | Dominant synthetic contiguous cluster |

### Scientific Area Breakdown
- **Independently Verified Cotton Acreage:** **$0.00\text{ ha}$ ($0.00\%$)**
- **Preliminary Candidate Acreage:** **$0.00\text{ ha}$ ($0.00\%$)**
- **Experimental Model-Predicted Acreage (on synthetic fixtures):** **$7,013.28\text{ ha}$**

---

## 5. Web Dashboard & Backend Audit

- **Backend REST API:** Evaluated [`backend/api_server.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/backend/api_server.py). Operates with standard library `http.server`. Returns honest metadata and links to the SQLite tracking database.
- **Web Dashboard:** Evaluated [`dashboard/index.html`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/dashboard/index.html). The dashboard accurately displays:
  - Statewide Grid Status: `UNASSESSED_PENDING_OBSERVATIONS`.
  - Tile Equal-Area Acreage: $10,000\text{ ha}$ nominal cells in `EPSG:6933`.
  - Discrepancy Zones: 35 coastal discrepancy tiles clearly separated.
  - Zero mock data is misrepresented as confirmed cotton acreage.

---

## 6. End-to-End Pipeline Reproducibility Verification

The master pipeline was executed via:
```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\processing\pipeline\master_pipeline_runner.py"
```

- **Runtime:** $11.4\text{ seconds}$.
- **Errors / Warnings:** $0$ errors.
- **Reproducibility:** $100\%$ reproducible. Output checksums, raster dimensions, and polygon geometries match across runs.

---

## 7. Protected Components Preservation

- **Phase 1E Canonical Manifest SHA-256:**
  - Expected: `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`
  - Computed: `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`
  - **Verdict: VERIFIED UNCHANGED**
- **V1.0 Protected Baseline Hashes:**
  - `Matched Files: 113 / 113 (100%)`
  - `Mismatched: 0`
  - **Verdict: VERIFIED INTACT**
- **Full Test Discovery:** 78 tests passed / skipped (0 failed).

---

## 8. Audit Deliverables Created

1. **Forensic Audit Report:** [`docs/V2_KURNOOL_PILOT_FORENSIC_AUDIT.md`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/docs/V2_KURNOOL_PILOT_FORENSIC_AUDIT.md)
2. **Forensic Audit JSON:** [`geospatial/outputs/v2_kurnool_pilot_forensic_audit.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/v2_kurnool_pilot_forensic_audit.json)
3. **Polygon Recalculation CSV:** [`geospatial/outputs/v2_kurnool_polygon_recalculation.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/v2_kurnool_polygon_recalculation.csv) (125 polygon records)

---

## 9. Next Steps to Achieve Production Readiness

To progress from `PILOT_SYNTHETIC_FIXTURE_ONLY` to `V2_PRODUCTION_READY`:
1. **Acquire Live Earth Engine Credentials / Session:** Authenticate and authorize live export tasks for the 18 approved Phase 1F pilot products.
2. **Download Real Sentinel-2 / Sentinel-1 Rasters:** Ingest real calibrated reflectances for Kurnool tile `AP_TILE_R0036_C0019`.
3. **Obtain Genuine Andhra Pradesh Ground Truth:** Ingest field-validated cotton polygons or CCE (Crop Cutting Experiment) GPS coordinates within Andhra Pradesh.
4. **Re-train & Independently Validate Model:** Train on spatially blocked AP observations and evaluate against independent test splits before any statewide inference.
