# AP Cotton Remote Sensing Master System

A statewide geospatial remote-sensing engineering platform for **Andhra Pradesh (28 districts, 1,722 10 km `EPSG:6933` equal-area grid cells)** combining Sentinel-2 optical imagery, auxiliary Sentinel-1 SAR, U-Net / CBAM-ASPP-U-Net field-boundary segmentation, two-reviewer ground-truth governance, Random Forest / ExtraTrees cotton classification, `EPSG:6933` field-wise & statewide acreage estimation, independent spatial validation, and a React/TypeScript web application.

## Current Verified Project Status (Honest Reporting)
- **Verified Software & Integration Completion (M01–M12):** **`94.58%`** (`1,135 / 1,200`, equal-weight 12-module average; M13 and mobile/APK excluded from the 12-module score).
- **Statewide Sentinel-2 Acquisition (`task-11819`):** `RUNNING` at the time of the latest report (`3,735+` `COMPLETE_VALIDATED` scenes; global QA `NOT_RUN` until `task-11819` exits).
- **Model Status:** `MODEL_NOT_TRAINED` / `TRAINING_NOT_READY` (`0` genuine verified M06 field boundaries, `0` genuine verified M08 cotton/non-cotton labels).
- **Scientific Validation:** `NOT_YET_ESTABLISHED` (`SCIENTIFICALLY_VALIDATED=False` — software validation framework is 100% tested, but requires genuine independent reference data).
- **Actual Cotton Acreage:** `NOT_AVAILABLE` (never fabricated from unverified predictions or NDVI/SAR alone).

## Original 12 Active Modules (M01–M12)
- **M01 — Grid & District Foundation (`100%`):** 28 AP districts, 10 km `EPSG:6933` equal-area grid.
- **M02 — Statewide Acquisition Engine (`100%`):** Transactional SQLite queue, `120 GB` ceiling, `15 MB` reservation, max `4` workers, `80%` valid-pixel gate.
- **M03 — Sentinel-2 Statewide Acquisition (`70%`):** Planetary Computer STAC/COG acquisition, `m03_raster_integrity.py` QA validator.
- **M04 — Sentinel-1 SAR Auxiliary (`90%`):** VV/VH metadata, Lee speckle filter, UTM->`EPSG:6933` alignment, strictly auxiliary.
- **M05 — 48-Feature S2 Extraction (`100%`):** 4 seasonal windows (`W1`–`W4`) x 6 bands + NDVI/NDMI/EVI/SAVI/BSI + GLCM texture.
- **M06 — Field-Boundary Ground Truth (`90%`):** GeoJSON/GeoPackage/Shapefile intake, SHA-256 provenance, overlap/duplicate/invalid rejection.
- **M07 — U-Net Field-Boundary Segmentation (`90%`):** 3-class `BoundaryAwareUNet` & optional `CBAM_ASPP_UNet`, 4 GB VRAM budget estimator, `UNVERIFIED` polygon vectorization.
- **M08 — Cotton Ground Truth Collection (`95%`):** 5-class schema, 2-reviewer independent verification, conflict exclusion, verified-only export.
- **M09 — Cotton Classification Pipeline (`100%` software):** Guarded RF/ExtraTrees pipeline, SHA-256 model serialization, `EPSG:6933` prediction raster writer.
- **M10 — Field-Wise & Statewide Acreage Estimation (`100%` software):** `EPSG:6933` field/mandal/district/statewide hierarchy + `NOT_AVAILABLE` guard.
- **M11 — Scientific Validation Protocol (`100%` software):** 10 km spatial blocks, 5 km separation buffer, leakage rejection, confusion matrix, Wilson 95% CI, area MAE/RMSE/bias.
- **M12 — Web Application (`100%`):** React + TypeScript + Vite dashboard + Python Prototype API (`http://127.0.0.1:8000`).

## Technology Stack
- **Backend & GIS:** Python 3.12+, NumPy, SciPy, Rasterio, GeoPandas, Shapely, scikit-learn, SQLite.
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Leaflet, Lucide icons.

## Quick Setup
### Backend API (`http://127.0.0.1:8000`)
```bash
pip install -r requirements.txt
python V2.0_STATEWIDE_RESEARCH/scripts/ap_cotton_prototype_api.py
```
Key endpoints: `/api/prototype/health`, `/api/prototype/imagery/canary`, `/api/prototype/districts`, `/api/prototype/modules/status`, `/api/prototype/gt/summary`, `/api/prototype/gt/records`, `/api/prototype/gt/review`, `/api/prototype/gt/export`, `/api/prototype/m06/upload`, `/api/prototype/classification/status`, `/api/prototype/acreage/status`, `/api/prototype/validation/status`.

### Frontend Web App (`http://127.0.0.1:5173`)
```bash
cd web_app
npm install
npm run dev -- --host 127.0.0.1
```

## Ground-Truth & Model Training Prerequisites
- **EXT-01 (M06):** Genuine authorized VHR (`<= 3 m`) or GPS (`1–5 m`) field boundaries with `provenance.json` and `human_reviewers.json`.
- **EXT-02 (M08):** Minimum `30` verified `COTTON` + `30` verified `NON_COTTON` fields across `>= 4` spatially independent 10 km blocks (`>= 5 km` buffer), approved by two distinct human reviewers.
- Large satellite rasters, local SQLite databases, virtual environments, and model weights are excluded from Git via `.gitignore` and remain stored locally.
