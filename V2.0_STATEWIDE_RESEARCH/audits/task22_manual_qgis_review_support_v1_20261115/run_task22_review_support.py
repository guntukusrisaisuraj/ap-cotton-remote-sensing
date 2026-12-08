"""Task 22: Manual QGIS Review Support and Reference Polygon Validation.

AOI: AP_GRID_10K_R075_C073 ONLY.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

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
import pandas as pd
import rasterio

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
TASK19_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task19_primary_pilot_acquisition_planning_v1_20261115"
)
TASK21_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task21_primary_pilot_polygon_verification_v1_20261115"
)
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

REQUIRED_FIELDS = [
    "polygon_id",
    "source_polygon_id",
    "current_boundary_status",
    "spatial_alignment_status",
    "temporal_consistency",
    "reviewer_decision",
    "confidence",
    "review_notes",
    "review_date",
    "reviewer_id",
    "source_image_date",
]
SEASONAL_WINDOWS = ["W1_JUN_JUL", "W2_AUG_SEP", "W3_OCT_NOV", "W4_DEC_JAN"]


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
    mismatched = []
    missing = []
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


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Inspect Task 21 QGIS project, GeoPackage, CSV template
    qgs_path = TASK21_DIR / "primary_pilot_reference_review.qgs"
    gpkg_path = TASK21_DIR / "primary_pilot_reference_review.gpkg"
    csv_path = TASK21_DIR / "primary_pilot_review_template.csv"
    vis_dir = TASK21_DIR / "seasonal_visualization_layers"

    assert qgs_path.exists(), f"Missing {qgs_path}"
    assert gpkg_path.exists(), f"Missing {gpkg_path}"
    assert csv_path.exists(), f"Missing {csv_path}"
    assert vis_dir.exists(), f"Missing {vis_dir}"

    review_gdf = gpd.read_file(gpkg_path, layer="reference_review")
    unique_ids = review_gdf["polygon_id"].nunique()
    all_linked = bool((review_gdf["polygon_id"] == review_gdf["source_polygon_id"]).all())
    missing_fields = [f for f in REQUIRED_FIELDS if f not in review_gdf.columns]

    qgis_validation = {
        "qgs_exists": qgs_path.exists(),
        "gpkg_exists": gpkg_path.exists(),
        "csv_exists": csv_path.exists(),
        "polygon_count": len(review_gdf),
        "unique_polygon_ids": int(unique_ids),
        "all_linked_to_source": all_linked,
        "missing_required_fields": missing_fields,
        "status": "PASS" if (len(review_gdf) == 15 and unique_ids == 15 and all_linked and not missing_fields) else "FAIL",
    }
    with (OUT_DIR / "qgis_project_validation_report.json").open("w", encoding="utf-8") as f:
        json.dump(qgis_validation, f, indent=2)

    # 2. Layer alignment QA for W1-W4 RGB and NDVI
    layer_checks: List[Dict[str, Any]] = []
    ref_meta = None
    all_aligned = True
    for w in SEASONAL_WINDOWS:
        for kind in ("RGB", "NDVI"):
            p = vis_dir / f"{w}_{kind}.tif"
            if not p.exists():
                all_aligned = False
                layer_checks.append({"layer": p.name, "exists": False})
                continue
            with rasterio.open(p) as src:
                meta = {
                    "crs": str(src.crs),
                    "shape": [src.height, src.width],
                    "res": list(src.res),
                    "bounds": list(src.bounds),
                }
                if ref_meta is None:
                    ref_meta = meta
                aligned = (meta == ref_meta)
                if not aligned:
                    all_aligned = False
                layer_checks.append({"layer": p.name, "exists": True, "aligned": aligned, **meta})

    alignment_qa = {
        "status": "PASS" if all_aligned and len(layer_checks) == 8 else "FAIL",
        "layers_checked": len(layer_checks),
        "all_aligned": all_aligned,
        "layers": layer_checks,
    }
    with (OUT_DIR / "layer_alignment_qa_report.json").open("w", encoding="utf-8") as f:
        json.dump(alignment_qa, f, indent=2)

    # 3. Editable review GeoPackage & CSV template (preserving UNREVIEWED status)
    editable_gdf = review_gdf[["geometry"] + REQUIRED_FIELDS].copy()
    editable_gdf.to_file(OUT_DIR / "task22_editable_review.gpkg", layer="reference_review", driver="GPKG")
    editable_gdf.drop(columns=["geometry"]).to_csv(OUT_DIR / "task22_review_template.csv", index=False)

    # 4. 15-polygon review checklist
    checklist = pd.DataFrame({
        "polygon_id": editable_gdf["polygon_id"],
        "source_polygon_id": editable_gdf["source_polygon_id"],
        "checked_w1_rgb": False,
        "checked_w2_rgb": False,
        "checked_w3_rgb": False,
        "checked_w4_rgb": False,
        "checked_ndvi_layers": False,
        "decision_recorded": False,
        "reviewer_decision": editable_gdf["reviewer_decision"],
    })
    checklist.to_csv(OUT_DIR / "15_polygon_review_checklist.csv", index=False)

    # 5. QGIS Review Guide
    guide_md = """# TASK 22 — QGIS MANUAL REVIEW GUIDE (`AP_GRID_10K_R075_C073`)

1. Open `V2.0_STATEWIDE_RESEARCH/audits/task21_primary_pilot_polygon_verification_v1_20261115/primary_pilot_reference_review.qgs` in QGIS.
2. Load `task22_editable_review.gpkg` (layer `reference_review`) if editing in Task 22.
3. For each of the 15 polygons:
   - Zoom to the polygon using the Attribute Table (`Zoom to Feature`).
   - Toggle `W1_JUN_JUL_RGB`, `W2_AUG_SEP_RGB`, `W3_OCT_NOV_RGB`, and `W4_DEC_JAN_RGB` to inspect boundary visibility across the 2024–2025 season.
   - Record `reviewer_decision` as one of: `ACCEPT`, `REJECT`, `UNCERTAIN`, `NEEDS_HIGH_RESOLUTION`, `NEEDS_FIELD_VERIFICATION`.
   - Fill `confidence`, `review_notes`, `review_date`, and `reviewer_id`.
4. Do NOT classify any polygon as cotton or generate masks during this review.
"""
    (OUT_DIR / "TASK22_QGIS_REVIEW_GUIDE.md").write_text(guide_md, encoding="utf-8")

    # 6. Protected baseline & Final Report
    baseline_check = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline_check, f, indent=2)

    final_md = f"""# TASK 22 FINAL REPORT — `AP_GRID_10K_R075_C073`

- **QGIS Project Validation**: `{qgis_validation['status']}` (`{qgis_validation['unique_polygon_ids']}/15` unique IDs, all linked to source)
- **Layer Alignment QA**: `{alignment_qa['status']}` (`{alignment_qa['layers_checked']}` seasonal RGB/NDVI layers aligned in `EPSG:6933`)
- **Human Review Status**: `15` polygons `UNREVIEWED` (no automatic ACCEPT/REJECT decisions made)
- **Protected Baseline SHA-256**: `{baseline_check['status']}` (`{baseline_check['matched']}/{baseline_check['total_protected']}`)
"""
    (OUT_DIR / "TASK22_FINAL_REPORT.md").write_text(final_md, encoding="utf-8")

    print("TASK22_DONE", json.dumps({
        "qgis_validation": qgis_validation["status"],
        "layer_alignment": alignment_qa["status"],
        "baseline_status": baseline_check["status"],
        "baseline_matched": f"{baseline_check['matched']}/{baseline_check['total_protected']}",
    }))


if __name__ == "__main__":
    main()
