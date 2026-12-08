# Prototype API Integration Report (`PROTOTYPE_API_INTEGRATION_REPORT.md`)

- **API Base URL:** `http://127.0.0.1:8000/api/prototype`
- **Implemented Endpoints (`scripts/ap_cotton_prototype_api.py`):** `/health`, `/imagery/canary`, `/districts`, `/modules/status`, `/classification/status`, `/classification/pipeline`, `/acreage/status`, `/validation/status`, `/gt/summary`, `/gt/records`, `/gt/review`, `/gt/export`, `/m06/upload`.
- **Remaining Blocker:** Duplicate `ap_cotton_prototype_api.py` processes (`PID 20264`, `PID 35780`) remain bound to port `8000` and cause `ERR_EMPTY_RESPONSE`; left untouched per strict safety constraint awaiting explicit user approval.
