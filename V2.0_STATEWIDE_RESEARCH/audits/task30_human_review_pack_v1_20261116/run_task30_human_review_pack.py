"""Task 30: Human Review Pack Generation for Primary Pilot Field-Boundary Verification.

AOI: AP_GRID_10K_R075_C073 ONLY.
NOTE: Generating review sheets does NOT constitute polygon verification.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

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

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
SHEETS_DIR = OUT_DIR / "task30_polygon_review_sheets"

TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK20_STACK = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task20_primary_pilot_R075_C073_20261115" / "AP_GRID_10K_R075_C073_74band_feature_stack.tif"
TASK23_METRICS = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task23_automated_polygon_screening_v1_20261115" / "polygon_quality_metrics.csv"
TASK29_GPKG = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task29_reference_verification_workflow_v1_20261115" / "task29_reference_review.gpkg"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R075_C073"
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
    matched = sum(1 for item in entries if (PROJECT_ROOT / item["path"]).exists() and sha256_file(PROJECT_ROOT / item["path"]) == item["sha256"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "status": "PASS" if matched == len(entries) else "FAIL",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    gdf = gpd.read_file(TASK29_GPKG, layer="source_polygons_preserved")
    metrics_df = pd.read_csv(TASK23_METRICS)
    merged = gdf.merge(metrics_df, on="polygon_id")

    with rasterio.open(TASK20_STACK) as src:
        r_transform = src.transform
        r_shape = (src.height, src.width)
        band_names = list(src.descriptions)
        stack = src.read()

    rgb_by_win, ndvi_by_win = {}, {}
    for w in SEASONAL_WINDOWS:
        b4 = stack[band_names.index(f"{w}_B4")]
        b3 = stack[band_names.index(f"{w}_B3")]
        b2 = stack[band_names.index(f"{w}_B2")]
        rgb = np.where(np.stack([b4, b3, b2], axis=-1) == NODATA_VAL, 0.0, np.stack([b4, b3, b2], axis=-1))
        rgb_by_win[w] = np.clip(rgb / 0.30, 0.0, 1.0)
        ndvi = stack[band_names.index(f"{w}_NDVI")]
        ndvi_by_win[w] = np.where(ndvi == NODATA_VAL, np.nan, ndvi)

    evidence_index = {}
    status_rows = []

    for _, row in merged.iterrows():
        poly_id = str(row["polygon_id"])
        mask = geometry_mask([row.geometry], out_shape=r_shape, transform=r_transform, invert=True, all_touched=True)
        ys, xs = np.where(mask)
        y0, y1 = max(0, int(ys.min()) - 6), min(r_shape[0], int(ys.max()) + 7)
        x0, x1 = max(0, int(xs.min()) - 6), min(r_shape[1], int(xs.max()) + 7)

        fig, axes = plt.subplots(2, 4, figsize=(12, 6.2), dpi=130)
        for col_i, w in enumerate(SEASONAL_WINDOWS):
            axes[0, col_i].imshow(rgb_by_win[w][y0:y1, x0:x1])
            axes[0, col_i].set_title(f"{w} RGB", fontsize=8)
            axes[0, col_i].axis("off")

            axes[1, col_i].imshow(ndvi_by_win[w][y0:y1, x0:x1], cmap="RdYlGn", vmin=-0.2, vmax=0.9)
            axes[1, col_i].set_title(f"{w} NDVI", fontsize=8)
            axes[1, col_i].axis("off")

        plt.suptitle(
            f"{poly_id} | Area: {row['area_ha']} ha | Pixels: {row['intersecting_10m_pixels']} | "
            f"Screening: {row['screening_category']} | Human Decision: UNREVIEWED",
            fontsize=10,
        )
        plt.tight_layout()
        sheet_name = f"{poly_id}_review_sheet.png"
        plt.savefig(SHEETS_DIR / sheet_name, dpi=130)
        plt.close(fig)

        evidence_index[poly_id] = {
            "review_sheet": f"task30_polygon_review_sheets/{sheet_name}",
            "area_ha": float(row["area_ha"]),
            "screening_category": str(row["screening_category"]),
            "human_decision": "UNREVIEWED",
        }
        status_rows.append({
            "polygon_id": poly_id,
            "area_ha": row["area_ha"],
            "intersecting_10m_pixels": row["intersecting_10m_pixels"],
            "screening_category": row["screening_category"],
            "human_decision": "UNREVIEWED",
            "review_sheet": f"task30_polygon_review_sheets/{sheet_name}",
        })

    status_df = pd.DataFrame(status_rows)
    status_df.to_csv(OUT_DIR / "task30_review_status.csv", index=False)

    with (OUT_DIR / "task30_evidence_index.json").open("w", encoding="utf-8") as f:
        json.dump(evidence_index, f, indent=2)

    html = (
        f"<html><body><h1>Task 30 Human Review Dashboard — {GRID_ID}</h1>"
        f"<p><b>Note:</b> Generating review sheets does NOT constitute polygon verification. All 15 polygons remain UNREVIEWED.</p>"
        f"{status_df.to_html(index=False)}</body></html>"
    )
    (OUT_DIR / "task30_review_dashboard.html").write_text(html, encoding="utf-8")

    (OUT_DIR / "task30_review_session_guide.md").write_text(
        f"# Task 30 Human Review Session Guide — {GRID_ID}\n\n"
        "1. Open `task30_review_dashboard.html` and inspect each sheet in `task30_polygon_review_sheets/`.\n"
        "2. Record `ACCEPTED`, `REJECTED`, `UNCERTAIN`, or `NEEDS_HIGH_RESOLUTION` in QGIS (`task29_reference_review.gpkg`).\n"
        "3. Generating these review sheets does NOT constitute polygon verification.\n",
        encoding="utf-8",
    )

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "grid_id": GRID_ID,
        "review_sheets_generated": len(status_df),
        "unreviewed_count": len(status_df),
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "task30_quality_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    (OUT_DIR / "task30_final_report.md").write_text(
        f"# TASK 30 FINAL REPORT — {GRID_ID}\n\n"
        f"- **Review Sheets Generated**: `{len(status_df)}/15`\n"
        f"- **Human Review Status**: `15` `UNREVIEWED` (generating review sheets does NOT constitute polygon verification)\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK30_DONE", json.dumps(qa))


if __name__ == "__main__":
    main()
