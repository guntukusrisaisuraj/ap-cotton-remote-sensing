# AP Cotton Detection System — Real Raster Model Output Visualization Report
**Document ID:** `DOC-AP-COTTON-EXP-MODEL-VIS-20261111-01`  
**Execution Timestamp:** 2026-11-10T20:32:00Z  
**Audit Standard:** Forensic Geospatial Model Output Traceability & Provenance Isolation  
**Project Workspace:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`  

---

## Executive Summary

In response to forensic diagnostic verification of model-positive pixels across authentic Sentinel-2 L2A observations in Andhra Pradesh, this implementation adds a dedicated, scientifically isolated visualization layer to the existing React + Starlette prototype.

### Core Achievements:
1. **Direct GeoTIFF Ingestion & Pixel Reproduction:**
   - Evaluated actual multiband Sentinel-2 L2A rasters (`B2`, `B3`, `B4`, `B8`, and `SCL`) using the serialized Random Forest classifier (`cotton_spectral_random_forest.joblib`).
   - Replicated exact model predictions at the standard $\ge 0.50$ probability threshold:
     - **Kadapa Scene (`S2A_T43PHS_20240616T051417_L2A`, June 16, 2024):** Exactly **70 positive pixels (0.70 ha)** reproduced.
     - **Nellore Scene (`S2B_T44PLA_20241105T050828_L2A`, November 5, 2024):** Exactly **1,159 positive pixels (11.59 ha)** reproduced.
     - **Kakinada Scene (`S2A_T44QPD_20240921T050451_L2A`, September 21, 2024):** Confirmed **0 valid land pixels** (100% water SCL = 6).
2. **Resolution of Discrepancy with Previous Pilot Reports:**
   - Previous pilot evaluation reports (e.g. `evaluation_report.json`) reported 0 cotton pixels because they evaluated a multi-date median temporal composite within a fixed bounding window (`[832770, 1660030, 834050, 1661310]`) where maximum probability was 0.2991.
   - The current audit evaluated the full scene footprint at native UTM coordinates (`[854360, 1644470, 855640, 1645750]`), capturing isolated vegetative clusters where raw probabilities exceeded 0.50.
3. **Dedicated Polygonization with Native Georeferencing:**
   - Polygonized positive pixel clusters into 49 GeoJSON polygons (`real_raster_experimental_model_polygons.geojson`), reprojecting from UTM Zones 43N/44N into WGS84 EPSG:4326.
4. **Dedicated React Map Visualization Layer:**
   - Added an **EXPERIMENTAL MODEL OUTPUT** layer in the React UI with distinct **Sky Blue dashed boundaries** (`#0284c7` border, `#38bdf8` fill).
   - Embedded a prominent warning badge: **`⚠️ NOT VALIDATED FOR ANDHRA PRADESH`**.
   - Kept strictly separate from legacy candidate polygons (`gpkg_field_candidate`) and synthetic fixtures (`experimental_test_fixture`).
   - Acreage from experimental model outputs is **never added to official or verified acreage**.
5. **Statewide 26-District Integration Preserved:**
   - All 26 AP districts remain selectable in the dropdown.
   - Districts without authentic imagery display the informative **`SATELLITE_DATA_PENDING`** banner.

---

## 1. Pixel Reproduction & Audit Table

| Scene Identifier | District | Observation Date | Dimensions | Valid Pixels | NDVI Mean | Positive Pixels ($\ge 0.50$) | Positive Area (ha) | Polygon Count | Provenance Classification |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `S2A_T43PHS_20240616T051417_L2A` | Kadapa(YSR) | 2024-06-16 | $64 \times 64$ | 4,002 | 0.1904 | **70** | 0.70 ha | 5 | `EXPERIMENTAL_MODEL_OUTPUT` |
| `S2B_T44PLA_20241105T050828_L2A` | SPSR Nellore | 2024-11-05 | $64 \times 64$ | 2,620 | 0.2745 | **1,159** | 11.59 ha | 44 | `EXPERIMENTAL_MODEL_OUTPUT` |
| `S2A_T44QPD_20240921T050451_L2A` | Kakinada | 2024-09-21 | $64 \times 64$ | 4,096 | -0.0338 | **0** | 0.00 ha | 0 | `NO_USABLE_LAND_OBSERVATIONS` |

---

## 2. System Architecture & UI Integration

1. **Backend Integration (`backend_api/server.py`):**
   - Implemented `_load_real_raster_experimental_features()` reading `real_raster_experimental_model_polygons.geojson`.
   - Updated `api_detect_fields` to accept parameter `include_model_outputs: bool` (default `true`).
   - Tagged each feature with:
     - `layer_type`: `experimental_model_output`
     - `provenance`: `EXPERIMENTAL_MODEL_OUTPUT`
     - `model_validation`: `MODEL_NOT_VALIDATED_FOR_AP`
     - `warning`: `NOT VALIDATED FOR ANDHRA PRADESH`
2. **Frontend Types (`web_app/src/types.ts` & `api.ts`):**
   - Extended `FieldProperties.layer_type` to support `experimental_model_output`.
   - Added metadata fields: `model_validation`, `warning`, `positive_pixel_count`, `scene_positive_area_ha`.
3. **Frontend Component (`web_app/src/components/ExplorePage.tsx`):**
   - Added dedicated toggle card in right sidebar: **EXPERIMENTAL MODEL OUTPUT** with prominent amber badge `NOT VALIDATED FOR AP`.
   - When clicked, Leaflet map renders polygons in sky blue with sticky warning tooltips.
   - When a polygon is selected, detail card shows acquisition date, scene ID, pixel count, area, and warning banner.

---

## 3. Governance and Baseline Integrity

- **Protected Baseline Integrity:**
  - `verify_protected.py` executed: **113/113 files matched (VERIFIED)**. Zero protected files modified.
- **Phase 1E Canonical Manifest Hash:**
  - `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`: **VERIFIED**.
- **Model Integrity:**
  - No synthetic data used in training. Classification threshold maintained strictly at $\ge 0.50$.
- **Audit JSON Generated:**
  - [experimental_model_output_audit.json](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/geospatial/outputs/experimental_model_output_audit.json)
