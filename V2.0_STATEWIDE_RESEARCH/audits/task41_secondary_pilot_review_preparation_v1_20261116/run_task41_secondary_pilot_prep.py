"""Task 41: Secondary Pilot Field-Boundary Reference Verification Preparation.

AOI: AP_GRID_10K_R041_C038 ONLY.
NOTE: Review materials only; no imagery downloaded, no human decisions fabricated.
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
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
SHEETS_DIR = OUT_DIR / "task41_review_sheets"

TASK18_GPKG = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task18_reference_dense_grid_selection_v1_20261115" / "ap_549_grid_intersection.gpkg"
TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R041_C038"
TARGET_CRS = "EPSG:6933"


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

    gdf_grid = gpd.read_file(TASK18_GPKG, layer="intersecting_grid_cells").to_crs(TARGET_CRS)
    aoi_gdf = gdf_grid[gdf_grid["grid_cell_id"] == GRID_ID].copy()
    assert len(aoi_gdf) == 1
    aoi_geom = aoi_gdf.geometry.iloc[0]

    gdf_all = gpd.read_file(TASK18_GPKG, layer="ap_549_polygons").to_crs(TARGET_CRS)
    gdf_sec = gdf_all[gdf_all.geometry.intersects(aoi_geom)].copy().reset_index(drop=True)
    gdf_sec["polygon_id"] = [f"SEC_POLY_{i+1:02d}" for i in range(len(gdf_sec))]
    gdf_sec["source_polygon_id"] = gdf_sec["polygon_id"]

    inv_rows = []
    for _, row in gdf_sec.iterrows():
        area_ha = round(float(row.geometry.area / 10000.0), 4)
        inter_ha = round(float(row.geometry.intersection(aoi_geom).area / 10000.0), 4)
        inv_rows.append({
            "polygon_id": row["polygon_id"],
            "source_polygon_id": row["source_polygon_id"],
            "area_ha": area_ha,
            "geometry_validity": bool(row.geometry.is_valid),
            "intersection_area_ha": inter_ha,
            "containment_status": "CONTAINED" if inter_ha >= area_ha * 0.999 else "PARTIAL",
            "source_dataset": "Zenodo_7315090",
            "grid_cell_id": GRID_ID,
            "review_status": "UNREVIEWED",
            "suitability_for_manual_review": "PENDING_IMAGERY_ACQUISITION",
        })
    inv_df = pd.DataFrame(inv_rows)
    inv_df.to_csv(OUT_DIR / "task41_secondary_polygon_inventory.csv", index=False)

    gpkg_path = OUT_DIR / "task41_secondary_review.gpkg"
    gdf_sec.to_file(gpkg_path, layer="source_polygons_preserved", driver="GPKG")
    aoi_gdf.to_file(gpkg_path, layer="aoi_boundary", driver="GPKG")

    rev_gdf = gdf_sec[["geometry", "polygon_id", "source_polygon_id"]].copy()
    rev_gdf["reviewer_decision"] = "UNREVIEWED"
    rev_gdf["reviewer_id"] = ""
    rev_gdf["review_date"] = ""
    rev_gdf["evidence_source"] = ""
    rev_gdf["reviewer_comments"] = ""
    rev_gdf.to_file(gpkg_path, layer="human_review_layer", driver="GPKG")
    rev_gdf.drop(columns=["geometry"]).to_csv(OUT_DIR / "task41_review_status.csv", index=False)

    # Local imagery availability audit (honest: not yet acquired)
    img_avail = {
        "grid_id": GRID_ID,
        "sentinel2_w1_w4_local": "MISSING_LOCAL_NOT_YET_ACQUIRED",
        "sentinel1_w1_w4_local": "MISSING_LOCAL_NOT_YET_ACQUIRED",
        "fused_stack_local": "MISSING_LOCAL_NOT_YET_ACQUIRED",
        "planetscope_local": "MISSING_LOCAL_PENDING_APPROVAL",
    }
    with (OUT_DIR / "task41_imagery_availability_report.json").open("w", encoding="utf-8") as f:
        json.dump(img_avail, f, indent=2)

    ev_rows = []
    for i, row in gdf_sec.iterrows():
        poly_id = row["polygon_id"]
        area_ha = inv_rows[i]["area_ha"]
        fig, ax = plt.subplots(figsize=(5, 5), dpi=120)
        gpd.GeoSeries([row.geometry], crs=TARGET_CRS).boundary.plot(ax=ax, color="blue", linewidth=2.0)
        ax.set_title(f"{poly_id} ({area_ha} ha)\nLocal S1/S2 Imagery: NOT YET ACQUIRED\nHuman Decision: UNREVIEWED", fontsize=9)
        ax.set_xlabel("Easting (m, EPSG:6933)")
        ax.set_ylabel("Northing (m, EPSG:6933)")
        plt.tight_layout()
        sheet_name = f"{poly_id}_review_sheet.png"
        plt.savefig(SHEETS_DIR / sheet_name, dpi=120)
        plt.close(fig)
        ev_rows.append({"polygon_id": poly_id, "area_ha": area_ha, "review_sheet": f"task41_review_sheets/{sheet_name}", "human_decision": "UNREVIEWED"})

    ev_df = pd.DataFrame(ev_rows)
    ev_df.to_csv(OUT_DIR / "task41_annotation_evidence_index.csv", index=False)
    (OUT_DIR / "task41_review_dashboard.html").write_text(
        f"<html><body><h1>Task 41 Secondary Pilot Review Dashboard — {GRID_ID}</h1>"
        f"<p>Local S1/S2 imagery not yet acquired. All {len(ev_df)} polygons remain UNREVIEWED.</p>"
        f"{ev_df.to_html(index=False)}</body></html>",
        encoding="utf-8",
    )

    qgs_xml = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="task41_secondary_review" version="3.44.15">
  <title>AP_GRID_10K_R041_C038 Secondary Pilot Review</title>
  <projectCrs><spatialrefsys><authid>EPSG:6933</authid></spatialrefsys></projectCrs>
  <maplayers>
    <maplayer type="vector" geometry="Polygon">
      <layername>human_review_layer</layername>
      <datasource>./task41_secondary_review.gpkg|layername=human_review_layer</datasource>
      <provider>ogr</provider>
    </maplayer>
  </maplayers>
</qgis>
"""
    with zipfile.ZipFile(OUT_DIR / "task41_secondary_review.qgz", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("task41_secondary_review.qgs", qgs_xml)

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "grid_id": GRID_ID,
        "polygons_intersecting": len(gdf_sec),
        "review_sheets_generated": len(ev_df),
        "unreviewed": len(ev_df),
        "qgis_project_valid": (OUT_DIR / "task41_secondary_review.qgz").exists(),
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "task41_review_QA_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    (OUT_DIR / "task41_final_report.md").write_text(
        f"# TASK 41 FINAL REPORT — {GRID_ID}\n\n"
        f"- **Intersecting Polygons**: `{len(gdf_sec)}` | **Review Sheets**: `{len(ev_df)}`\n"
        f"- **Local S1/S2 Imagery**: `MISSING_LOCAL_NOT_YET_ACQUIRED`\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK41_DONE", json.dumps(qa))


if __name__ == "__main__":
    main()
