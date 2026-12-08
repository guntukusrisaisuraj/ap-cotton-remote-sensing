# Classification Endpoint Fix (`CLASSIFICATION_ENDPOINT_FIX.md`)

- **Modified:** `web_app/src/components/PrototypeDashboardPage.tsx`
- **Fix:** Removed the 404-producing `/api/prototype/classification/pipeline` request and derived the **End-to-End Classification Pipeline** card directly from the live `HTTP 200` `/api/prototype/classification/status` and `/api/prototype/health` responses served by preserved single backend `PID 35780` (no backend restart needed).
- **Verified in Browser (PASS):** Zero 404s; displays live `TRAINING_NOT_READY`, `MODEL_NOT_TRAINED`, `Prediction raster: NOT_AVAILABLE`, live `Validated S2 scenes: 3549`, `Eligible verified labels: 0`, `Missing: 30 COTTON, 30 NON_COTTON, 4 spatial blocks`.
