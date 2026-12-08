# Phase 4I — Standalone Earth Search Connectivity Test Preparation

**Status: prepared; connectivity script was not executed.** No network request was made during preparation.

## Files created

- `phase4f2_earth_search_metadata_test.py` — standalone diagnostic, separate from the imagery acquisition helper.
- `tests/test_phase4i_connectivity_script_static.py` — static AST-based checks; it does not import or execute the diagnostic.
- `PHASE4I_MANUAL_CONNECTIVITY_TEST_GUIDE.md` — manual CMD and PowerShell commands.
- `PHASE4I_CONNECTIVITY_TEST_PREPARATION_REPORT.md` — this report.

No existing files were changed.

## Request definition

- Endpoint: `https://earth-search.aws.element84.com/v1/search`
- Method: one `POST` using Python Requests.
- STAC Item Search JSON: collection `sentinel-2-l2a`; bbox `[76.7, 12.6, 84.8, 19.2]`; datetime `2026-06-01T00:00:00Z/2026-11-04T23:59:59Z`; `eo:cloud_cover < 30`; ascending sort by `eo:cloud_cover`; limit 100.
- Headers: `Accept: application/geo+json`, `Content-Type: application/json`.
- Timeout: `(10, 30)` seconds for connect and read.
- TLS: certificate verification enabled (`verify=True`).
- Retries: explicit `HTTPAdapter(max_retries=0)`.
- Redirects: disabled (`allow_redirects=False`). A redirect response is recorded as returned; it is not followed.

The only HTTP call is one `session.post` inside `run_once()`. The script checks that it is running under the exact configured venv interpreter before sending. It parses the STAC response structure and the `collection` field on returned Items; for an empty FeatureCollection it marks collection identity unverified. It records status, elapsed time, content type, Requests exception type/message, and a note that DNS/TCP/TLS timing is not instrumented.

## Data and scope protection

The script does not import `phase4_acquisition`, Rasterio, or the COG decoder. It does not access any asset `href`, fetch assets or imagery, select scenes, invoke the acquisition runner, or write a report/state file. It does not read or modify the persistent ledger. Existing 12-scene and 2 GiB limits are untouched.

## Offline validation

Ran only static/offline validation with the specified venv Python:

```powershell
& 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe' -m unittest discover -s tests -p 'test_phase4i_connectivity_script_static.py' -v
```

**5 tests passed.** A separate `compile(source, filename, "exec")` syntax check also passed without executing the script.

The tests parse and compile the script source without executing it. They verify the endpoint and request payload, one `POST` call and no other HTTP verb, finite timeout, TLS verification, no redirects, zero-retry adapter, and separation from acquisition/asset code. No connection test was run. The diagnostic script itself was not executed.

## Ledger, protected outputs, and network activity

- Acquisition ledger remains `phase4_byte_ledger_v1`, limit **2,147,483,648 bytes**, accepted bytes **0**, entries **0**; it was validated read-only after offline checks.
- No model, database, candidate ID, historical raster, dashboard or acquisition output was changed.
- **No network request was made during preparation. No imagery was downloaded.**

## Manual command

From Windows CMD, execute:

```cmd
"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\phase3_research\phase4f2_earth_search_metadata_test.py"
```

This only prepares the user's manually initiated one-request test; Phase 4F.2 has not been run.

