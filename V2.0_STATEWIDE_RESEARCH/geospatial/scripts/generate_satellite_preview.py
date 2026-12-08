import json
from datetime import datetime, timezone
from pathlib import Path

out_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs")

preview_data = {
    "preview_timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "preview_target": "REAL_SATELLITE_ACQUISITION_PREVIEW",
    "pilot_tile_id": "AP_TILE_R0036_C0019",
    "pilot_district": "Kurnool",
    "pilot_crs": "EPSG:32644",
    "earth_engine_authentication": {
        "status": "AUTHENTICATION_REQUIRED",
        "interactive_auth_command": "earthengine authenticate",
        "service_account_configured": False,
        "token_detected_in_offline_sandbox": False,
        "offline_sandbox_safe": True
    },
    "collections": {
        "optical": {
            "satellite": "Sentinel-2 MSI",
            "level": "Level-2A (Bottom of Atmosphere Reflectance)",
            "ee_collection": "COPERNICUS/S2_SR_HARMONIZED",
            "bands_10m": ["B2", "B3", "B4", "B8"],
            "bands_20m": ["B5", "B6", "B7", "B8A", "B11", "B12"],
            "cloud_masking": "SCL (Scene Classification Layer: classes 3, 7, 8, 9, 10 masked) + QA60 bitmask fallback",
            "scaling": "Single multiplication by 0.0001 (reflectance 0.0 to 1.0)",
            "nodata_value": -9999.0,
            "export_dtype": "float32"
        },
        "sar": {
            "satellite": "Sentinel-1 C-SAR",
            "level": "Level-1 GRD (Ground Range Detected, IW Mode)",
            "ee_collection": "COPERNICUS/S1_GRD",
            "polarizations": ["VV", "VH"],
            "preprocessing": "Border noise removal, thermal noise removal, radiometric calibration to gamma0/sigma0 (dB), terrain correction (SRTM 30m)",
            "export_dtype": "float32",
            "nodata_value": -9999.0
        }
    },
    "temporal_windows": {
        "WINDOW_A": {
            "phase": "Vegetative / Squaring",
            "start_date": "2020-09-01",
            "end_date": "2020-09-30"
        },
        "WINDOW_B": {
            "phase": "Flowering / Boll Formation",
            "start_date": "2020-10-15",
            "end_date": "2020-11-15"
        }
    },
    "export_grid_specifications": {
        "10m_resolution": {
            "resolution_m": 10.0,
            "expected_shape": [1000, 1000],
            "affine_transform": [10.0, 0.0, 249360.0, 0.0, -10.0, 1720420.0],
            "format": "Cloud-Optimized GeoTIFF (COG)",
            "drive_folder": "AP_Cotton_V2_Sentinel2_Pilot"
        },
        "20m_resolution": {
            "resolution_m": 20.0,
            "expected_shape": [500, 500],
            "affine_transform": [20.0, 0.0, 249360.0, 0.0, -20.0, 1720420.0],
            "format": "Cloud-Optimized GeoTIFF (COG)",
            "drive_folder": "AP_Cotton_V2_Sentinel2_Pilot"
        }
    },
    "export_safety_and_authorization_checklist": {
        "canonical_manifest_sha256": "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576",
        "raw_manifest_file_sha256": "661513256de99710d48ab6fc424de8047076964d4b16451583b09225c4259a82",
        "total_manifest_products": 20,
        "eligible_products_count": 18,
        "excluded_products_count": 2,
        "excluded_product_ids": [
            "EXP_AP_TILE_R0037_C0028_WINDOW_A_10m",
            "EXP_AP_TILE_R0037_C0028_WINDOW_A_20m"
        ],
        "excluded_reason": "Prakasam Window A excessive cloud coverage (>40% valid pixels masked). REVIEW_REQUIRED.",
        "user_approval_granted_count": 0,
        "active_export_tasks_submitted": 0,
        "export_execution_permitted": False,
        "enforcement_action": "Strict prohibition of live task submission. Offline dry-run verification only."
    }
}

preview_path = out_dir / "real_satellite_acquisition_preview.json"
with open(preview_path, "w", encoding="utf-8") as f:
    json.dump(preview_data, f, indent=2)

print(f"Wrote acquisition preview to {preview_path}")
