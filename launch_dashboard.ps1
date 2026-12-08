$ErrorActionPreference = "Stop"

$ProjectRoot = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
$PythonExe = "C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe"
$SitePackages = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Lib\site-packages"
$PrototypeDir = Join-Path $ProjectRoot "prototype_v1"
$Dashboard = Join-Path $ProjectRoot "dashboard\app.py"

Write-Host ""
Write-Host "AP COTTON FIELD DETECTION SYSTEM V1.0" -ForegroundColor Cyan
Write-Host "-------------------------------------"

# Check files
foreach ($Path in @($PythonExe, $SitePackages, $Dashboard)) {
    if (!(Test-Path $Path)) {
        Write-Host "[ERROR] Missing: $Path" -ForegroundColor Red
        exit 1
    }
}

Write-Host "[OK] Project files verified" -ForegroundColor Green

# Set Python paths
$env:PYTHONPATH = "$SitePackages;$PrototypeDir;$ProjectRoot"
$env:PYTHONNOUSERSITE = "1"

# Verify dependencies
Write-Host "[INFO] Checking Python dependencies..."

& $PythonExe -c "import streamlit, rasterio, pydeck, numpy, pandas, scipy, joblib, PIL; print('SUCCESS')"

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Dependency verification failed" -ForegroundColor Red
    exit 1
}

Write-Host "[OK] Dependencies verified" -ForegroundColor Green

# Change directory
Set-Location $ProjectRoot

# Launch dashboard
Write-Host ""
Write-Host "Starting AP Cotton Dashboard..." -ForegroundColor Cyan
Write-Host "URL: http://localhost:8531" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop."
Write-Host ""

& $PythonExe -m streamlit run $Dashboard `
    --server.address 127.0.0.1 `
    --server.port 8531 `
    --browser.gatherUsageStats false `
    --theme.base "light" `
    --theme.primaryColor "#15803d" `
    --theme.backgroundColor "#f8fafc" `
    --theme.secondaryBackgroundColor "#ffffff" `
    --theme.textColor "#0f172a"
