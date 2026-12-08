# API Documentation — `/api/satellite/timeline`

- **Method:** `GET`
- **URL:** `/api/satellite/timeline`
- **Response:**
  - `status`: `"VERIFIED"` | `"METADATA_NOT_YET_INDEXED"`
  - `count`: `integer`
  - `records`: `array` of verified Sentinel-1 / Sentinel-2 acquisition records from Task 58
  - `note`: provenance note
