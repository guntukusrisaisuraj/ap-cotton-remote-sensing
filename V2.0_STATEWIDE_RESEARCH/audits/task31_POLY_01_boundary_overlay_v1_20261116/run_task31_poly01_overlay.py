"""Task 31: POLY_01 Field-Boundary Overlay and Visual Verification Preparation.

AOI: AP_GRID_10K_R075_C073 ONLY.
NOTE: Visual evidence preparation only; human_decision remains UNREVIEWED.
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
import rasterio
from rasterio.features import geometry_mask

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
OVERLAYS_DIR = OUT_DIR / "task31_POLY_01_seasonal_boundary_overlays"

TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK20_STACK = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task20_primary_pilot_R075_C073_20261115" / "AP_GRID_10K_R075_C073_74band_feature_stack.tif"
TASK29_GPKG = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task29_reference_verification_workflow_v1_20261115" / "task29_reference_review.gpkg"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

POLY_ID = "POLY_01"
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


def _plot_with_boundary(img: np.ndarray, extent: list, gdf_poly: gpd.GeoDataFrame, title: str, out_path: Path, cmap: str | None = None, vmin=None, vmax=None) -> None:
    fig, ax = plt.subplots(figsize=(6, 6), dpi=140)
    ax.imshow(img, extent=extent, origin="upper", cmap=cmap, vmin=vmin, vmax=vmax)
    gdf_poly.boundary.plot(ax=ax, color="yellow", linewidth=2.0)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel("Easting (m, EPSG:6933)")
    ax.set_ylabel("Northing (m, EPSG:6933)")
    ax.annotate("N ↑", xy=(0.95, 0.95), xycoords="axes fraction", color="white", fontsize=11, fontweight="bold", ha="center", va="top")
    plt.tight_layout()
    plt.savefig(out_path, dpi=140)
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OVERLAYS_DIR.mkdir(parents=True, exist_ok=True)

    gdf = gpd.read_file(TASK29_GPKG, layer="source_polygons_preserved")
    poly_gdf = gdf[gdf["polygon_id"] == POLY_ID].copy()
    assert len(poly_gdf) == 1, f"Expected 1 feature for {POLY_ID}, got {len(poly_gdf)}"
    geom = poly_gdf.geometry.iloc[0]
    area_ha = round(float(geom.area / 10000.0), 4)

    with rasterio.open(TASK20_STACK) as src:
        r_transform = src.transform
        r_shape = (src.height, src.width)
        band_names = list(src.descriptions)
        stack = src.read()

    mask = geometry_mask([geom], out_shape=r_shape, transform=r_transform, invert=True, all_touched=True)
    ys, xs = np.where(mask)
    y0, y1 = max(0, int(ys.min()) - 8), min(r_shape[0], int(ys.max()) + 9)
    x0, x1 = max(0, int(xs.min()) - 8), min(r_shape[1], int(xs.max()) + 9)

    ulx, uly = rasterio.transform.xy(r_transform, y0, x0, offset="ul")
    lrx, lry = rasterio.transform.xy(r_transform, y1 - 1, x1 - 1, offset="lr")
    extent = [ulx, lrx, lry, uly]

    for w in SEASONAL_WINDOWS:
        b4 = stack[band_names.index(f"{w}_B4"), y0:y1, x0:x1]
        b3 = stack[band_names.index(f"{w}_B3"), y0:y1, x0:x1]
        b2 = stack[band_names.index(f"{w}_B2"), y0:y1, x0:x1]
        rgb = np.where(np.stack([b4, b3, b2], axis=-1) == NODATA_VAL, 0.0, np.stack([b4, b3, b2], axis=-1))
        rgb_vis = np.clip(rgb / 0.30, 0.0, 1.0)
        _plot_with_boundary(rgb_vis, extent, poly_gdf, f"{POLY_ID} — {w} RGB ({area_ha} ha)", OVERLAYS_DIR / f"{POLY_ID}_{w}_RGB.png")

        ndvi = stack[band_names.index(f"{w}_NDVI"), y0:y1, x0:x1]
        ndvi_vis = np.where(ndvi == NODATA_VAL, np.nan, ndvi)
        _plot_with_boundary(ndvi_vis, extent, poly_gdf, f"{POLY_ID} — {w} NDVI ({area_ha} ha)", OVERLAYS_DIR / f"{POLY_ID}_{w}_NDVI.png", cmap="RdYlGn", vmin=-0.2, vmax=0.9)

    # Context map (wider 30px buffer)
    cy0, cy1 = max(0, int(ys.min()) - 30), min(r_shape[0], int(ys.max()) + 31)
    cx0, cx1 = max(0, int(xs.min()) - 30), min(r_shape[1], int(xs.max()) + 31)
    culx, culy = rasterio.transform.xy(r_transform, cy0, cx0, offset="ul")
    clrx, clry = rasterio.transform.xy(r_transform, cy1 - 1, cx1 - 1, offset="lr")
    cextent = [culx, clrx, clry, culy]
    cb4 = stack[band_names.index("W3_OCT_NOV_B4"), cy0:cy1, cx0:cx1]
    cb3 = stack[band_names.index("W3_OCT_NOV_B3"), cy0:cy1, cx0:cx1]
    cb2 = stack[band_names.index("W3_OCT_NOV_B2"), cy0:cy1, cx0:cx1]
    crgb = np.clip(np.where(np.stack([cb4, cb3, cb2], axis=-1) == NODATA_VAL, 0.0, np.stack([cb4, cb3, cb2], axis=-1)) / 0.30, 0.0, 1.0)
    _plot_with_boundary(crgb, cextent, poly_gdf, f"{POLY_ID} Context Map — W3_OCT_NOV RGB ({area_ha} ha)", OUT_DIR / f"task31_{POLY_ID}_context_map.png")

    # QGIS .qgz
    qgs_xml = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="task31_POLY_01_boundary_review" version="3.44.15">
  <title>POLY_01 Boundary Review</title>
  <projectCrs><spatialrefsys><authid>EPSG:6933</authid></spatialrefsys></projectCrs>
  <maplayers>
    <maplayer type="vector" geometry="Polygon">
      <layername>source_polygons_preserved</layername>
      <datasource>../task29_reference_verification_workflow_v1_20261115/task29_reference_review.gpkg|layername=source_polygons_preserved</datasource>
      <provider>ogr</provider>
    </maplayer>
  </maplayers>
</qgis>
"""
    with zipfile.ZipFile(OUT_DIR / f"task31_{POLY_ID}_boundary_review.qgz", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"task31_{POLY_ID}_boundary_review.qgs", qgs_xml)

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    qa = {
        "polygon_id": POLY_ID,
        "area_ha": area_ha,
        "crs": str(poly_gdf.crs),
        "human_decision": "UNREVIEWED",
        "sentinel2_assessment": "NEEDS_HIGH_RESOLUTION",
        "overlays_generated": 8,
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / f"task31_{POLY_ID}_quality_report.json").open("w", encoding="utf-8") as f:
        json.dump(qa, f, indent=2)

    (OUT_DIR / f"task31_{POLY_ID}_visual_evidence_report.md").write_text(
        f"# Task 31 Visual Evidence Report — {POLY_ID}\n\n"
        f"- **Area**: `{area_ha} ha` (`EPSG:6933`)\n"
        f"- **Human Decision**: `UNREVIEWED`\n"
        f"- **Sentinel-2 10 m Visibility**: `NEEDS_HIGH_RESOLUTION` (10 m pixels cannot resolve narrow field bunds with certainty)\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK31_DONE", json.dumps(qa))


if __name__ == "__main__":
    main()
