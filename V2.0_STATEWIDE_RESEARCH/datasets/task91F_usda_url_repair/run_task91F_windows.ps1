$ErrorActionPreference = 'Stop'
$py = "V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe"
$t91f = "V2.0_STATEWIDE_RESEARCH\datasets\task91F_usda_url_repair"
$t91e = "V2.0_STATEWIDE_RESEARCH\datasets\task91E_usda_cdl_2024_native_10m"

& $py "$t91f\download_usda_cdl_2024_v2.py" --check-url
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py "$t91f\download_usda_cdl_2024_v2.py" --out-dir "$t91f\raw"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py "$t91e\verify_archive.py" "$t91f\raw\2024_10m_cdls.zip"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py "$t91e\extract_lubbock_cdl.py" "$t91f\raw\2024_10m_cdls.zip" --out-tif "$t91f\USDA_CDL_2024_Lubbock_10m.tif"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py "$t91e\validate_lubbock_raster.py" "$t91f\USDA_CDL_2024_Lubbock_10m.tif"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
