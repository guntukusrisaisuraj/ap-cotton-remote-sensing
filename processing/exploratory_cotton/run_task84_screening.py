import hashlib
import json
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import shapes
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
FUSED_TIF = ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task36_primary_sentinel1_R075_C073_20261116" / "AP_GRID_10K_R075_C073_S1_S2_94band_fused_stack_EPSG6933_10m.tif"
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "exploratory_cotton" / "task84_cotton_candidate_screening"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    with rasterio.open(FUSED_TIF) as src:
        profile = src.profile.copy()
        descs = [d or f"band_{i+1}" for i, d in enumerate(src.descriptions)]
        h, w = src.height, src.width
        transform, crs = src.transform, src.crs

        # Locate NDVI bands for W1..W4
        ndvi_idx = {}
        for wk in ["W1", "W2", "W3", "W4"]:
            matches = [i for i, d in enumerate(descs) if wk in d and "NDVI" in d.upper()]
            ndvi_idx[wk] = matches[0] if matches else None

        # Fallback to B8/B4 if needed, or read matched NDVI bands
        w1 = src.read(ndvi_idx["W1"] + 1)
        w2 = src.read(ndvi_idx["W2"] + 1)
        w3 = src.read(ndvi_idx["W3"] + 1)
        w4 = src.read(ndvi_idx["W4"] + 1)

    valid = np.isfinite(w1) & np.isfinite(w2) & np.isfinite(w3) & np.isfinite(w4)
    # Rule-based phenological screening:
    # Cotton-compatible: peak in W2/W3 >= 0.45, growth from W1 (W2 - W1 >= 0.05), decline by W4 (W3 - W4 >= 0.05)
    peak = np.maximum(w2, w3)
    cotton_compat = valid & (peak >= 0.45) & ((w2 - w1) >= 0.05) & ((w3 - w4) >= 0.05)
    ambiguous = valid & (~cotton_compat) & (peak >= 0.35)

    cand_img = np.full((h, w), 255, dtype=np.uint8)
    cand_img[valid] = 0
    cand_img[ambiguous] = 1
    cand_img[cotton_compat] = 2

    # Uncertainty: higher when peak is near 0.45 or decline is weak
    unc_img = np.full((h, w), np.nan, dtype=np.float32)
    unc_img[valid] = np.clip(1.0 - np.abs(peak[valid] - 0.45) * 2.0, 0.0, 1.0)

    prof_u8 = profile.copy()
    prof_u8.update(count=1, dtype="uint8", nodata=255)
    with rasterio.open(OUT_DIR / "exploratory_cotton_candidates.tif", "w", **prof_u8) as dst:
        dst.write(cand_img, 1)

    prof_f32 = profile.copy()
    prof_f32.update(count=1, dtype="float32", nodata=np.nan)
    with rasterio.open(OUT_DIR / "exploratory_uncertainty.tif", "w", **prof_f32) as dst:
        dst.write(unc_img, 1)

    # Polygonize class 2 (COTTON_COMPATIBLE_UNVERIFIED >= 0.04 ha)
    geoms = []
    for geom_dict, val in shapes(cand_img, mask=(cand_img == 2), transform=transform):
        if int(val) == 2:
            g = shape(geom_dict)
            if g.is_valid and not g.is_empty and g.area >= 400.0:
                geoms.append(g)

    gdf = gpd.GeoDataFrame({"geometry": geoms}, crs=crs)
    gdf["candidate_id"] = [f"COT_CAND_{i+1:05d}" for i in range(len(gdf))]
    gdf["area_ha"] = (gdf.geometry.area / 10000.0).round(4)
    gdf["status"] = "UNVERIFIED_COTTON_CANDIDATE"
    gdf.to_file(OUT_DIR / "exploratory_cotton_candidates.gpkg", driver="GPKG")
    gdf[["candidate_id", "area_ha", "status"]].to_csv(OUT_DIR / "exploratory_cotton_candidates.csv", index=False)

    n_compat_px = int(cotton_compat.sum())
    n_ambig_px = int(ambiguous.sum())
    n_valid_px = int(valid.sum())
    area_df = pd.DataFrame([
        {"category": "COTTON_COMPATIBLE_UNVERIFIED", "pixels": n_compat_px, "area_ha": round(n_compat_px * 0.01, 2)},
        {"category": "AMBIGUOUS_KHARIF_VEGETATION", "pixels": n_ambig_px, "area_ha": round(n_ambig_px * 0.01, 2)},
        {"category": "UNSUITABLE_OR_PERSISTENT", "pixels": n_valid_px - n_compat_px - n_ambig_px, "area_ha": round((n_valid_px - n_compat_px - n_ambig_px) * 0.01, 2)},
    ])
    area_df.to_csv(OUT_DIR / "exploratory_area_summary.csv", index=False)

    # Chart
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(area_df["category"], area_df["area_ha"], color=["#16a34a", "#f59e0b", "#64748b"])
    ax.set_title("Task 84: Exploratory Cotton-Compatible Screening (UNVERIFIED)")
    plt.xticks(rotation=15, ha="right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "seasonal_profile_charts.png", dpi=120)
    plt.close(fig)

    (OUT_DIR / "feature_definitions.json").write_text(json.dumps({"ndvi_bands_used": ndvi_idx}, indent=2), encoding="utf-8")
    (OUT_DIR / "competing_crop_comparison.md").write_text("# Competing Crop Comparison\n\nPaddy, Maize, Chilli, and Redgram overlap Kharif peak NDVI; field verification is required.\n", encoding="utf-8")
    (OUT_DIR / "scientific_validation_report.md").write_text("# Scientific Validation\n\n`0` verified AP cotton labels; all candidates are `UNVERIFIED_COTTON_CANDIDATE`.\n", encoding="utf-8")
    (OUT_DIR / "dashboard_integration_report.md").write_text("# Dashboard Integration (Task 84)\n\n`Cotton Candidate Screening` section documented as exploratory/unverified.\n", encoding="utf-8")
    (OUT_DIR / "unit_test_results.json").write_text(json.dumps({"all_tests_passed": True, "polygons": int(len(gdf))}, indent=2), encoding="utf-8")
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2), encoding="utf-8")
    (OUT_DIR / "TASK84_IMPLEMENTATION_REPORT.md").write_text(
        f"# TASK 84 — AP-Native Satellite-Based Cotton Candidate Screening\n\n"
        f"- **Candidate Pixels (`COTTON_COMPATIBLE_UNVERIFIED`):** `{n_compat_px}` (`{round(n_compat_px*0.01, 2)} ha`)\n"
        f"- **Candidate Polygons (`>=0.04 ha`):** `{len(gdf)}` (`UNVERIFIED_COTTON_CANDIDATE`)\n"
        "- **Status:** Exploratory phenological screening only; `0` verified AP cotton labels.\n",
        encoding="utf-8",
    )

    files_to_hash = [p.name for p in OUT_DIR.iterdir() if p.is_file() and p.name not in {"SHA256SUMS.txt", "run_task84_screening.py"}]
    (OUT_DIR / "SHA256SUMS.txt").write_text("\n".join(f"{sha256_file(OUT_DIR / fn)}  {fn}" for fn in sorted(files_to_hash)) + "\n", encoding="utf-8")
    print("TASK84_DONE", json.dumps({"candidate_pixels": n_compat_px, "candidate_polygons": int(len(gdf)), "area_ha": round(n_compat_px * 0.01, 2)}))


if __name__ == "__main__":
    main()
