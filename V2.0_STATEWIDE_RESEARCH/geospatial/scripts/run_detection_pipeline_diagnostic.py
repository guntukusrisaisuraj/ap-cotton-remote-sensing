import os
import sys
import json
import rasterio
import numpy as np
import pandas as pd

if os.name == "nt":
    qgis_bin = r"C:\Program Files\QGIS 3.44.15\bin"
    if os.path.exists(qgis_bin):
        os.add_dll_directory(qgis_bin)

fast_training_site = r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Lib\site-packages"
if os.path.exists(fast_training_site) and fast_training_site not in sys.path:
    sys.path.insert(0, fast_training_site)

import joblib

base_dir = r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton"
scenes = [
    "S2A_T43PHS_20240616T051417_L2A",
    "S2A_T44QPD_20240921T050451_L2A",
    "S2B_T44PLA_20241105T050828_L2A",
]

model_path = os.path.join(base_dir, "fast_training", "model_output", "cotton_spectral_random_forest.joblib")
model = joblib.load(model_path)
model_features = list(getattr(model, "feature_names_in_", ["B2", "B3", "B4", "B8"]))
cotton_class_idx = list(model.classes_).index("cotton") if "cotton" in model.classes_ else 0

diagnostic_results = {
    "model_loaded": {
        "path": model_path,
        "type": str(type(model)),
        "input_features": model_features,
        "classes": [str(c) for c in model.classes_],
        "training_data_source": "Central Asian Crop Type Remote Sensing (Xinjiang/Tarim Basin 2020)",
        "training_samples_count": 2983,
        "validation_status_for_ap": "MODEL_NOT_VALIDATED_FOR_AP"
    },
    "rasters_audited": []
}

for scene in scenes:
    scene_dir = os.path.join(base_dir, "experimental_sentinel2_detection", "expansion_v2_20261104", "imagery", scene)
    b2_path = os.path.join(scene_dir, "B2.tif")
    b3_path = os.path.join(scene_dir, "B3.tif")
    b4_path = os.path.join(scene_dir, "B4.tif")
    b8_path = os.path.join(scene_dir, "B8.tif")
    scl_path = os.path.join(scene_dir, "SCL.tif")

    if not all(os.path.exists(p) for p in [b2_path, b3_path, b4_path, b8_path]):
        print(f"Skipping {scene}, files missing")
        continue

    with rasterio.open(b2_path) as src2, rasterio.open(b3_path) as src3, rasterio.open(b4_path) as src4, rasterio.open(b8_path) as src8:
        b2 = src2.read(1)
        b3 = src3.read(1)
        b4 = src4.read(1)
        b8 = src8.read(1)
        h, w = b2.shape
        crs = str(src2.crs)
        bounds = [src2.bounds.left, src2.bounds.bottom, src2.bounds.right, src2.bounds.top]
        transform = [float(x) for x in src2.transform][:6]

    # Cloud/water mask via SCL if present
    # SCL values: 0: NoData, 1: Saturated/Defective, 2: Dark Area, 3: Cloud Shadows, 4: Vegetation, 5: Not-Vegetated, 6: Water, 7: Unclassified, 8: Cloud Medium Prob, 9: Cloud High Prob, 10: Cirrus, 11: Snow
    scl_mask = np.ones((h, w), dtype=bool)
    scl_counts = {}
    if os.path.exists(scl_path):
        with rasterio.open(scl_path) as src_scl:
            scl = src_scl.read(1)
            u_vals, u_cnts = np.unique(scl, return_counts=True)
            scl_counts = {int(k): int(v) for k, v in zip(u_vals, u_cnts)}
            # SCL filtering: reject clouds (8, 9), shadow (3), cirrus (10)
            # Note: value 6 is Water. If entire scene is classified as water, check without water filter to observe raw vegetation
            is_valid_scl = ~np.isin(scl, [0, 1, 3, 8, 9, 10])
            if np.any(is_valid_scl):
                scl_mask = is_valid_scl

    valid_mask = (b2 > 0) & (b4 > 0) & (b8 > 0) & scl_mask
    valid_count = int(np.sum(valid_mask))

    from rasterio.warp import transform_bounds
    lonlat_bounds = list(transform_bounds(src2.crs, "EPSG:4326", *src2.bounds))
    center_lon = round((lonlat_bounds[0] + lonlat_bounds[2]) / 2.0, 6)
    center_lat = round((lonlat_bounds[1] + lonlat_bounds[3]) / 2.0, 6)

    if valid_count == 0:
        r_audit = {
            "scene_id": scene,
            "path": scene_dir,
            "provenance": "REAL_SATELLITE_OBSERVATION (Copernicus Sentinel-2 L2A)",
            "dimensions": [h, w],
            "total_pixels": h * w,
            "crs": crs,
            "bounds_utm": bounds,
            "bounds_wgs84": lonlat_bounds,
            "center_wgs84": [center_lat, center_lon],
            "valid_pixel_count": 0,
            "scl_distribution": scl_counts,
            "status": "ALL_PIXELS_MASKED (e.g. SCL Water or Cloud Shadow)"
        }
        diagnostic_results["rasters_audited"].append(r_audit)
        print(f"Audited {scene}: 0 valid pixels after SCL masking. SCL counts: {scl_counts}")
        continue

    # Compute spectral indices on valid pixels
    denom = b8[valid_mask].astype(float) + b4[valid_mask].astype(float)
    ndvi = (b8[valid_mask].astype(float) - b4[valid_mask].astype(float)) / np.where(denom == 0, 1e-6, denom)
    
    # Model prediction
    df_pixels = pd.DataFrame({
        "B2": b2[valid_mask].astype(float),
        "B3": b3[valid_mask].astype(float),
        "B4": b4[valid_mask].astype(float),
        "B8": b8[valid_mask].astype(float),
    })

    probs = model.predict_proba(df_pixels)[:, cotton_class_idx]

    cotton_pos_05 = int(np.sum(probs >= 0.50))
    cotton_pos_03 = int(np.sum(probs >= 0.30))

    r_audit = {
        "scene_id": scene,
        "path": scene_dir,
        "provenance": "REAL_SATELLITE_OBSERVATION (Copernicus Sentinel-2 L2A)",
        "dimensions": [h, w],
        "total_pixels": h * w,
        "crs": crs,
        "bounds_utm": bounds,
        "bounds_wgs84": lonlat_bounds,
        "center_wgs84": [center_lat, center_lon],
        "valid_pixel_count": valid_count,
        "valid_pixel_percentage": round((valid_count / (h * w)) * 100.0, 2),
        "scl_distribution": scl_counts,
        "band_statistics_valid_pixels": {
            "B2_mean": round(float(np.mean(b2[valid_mask])), 2),
            "B3_mean": round(float(np.mean(b3[valid_mask])), 2),
            "B4_mean": round(float(np.mean(b4[valid_mask])), 2),
            "B8_mean": round(float(np.mean(b8[valid_mask])), 2),
        },
        "ndvi_statistics": {
            "min": round(float(np.min(ndvi)), 4),
            "mean": round(float(np.mean(ndvi)), 4),
            "max": round(float(np.max(ndvi)), 4),
            "pixels_ndvi_gte_0_25": int(np.sum(ndvi >= 0.25)),
            "pct_ndvi_gte_0_25": round(float(np.mean(ndvi >= 0.25) * 100.0), 2)
        },
        "model_prediction_statistics": {
            "model_input_feature_count": len(model_features),
            "prob_min": round(float(np.min(probs)), 4),
            "prob_mean": round(float(np.mean(probs)), 4),
            "prob_max": round(float(np.max(probs)), 4),
            "prob_std": round(float(np.std(probs)), 4),
            "cotton_positive_pixels_at_0_50_threshold": cotton_pos_05,
            "cotton_positive_acreage_ha_at_0_50": round(cotton_pos_05 * 0.01, 2),
            "cotton_positive_pixels_at_0_30_threshold": cotton_pos_03,
            "cotton_positive_acreage_ha_at_0_30": round(cotton_pos_03 * 0.01, 2)
        }
    }
    diagnostic_results["rasters_audited"].append(r_audit)
    print(f"Audited {scene}: valid={valid_count}, NDVI mean={r_audit['ndvi_statistics']['mean']}, Prob max={r_audit['model_prediction_statistics']['prob_max']}, pos@0.5={cotton_pos_05}")

out_path = os.path.join(base_dir, "ap_cotton_master_system", "geospatial", "outputs", "cotton_detection_pipeline_diagnostic.json")
os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(diagnostic_results, f, indent=2)

print("Saved diagnostic JSON to:", out_path)
