# Website Defect Audit (`WEBSITE_DEFECT_AUDIT.md`)

- **CRITICAL:** Duplicate port-`8000` API listeners (`PID 20264` & `PID 35780`) causing `ERR_EMPTY_RESPONSE` on `/api/prototype/*` (left untouched awaiting explicit user approval).
- **HIGH:** Contradictory `Network: ONLINE` / `API: UNAVAILABLE` badges, empty `{}` acquisition display, stale `task-11207` heading, and blank dashes (`—`) on the Canary card when API is offline.
- **HIGH:** Raw technical status codes (`DATA_UNAVAILABLE`, `NOT_VALIDATED`, `NOT_AVAILABLE`, `MODEL_NOT_TRAINED`) shown directly to users in Cotton Statistics & Prototype pages.
- **MEDIUM:** Field Candidate Review page notes browser-local persistence; server-backed M08 GT persistence exists in Prototype API once port `8000` is cleaned up.
