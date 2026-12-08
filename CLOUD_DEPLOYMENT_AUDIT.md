# CLOUD DEPLOYMENT & TECHNICAL AUDIT
## Andhra Pradesh Cotton Field Detection System

**Audit Date:** 2026-11-09  
**Version:** V1.0 to Android & Google Cloud Architecture  
**Scope:** Architecture, Data Integrity, ML Provenance, Android/Capacitor Packaging, Google Cloud Infrastructure  

---

### 1. Executive Summary

This audit assesses the readiness of the Andhra Pradesh Cotton Field Detection System for Android packaging (via Capacitor) and deployment onto Google Cloud Platform (Cloud Run, Cloud SQL PostGIS, Cloud Storage, Firebase Auth, Secret Manager).

A strict non-destructive audit and file protection routine was executed prior to any modifications:
- **Protected Files Baseline:** 113 critical files (GeoPackage, CSV candidate registries, GeoTIFF spectral rasters, Random Forest joblib model, reference boundary GeoJSONs, and SQLite databases) were hashed (SHA-256) into `deployment/protected_hashes_baseline.tsv`.
- **Pre-Cloud Backup:** A deployment snapshot of `backend_api/`, `web_app/`, and launch scripts was archived into `deployment/backup_pre_cloud_20261109/`.

---

### 2. Architecture & Service Inventory

```
+-----------------------------------------------------------------------------------+
|                              Client Interfaces                                    |
|   +------------------------------------+   +----------------------------------+   |
|   |   Android Mobile App (Capacitor)   |   |    Web Platform (React + Vite)   |   |
|   +-----------------+------------------+   +-----------------+----------------+   |
+---------------------|----------------------------------------|--------------------+
                      | HTTPS REST + Bearer Token (Firebase)   |
                      v                                        v
+-----------------------------------------------------------------------------------+
|                        Google Cloud Run Service (FastAPI / Starlette)             |
|   - Authentication Middleware (Firebase Admin SDK token verification)             |
|   - Administrative Boundaries API (GeoJSON, GeoBoundaries AP 2021)                |
|   - Candidate Polygon Detection API (128 in-state AP polygons)                    |
|   - Pilot Spectral Screening API (26 connected regions, top-20% cutoff)           |
|   - Missing Field Polygon Inspection (Geodesic area + Sentinel-2 index sampling)  |
|   - Experimental Random Forest Inference Service (B2, B3, B4, B8)                 |
|   - User Saved Farms & Audit Log API                                              |
+---------------------+-----------------------+--------------------+----------------+
                      |                       |                    |
                      v                       v                    v
      +-------------------------------+ +-----------------+ +---------------------+
      |   Cloud SQL (PostgreSQL+GIS)  | |  Cloud Storage  | |  Firebase Auth     |
      |   - user_profiles             | |  - Model joblib | |  - User accounts   |
      |   - user_saved_farms          | |  - GeoTIFFs     | |  - ID Token issuer |
      |   - activity_logs             | |  - Boundaries   | +---------------------+
      +-------------------------------+ +-----------------+
```

---

### 3. Scientific Integrity & Model Provenance Audit

1. **Candidate Polygon Telemetry:**
   - Source: `experimental_sentinel2_detection/candidate_review_v1/outputs/exports/candidate_review.gpkg` (386 total objects).
   - In-State AP Features: Exactly **128 candidate polygons** spanning **70.68 ha** (**76** in `Kadapa(YSR)` [39.96 ha], **52** in `Sri Potti Sriramulu Nellore` [30.72 ha]).
   - Out-of-State / Coastal Margin Features: Exactly **258 polygons** excluded from the AP state display.
   - Classification: **Preliminary unverified multi-date spectral persistence candidates**, NOT ground-truth confirmed cotton parcels.

2. **Pilot Spectral Screening Regions:**
   - Source: `spectral_candidate_class.tif` & `spectral_temporal_score.tif`.
   - Regions: Exactly **26 connected regions** spanning **32.76 ha** in Kadapa(YSR).
   - Provenance: Relative top-20% spectral-temporal score within the pilot window. Not cadastral boundaries.

3. **Random Forest ML Model:**
   - Artifact: `fast_training/model_output/cotton_spectral_random_forest.joblib` (RandomForestClassifier, 4 input bands: B2, B3, B4, B8).
   - Training Origin: Central Asian remote sensing crop dataset (CAWa).
   - Evaluation on AP Pilot: Evaluated on 4,096 valid pilot pixels; resulted in **0 cotton-class detections at the 0.5 threshold** (maximum probability ~0.299).
   - Status: **Strictly out-of-domain experimental model**. The API and mobile app must present results with clear experimental disclaimers and must not fabricate cotton classifications.

4. **Ground Truth Status:**
   - `ground_truth_v2.sqlite` contains 0 verified ground-truth fields for AP.

---

### 4. API Route Inventory & Live Smoke Test Status

Live smoke testing against the Starlette backend (`smoke_api.py`) confirmed:

| Method | Route | Status | Response Summary | Local Dependency / Issue |
|---|---|---|---|---|
| GET | `/api/health` | 200 OK | `status: healthy`, version 1.0.0 | None |
| GET | `/api/config` | 404 Not Found | Missing | Needed for Android dynamic env config |
| POST | `/api/auth/login` | 200 OK | Demo auth token & user info | Needs Firebase Auth integration |
| GET | `/api/dashboard/summary` | 200 OK | Metrics (154 fields, 103.44 ha) | Dependent on local disk files |
| GET | `/api/locations` | 200 OK | India -> Andhra Pradesh -> 13 Districts | Cached GeoJSON dependency |
| GET | `/api/boundaries/state` | 200 OK | AP State GeoJSON | Cached GeoJSON dependency |
| GET | `/api/boundaries/district` | 200 OK | District GeoJSON (e.g. Kadapa) | Checks Yanam -> 404 (Verified) |
| POST | `/api/detect` | 200 OK | GeoJSON features for district | Reads local GPKG & pilot rasters |
| POST | `/api/analyze-polygon` | 200 OK | Custom polygon geodesic + raster sampling | Local GeoTIFF raster sampling |
| GET | `/api/farms` | 200 OK | List saved farms | Reads `data/saved_farms.json` |
| POST | `/api/farms` | 200 OK | Add farm to registry | Writes `data/saved_farms.json` |
| DELETE | `/api/farms/{id}` | 200 OK | Remove farm | Writes `data/saved_farms.json` |
| GET | `/api/model/info` | 404 Not Found | Missing | Needed for Phase E ML inference |
| POST | `/api/model/predict` | 405 Method Not Allowed | Route not mounted | Needed for Phase E ML inference |

---

### 5. Deployment Blockers & Remediation Plan

1. **Local File Path Hardcoding:**
   - Current backend relies on absolute `D:\AgriFieldNet_Project\...` paths.
   - *Remediation:* Implement environment-aware configuration via `APP_DATA_DIR` and Google Cloud Storage fallback / mounted volume support.
2. **Missing ML Endpoints:**
   - `/api/model/info` and `/api/model/predict` are missing.
   - *Remediation:* Implement endpoints with strict out-of-domain telemetry and warnings.
3. **Database Concurrency & Persistence:**
   - Current saved farms and activity logs use local JSON files.
   - *Remediation:* Create dual-mode database repository (SQLite/JSON for local offline development; PostgreSQL with PostGIS for Google Cloud SQL).
4. **Firebase Token Verification:**
   - Current login is local mock session.
   - *Remediation:* Implement Firebase Authentication middleware supporting Firebase ID token verification with graceful fallback.
5. **Android Packaging:**
   - Capacitor needs to be configured in `web_app/` with Android SDK configuration and assets.
