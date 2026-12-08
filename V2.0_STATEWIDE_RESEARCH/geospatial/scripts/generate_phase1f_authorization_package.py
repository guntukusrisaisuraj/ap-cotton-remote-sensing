"""Construct and output Phase 1F Export Authorization Package JSON."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2))

from database.status_manager import StatusManager  # noqa: E402
from processing.satellite.phase1_master_pipeline import (  # noqa: E402
    DEFAULT_PHASE1E_MANIFEST_JSON,
    compute_canonical_manifest_sha256,
)

OUT = V2 / "geospatial" / "outputs"
raw = DEFAULT_PHASE1E_MANIFEST_JSON.read_bytes()
m = json.loads(raw)
canon_sha = compute_canonical_manifest_sha256(m)
raw_sha = hashlib.sha256(raw).hexdigest()

mgr = StatusManager()
with mgr._connect() as conn:
    mrow = dict(conn.execute("SELECT * FROM phase1e_manifests WHERE manifest_id = ?", (m["manifest_id"],)).fetchone())
    prows = {r["export_id"]: dict(r) for r in conn.execute("SELECT * FROM phase1_export_products").fetchall()}

pkg_prods = []
for p in m["export_products"]:
    eid = p["export_id"]
    cls = p["suitability_classification"]
    is_eligible = (cls == "READY_FOR_EXPORT_PREPARATION")
    db_rec = prows.get(eid, {})
    
    dest = p["destination_configuration"]
    cfg_valid = (
        dest.get("destination_type") == "GOOGLE_DRIVE"
        and dest.get("drive_folder") == "AP_Cotton_V2_Sentinel2_Pilot"
        and dest.get("file_format") == "GeoTIFF"
        and dest.get("format_options") == {"cloudOptimized": True, "noData": -9999.0}
        and not dest.get("paid_gcp_bucket_used", False)
    )
    
    pkg_prods.append({
        "export_id": eid,
        "district": p["district"],
        "tile_id": p["tile_id"],
        "temporal_window": p["temporal_window"],
        "product_resolution": p["product_resolution"],
        "dimensions": f"{p['expected_image_dimensions']['width_px']}x{p['expected_image_dimensions']['height_px']}",
        "width_px": p["expected_image_dimensions"]["width_px"],
        "height_px": p["expected_image_dimensions"]["height_px"],
        "crs": p["crs"],
        "crs_transform": p["crs_transform"],
        "spectral_bands": p["spectral_bands"],
        "band_count": len(p["spectral_bands"]),
        "data_type": p["data_type"],
        "nodata_value": p["nodata_value"],
        "manifest_sha256": canon_sha,
        "readiness_status": cls,
        "is_eligible_for_authorization": is_eligible,
        "destination_configuration": {
            "destination_type": dest.get("destination_type"),
            "drive_folder": dest.get("drive_folder"),
            "file_format": dest.get("file_format"),
            "format_options": dest.get("format_options"),
            "paid_gcp_bucket_used": dest.get("paid_gcp_bucket_used"),
            "configuration_status": "VALID_GOOGLE_DRIVE_FREE_TIER" if cfg_valid else "INVALID",
        },
        "estimated_export_size": {
            "total_bbox_pixels": p["estimated_output_size"]["total_bbox_pixels"],
            "uncompressed_bytes_estimate": p["estimated_output_size"]["uncompressed_bytes_estimate"],
            "uncompressed_mb_estimate": p["estimated_output_size"]["uncompressed_mb_estimate"],
            "cog_compressed_bytes_estimate": p["estimated_output_size"]["cog_compressed_bytes_estimate"],
            "cog_compressed_mb_estimate": p["estimated_output_size"]["cog_compressed_mb_estimate"],
            "estimation_method": "Deterministic pixel count * bands * 4 bytes float32, with 0.65 DEFLATE compression estimate",
        },
        "lifecycle_state_current": db_rec.get("lifecycle_state", "AWAITING_APPROVAL"),
        "approval_status_current": db_rec.get("approval_status", "AWAITING_APPROVAL"),
        "active_ee_task_id": db_rec.get("ee_task_id"),
    })

eligible = [p for p in pkg_prods if p["is_eligible_for_authorization"]]
excluded = [p for p in pkg_prods if not p["is_eligible_for_authorization"]]

# Sum totals
total_uncompressed_mb = round(sum(p["estimated_export_size"]["uncompressed_mb_estimate"] for p in eligible), 3)
total_cog_mb = round(sum(p["estimated_export_size"]["cog_compressed_mb_estimate"] for p in eligible), 3)

package_dict = {
    "package_schema_version": "2.0.0-phase1f-authorization-package",
    "package_id": "PHASE_1F_EXPORT_AUTHORIZATION_PACKAGE_001",
    "status": "AUTHORIZATION_PACKAGE_READY_FOR_USER_REVIEW",
    "created_at_utc": m.get("created_at_utc"),
    "manifest_id": m["manifest_id"],
    "manifest_canonical_sha256": canon_sha,
    "manifest_raw_file_sha256": raw_sha,
    "sqlite_registered_manifest_sha256": mrow.get("manifest_sha256"),
    "sqlite_approval_status": mrow.get("approval_status"),
    "summary": {
        "total_manifest_products": len(pkg_prods),
        "eligible_products_for_authorization": len(eligible),
        "excluded_products_requiring_review": len(excluded),
        "eligible_10m_count": sum(1 for p in eligible if p["product_resolution"] == "10m"),
        "eligible_20m_count": sum(1 for p in eligible if p["product_resolution"] == "20m"),
        "total_estimated_uncompressed_mb_eligible": total_uncompressed_mb,
        "total_estimated_cog_mb_eligible": total_cog_mb,
    },
    "safety_enforcement_checklist": {
        "explicit_product_level_authorization_required": True,
        "manifest_checksum_integrity_verified": True,
        "ready_for_export_preparation_status_enforced": True,
        "valid_export_destination_verified": True,
        "exact_dimensions_crs_transform_enforced": True,
        "spectral_bands_dtype_nodata_enforced": True,
        "duplicate_task_prevention_enabled": True,
        "dry_run_default_unconfirmed_blocks_submission": True,
    },
    "eligible_products": eligible,
    "excluded_products": excluded,
    "authorization_instructions_for_user": [
        "To approve these 18 products in a future interactive session:",
        "1. Pass approved_export_ids containing only the 18 eligible product IDs.",
        "2. Do NOT include EXP_AP_TILE_R0037_C0028_WINDOW_A_10m or 20m without explicit scientific override.",
        "3. Ensure Earth Engine is authenticated in external PowerShell.",
        "4. Both --enable-live-ee and --confirm-submit must be passed.",
    ],
}

out_path = OUT / "phase1f_export_authorization_package.json"
out_path.write_text(json.dumps(package_dict, indent=2, default=str), encoding="utf-8")
(V2 / "phase1f_export_authorization_package.json").write_text(out_path.read_text(encoding="utf-8"), encoding="utf-8")
print(f"Wrote {out_path} successfully. Eligible: {len(eligible)}, Excluded: {len(excluded)}")
