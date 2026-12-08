# TASK 91F — USDA 2024 10m Archive URL Correction & Workflow Repair

- **Corrected URL:** `https://www.nass.usda.gov/sites/default/files/Research_and_Science/Cropland/Release/datasets/2024_10m_cdls.zip`
- **Sandbox Status:** `BLOCKED_NETWORK` (offline sandbox; run `--check-url` on Windows).
- **PowerShell Fail-Fast:** `run_task91F_windows.ps1` enforces `$ErrorActionPreference = 'Stop'` and `$LASTEXITCODE -ne 0` checks after every stage.
