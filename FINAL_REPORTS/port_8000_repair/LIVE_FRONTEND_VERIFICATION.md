# Live Frontend Verification (`LIVE_FRONTEND_VERIFICATION.md`)

Host-verified on `http://127.0.0.1:5173/` (`POST_FIX_SCREENSHOTS/final_step_18.png`):
1. **Cotton Prototype Dashboard:** **PASS** — `Browser: Online`, `Backend API: Reachable`, zero offline banners, live queue (`COMPLETE_VALIDATED: 3536`, `DOWNLOADING: 4`, `PARTIAL: 219`, `PENDING: 1854`, `RETRY_PENDING: 1242`), Canary (`Valid pixels: 100%`, `EPSG:6933`, `NDVI: 0.216946`, `NDMI: -0.080497`, `EVI: 0.225452`), `Acreage estimate unavailable`, `Awaiting independent validation`, `Download JSON Status Report` button present.
2. **AP Field Candidate Review:** **PASS** — Loads cleanly (`2,144` candidates, Leaflet map, filters, review decision form).
3. **AP Cotton Statistics:** **PARTIAL** — Pill badges humanized cleanly (`Data not yet available`, `Awaiting independent validation`), while some raw `DATA_UNAVAILABLE` / `NOT_VALIDATED` text remains in KPI headings and table cells.
4. **Note:** `PID 35780` predates `/api/prototype/classification/pipeline` (returns `404`), so the Pipeline card honestly displays `Pipeline status unavailable (endpoint not reachable). No values substituted.` until `PID 35780` is reloaded.
