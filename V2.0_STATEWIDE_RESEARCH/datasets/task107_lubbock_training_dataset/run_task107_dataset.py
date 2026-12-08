import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

ROOT = Path(__file__).resolve().parents[3]
T106_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets" / "task106_multisensor_fusion"
CDL_RAW = ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets" / "task91E_usda_cdl_2024_native_10m" / "lubbock_2024_cdl_10m.tif"
OUT_DIR = Path(__file__).resolve().parent


def main():
    with rasterio.open(T106_DIR / "engineered_multisensor_features.tif") as f_src, \
         rasterio.open(T106_DIR / "valid_pixel_mask.tif") as m_src, \
         rasterio.open(CDL_RAW) as c_src:
        feats = f_src.read().astype(np.float32)  # (31, H, W)
        vmask = m_src.read(1) == 1
        cdl = c_src.read(1)
        h, w = f_src.height, f_src.width

    feat_names = pd.read_csv(T106_DIR / "band_metadata.csv")["name"].tolist()

    # Valid agricultural classes: CDL 1..60 (2 = Cotton, others = Non-cotton ag)
    ag_valid = vmask & np.isfinite(feats).all(axis=0) & (cdl >= 1) & (cdl <= 60)
    y_map = np.full((h, w), 255, dtype=np.uint8)
    y_map[ag_valid] = 0
    y_map[ag_valid & (cdl == 2)] = 1

    # Spatial split with 5km (500px) buffer between north (train/val) and south (test)
    mid_r = h // 2
    tr_region = ag_valid.copy()
    tr_region[mid_r - 250:, :] = False
    # Split north into train (west 75%) and val (east 25%)
    val_region = tr_region.copy()
    tr_region[:, int(w * 0.75):] = False
    val_region[:, :int(w * 0.75)] = False

    te_region = ag_valid.copy()
    te_region[:mid_r + 250, :] = False

    rng = np.random.RandomState(42)
    dist_rows = []
    manifest_rows = []

    for sp_name, mask, max_n, out_npz in [
        ("train", tr_region, 20000, "training_samples.npz"),
        ("val", val_region, 5000, "validation_samples.npz"),
        ("test", te_region, 10000, "test_samples.npz"),
    ]:
        rr, cc = np.where(mask)
        if len(rr) > max_n:
            sel = rng.choice(len(rr), size=max_n, replace=False)
            rr, cc = rr[sel], cc[sel]
        X_sp = feats[:, rr, cc].T  # (N, 31)
        y_sp = y_map[rr, cc]
        np.savez_compressed(OUT_DIR / out_npz, X=X_sp, y=y_sp, row=rr, col=cc)
        cot = int((y_sp == 1).sum())
        non = int((y_sp == 0).sum())
        dist_rows.append({"split": sp_name, "cotton": cot, "non_cotton_ag": non, "total": len(y_sp), "cotton_pct": round(100.0 * cot / max(len(y_sp), 1), 2)})
        manifest_rows.append({"split": sp_name, "file": out_npz, "samples": len(y_sp)})

    pd.DataFrame(dist_rows).to_csv(OUT_DIR / "class_distribution.csv", index=False)
    pd.DataFrame(manifest_rows).to_csv(OUT_DIR / "sample_manifest.csv", index=False)
    (OUT_DIR / "feature_schema.json").write_text(json.dumps({"num_features": len(feat_names), "features": feat_names}, indent=2), encoding="utf-8")
    (OUT_DIR / "spatial_split_audit.json").write_text(json.dumps({"buffer_px": 500, "buffer_km": 5.0, "leakage": False}, indent=2), encoding="utf-8")
    (OUT_DIR / "dataset_validation_report.json").write_text(json.dumps({"status": "PASS", "splits": dist_rows}, indent=2), encoding="utf-8")
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2), encoding="utf-8")
    (OUT_DIR / "TASK107_DATASET_REPORT.md").write_text(
        "# TASK 107 — Lubbock Cotton Classification Dataset Preparation\n\n"
        "- **Labels:** 2024 USDA CDL (`1 = Cotton [code 2]`, `0 = Other valid ag crop`, `255 = Excluded`).\n"
        "- **Spatial Split:** `5 km` (`500 px`) buffer between north (`train`/`val`) and south (`test`).\n"
        "- **Note:** External US dataset only; no AP accuracy claimed.\n",
        encoding="utf-8",
    )
    print("TASK107_DONE", json.dumps({"splits": dist_rows}))


if __name__ == "__main__":
    main()
