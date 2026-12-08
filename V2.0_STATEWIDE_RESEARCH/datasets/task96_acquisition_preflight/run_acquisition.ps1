$ErrorActionPreference = 'Stop'
$py = "V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe"
$dir = "V2.0_STATEWIDE_RESEARCH\datasets\task96_acquisition_preflight"
& $py "$dir\acquisition_preflight.py"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py "$dir\acquire_lubbock_sentinel.py" --dry-run
