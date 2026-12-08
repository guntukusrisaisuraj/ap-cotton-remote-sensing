# Windows Execution Runbook (Task 90)

1. **Connectivity Check:** `powershell -File check_connectivity.ps1`
2. **USDA CDL (10m, 2024):** `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe acquire_usda_cdl_lubbock.py`
3. **Copernicus STAC Discovery:** `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe discover_copernicus_stac.py`
4. **Optional Download:** Disabled by default in `download_sentinel_optional.py`.
