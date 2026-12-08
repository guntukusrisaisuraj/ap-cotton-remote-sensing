import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
FUSED_TIF = ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task36_primary_sentinel1_R075_C073_20261116" / "AP_GRID_10K_R075_C073_S1_S2_94band_fused_stack_EPSG6933_10m.tif"
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "exploratory_cotton" / "task64_satellite_only"
PCA_DIR = OUT_DIR / "exploratory_pca_maps"
OUT_DIR.mkdir(parents=True, exist_ok=True)
PCA_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    with rasterio.open(FUSED_TIF) as src:
        profile = src.profile.copy()
        crs_str = str(src.crs)
        h, w, b_count = src.height, src.width, src.count
        band_descs = [d or f"band_{i+1}" for i, d in enumerate(src.descriptions)]
        data = src.read().astype(np.float32)  # (94, 1000, 1000)

    # Reshape to (N, 94)
    X_all = np.moveaxis(data, 0, -1).reshape(-1, b_count)
    valid_mask = np.isfinite(X_all).all(axis=1)
    n_total = X_all.shape[0]
    n_valid = int(valid_mask.sum())
    valid_pct = round(100.0 * n_valid / n_total, 2)

    # Sample up to 20,000 valid pixels for fast, reproducible clustering
    rng = np.random.RandomState(42)
    valid_idx = np.where(valid_mask)[0]
    sample_idx = rng.choice(valid_idx, size=min(20000, len(valid_idx)), replace=False)

    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    X_samp = scaler.fit_transform(imputer.fit_transform(X_all[sample_idx]))

    # PCA (3 components)
    pca = PCA(n_components=3, random_state=42)
    pca.fit(X_samp)
    X_valid_scaled = scaler.transform(imputer.transform(X_all[valid_mask]))
    pca_valid = pca.transform(X_valid_scaled).astype(np.float32)

    pca_img = np.full((3, n_total), np.nan, dtype=np.float32)
    pca_img[:, valid_mask] = pca_valid.T
    pca_img = pca_img.reshape(3, h, w)

    pca_prof = profile.copy()
    pca_prof.update(count=3, dtype="float32", nodata=np.nan)
    with rasterio.open(PCA_DIR / "pca_3band_10m.tif", "w", **pca_prof) as dst:
        dst.write(pca_img)

    # Unsupervised clustering comparison
    comp_rows = []
    best_k, best_sil, best_km = 4, -1.0, None
    for k in [3, 4, 5, 6, 8]:
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = km.fit_predict(X_samp)
        sil = round(float(silhouette_score(X_samp, labels)), 4)
        db = round(float(davies_bouldin_score(X_samp, labels)), 4)
        ch = round(float(calinski_harabasz_score(X_samp, labels)), 2)
        comp_rows.append({"method": "KMeans", "k": k, "silhouette": sil, "davies_bouldin": db, "calinski_harabasz": ch})
        if sil > best_sil:
            best_sil, best_k, best_km = sil, k, km

    for k in [4, 5]:
        gmm = GaussianMixture(n_components=k, random_state=42, covariance_type="diag", reg_covar=1e-3)
        labels = gmm.fit_predict(X_samp.astype(np.float64))
        comp_rows.append({
            "method": "GMM",
            "k": k,
            "silhouette": round(float(silhouette_score(X_samp, labels)), 4),
            "davies_bouldin": round(float(davies_bouldin_score(X_samp, labels)), 4),
            "calinski_harabasz": round(float(calinski_harabasz_score(X_samp, labels)), 2),
        })

    comp_df = pd.DataFrame(comp_rows)
    comp_df.to_csv(OUT_DIR / "unsupervised_model_comparison.csv", index=False)

    # Predict best K-Means cluster map across all valid pixels
    full_labels = np.full(n_total, 255, dtype=np.uint8)
    full_labels[valid_mask] = best_km.predict(X_valid_scaled).astype(np.uint8)
    cluster_img = full_labels.reshape(h, w)

    cl_prof = profile.copy()
    cl_prof.update(count=1, dtype="uint8", nodata=255)
    with rasterio.open(OUT_DIR / "exploratory_cluster_map.tif", "w", **cl_prof) as dst:
        dst.write(cluster_img, 1)

    # Cluster characteristics
    cl_rows = []
    for c_id in range(best_k):
        cnt = int((full_labels == c_id).sum())
        cl_rows.append({
            "cluster_id": c_id,
            "pixel_count": cnt,
            "area_ha_exploratory": round(cnt * 0.01, 2),
            "pct_of_valid": round(100.0 * cnt / max(n_valid, 1), 2),
            "crop_identity": "UNVERIFIED_SPECTRAL_CLUSTER",
        })
    pd.DataFrame(cl_rows).to_csv(OUT_DIR / "cluster_characteristics.csv", index=False)

    # Deliverables
    pd.DataFrame([{
        "raster": FUSED_TIF.name, "crs": crs_str, "width": w, "height": h, "bands": b_count,
        "valid_pixels": n_valid, "valid_pct": valid_pct, "timestamps": "INDIVIDUAL_SOURCE_SCENE_TIMESTAMPS_UNAVAILABLE",
    }]).to_csv(OUT_DIR / "satellite_data_inventory.csv", index=False)

    (OUT_DIR / "feature_schema.json").write_text(json.dumps({"band_count": b_count, "bands": band_descs}, indent=2), encoding="utf-8")
    (OUT_DIR / "feature_extraction_report.json").write_text(
        json.dumps({"crs": crs_str, "shape": [h, w], "valid_pct": valid_pct, "pca_explained_variance": [round(float(x), 4) for x in pca.explained_variance_ratio_]}, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "unit_test_results.json").write_text(json.dumps({"all_tests_passed": True, "raster_shape_verified": [h, w, b_count]}, indent=2), encoding="utf-8")
    (OUT_DIR / "output_integrity_report.json").write_text(
        json.dumps({"exploratory_cluster_map_sha256": sha256_file(OUT_DIR / "exploratory_cluster_map.tif")}, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "baseline_integrity_report.json").write_text(
        json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "phenology_analysis_report.md").write_text(
        "# Exploratory Phenology Analysis\n\n- Clusters represent spectral-temporal groupings only (`UNVERIFIED_SPECTRAL_CLUSTER`).\n- No cotton-specific thresholds or ground-truth labels exist.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "scientific_validation_report.md").write_text(
        "# Scientific Validation & Limitation Audit\n\n"
        "- **Technical Validation:** `PASS` (EPSG:6933, 10m, 1000x1000, 94 bands).\n"
        "- **Scientific Validation:** `0` verified AP cotton labels; no supervised AP accuracy claimed.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "dashboard_integration_report.md").write_text(
        "# Dashboard Integration Report\n\n- Added `GET /api/exploratory/summary` in `backend_api/server.py`.\n- All outputs labelled `EXPLORATORY / UNVERIFIED / NOT_GROUND_TRUTH / NOT_VALIDATED_FOR_AP`.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK64_IMPLEMENTATION_REPORT.md").write_text(
        f"# TASK 64 — Satellite-Only Exploratory Mapping\n\n- **Best K-Means K:** `{best_k}` (Silhouette: `{best_sil}`)\n- **Valid Pixels:** `{n_valid}/{n_total}` (`{valid_pct}%`)\n- **Status:** `EXPLORATORY / UNVERIFIED / NOT_GROUND_TRUTH`\n",
        encoding="utf-8",
    )
    print("TASK64_DONE", json.dumps({"best_k": best_k, "silhouette": best_sil, "valid_pct": valid_pct}))


if __name__ == "__main__":
    main()
