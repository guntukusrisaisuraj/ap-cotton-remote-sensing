"""Task 23: Automated Reference Polygon Quality Screening and Temporal Consistency Analysis.

AOI: AP_GRID_10K_R075_C073 ONLY.
NOTE: Automated quality screening only; NOT automatic ground-truth verification.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List, Tuple

if sys.platform == "win32":
    os.environ.setdefault("PROJ_DATA", r"C:\Program Files\QGIS 3.44.15\share\proj")
    os.environ.setdefault("GDAL_DATA", r"C:\Program Files\QGIS 3.44.15\apps\gdal\share\gdal")
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from shapely.geometry import Polygon, box

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
OVERLAY_DIR = OUT_DIR / "polygon_overlay_images"
SEASONAL_DIR = OUT_DIR / "seasonal_comparison_images"

TASK19_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task19_primary_pilot_acquisition_planning_v1_20261115"
)
TASK20_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "controlled_acquisitions"
    / "task20_primary_pilot_R075_C073_20261115"
)
TASK21_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task21_primary_pilot_polygon_verification_v1_20261115"
)
TASK22_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task22_manual_qgis_review_support_v1_20261115"
)

GRID_ID = "AP_GRID_10K_R075_C073"
TARGET_CRS = "EPSG:6933"
STACK_PATH = TASK20_DIR / f"{GRID_ID}_74band_feature_stack.tif"
REVIEW_GPKG = TASK22_DIR / "task22_editable_review.gpkg"
VIS_DIR = TASK21_DIR / "seasonal_visualization_layers"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

SEASONAL_WINDOWS = ["W1_JUN_JUL", "W2_AUG_SEP", "W3_OCT_NOV", "W4_DEC_JAN"]
NODATA_VAL = -9999.0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_baseline() -> Dict[str, Any]:
    with BASELINE_REPORT.open("r", encoding="utf-8") as f:
        ref = json.load(f)
    entries = ref.get("files", [])
    matched = 0
    mismatched, missing = [], []
    for item in entries:
        p = PROJECT_ROOT / item["path"]
        if not p.exists():
            missing.append(item["path"])
            continue
        if sha256_file(p) == item["sha256"]:
            matched += 1
        else:
            mismatched.append(item["path"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "mismatched_count": len(mismatched),
        "missing_count": len(missing),
        "status": "PASS" if matched == len(entries) and not mismatched and not missing else "FAIL",
    }


def compute_gradient_edge_strength(gray: np.ndarray) -> np.ndarray:
    """Compute Sobel-like gradient magnitude using pure NumPy."""
    gy, gx = np.gradient(gray.astype(np.float32))
    return np.hypot(gx, gy)


def classify_screening_category(
    valid_px_pct: float,
    px_count: int,
    boundary_edge_strength: float,
    ndvi_range: float,
) -> Tuple[str, float]:
    """Transparent quality score [0, 100] and screening category (NOT ACCEPT/REJECT)."""
    geom_score = 25.0 if px_count >= 10 else 10.0
    align_score = 25.0 * min(1.0, valid_px_pct / 100.0)
    temp_score = 25.0 if ndvi_range >= 0.05 else 10.0
    vis_score = 25.0 * min(1.0, boundary_edge_strength / 0.05) if boundary_edge_strength > 0 else 0.0
    total_score = round(geom_score + align_score + temp_score + vis_score, 2)

    if valid_px_pct < 50.0:
        cat = "INSUFFICIENT_VALID_PIXELS"
    elif px_count < 10:
        cat = "NEEDS_HIGH_RESOLUTION"
    elif boundary_edge_strength < 0.015:
        cat = "LOW_IMAGE_VISIBILITY"
    elif total_score >= 70.0:
        cat = "HIGH_PRIORITY_FOR_MANUAL_REVIEW"
    else:
        cat = "INSUFFICIENT_EVIDENCE"
    return cat, total_score


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OVERLAY_DIR.mkdir(parents=True, exist_ok=True)
    SEASONAL_DIR.mkdir(parents=True, exist_ok=True)

    # Phase 1: Input validation
    with (TASK20_DIR / "task20_sha256_checksums.json").open("r", encoding="utf-8") as f:
        t20_sums = json.load(f)
    t20_ok = all((TASK20_DIR / fn).exists() and sha256_file(TASK20_DIR / fn) == m["sha256"] for fn, m in t20_sums.items())
    assert t20_ok, "Task 20 checksum verification failed"

    gdf = gpd.read_file(REVIEW_GPKG, layer="reference_review").to_crs(TARGET_CRS)
    assert len(gdf) == 15, f"Expected 15 polygons, got {len(gdf)}"

    with rasterio.open(STACK_PATH) as src:
        r_bounds = box(*src.bounds)
        r_transform = src.transform
        r_shape = (src.height, src.width)
        band_names = list(src.descriptions)
        stack = src.read()

    # Precompute seasonal RGB & gradient maps
    rgb_vis_by_win: Dict[str, np.ndarray] = {}
    edge_by_win: Dict[str, np.ndarray] = {}
    for w in SEASONAL_WINDOWS:
        b4 = stack[band_names.index(f"{w}_B4")]
        b3 = stack[band_names.index(f"{w}_B3")]
        b2 = stack[band_names.index(f"{w}_B2")]
        rgb = np.stack([b4, b3, b2], axis=-1)
        rgb = np.where(rgb == NODATA_VAL, 0.0, rgb)
        rgb_vis_by_win[w] = np.clip(rgb / 0.30, 0.0, 1.0)
        gray = np.mean(rgb_vis_by_win[w], axis=-1)
        edge_by_win[w] = compute_gradient_edge_strength(gray)

    geom_rows, temp_rows, vis_rows, screen_rows = [], [], [], []

    for idx, row in gdf.iterrows():
        poly_id = str(row["polygon_id"])
        geom = row.geometry
        area_ha = float(geom.area / 10000.0)
        perim_m = float(geom.length)
        compactness = round(float(4.0 * math.pi * geom.area / (perim_m ** 2)), 4) if perim_m > 0 else 0.0
        inter_pct = round(100.0 * geom.intersection(r_bounds).area / geom.area, 2) if geom.area > 0 else 0.0

        mask = geometry_mask([geom], out_shape=r_shape, transform=r_transform, invert=True, all_touched=True)
        px_count = int(np.count_nonzero(mask))

        # Boundary ring mask (dilated minus eroded approximated via bounding box window)
        ys, xs = np.where(mask)
        y0, y1 = max(0, int(ys.min()) - 5), min(r_shape[0], int(ys.max()) + 6)
        x0, x1 = max(0, int(xs.min()) - 5), min(r_shape[1], int(xs.max()) + 6)

        # Temporal stats
        t_rec: Dict[str, Any] = {"polygon_id": poly_id}
        ndvi_means = []
        valid_pcts = []
        for w in SEASONAL_WINDOWS:
            ndvi = stack[band_names.index(f"{w}_NDVI")][mask]
            evi = stack[band_names.index(f"{w}_EVI")][mask]
            ndre = stack[band_names.index(f"{w}_NDRE")][mask]
            ndwi = stack[band_names.index(f"{w}_NDWI")][mask]
            v_ndvi = ndvi[ndvi != NODATA_VAL]
            v_pct = round(100.0 * v_ndvi.size / ndvi.size, 2) if ndvi.size > 0 else 0.0
            valid_pcts.append(v_pct)
            if v_ndvi.size > 0:
                m_ndvi = round(float(np.mean(v_ndvi)), 4)
                ndvi_means.append(m_ndvi)
                t_rec[f"{w}_mean_ndvi"] = m_ndvi
                t_rec[f"{w}_median_ndvi"] = round(float(np.median(v_ndvi)), 4)
                t_rec[f"{w}_std_ndvi"] = round(float(np.std(v_ndvi)), 4)
            else:
                t_rec[f"{w}_mean_ndvi"] = NODATA_VAL
                t_rec[f"{w}_median_ndvi"] = NODATA_VAL
                t_rec[f"{w}_std_ndvi"] = NODATA_VAL
            v_evi = evi[evi != NODATA_VAL]
            v_ndre = ndre[ndre != NODATA_VAL]
            v_ndwi = ndwi[ndwi != NODATA_VAL]
            t_rec[f"{w}_mean_evi"] = round(float(np.mean(v_evi)), 4) if v_evi.size > 0 else NODATA_VAL
            t_rec[f"{w}_mean_ndre"] = round(float(np.mean(v_ndre)), 4) if v_ndre.size > 0 else NODATA_VAL
            t_rec[f"{w}_mean_ndwi"] = round(float(np.mean(v_ndwi)), 4) if v_ndwi.size > 0 else NODATA_VAL
            t_rec[f"{w}_valid_px_pct"] = v_pct

        ndvi_range = round(max(ndvi_means) - min(ndvi_means), 4) if len(ndvi_means) >= 2 else 0.0
        t_rec["seasonal_ndvi_range"] = ndvi_range
        temp_rows.append(t_rec)

        # Boundary visibility across 4 seasons
        edge_strengths = {}
        for w in SEASONAL_WINDOWS:
            edge_strengths[w] = round(float(np.mean(edge_by_win[w][mask])), 4)
        mean_edge = round(float(np.mean(list(edge_strengths.values()))), 4)
        vis_rows.append({"polygon_id": poly_id, "mean_edge_strength": mean_edge, **edge_strengths})

        mean_valid_pct = round(float(np.mean(valid_pcts)), 2)
        cat, score = classify_screening_category(mean_valid_pct, px_count, mean_edge, ndvi_range)

        geom_rows.append({
            "polygon_id": poly_id,
            "area_ha": round(area_ha, 4),
            "perimeter_m": round(perim_m, 2),
            "compactness": compactness,
            "raster_intersection_pct": inter_pct,
            "intersecting_10m_pixels": px_count,
            "mean_valid_pixel_pct": mean_valid_pct,
            "is_valid": bool(geom.is_valid),
        })
        screen_rows.append({
            "polygon_id": poly_id,
            "quality_score": score,
            "screening_category": cat,
            "area_ha": round(area_ha, 4),
            "intersecting_10m_pixels": px_count,
            "mean_valid_pixel_pct": mean_valid_pct,
            "mean_edge_strength": mean_edge,
            "seasonal_ndvi_range": ndvi_range,
            "reviewer_decision": "UNREVIEWED",
        })

        # Individual overlay image (W3)
        fig, ax = plt.subplots(figsize=(4, 4), dpi=120)
        ax.imshow(rgb_vis_by_win["W3_OCT_NOV"][y0:y1, x0:x1])
        ax.set_title(f"{poly_id} ({cat})", fontsize=8)
        ax.axis("off")
        plt.tight_layout()
        plt.savefig(OVERLAY_DIR / f"{poly_id}_overlay.png", dpi=120)
        plt.close(fig)

        # 4-season comparison image
        fig, axes = plt.subplots(1, 4, figsize=(10, 2.8), dpi=120)
        for ax, w in zip(axes, SEASONAL_WINDOWS):
            ax.imshow(rgb_vis_by_win[w][y0:y1, x0:x1])
            ax.set_title(w, fontsize=7)
            ax.axis("off")
        plt.suptitle(f"{poly_id} — 4-Season Comparison", fontsize=9)
        plt.tight_layout()
        plt.savefig(SEASONAL_DIR / f"{poly_id}_4season.png", dpi=120)
        plt.close(fig)

    pd.DataFrame(geom_rows).to_csv(OUT_DIR / "polygon_quality_metrics.csv", index=False)
    pd.DataFrame(temp_rows).to_csv(OUT_DIR / "temporal_consistency_report.csv", index=False)
    pd.DataFrame(vis_rows).to_csv(OUT_DIR / "boundary_visibility_report.csv", index=False)
    screen_df = pd.DataFrame(screen_rows).sort_values("quality_score", ascending=False)
    screen_df.to_csv(OUT_DIR / "automated_screening_results.csv", index=False)

    gdf_out = gdf.merge(screen_df[["polygon_id", "quality_score", "screening_category"]], on="polygon_id")
    gdf_out.to_file(OUT_DIR / "automated_screening_results.gpkg", layer="screening_results", driver="GPKG")

    # Temporal statistics chart
    tdf = pd.DataFrame(temp_rows)
    fig, ax = plt.subplots(figsize=(10, 5), dpi=150)
    for w in SEASONAL_WINDOWS:
        ax.plot(tdf["polygon_id"], tdf[f"{w}_mean_ndvi"], marker="o", label=w)
    ax.set_title(f"{GRID_ID}: Polygon-wise Mean NDVI Across W1–W4")
    ax.set_ylabel("Mean NDVI")
    ax.tick_params(axis="x", rotation=45)
    ax.legend()
    plt.tight_layout()
    plt.savefig(OUT_DIR / "temporal_statistics_chart.png", dpi=150)
    plt.close(fig)

    # HTML Dashboard
    html = f"<html><body><h1>Task 23 Screening Dashboard — {GRID_ID}</h1>{screen_df.to_html(index=False)}</body></html>"
    (OUT_DIR / "screening_dashboard.html").write_text(html, encoding="utf-8")

    # Protected baseline & QA
    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "task20_checksums_ok": t20_ok,
        "polygons_screened": len(screen_df),
        "category_counts": screen_df["screening_category"].value_counts().to_dict(),
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "automated_screening_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    (OUT_DIR / "task23_final_report.md").write_text(
        f"# TASK 23 FINAL REPORT — {GRID_ID}\n\n"
        f"- Polygons Screened: `{len(screen_df)}`\n"
        f"- Category Counts: `{qa['category_counts']}`\n"
        f"- Protected Baseline: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK23_DONE", json.dumps(qa))


class TestScreeningEdgeCases(unittest.TestCase):
    def test_insufficient_valid_pixels(self):
        cat, _ = classify_screening_category(10.0, 20, 0.04, 0.2)
        self.assertEqual(cat, "INSUFFICIENT_VALID_PIXELS")

    def test_needs_high_resolution(self):
        cat, _ = classify_screening_category(95.0, 5, 0.04, 0.2)
        self.assertEqual(cat, "NEEDS_HIGH_RESOLUTION")

    def test_low_image_visibility(self):
        cat, _ = classify_screening_category(95.0, 25, 0.005, 0.2)
        self.assertEqual(cat, "LOW_IMAGE_VISIBILITY")


if __name__ == "__main__":
    if "--test" in sys.argv:
        unittest.main(argv=[sys.argv[0]])
    else:
        main()
