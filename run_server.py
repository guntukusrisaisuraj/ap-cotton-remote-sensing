import os
import sys

# 1. Add QGIS bin for GDAL/GEOS/spatial DLLs
if os.name == "nt":
    qgis_bin = r"C:\Program Files\QGIS 3.44.15\bin"
    if os.path.exists(qgis_bin):
        try:
            os.add_dll_directory(qgis_bin)
        except Exception:
            pass

# 2. Add fast_training .venv site-packages for Starlette and Uvicorn
fast_training_site = r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Lib\site-packages"
if os.path.exists(fast_training_site) and fast_training_site not in sys.path:
    sys.path.insert(0, fast_training_site)

sys.path.insert(0, ".")

import uvicorn
from backend_api.server import app

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 8000))
    print(f"Starting AP Cotton Field Detection Server on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
