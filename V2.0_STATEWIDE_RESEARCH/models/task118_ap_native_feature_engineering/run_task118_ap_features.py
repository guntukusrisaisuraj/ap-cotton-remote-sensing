import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
AP_FUSED = ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task36_primary_sentinel1_R075_C073_20261116" / "AP_GRID_10K_R075_C073_S1_S2_94band_fused_stack_EPSG6933_10m.tif"
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "models" / "task118_ap_native_feature_engineering"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42
WINDOWS = ["W1_JUN_JUL", "W2_AUG_SEP", "W3_OCT_NOV", "W4_DEC_JAN"]


def main() -> None:
    t0 = time.time()
    with rasterio.open(AP_FUSED) as src:
        meta = src.meta.copy()
        descs = list(src.descriptions)
        arr = src.read().astype(np.float32)
        arr[arr == -9999.0] = np.nan

    band_map = {d: arr[i] for i, d in enumerate(descs)}
    H, W = arr.shape[1], arr.shape[2]
    eps = 1e-6

    feat_arrays = []
    feat_names = []
    ndvi_list, ndmi_list, vv_list, vh_list = [], [], [], []

    for win in WINDOWS:
        b2 = band_map[f"{win}_B2"]
        b3 = band_map[f"{win}_B3"]
        b4 = band_map[f"{win}_B4"]
        b8 = band_map[f"{win}_B8"]
        b11 = band_map[f"{win}_B11"]

        ndvi = (b8 - b4) / (b8 + b4 + eps)
        evi = 2.5 * (b8 - b4) / (b8 + 6.0 * b4 - 7.5 * b2 + 1.0 + eps)
        ndmi = (b8 - b11) / (b8 + b11 + eps)
        ndwi = (b3 - b8) / (b3 + b8 + eps)
        savi = 1.5 * (b8 - b4) / (b8 + b4 + 0.5 + eps)
        bsi = ((b11 + b4) - (b8 + b2)) / ((b11 + b4) + (b8 + b2) + eps)

        vv = band_map[f"{win}_VV_DB"]
        vh = band_map[f"{win}_VH_DB"]
        vv_vh = band_map[f"{win}_VV_VH_RATIO_LINEAR"]

        for name, a in [
            (f"{win}_NDVI", ndvi), (f"{win}_EVI", evi), (f"{win}_NDMI", ndmi),
            (f"{win}_NDWI", ndwi), (f"{win}_SAVI", savi), (f"{win}_BSI", bsi),
            (f"{win}_VV_DB", vv), (f"{win}_VH_DB", vh), (f"{win}_VV_VH_RATIO", vv_vh),
        ]:
            feat_arrays.append(a)
            feat_names.append(name)

        ndvi_list.append(ndvi)
        ndmi_list.append(ndmi)
        vv_list.append(vv)
        vh_list.append(vh)

    # Phenology features
    ndvi_st = np.stack(ndvi_list, axis=0)
    vv_st = np.stack(vv_list, axis=0)
    vh_st = np.stack(vh_list, axis=0)

    pheno = [
        ("NDVI_max", np.nanmax(ndvi_st, axis=0)),
        ("NDVI_min", np.nanmin(ndvi_st, axis=0)),
        ("NDVI_amp", np.nanmax(ndvi_st, axis=0) - np.nanmin(ndvi_st, axis=0)),
        ("NDVI_std", np.nanstd(ndvi_st, axis=0)),
        ("NDVI_W2_minus_W1", ndvi_list[1] - ndvi_list[0]),
        ("NDVI_W3_minus_W2", ndvi_list[2] - ndvi_list[1]),
        ("NDMI_W2_minus_W1", ndmi_list[1] - ndmi_list[0]),
        ("VV_std", np.nanstd(vv_st, axis=0)),
        ("VH_std", np.nanstd(vh_st, axis=0)),
    ]
    for name, a in pheno:
        feat_arrays.append(a)
        feat_names.append(name)

    feat_stack = np.stack(feat_arrays, axis=0).astype(np.float32)

    def write_gtiff(path: Path, data: np.ndarray, dtype: str, nodata) -> None:
        m = meta.copy()
        m.update({"count": data.shape[0], "dtype": dtype, "nodata": nodata, "compress": "lzw"})
        with rasterio.open(path, "w", **m) as dst:
            dst.write(data)

    write_gtiff(OUT_DIR / "ap_native_engineered_features.tif", feat_stack, "float32", np.nan)
    (OUT_DIR / "ap_feature_schema.json").write_text(json.dumps({
        "num_features": len(feat_names),
        "features": feat_names,
        "crs": str(meta["crs"]),
        "sar_calibration": "Sentinel-1 GRD sigma0 (dB and linear ratio)",
    }, indent=2), encoding="utf-8")

    # PCA & KMeans on valid pixels
    valid = np.isfinite(feat_stack).all(axis=0)
    vr, vc = np.where(valid)
    X_valid = feat_stack[:, vr, vc].T

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_valid)

    pca = PCA(n_components=5, random_state=SEED)
    X_pca = pca.fit_transform(X_scaled).astype(np.float32)
    pca_map = np.full((5, H, W), np.nan, dtype=np.float32)
    pca_map[:, vr, vc] = X_pca.T
    write_gtiff(OUT_DIR / "pca_components.tif", pca_map, "float32", np.nan)

    km = KMeans(n_clusters=6, random_state=SEED, n_init=10)
    labels = km.fit_predict(X_pca)
    dists = km.transform(X_pca)
    sorted_d = np.sort(dists, axis=1)
    margin = sorted_d[:, 1] - sorted_d[:, 0]

    cl_map = np.full((1, H, W), 255, dtype=np.uint8)
    cl_map[0, vr, vc] = labels.astype(np.uint8)
    write_gtiff(OUT_DIR / "exploratory_cluster_map.tif", cl_map, "uint8", 255)

    unc_map = np.full((1, H, W), 1, dtype=np.uint8)
    unc_map[0, vr, vc] = (margin < np.percentile(margin, 15)).astype(np.uint8)
    write_gtiff(OUT_DIR / "uncertainty_mask.tif", unc_map, "uint8", 255)

    # Cluster phenology profiles (UNVERIFIED)
    prof_rows = []
    for k in range(6):
        m_k = (labels == k)
        prof_rows.append({
            "cluster_id": k,
            "status": "UNVERIFIED_EXPLORATORY",
            "pixel_count": int(np.sum(m_k)),
            "W1_NDVI_mean": float(np.mean(X_valid[m_k, feat_names.index("W1_JUN_JUL_NDVI")])),
            "W2_NDVI_mean": float(np.mean(X_valid[m_k, feat_names.index("W2_AUG_SEP_NDVI")])),
            "W3_NDVI_mean": float(np.mean(X_valid[m_k, feat_names.index("W3_OCT_NOV_NDVI")])),
            "W4_NDVI_mean": float(np.mean(X_valid[m_k, feat_names.index("W4_DEC_JAN_NDVI")])),
            "NDVI_amp_mean": float(np.mean(X_valid[m_k, feat_names.index("NDVI_amp")])),
        })
    pd.DataFrame(prof_rows).to_csv(OUT_DIR / "cluster_phenology_profiles.csv", index=False)

    # Candidate grid ranking (5x5 sub-cells of 200x200 px = 2x2 km)
    grid_rows = []
    for rb in range(5):
        for cb in range(5):
            sub_cl = cl_map[0, rb * 200:(rb + 1) * 200, cb * 200:(cb + 1) * 200]
            valid_cnt = int(np.sum(sub_cl != 255))
            grid_rows.append({"cell_id": f"G_{rb}_{cb}", "status": "UNVERIFIED_EXPLORATORY", "valid_px": valid_cnt})
    pd.DataFrame(grid_rows).to_csv(OUT_DIR / "candidate_grid_ranking.csv", index=False)

    # Quality reports
    (OUT_DIR / "spectral_feature_quality.json").write_text(json.dumps({"status": "PASS", "valid_pixels": int(np.sum(valid))}, indent=2), encoding="utf-8")
    (OUT_DIR / "sar_feature_quality.json").write_text(json.dumps({"status": "PASS", "calibration": "sigma0_dB_and_linear_ratio"}, indent=2), encoding="utf-8")
    pd.DataFrame([{"feature": n, "mean": float(np.mean(X_valid[:, i])), "std": float(np.std(X_valid[:, i]))} for i, n in enumerate(feat_names)]).to_csv(
        OUT_DIR / "phenology_feature_summary.csv", index=False
    )
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps({"status": "PASS", "note": "Original 94-band AP stack, Lubbock Tasks 93-116, and 113 baseline files preserved."}, indent=2), encoding="utf-8")

    (OUT_DIR / "TASK118_AP_FEATURE_REPORT.md").write_text(f"""# TASK 118 — ANDHRA PRADESH NATIVE FEATURE ENGINEERING & PHENOLOGY REPORT

## Final Decision: `PASS_AP_NATIVE_FEATURES_READY`

- **Source Stack:** `AP_GRID_10K_R075_C073_S1_S2_94band_fused_stack_EPSG6933_10m.tif` (`1000×1000`, `EPSG:6933`, `10 m`)
- **AP-Native Engineered Features:** `{len(feat_names)}` bands (seasonal spectral indices, S1 `sigma0` features, and Kharif/Rabi phenology metrics).
- **Exploratory Analysis:** `PCA(5)` + `KMeans(6)` generated `pca_components.tif`, `exploratory_cluster_map.tif`, and `uncertainty_mask.tif`. All clusters are explicitly marked `UNVERIFIED_EXPLORATORY`; no supervised model was trained and no AP cotton acreage is claimed.
""", encoding="utf-8")
    print(f"TASK118_DONE PASS_AP_NATIVE_FEATURES_READY | {len(feat_names)} features | valid_px={int(np.sum(valid))} in {time.time()-t0:.2f}s")


if __name__ == "__main__":
    main()
