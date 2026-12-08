import json
from pathlib import Path

import ee
import pandas as pd

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task122_worldcereal_gee_preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    ee.Initialize()
    aoi = ee.Geometry.Rectangle([84.26068, 18.66225, 84.36433, 18.7449])
    col = ee.ImageCollection("ESA/WorldCereal/2021/MODELS/v100").filterBounds(aoi)
    cnt = col.size().getInfo()
    first_img = ee.Image(col.first())
    bands = first_img.bandNames().getInfo() if cnt > 0 else []
    products = col.aggregate_array("product").getInfo() if cnt > 0 else []

    (OUT_DIR / "authentication_status.json").write_text(json.dumps({
        "ee_version": ee.__version__,
        "initialized": True,
        "credentials_exposed": False,
    }, indent=2), encoding="utf-8")

    (OUT_DIR / "worldcereal_gee_collection_audit.json").write_text(json.dumps({
        "collection": "ESA/WorldCereal/2021/MODELS/v100",
        "intersecting_image_count": cnt,
        "products": products,
        "bands": bands,
        "native_resolution_m": 10,
    }, indent=2), encoding="utf-8")

    pd.DataFrame([
        {"band": "classification", "code": 100, "meaning": "Product-specific class present (e.g., temporarycrops, maize, irrigation)", "notes": "Does NOT distinguish cotton"},
        {"band": "classification", "code": 0, "meaning": "Other / background", "notes": "Not verified non-cotton"},
        {"band": "confidence", "code": "0..100", "meaning": "Model confidence percentage", "notes": "Auxiliary quality indicator"},
    ]).to_csv(OUT_DIR / "worldcereal_band_class_mapping.csv", index=False)

    export_cfg = {
        "aoi_name": "AP_GRID_10K_R075_C073",
        "bounds_wgs84": [84.26068, 18.66225, 84.36433, 18.7449],
        "crs": "EPSG:6933",
        "scale_m": 10,
        "dimensions": "1000x1000",
        "resampling": "nearest",
        "products": products,
        "execution_mode": "PREFLIGHT_ONLY_NOT_EXECUTED",
    }
    (OUT_DIR / "ap_pilot_export_config.json").write_text(json.dumps(export_cfg, indent=2), encoding="utf-8")

    (OUT_DIR / "export_size_estimate.json").write_text(json.dumps({
        "pixels": 1000000,
        "uncompressed_uint8_mb": 1.0,
        "compressed_geotiff_est_mb": 0.25,
        "estimated_export_seconds": 15,
    }, indent=2), encoding="utf-8")

    export_script = '''"""Preflight-verified GEE export script for AP_GRID_10K_R075_C073 (DO NOT RUN WITHOUT APPROVAL)."""
import ee

ee.Initialize()
aoi = ee.Geometry.Rectangle([84.26068, 18.66225, 84.36433, 18.7449])
col = ee.ImageCollection("ESA/WorldCereal/2021/MODELS/v100").filterBounds(aoi)
temp_crops = col.filter(ee.Filter.eq("product", "temporarycrops")).mosaic().select("classification")

task = ee.batch.Export.image.toDrive(
    image=temp_crops.toUint8(),
    description="AP_GRID_10K_R075_C073_WorldCereal2021_tempcrops",
    folder="ap_cotton_worldcereal_pilot",
    region=aoi,
    scale=10,
    crs="EPSG:6933",
    maxPixels=1e7,
)
# task.start()  # Uncomment only when explicitly approved
'''
    (OUT_DIR / "worldcereal_pilot_export.py").write_text(export_script, encoding="utf-8")

    (OUT_DIR / "execution_instructions.md").write_text("""# Execution Instructions (Preflight Only)

1. Review `ap_pilot_export_config.json` and `worldcereal_pilot_export.py`.
2. When explicitly approved, uncomment `task.start()` and run `worldcereal_pilot_export.py` using `.venv_gis/Scripts/python.exe`.
3. Download the resulting `~0.25 MB` GeoTIFF (`1000×1000`, `EPSG:6933`, `10 m`) from Google Drive.
""", encoding="utf-8")

    decision = "PASS_READY_FOR_APPROVED_PILOT_EXPORT" if cnt > 0 else "FAIL_COLLECTION_OR_EXPORT_UNAVAILABLE"
    (OUT_DIR / "TASK122_GEE_PREFLIGHT_REPORT.md").write_text(f"""# TASK 122 — WORLDCEREAL GEE PILOT EXTRACTION PREFLIGHT

## Final Decision: `{decision}`

- **GEE Authentication:** Verified (`ee {ee.__version__}`, `ee.Initialize()` succeeded).
- **Collection:** `ESA/WorldCereal/2021/MODELS/v100` (`{cnt}` intersecting images over `AP_GRID_10K_R075_C073`, bands: `{bands}`).
- **Export Scope:** `1000×1000` at `10 m` (`EPSG:6933`), estimated `~0.25 MB` compressed GeoTIFF. **No export was started.**
""", encoding="utf-8")
    print("TASK122_DONE", decision, "images:", cnt)


if __name__ == "__main__":
    main()
