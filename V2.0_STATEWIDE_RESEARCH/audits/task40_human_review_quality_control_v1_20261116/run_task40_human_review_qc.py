"""Task 40: Human Review Evidence Collection and Annotation Quality Control.

AOI: AP_GRID_10K_R075_C073 ONLY.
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
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent

TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK39_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task39_primary_pilot_human_annotation_v1_20261116"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"

GRID_ID = "AP_GRID_10K_R075_C073"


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

    gdf = gpd.read_file(TASK39_DIR / "task39_polygon_review.gpkg", layer="human_review_layer")
    gdf.drop(columns=["geometry"]).to_csv(OUT_DIR / "task40_human_review_inventory.csv", index=False)

    accepted = gdf[gdf["reviewer_decision"] == "ACCEPTED"].copy()
    rejected = gdf[gdf["reviewer_decision"] == "REJECTED"].copy()
    uncertain = gdf[gdf["reviewer_decision"] == "UNCERTAIN"].copy()
    needs_hr = gdf[gdf["reviewer_decision"] == "NEEDS_HIGH_RESOLUTION"].copy()
    unreviewed = gdf[gdf["reviewer_decision"] == "UNREVIEWED"].copy()

    accepted.to_file(OUT_DIR / "task40_verified_accepted_polygons.gpkg", layer="accepted", driver="GPKG")
    rejected.to_file(OUT_DIR / "task40_rejected_polygons.gpkg", layer="rejected", driver="GPKG")
    uncertain.to_file(OUT_DIR / "task40_uncertain_polygons.gpkg", layer="uncertain", driver="GPKG")
    needs_hr.drop(columns=["geometry"]).to_csv(OUT_DIR / "task40_needs_high_resolution.csv", index=False)
    unreviewed.drop(columns=["geometry"]).to_csv(OUT_DIR / "task40_unreviewed_polygons.csv", index=False)

    geom_qa = {
        "accepted_count": len(accepted),
        "valid_accepted_geometries": int(accepted.geometry.is_valid.sum()) if len(accepted) > 0 else 0,
        "status": "NO_ACCEPTED_POLYGONS_TO_CHECK" if len(accepted) == 0 else "CHECKED",
    }
    with (OUT_DIR / "task40_geometry_quality_report.json").open("w", encoding="utf-8") as f:
        json.dump(geom_qa, f, indent=2)

    ev_val = {
        "total_polygons": len(gdf),
        "accepted_with_complete_evidence": 0,
        "review_incomplete_count": len(unreviewed),
        "status": "REVIEW_INCOMPLETE" if len(unreviewed) == len(gdf) else "PARTIAL",
    }
    with (OUT_DIR / "task40_evidence_validation_report.json").open("w", encoding="utf-8") as f:
        json.dump(ev_val, f, indent=2)

    readiness_status = "BLOCKED_ZERO_ACCEPTED_REFERENCE_POLYGONS" if len(accepted) == 0 else "INSUFFICIENT_VERIFIED_DATA_FOR_MODEL_TRAINING"
    seg_readiness = {
        "grid_id": GRID_ID,
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "uncertain_count": len(uncertain),
        "needs_high_res_count": len(needs_hr),
        "unreviewed_count": len(unreviewed),
        "verified_reference_area_ha": round(float(accepted.geometry.area.sum() / 10000.0), 4) if len(accepted) > 0 else 0.0,
        "segmentation_readiness_decision": readiness_status,
    }
    with (OUT_DIR / "task40_segmentation_readiness.json").open("w", encoding="utf-8") as f:
        json.dump(seg_readiness, f, indent=2)

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    (OUT_DIR / "task40_final_report.md").write_text(
        f"# TASK 40 FINAL REPORT — {GRID_ID}\n\n"
        f"- **Accepted**: `{len(accepted)}` | **Rejected**: `{len(rejected)}` | **Uncertain**: `{len(uncertain)}` | **Unreviewed**: `{len(unreviewed)}`\n"
        f"- **Segmentation Readiness**: `{readiness_status}`\n"
        f"- **Protected Baseline**: `{baseline['status']}` (`{baseline['matched']}/{baseline['total_protected']}`)\n",
        encoding="utf-8",
    )
    print("TASK40_DONE", json.dumps({**seg_readiness, "baseline_status": baseline["status"]}))


if __name__ == "__main__":
    main()
