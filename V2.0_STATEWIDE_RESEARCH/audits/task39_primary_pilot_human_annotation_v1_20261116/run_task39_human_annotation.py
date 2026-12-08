"""Task 39: Primary Pilot Human Annotation and Reference Verification.

AOI: AP_GRID_10K_R075_C073 ONLY.
NOTE: Software-generated review materials only; zero human decisions fabricated.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import zipfile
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
SHEETS_DIR = OUT_DIR / "task39_review_sheets"

TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK29_GPKG = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task29_reference_verification_workflow_v1_20261115" / "task29_reference_review.gpkg"
TASK36_FUSED = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task36_primary_sentinel1_R075_C073_20261116" / "AP_GRID_10K_R075_C073_S1_S2_94band_fused_stack_EPSG6933_10m.tif"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R075_C073"
WINDOWS = ["W1_JUN_JUL", "W2_AUG_SEP", "W3_OCT_NOV", "W4_DEC_JAN"]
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
    gpkg_path = OUT_DIR / "task39_polygon_review.gpkg"
    gdf.to_file(gpkg_path, layer="source_polygons_preserved", driver="GPKG")

    review_gdf = gdf[["geometry", "polygon_id", "source_polygon_id"]].copy()
    review_gdf["reviewer_decision"] = "UNREVIEWED"
    review_gdf["reviewer_id"] = ""
    review_gdf["review_date"] = ""
    review_gdf["evidence_source"] = ""
    review_gdf["evidence_date"] = ""
    review_gdf["boundary_visibility"] = "UNKNOWN"
    review_gdf["geometry_correctness"] = "UNREVIEWED"
    review_gdf["field_presence"] = "UNREVIEWED"
    review_gdf["confidence_level"] = ""
    review_gdf["reviewer_comments"] = ""
    review_gdf["accepted_for_segmentation"] = False
    review_gdf["rejection_reason"] = ""
    review_gdf.to_file(gpkg_path, layer="human_review_layer", driver="GPKG")

    review_gdf.drop(columns=["geometry"]).to_csv(OUT_DIR / "task39_review_status.csv", index=False)

    with rasterio.open(TASK36_FUSED) as src:
        r_transform = src.transform
        r_shape = (src.height, src.width)
        band_names = list(src.descriptions)
        stack = src.read()

    evidence_rows = []
    for _, row in gdf.iterrows():
        poly_id = str(row["polygon_id"])
        area_ha = round(float(row.geometry.area / 10000.0), 4)
        mask = geometry_mask([row.geometry], out_shape=r_shape, transform=r_transform, invert=True, all_touched=True)
        ys, xs = np.where(mask)
        y0, y1 = max(0, int(ys.min()) - 6), min(r_shape[0], int(ys.max()) + 7)
        x0, x1 = max(0, int(xs.min()) - 6), min(r_shape[1], int(xs.max()) + 7)

        fig, axes = plt.subplots(3, 4, figsize=(12, 8.5), dpi=120)
        for col_i, w in enumerate(WINDOWS):
            b4 = stack[band_names.index(f"{w}_B4"), y0:y1, x0:x1]
            b3 = stack[band_names.index(f"{w}_B3"), y0:y1, x0:x1]
            b2 = stack[band_names.index(f"{w}_B2"), y0:y1, x0:x1]
            rgb = np.clip(np.where(np.stack([b4, b3, b2], axis=-1) == NODATA_VAL, 0.0, np.stack([b4, b3, b2], axis=-1)) / 0.30, 0.0, 1.0)
            axes[0, col_i].imshow(rgb)
            axes[0, col_i].set_title(f"{w} S2 RGB", fontsize=8)
            axes[0, col_i].axis("off")

            ndvi = np.where(stack[band_names.index(f"{w}_NDVI"), y0:y1, x0:x1] == NODATA_VAL, np.nan, stack[band_names.index(f"{w}_NDVI"), y0:y1, x0:x1])
            axes[1, col_i].imshow(ndvi, cmap="RdYlGn", vmin=-0.2, vmax=0.9)
            axes[1, col_i].set_title(f"{w} S2 NDVI", fontsize=8)
            axes[1, col_i].axis("off")

            vv = np.where(stack[band_names.index(f"{w}_VV_DB"), y0:y1, x0:x1] == NODATA_VAL, np.nan, stack[band_names.index(f"{w}_VV_DB"), y0:y1, x0:x1])
            axes[2, col_i].imshow(vv, cmap="gray", vmin=-20, vmax=0)
            axes[2, col_i].set_title(f"{w} S1 VV (dB)", fontsize=8)
            axes[2, col_i].axis("off")

        plt.suptitle(f"{poly_id} ({area_ha} ha) | Human Decision: UNREVIEWED", fontsize=10)
        plt.tight_layout()
        sheet_name = f"{poly_id}_task39_sheet.png"
        plt.savefig(SHEETS_DIR / sheet_name, dpi=120)
        plt.close(fig)

        evidence_rows.append({
            "polygon_id": poly_id,
            "area_ha": area_ha,
            "review_sheet": f"task39_review_sheets/{sheet_name}",
            "human_decision": "UNREVIEWED",
        })

    ev_df = pd.DataFrame(evidence_rows)
    ev_df.to_csv(OUT_DIR / "task39_annotation_evidence_index.csv", index=False)

    (OUT_DIR / "task39_review_dashboard.html").write_text(
        f"<html><body><h1>Task 39 Human Review Dashboard — {GRID_ID}</h1>"
        f"<p>All 15 polygons remain UNREVIEWED pending human inspection.</p>"
        f"{ev_df.to_html(index=False)}</body></html>",
        encoding="utf-8",
    )

    (OUT_DIR / "task39_acceptance_criteria.md").write_text(
        "# Task 39 Acceptance Criteria\n\n"
        "- A polygon may be `ACCEPTED` only when a human reviewer has sufficient visual evidence of a real, aligned agricultural field boundary.\n"
        "- Sentinel-2 NDVI or Sentinel-1 backscatter alone are NOT sufficient proof of a field boundary.\n",
        encoding="utf-8",
    )

    qgs_xml = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="task39_primary_pilot_review" version="3.44.15">
  <title>AP_GRID_10K_R075_C073 Task 39 Human Review</title>
  <projectCrs><spatialrefsys><authid>EPSG:6933</authid></spatialrefsys></projectCrs>
  <maplayers>
    <maplayer type="vector" geometry="Polygon">
      <layername>human_review_layer</layername>
      <datasource>./task39_polygon_review.gpkg|layername=human_review_layer</datasource>
      <provider>ogr</provider>
    </maplayer>
    <maplayer type="vector" geometry="Polygon">
      <layername>source_polygons_preserved</layername>
      <datasource>./task39_polygon_review.gpkg|layername=source_polygons_preserved</datasource>
      <provider>ogr</provider>
    </maplayer>
  </maplayers>
</qgis>
"""
    with zipfile.ZipFile(OUT_DIR / "task39_primary_pilot_review.qgz", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("task39_primary_pilot_review.qgs", qgs_xml)

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "grid_id": GRID_ID,
        "total_polygons": len(gdf),
        "accepted": 0,
        "rejected": 0,
        "uncertain": 0,
        "unreviewed": len(gdf),
        "mask_readiness": "BLOCKED_ZERO_ACCEPTED_REFERENCE_POLYGONS",
        "qgis_project_valid": (OUT_DIR / "task39_primary_pilot_review.qgz").exists(),
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "task39_review_QA_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    (OUT_DIR / "task39_final_report.md").write_text(
        f"# TASK 39 FINAL REPORT — {GRID_ID}\n\n"
        f"- **Prepared for Review**: `{len(gdf)}` polygons\n"
        f"- **Accepted**: `0` | **Rejected**: `0` | **Uncertain**: `0` | **Unreviewed**: `{len(gdf)}`\n"
        f"- **Mask Readiness**: `BLOCKED_ZERO_ACCEPTED_REFERENCE_POLYGONS`\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK39_DONE", json.dumps(qa))


if __name__ == "__main__":
    main()
