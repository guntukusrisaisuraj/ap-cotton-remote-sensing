# Live API Verification (`LIVE_API_VERIFICATION.md`)

All **7/7** required endpoints returned **HTTP 200** on `http://127.0.0.1:8000` (`PID 35780`):
- `GET /api/prototype/health` -> `HTTP 200` (`728` bytes, `all_software_checks_passed: true`)
- `GET /api/prototype/imagery/canary` -> `HTTP 200` (`596` bytes, `AP_GRID_10K_CELL_0966`, `W4`, `EPSG:6933`)
- `GET /api/prototype/gt/summary` -> `HTTP 200` (`914` bytes, `total_records: 0`, `verified_records: 0`)
- `GET /api/prototype/classification/status` -> `HTTP 200` (`413` bytes, `MODEL_NOT_TRAINED`)
- `GET /api/prototype/acreage/status` -> `HTTP 200` (`174` bytes, `NOT_AVAILABLE`)
- `GET /api/prototype/validation/status` -> `HTTP 200` (`721` bytes, `SCIENTIFICALLY_VALIDATED: false`)
- `GET /api/prototype/modules/status` -> `HTTP 200` (`1,471` bytes)
