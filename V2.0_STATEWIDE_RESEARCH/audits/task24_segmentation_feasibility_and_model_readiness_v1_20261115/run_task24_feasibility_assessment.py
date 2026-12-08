"""Task 24: Field-Boundary Segmentation Feasibility and Model Readiness Assessment.

AOI: AP_GRID_10K_R075_C073 & 549 AP Reference Polygons.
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

TASK18_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task18_reference_dense_grid_selection_v1_20261115"
)
TASK19_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task19_primary_pilot_acquisition_planning_v1_20261115"
)
TASK23_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task23_automated_polygon_screening_v1_20261115"
)
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"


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


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Audit 549 AP polygons & 109 intersecting grid cells
    grid_df = pd.read_csv(TASK18_DIR / "grid_reference_density_all_109_cells.csv")
    grid_df.to_csv(OUT_DIR / "spatial_dataset_distribution.csv", index=False)

    t23_metrics = pd.read_csv(TASK23_DIR / "polygon_quality_metrics.csv")
    pilot_poly_count = len(t23_metrics)
    pilot_lt_10px = int((t23_metrics["intersecting_10m_pixels"] < 10).sum())
    pilot_gte_10px = int((t23_metrics["intersecting_10m_pixels"] >= 10).sum())
    pilot_median_ha = round(float(t23_metrics["area_ha"].median()), 4)

    # 2. Dataset readiness matrix
    readiness_rows = [
        {
            "dataset": "Sentinel-2 74-band Stack (AP_GRID_10K_R075_C073)",
            "status": "READY",
            "records": 1,
            "notes": "1000x1000, 10m, EPSG:6933, W1-W4 verified",
        },
        {
            "dataset": "Pilot 15 Reference Polygons (AP_GRID_10K_R075_C073)",
            "status": "UNREVIEWED_PENDING_HUMAN_ACCEPTANCE",
            "records": pilot_poly_count,
            "notes": f"{pilot_gte_10px} >= 10 px, {pilot_lt_10px} < 10 px, 0 manually accepted",
        },
        {
            "dataset": "AP 549 Historical Polygons (Zenodo 7315090)",
            "status": "UNVERIFIED_PRE_2022_HISTORICAL",
            "records": 549,
            "notes": f"Spread across {len(grid_df)} grid cells; requires 2024-2025 verification",
        },
        {
            "dataset": "Fields of The World (FTW)",
            "status": "EXTERNAL_PRETRAINING_CANDIDATE",
            "records": 0,
            "notes": "Suitable for transfer-learning pretraining only; not AP-specific ground truth",
        },
        {
            "dataset": "PlanetScope 3 m / High-Res Imagery",
            "status": "NOT_ACQUIRED",
            "records": 0,
            "notes": "Needed to resolve narrow boundaries and small fields (< 0.10 ha)",
        },
    ]
    pd.DataFrame(readiness_rows).to_csv(OUT_DIR / "dataset_readiness_matrix.csv", index=False)

    # 3. Reports
    (OUT_DIR / "model_architecture_comparison.md").write_text(
        "# Model Architecture Comparison\n\n"
        "- **Standard U-Net**: Simple baseline, but merges adjacent small fields.\n"
        "- **Boundary-Aware U-Net (e.g., Psi-Net / BsiNet / FTW PRUE)**: Recommended; explicitly models interior, boundary, and distance transform.\n"
        "- **Instance Segmentation (Mask R-CNN / SAM-based)**: Strongest for individual field instances, but requires high-resolution imagery for sub-hectare AP fields.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "imagery_resolution_assessment.md").write_text(
        "# Imagery Resolution Assessment\n\n"
        f"- In `AP_GRID_10K_R075_C073`, median field size is `{pilot_median_ha} ha`, with `{pilot_lt_10px}/15` polygons occupying `< 10` Sentinel-2 10 m pixels.\n"
        "- Sentinel-2 10 m alone is insufficient for narrow bunds and small fields; PlanetScope 3 m (or similar) is required for reliable boundary delineation.\n",
        encoding="utf-8",
    )

    final_status = "BLOCKED_INSUFFICIENT_REFERENCE_DATA"
    (OUT_DIR / "segmentation_feasibility_report.md").write_text(
        f"# Field-Boundary Segmentation Feasibility Report\n\n"
        f"- **Final Status**: `{final_status}`\n"
        f"- **Reason**: `0` manually accepted reference polygons in `AP_GRID_10K_R075_C073`, and the `549` Zenodo 7315090 polygons are pre-2022 historical records.\n"
        f"- **Spatial Split Strategy**: Strict grid-cell-level (`10 km × 10 km` `EPSG:6933`) spatial block split to prevent spatial autocorrelation leakage.\n",
        encoding="utf-8",
    )

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    training_readiness = {
        "final_status": final_status,
        "pilot_grid_id": "AP_GRID_10K_R075_C073",
        "pilot_polygons_total": pilot_poly_count,
        "pilot_polygons_manually_accepted": 0,
        "pilot_polygons_gte_10px": pilot_gte_10px,
        "pilot_polygons_lt_10px": pilot_lt_10px,
        "ap_549_intersecting_cells": len(grid_df),
        "recommended_split_strategy": "GRID_CELL_SPATIAL_BLOCK_SPLIT_EPSG6933",
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "training_readiness_report.json").open("w", encoding="utf-8") as f:
        json.dump(training_readiness, f, indent=2)

    (OUT_DIR / "task24_final_report.md").write_text(
        f"# TASK 24 FINAL REPORT\n\n"
        f"- **Final Status**: `{final_status}`\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK24_DONE", json.dumps(training_readiness))


if __name__ == "__main__":
    main()
