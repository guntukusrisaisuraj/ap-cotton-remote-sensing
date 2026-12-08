$ErrorActionPreference = "Stop"

$ProjectRoot = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
$PythonExe = "C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe"
$QgisBin = "C:\Program Files\QGIS 3.44.15\bin"
$SitePackages = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Lib\site-packages"
$PrototypeDir = Join-Path $ProjectRoot "prototype_v1"
$WebAppDir = Join-Path $ProjectRoot "web_app"
$WebDistDir = Join-Path $WebAppDir "dist"

Write-Host ""
Write-Host "AGRISENSE AI - AP COTTON FIELD DETECTION PLATFORM (REACT + VITE + STARLETTE/UVICORN)" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------------------------------"

$env:PATH = "$QgisBin;" + $env:PATH
$env:PYTHONPATH = "$SitePackages;$PrototypeDir;$ProjectRoot"
$env:PYTHONNOUSERSITE = "1"

Write-Host "[INFO] Building React + TypeScript + Vite frontend bundle..." -ForegroundColor Yellow
Push-Location $WebAppDir
npm run build
Pop-Location

Write-Host "[OK] Starting Full-Stack Geospatial Web Server on http://localhost:8005" -ForegroundColor Green
Set-Location $ProjectRoot
& $PythonExe -m uvicorn backend_api.server:app --host 127.0.0.1 --port 8005
