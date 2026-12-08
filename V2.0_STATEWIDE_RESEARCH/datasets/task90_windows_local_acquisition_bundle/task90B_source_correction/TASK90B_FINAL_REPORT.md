# TASK 90B — Final Source Correction & Regional Download Investigation Report

- **Corrected Official URL:** `https://www.nass.usda.gov/Research_and_Science/Cropland/Release/datasets/2024_10m_cdls.zip` (~9.0 GB national archive, 10m resolution).
- **30m URL Rejection:** Enforced in `acquire_usda_cdl_lubbock.py` (`ValueError` if `"30m"` in URL).
- **Dry-Run Verification:** Passed (`exit code 0`, `free_disk_gb: 204.35`, `aoi: [-101.9, 33.5, -101.79, 33.59]`).
- **HTTP Metadata & Regional Download:** Live HTTP `HEAD` check is `BLOCKED_OFFLINE_SANDBOX`; on Windows, either download the 9.0 GB national archive or use CroplandCROS interactive AOI export for Lubbock County, TX.
- **Baseline Integrity:** All 113 protected baseline files remain untouched.
