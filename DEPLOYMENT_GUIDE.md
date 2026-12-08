# GOOGLE CLOUD & ANDROID DEPLOYMENT ARCHITECTURE
## Andhra Pradesh Cotton Field Detection System

**Version:** 1.0.0-CloudReady  
**Backend:** Starlette + Uvicorn (Google Cloud Run)  
**Database:** Cloud SQL (PostgreSQL 15 + PostGIS) & Local JSON fallback  
**Storage:** Google Cloud Storage (`ap-cotton-assets`)  
**Auth:** Firebase Authentication with ID Token Verification  
**Mobile:** Native Android App via Capacitor (`in.gov.ap.cotton.agrisense`)  

---

### 1. Cloud Architecture Overview

```
                      +------------------------------------+
                      |     Android Mobile App (Capacitor) |
                      |    (in.gov.ap.cotton.agrisense)    |
                      +-----------------+------------------+
                                        | HTTPS / REST
                                        v
+-----------------------------------------------------------------------------------+
|                        Google Cloud Run Service (asia-south1)                     |
|                                                                                   |
|   GET  /api/health              - Container & service health                      |
|   GET  /api/config              - Dynamic runtime configuration                   |
|   POST /api/auth/login          - Firebase / local analyst session                |
|   GET  /api/dashboard/summary   - Telemetry (154 fields, 103.44 ha)               |
|   GET  /api/locations           - 13 verified AP districts + India hierarchy      |
|   GET  /api/boundaries/state    - AP State GeoJSON boundary                       |
|   GET  /api/boundaries/district - Selected AP district polygon                   |
|   POST /api/detect              - 128 candidates & 26 pilot spectral regions      |
|   POST /api/analyze-polygon     - User polygon geodesic + Sentinel-2 sampling     |
|   GET  /api/farms               - User-specific persistent saved farms            |
|   POST /api/farms               - Save field to registry                          |
|   DELETE /api/farms/{id}        - Remove saved field                              |
|   GET  /api/model/info          - Random Forest model provenance & metrics        |
|   POST /api/model/predict       - Experimental out-of-domain inference            |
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

### 2. Google Cloud Deployment Steps

#### Step 1: GCP Project Setup
```bash
gcloud config set project [YOUR_PROJECT_ID]
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com \
  sqladmin.googleapis.com \
  secretmanager.googleapis.com \
  storage.googleapis.com
```

#### Step 2: Create Artifact Registry Repository
```bash
gcloud artifacts repositories create ap-cotton-repo \
  --repository-format=docker \
  --location=asia-south1 \
  --description="Docker repository for AP Cotton System"
```

#### Step 3: Deploy Cloud Infrastructure via Terraform
```bash
cd deployment/terraform
terraform init
terraform apply -var="project_id=[YOUR_PROJECT_ID]"
```

#### Step 4: Build and Deploy Container to Cloud Run
```bash
cd ../..
gcloud builds submit --config=deployment/cloudbuild.yaml
```

---

### 3. Native Android Build & Execution

#### Step 1: Update Production Endpoint
Edit `web_app/.env.production`:
```env
VITE_API_BASE_URL=https://[YOUR_CLOUD_RUN_SERVICE_URL]
```

#### Step 2: Compile & Sync
```powershell
cd web_app
npm run build
npx cap sync android
```

#### Step 3: Build APK
```powershell
cd android
.\gradlew.bat assembleDebug
```
Output: `web_app/android/app/build/outputs/apk/debug/app-debug.apk`

---

### 4. Scientific Integrity Safeguards
- **128 Preliminary Field Polygons:** Explicitly presented as *unverified multi-date spectral persistence candidates*, NOT verified ground-truth fields.
- **26 Pilot Spectral Regions:** Presented as *top-20% relative screening regions*.
- **Random Forest Model:** Documented with training provenance (CAWa Central Asia baseline) and pilot validation outcome (0 cotton-class pixels at 0.5 threshold, max probability ~0.299). All inference responses carry mandatory out-of-domain notices.
- **100% Protected Data Baseline:** All 113 original dataset files remain untouched with cryptographically verified SHA-256 hashes.
