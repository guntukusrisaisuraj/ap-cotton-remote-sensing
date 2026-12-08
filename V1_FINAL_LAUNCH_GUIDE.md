# V1.0 FINAL LAUNCH GUIDE — AP COTTON FIELD DETECTION SYSTEM
**Project Location:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`  
**Application Entry Point:** `dashboard/app.py`  
**Standard Port:** `8531`  
**Dashboard URL:** `http://localhost:8531`

---

## 1. Environment Architecture & Diagnosis

The project's virtual environment at `fast_training\.venv` contains all required production libraries (`streamlit`, `rasterio`, `pydeck`, `numpy`, `pandas`, `scipy`, `joblib`, `PIL`). However, its configuration file `pyvenv.cfg` references a base Python executable (`C:\Users\User\AppData\Local\Python\pythoncore-3.12-64\python.exe`) that is no longer accessible on the host machine.

A fully compatible, verified 64-bit Python 3.12.14 runtime is installed and verified at:
```text
C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe
```

By configuring `PYTHONPATH` to include the virtual environment's `site-packages`, the system achieves **100% dependency compatibility** without modifying the virtual environment or installing new packages.

---

## 2. Recommended Launch Method (Automated Script)

A dedicated, pre-flight checked launcher script is located in the project root:
[`launch_dashboard.ps1`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/launch_dashboard.ps1)

### Execution Steps:
1. Open PowerShell on Windows.
2. Navigate to the project root:
   ```powershell
   Set-Location 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system'
   ```
3. Run the launch script:
   ```powershell
   .\launch_dashboard.ps1
   ```

The script automatically:
- Verifies that the Python 3.12 executable exists.
- Verifies that the required `site-packages` directory exists.
- Performs an in-memory pre-flight import test of all 7 core packages.
- Configures custom geospatial UI themes (`dark` slate/navy theme with emerald accents).
- Starts the Streamlit server bound to `127.0.0.1:8531`.

---

## 3. Alternative Direct Command Line Launch

If you prefer executing directly from a single PowerShell command:

```powershell
Set-Location 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system'
$env:PYTHONPATH = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Lib\site-packages;D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\prototype_v1;D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
& "C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe" -m streamlit run "dashboard\app.py" --server.address 127.0.0.1 --server.port 8531 --browser.gatherUsageStats false
```

---

## 4. Troubleshooting & Verification

| Issue | Cause | Solution |
| :--- | :--- | :--- |
| `ExecutionPolicy` error | PowerShell script execution disabled | Run `powershell -ExecutionPolicy Bypass -File .\launch_dashboard.ps1` |
| `Port 8531 is already in use` | Another instance is already running | Terminate the previous process or launch with custom port: `.\launch_dashboard.ps1 -Port 8532` |
| `No module named ...` | `PYTHONPATH` not populated | Ensure `launch_dashboard.ps1` is used, which sets `$env:PYTHONPATH` automatically |
| Browser does not open automatically | Headless / server mode | Open your browser and navigate manually to **`http://localhost:8531`** |

---

## 5. Stopping the Dashboard

To stop the Streamlit application:
- Press `Ctrl + C` in the PowerShell terminal window running the dashboard.

