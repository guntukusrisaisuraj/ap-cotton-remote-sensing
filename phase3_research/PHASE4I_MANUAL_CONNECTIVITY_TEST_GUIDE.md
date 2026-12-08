# Manual Earth Search Metadata Connectivity Test

Run this only from an ordinary Windows terminal where outbound access is permitted by your organization. The diagnostic makes one metadata-only STAC POST and exits. It does not retry, follow redirects, fetch item assets, download imagery, or invoke the acquisition runner.

## Command Prompt (CMD)

```cmd
"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\phase3_research\phase4f2_earth_search_metadata_test.py"
```

## PowerShell

```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\phase3_research\phase4f2_earth_search_metadata_test.py"
```

The script refuses to send a request if `sys.executable` is not the specified virtual-environment interpreter. Copy the single JSON result line for the connectivity record. A successful empty FeatureCollection means the STAC endpoint returned a structurally valid response, but the collection cannot be confirmed from returned Items when there are no features. A non-empty result is checked to ensure each returned Item identifies `sentinel-2-l2a`; the script reports only a feature count and validation outcome, not scene IDs or asset links.

The current prepared request is a conservative metadata-only STAC Item Search: `POST https://earth-search.aws.element84.com/v1/search`, collection `sentinel-2-l2a`, bbox `[76.7, 12.6, 84.8, 19.2]`, date interval `2026-06-01T00:00:00Z/2026-11-04T23:59:59Z`, cloud cover below 30, and a 100-item limit. The optional sort clause from the earlier request was removed because its field notation is a plausible HTTP 400 cause and the server error body was not retained. This is a diagnostic candidate, not a verified server-side correction. The script uses a 10-second connect timeout, 30-second read timeout, normal TLS certificate verification, a Requests adapter with zero retries, and redirects disabled. If a later response is non-200, the script records up to 2,000 characters of its error body.

