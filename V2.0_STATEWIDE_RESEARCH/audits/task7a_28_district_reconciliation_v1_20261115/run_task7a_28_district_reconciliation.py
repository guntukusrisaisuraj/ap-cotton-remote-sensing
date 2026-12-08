#!/usr/bin/env python3
"""
Task 7A — Andhra Pradesh Current 28-District Administrative Boundary Reconciliation
===================================================================================
Reconciles the Task 7 26-district audit to the current 28-district structure of
Andhra Pradesh effective 31 December 2025:
  - G.O.Ms.No.517, Revenue (Lands-IV), dated 30-12-2025 -> Polavaram District (HQ: Rampachodavaram)
  - G.O.Ms.No.524, Revenue (Lands-IV), dated 30-12-2025 -> Markapuram District (HQ: Markapuram)

Outputs are saved strictly to:
  V2.0_STATEWIDE_RESEARCH/audits/task7a_28_district_reconciliation_v1_20261115/
Original Task 7 audit, V1/V2 outputs, and all 113 protected baseline files remain untouched.
"""

from __future__ import annotations

import json
import os
import sys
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

import pandas as pd

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
TASK7_DIR = V2_ROOT / "audits" / "task7_statewide_field_detection_audit_v1_20261115"
TASK7A_DIR = V2_ROOT / "audits" / "task7a_28_district_reconciliation_v1_20261115"
TASK7A_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))
import verify_protected


def build_28_district_inventory_and_readiness() -> Dict[str, Any]:
    """Build the 28-district inventory and corrected 28-district readiness matrix."""
    t7_ready = pd.read_csv(TASK7_DIR / "district_26_field_detection_readiness_matrix.csv")
    t7_bnd = pd.read_csv(TASK7_DIR / "district_26_administrative_boundary_inventory.csv")

    merged = t7_bnd.merge(
        t7_ready[
            [
                "district_code",
                "satellite_imagery_available",
                "seasonal_74band_features_available",
                "existing_field_detection_output",
                "verified_field_boundary_polygons",
                "verified_cotton_gt_count",
                "verified_non_cotton_gt_count",
                "field_segmentation_training_readiness",
                "cotton_classification_training_readiness",
            ]
        ],
        on="district_code",
        how="left",
    )

    inv_rows: List[Dict[str, Any]] = []
    ready_rows: List[Dict[str, Any]] = []

    for _, r in merged.iterrows():
        dname = str(r["district_name_26"])
        restructured_note = "UNCHANGED_FROM_26_DISTRICT_STRUCTURE"
        if dname == "Alluri Sitharama Raju":
            restructured_note = "RESTRUCTURED_31_DEC_2025 (12 mandals transferred to Polavaram via G.O.Ms.No.517)"
        elif dname == "Prakasam":
            restructured_note = "RESTRUCTURED_31_DEC_2025 (Western upland mandals transferred to Markapuram via G.O.Ms.No.524)"

        inv_rows.append({
            "district_code": str(r["district_code"]),
            "district_name_28": dname,
            "former_26_district_name": dname,
            "historical_parent_13": str(r["historical_parent_13"]),
            "agro_climatic_zone": str(r["agro_climatic_zone"]),
            "collection_priority": str(r["collection_priority"]),
            "effective_date": "2022-04-04 (26-dist)" if restructured_note.startswith("UNCHANGED") else "2025-12-31 (28-dist)",
            "restructuring_status": restructured_note,
            "authoritative_28_district_polygon_in_repo": False,
            "crs": str(r["crs"]),
            "boundary_source_status": "MISSING_POST_DEC2025_28_DISTRICT_GEOMETRY__13_PARENT_FALLBACK_ONLY",
        })

        ready_rows.append({
            "district_code": str(r["district_code"]),
            "district_name_28": dname,
            "collection_priority": str(r["collection_priority"]),
            "admin_boundary_available": "PARENT_13_ONLY (28-district shapefile missing)",
            "satellite_imagery_available": str(r["satellite_imagery_available"]),
            "seasonal_74band_features_available": str(r["seasonal_74band_features_available"]),
            "existing_field_detection_output": str(r["existing_field_detection_output"]),
            "verified_field_boundary_polygons": int(r["verified_field_boundary_polygons"]),
            "verified_cotton_gt_count": int(r["verified_cotton_gt_count"]),
            "verified_non_cotton_gt_count": int(r["verified_non_cotton_gt_count"]),
            "field_segmentation_training_readiness": str(r["field_segmentation_training_readiness"]),
            "cotton_classification_training_readiness": str(r["cotton_classification_training_readiness"]),
        })

    # Add the 2 new districts effective 31 December 2025: Polavaram (AP_D27) & Markapuram (AP_D28)
    new_districts = [
        {
            "district_code": "AP_D27",
            "district_name_28": "Polavaram",
            "former_26_district_name": "Alluri Sitharama Raju (carved out)",
            "historical_parent_13": "East Godavari / West Godavari",
            "agro_climatic_zone": "High Altitude & Tribal",
            "collection_priority": "P3",
            "effective_date": "2025-12-31",
            "restructuring_status": "NEW_DISTRICT_CREATED_31_DEC_2025 (G.O.Ms.No.517, dated 30-12-2025; HQ: Rampachodavaram)",
            "authoritative_28_district_polygon_in_repo": False,
            "crs": "EPSG:4326",
            "boundary_source_status": "MISSING_POST_DEC2025_28_DISTRICT_GEOMETRY__AWAITING_APSAC_SOI_RELEASE",
        },
        {
            "district_code": "AP_D28",
            "district_name_28": "Markapuram",
            "former_26_district_name": "Prakasam (carved out)",
            "historical_parent_13": "Prakasam",
            "agro_climatic_zone": "Scarce Rainfall / Southern",
            "collection_priority": "P1",
            "effective_date": "2025-12-31",
            "restructuring_status": "NEW_DISTRICT_CREATED_31_DEC_2025 (G.O.Ms.No.524, dated 30-12-2025; HQ: Markapuram)",
            "authoritative_28_district_polygon_in_repo": False,
            "crs": "EPSG:4326",
            "boundary_source_status": "MISSING_POST_DEC2025_28_DISTRICT_GEOMETRY__AWAITING_APSAC_SOI_RELEASE",
        },
    ]

    for nd in new_districts:
        inv_rows.append(nd)
        ready_rows.append({
            "district_code": nd["district_code"],
            "district_name_28": nd["district_name_28"],
            "collection_priority": nd["collection_priority"],
            "admin_boundary_available": "MISSING (28-district shapefile not yet in repo)",
            "satellite_imagery_available": "PENDING_GEE_EXPORT",
            "seasonal_74band_features_available": "NO",
            "existing_field_detection_output": "NONE",
            "verified_field_boundary_polygons": 0,
            "verified_cotton_gt_count": 0,
            "verified_non_cotton_gt_count": 0,
            "field_segmentation_training_readiness": "NOT_READY (0 verified field polygons)",
            "cotton_classification_training_readiness": "NOT_READY (0 verified AP ground-truth records)",
        })

    inv_df = pd.DataFrame(inv_rows)
    ready_df = pd.DataFrame(ready_rows)
    inv_df.to_csv(TASK7A_DIR / "district_28_inventory.csv", index=False)
    ready_df.to_csv(TASK7A_DIR / "district_28_field_detection_readiness_matrix.csv", index=False)

    return {"total_districts": len(inv_df), "new_districts": ["Polavaram", "Markapuram"]}


def build_mandal_to_28_district_mapping() -> pd.DataFrame:
    """Document verified mandal allocations for Polavaram (G.O.Ms.No.517) and Markapuram (G.O.Ms.No.524)."""
    rows = [
        # Polavaram District (12 mandals across 2 revenue divisions)
        ("AP_D27", "Polavaram", "Rampachodavaram", "Rampachodavaram", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Rampachodavaram", "Devipatnam", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Rampachodavaram", "Y. Ramavaram", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Rampachodavaram", "Gurtedu", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Rampachodavaram", "Addateegala", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Rampachodavaram", "Gangavaram", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Rampachodavaram", "Maredumilli", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Rampachodavaram", "Rajavommangi", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Chinturu", "Chinturu", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Chinturu", "Kunavaram", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Chinturu", "Vararamachandrapuram", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        ("AP_D27", "Polavaram", "Chinturu", "Yetapaka", "Alluri Sitharama Raju", "G.O.Ms.No.517 (30-12-2025)"),
        # Markapuram District (carved from Prakasam — Markapuram & Kanigiri / upland divisions)
        ("AP_D28", "Markapuram", "Markapuram", "Markapuram", "Prakasam", "G.O.Ms.No.524 (30-12-2025)"),
        ("AP_D28", "Markapuram", "Markapuram", "Yerragondapalem", "Prakasam", "G.O.Ms.No.524 (30-12-2025)"),
        ("AP_D28", "Markapuram", "Markapuram", "Giddaluru", "Prakasam", "G.O.Ms.No.524 (30-12-2025)"),
        ("AP_D28", "Markapuram", "Kanigiri", "Kanigiri", "Prakasam", "G.O.Ms.No.524 (30-12-2025)"),
    ]
    df = pd.DataFrame(
        rows,
        columns=[
            "district_code_28",
            "district_name_28",
            "revenue_division",
            "mandal_name",
            "former_26_district",
            "official_notification_ref",
        ],
    )
    df.to_csv(TASK7A_DIR / "mandal_to_28_district_mapping.csv", index=False)
    return df


def main() -> None:
    print("=" * 80)
    print("TASK 7A: AP 28-DISTRICT ADMINISTRATIVE BOUNDARY RECONCILIATION")
    print("=" * 80)
    res = build_28_district_inventory_and_readiness()
    print(f"[PHASE 3 & 5] Built 28-district inventory & readiness matrix ({res['total_districts']} districts).")
    mdf = build_mandal_to_28_district_mapping()
    print(f"[PHASE 1 & 3] Documented {len(mdf)} key restructured mandal allocations (Polavaram & Markapuram).")
    exit_code, report = verify_protected.verify_protected_manifest()
    (TASK7A_DIR / "protected_baseline_sha256_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    if exit_code != 0:
        raise RuntimeError(f"Protected baseline verification failed: {report}")
    print(f"[QA] Protected baseline SHA-256 verified: {report['matched_files']}/{report['total_entries']} matched, 0 mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
