# AP Cotton Detection System V2.0 — Local Deployment & User Operations Guide

**System Version:** `2.0.0-statewide`  
**Workspace:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH`  
**Execution Environment:** Windows PowerShell, Python 3.12 (`.venv_gis`)  

---

## 1. Quick Start Commands (PowerShell)

Set working directory and Python path:
```powershell
$ROOT = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
$V2 = "$ROOT\V2.0_STATEWIDE_RESEARCH"
$PY = "$V2\.venv_gis\Scripts\python.exe"
```

### A. Run System Integrity & Acceptance Suite
```powershell
& $PY -m unittest discover -s "$V2\tests" -t "$V2" -v
```

### B. Verify V1.0 Protected Baseline (113/113 Hashes)
```powershell
& $PY "$V2\geospatial\scripts\verify_protected.py"
```

### C. Run Master End-to-End Pipeline on Pilot Tile
Processes satellite acquisition, spectral features, model inference, field polygon extraction, and seasonal monitoring:
```powershell
& $PY "$V2\processing\pipeline\master_pipeline_runner.py"
```

### D. Start Local REST API Backend
Starts the REST API server on `http://127.0.0.1:8000`:
```powershell
& $PY "$V2\backend\api_server.py" 8000
```

### E. Launch Statewide Web Dashboard
Open the standalone Leaflet/Tailwind visualization dashboard in any modern web browser:
```powershell
Start-Process "$V2\dashboard\index.html"
```

---

## 2. API Endpoints Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v2/health` | Service health status, tile grid metrics, and operational readiness. |
| `GET` | `/api/v2/districts` | Authoritative 14-district inventory with EPSG:6933 equal-area hectarage. |
| `GET` | `/api/v2/tiles?limit=100&offset=0&district=Kurnool` | Paginated 1,872 statewide tile inventory filtered by district. |
| `GET` | `/api/v2/tile-detail?tile_id=AP_TILE_R0036_C0019` | Detailed metadata, affine transforms, bounding coordinates, and dimensions. |
| `GET` | `/api/v2/model-info` | Serialized model parameters, tree depth, and feature importance proxy. |
| `GET` | `/api/v2/fields?district=Kurnool` | GeoJSON field boundary polygons extracted from classification rasters. |
| `GET` | `/api/v2/geometry-accounting` | Equal-area state, district union, uncovered, and coastal discrepancy metrics. |
| `GET` | `/api/v2/crosswalk` | 13 historical districts + Yanam enclave to 26 post-2022 districts mapping. |

---

## 3. Operational Safety & Scientific Protocols

1. **Earth Engine Live Submissions:** No satellite task submissions are executed without explicit user authorization. The platform operates local synthetic and test fixtures seamlessly in offline mode.
2. **Ground Truth Integrity:** All model detections are strictly labeled as `MODEL_PREDICTION`. No experimental polygons are labeled as verified ground truth.
3. **Data Immutability:** Canonical pilot manifest SHA-256 (`47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`) and V1.0 baseline files remain strictly preserved.
