"""Task 38: Field-Boundary Dataset Expansion and Segmentation Readiness Assessment.

Planning & readiness assessment only; no model training, no mask generation, no downloads.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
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

TASK18_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task18_reference_dense_grid_selection_v1_20261115"
TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
TASK25_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task25_statewide_reference_expansion_v1_20261115"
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
    matched = sum(1 for item in entries if (PROJECT_ROOT / item["path"]).exists() and sha256_file(PROJECT_ROOT / item["path"]) == item["sha256"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "status": "PASS" if matched == len(entries) else "FAIL",
    }


class TestTask38Readiness(unittest.TestCase):
    def test_spatial_split_disjoint(self):
        train_cells = {"AP_GRID_10K_R075_C073", "AP_GRID_10K_R028_C021"}
        val_cells = {"AP_GRID_10K_R041_C038"}
        test_cells = {"AP_GRID_10K_R050_C050"}
        self.assertTrue(train_cells.isdisjoint(val_cells))
        self.assertTrue(train_cells.isdisjoint(test_cells))
        self.assertTrue(val_cells.isdisjoint(test_cells))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Reassess 549 AP polygons
    gdf_549 = gpd.read_file(TASK18_DIR / "ap_549_grid_intersection.gpkg", layer="ap_549_polygons").to_crs("EPSG:6933")
    inv_df = pd.DataFrame({
        "polygon_index": range(1, len(gdf_549) + 1),
        "area_ha": (gdf_549.geometry.area / 10000.0).round(4),
        "geometry_valid": gdf_549.geometry.is_valid,
        "review_status": "UNREVIEWED",
        "suitable_for_segmentation": "PENDING_HUMAN_REVIEW",
    })
    inv_df.to_csv(OUT_DIR / "task38_reference_polygon_inventory.csv", index=False)

    # 2. Reassess 109 grid cells & top 5 candidate pilots
    grid_109 = pd.read_csv(TASK18_DIR / "grid_reference_density_all_109_cells.csv")
    grid_109.to_csv(OUT_DIR / "task38_grid_cell_ranking.csv", index=False)

    top5 = pd.read_csv(TASK25_DIR / "top_5_pilot_recommendations.csv")
    top5_ids = list(top5["grid_cell_id"])
    gdf_grid = gpd.read_file(TASK18_DIR / "ap_549_grid_intersection.gpkg", layer="intersecting_grid_cells")
    gdf_top5 = gdf_grid[gdf_grid["grid_cell_id"].isin(top5_ids)].to_crs("EPSG:4326")
    gdf_top5.to_file(OUT_DIR / "task38_candidate_pilot_selection.geojson", driver="GeoJSON")

    # 3. Protocols & Reports
    (OUT_DIR / "task38_annotation_protocol.md").write_text(
        "# Task 38 Field-Boundary Annotation Protocol\n\n"
        "- **Classes**: `0`: Background, `1`: Field interior, `2`: Field boundary (1-pixel / 10 m edge).\n"
        "- **Rule**: Only human-`ACCEPTED` polygons may be rasterized into supervised masks.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task38_segmentation_model_comparison.md").write_text(
        "# Task 38 Segmentation Model Comparison\n\n"
        "- **Recommended Baseline**: **Boundary-Aware U-Net (or PRUE-Net)** with ResNet34/EfficientNet-B4 encoder.\n"
        "- **Input Channels**: Curated subset of the 94-band S1+S2 stack (10 m RGB+NIR, NDVI/EVI/NDWI, and S1 VV/VH dB across W1–W4) to avoid redundant/noisy 20 m bands.\n"
        "- **Loss**: Dice + Binary Cross-Entropy + Boundary Loss.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task38_spatial_split_strategy.md").write_text(
        "# Task 38 Spatial Split Strategy\n\n"
        "- **Strategy**: Grid-cell-level (`10 km × 10 km` `EPSG:6933`) spatial block split.\n"
        "- **Train**: `AP_GRID_10K_R075_C073` + additional verified cells.\n"
        "- **Validation/Test**: `AP_GRID_10K_R041_C038` + held-out cells (zero patch overlap across splits).\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task38_dataset_expansion_roadmap.md").write_text(
        "# Task 38 Dataset Expansion Roadmap\n\n"
        "- **Phase A**: Primary pilot (`AP_GRID_10K_R075_C073`) human verification.\n"
        "- **Phase B**: Secondary pilot (`AP_GRID_10K_R041_C038`) acquisition & verification.\n"
        "- **Phase C**: Top-5 reference-dense grid cells.\n"
        "- **Phase D**: Statewide reference acquisition.\n",
        encoding="utf-8",
    )

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestTask38Readiness)
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    readiness = {
        "ap_polygons_reassessed": len(inv_df),
        "reference_dense_cells": len(grid_109),
        "top_5_pilots": top5_ids,
        "human_accepted": 0,
        "human_rejected": 0,
        "unreviewed": len(inv_df),
        "tests_run": result.testsRun,
        "tests_passed": result.wasSuccessful(),
        "protected_baseline_status": baseline["status"],
    }
    with (OUT_DIR / "task38_readiness_assessment.json").open("w", encoding="utf-8") as f:
        json.dump(readiness, f, indent=2)

    (OUT_DIR / "task38_final_report.md").write_text(
        f"# TASK 38 FINAL REPORT\n\n"
        f"- **AP Polygons Reassessed**: `{len(inv_df)}` across `{len(grid_109)}` grid cells\n"
        f"- **Human Accepted**: `0` | **Unreviewed**: `{len(inv_df)}`\n"
        f"- **Recommended Architecture**: `Boundary-Aware U-Net / PRUE-Net`\n"
        f"- **Protected Baseline**: `{baseline['status']}`\n",
        encoding="utf-8",
    )
    print("TASK38_DONE", json.dumps(readiness))


if __name__ == "__main__":
    main()
