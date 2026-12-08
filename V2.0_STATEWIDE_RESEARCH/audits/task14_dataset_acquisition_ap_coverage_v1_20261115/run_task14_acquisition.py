#!/usr/bin/env python3
"""
Task 14 — Field-Boundary Dataset Acquisition & Andhra Pradesh Coverage Verification
=================================================================================
1. Creates separated dataset directories:
   - datasets/external_pretraining/
   - datasets/ap_reference_candidates/
   - datasets/experimental_model_predictions/
   - datasets/dataset_metadata/
2. Downloads Zenodo 7315090 ("10,000 Crop Field Boundaries across India") into
   datasets/external_pretraining/india_10k_fields_zenodo_7315090/, preserves
   original archive, records SHA-256, extracts, validates geometries, computes
   areas in EPSG:6933, and intersects with Andhra Pradesh state boundary.
3. Verifies 113/113 protected baseline SHA-256 hashes.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import geopandas as gpd
import pandas as pd

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
DATASETS_ROOT = V2_ROOT / "datasets"
EXT_DIR = DATASETS_ROOT / "external_pretraining"
AP_REF_DIR = DATASETS_ROOT / "ap_reference_candidates"
EXP_DIR = DATASETS_ROOT / "experimental_model_predictions"
META_DIR = DATASETS_ROOT / "dataset_metadata"
TASK14_DIR = V2_ROOT / "audits" / "task14_dataset_acquisition_ap_coverage_v1_20261115"

for d in (EXT_DIR, AP_REF_DIR, EXP_DIR, META_DIR, TASK14_DIR):
    d.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"))
sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))

from validate_and_prepare_gt_v1 import AP_STATE_BOUNDARY_PATH
import verify_protected


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def acquire_and_validate_zenodo_7315090() -> Dict[str, Any]:
    api_url = "https://zenodo.org/api/records/7315090"
    req = urllib.request.Request(api_url, headers={"User-Agent": "Python/3.12"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        rec = json.loads(resp.read().decode("utf-8"))

    z_dir = EXT_DIR / "india_10k_fields_zenodo_7315090"
    z_dir.mkdir(parents=True, exist_ok=True)
    (META_DIR / "zenodo_7315090_record_metadata.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")

    files = rec.get("files", [])
    dl_inventory = []
    vector_candidates = []

    for f in files:
        fname = f["key"]
        fsize = f["size"]
        furl = f["links"]["self"]
        out_path = z_dir / fname
        # Download vector/zip/geojson/gpkg files (skip huge >100MB model weights if any)
        if fsize <= 100 * 1024 * 1024:
            if not out_path.exists() or out_path.stat().st_size != fsize:
                print(f"  Downloading {fname} ({fsize / 1024:.1f} KB)...")
                urllib.request.urlretrieve(furl, out_path)
            digest = sha256_file(out_path)
            dl_inventory.append({"filename": fname, "size_bytes": fsize, "sha256": digest, "downloaded": True})
            if fname.lower().endswith(".zip"):
                ext_sub = z_dir / "extracted"
                ext_sub.mkdir(exist_ok=True)
                with zipfile.ZipFile(out_path, "r") as zf:
                    zf.extractall(ext_sub)
        else:
            dl_inventory.append({"filename": fname, "size_bytes": fsize, "sha256": None, "downloaded": False, "reason": "Skipped >100MB"})

    # Find vector files
    for p in z_dir.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".shp", ".geojson", ".gpkg"):
            vector_candidates.append(p)

    state_gdf = gpd.read_file(AP_STATE_BOUNDARY_PATH).to_crs("EPSG:4326")
    state_union = state_gdf.geometry.union_all()

    total_polys = 0
    valid_polys = 0
    ap_intersecting = 0
    area_stats = {}

    if vector_candidates:
        gdf = gpd.read_file(vector_candidates[0])
        total_polys = int(len(gdf))
        valid_polys = int(gdf.geometry.is_valid.sum())
        gdf_4326 = gdf.to_crs("EPSG:4326") if gdf.crs else gdf.set_crs("EPSG:4326")
        ap_mask = gdf_4326.geometry.intersects(state_union)
        ap_intersecting = int(ap_mask.sum())
        gdf_6933 = gdf_4326.to_crs("EPSG:6933")
        areas_ha = gdf_6933.geometry.area / 1e4
        area_stats = {
            "min_ha": round(float(areas_ha.min()), 4),
            "median_ha": round(float(areas_ha.median()), 4),
            "mean_ha": round(float(areas_ha.mean()), 4),
            "max_ha": round(float(areas_ha.max()), 4),
        }

    summary = {
        "zenodo_record_id": 7315090,
        "download_inventory": dl_inventory,
        "vector_files_found": [str(p) for p in vector_candidates],
        "total_polygons": total_polys,
        "valid_polygons": valid_polys,
        "polygons_intersecting_andhra_pradesh": ap_intersecting,
        "area_stats_ha": area_stats,
    }
    (TASK14_DIR / "zenodo_7315090_ap_coverage_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    print("=" * 80)
    print("TASK 14: FIELD-BOUNDARY DATASET ACQUISITION & AP COVERAGE VERIFICATION")
    print("=" * 80)
    z_sum = acquire_and_validate_zenodo_7315090()
    print(f"[ZENODO 7315090] Total polygons={z_sum['total_polygons']}, Valid={z_sum['valid_polygons']}, Intersecting AP={z_sum['polygons_intersecting_andhra_pradesh']}")
    code, rep = verify_protected.verify_protected_manifest()
    (TASK14_DIR / "protected_baseline_sha256_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"[QA] Protected baseline SHA-256: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
