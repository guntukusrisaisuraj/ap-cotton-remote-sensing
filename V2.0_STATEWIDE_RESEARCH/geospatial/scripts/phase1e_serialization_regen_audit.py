"""Regenerate Phase 1E manifest with explicit serialization metadata (reusing verified live EE
suitability measurements on disk) and write the serialization audit JSON. Submits NO EE tasks."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2))

from database.status_manager import StatusManager  # noqa: E402  (registers sqlite DLL path)
from processing.satellite.phase1_master_pipeline import (  # noqa: E402
    DEFAULT_PHASE1E_INVENTORY_CSV,
    DEFAULT_PHASE1E_MANIFEST_JSON,
    compute_canonical_manifest_sha256,
    prepare_phase1e_exports,
)

OUT = V2 / "geospatial" / "outputs"
PRE_SHA = "021f6ac740f36c2013f9dbd1942086db1fd0f20bc93464bd02b026488b76ac2f"

pre = json.loads(DEFAULT_PHASE1E_MANIFEST_JSON.read_text(encoding="utf-8"))
pre_by_id = {p["export_id"]: p for p in pre["export_products"]}

manifest = prepare_phase1e_exports(enable_live_ee=False)
post_by_id = {p["export_id"]: p for p in manifest["export_products"]}

invariant_keys = [
    "tile_id", "temporal_window", "date_start", "date_end_inclusive", "spectral_bands", "crs",
    "crs_transform", "expected_image_dimensions", "snapped_export_bounds_epsg32644",
    "actual_tile_area_epsg6933_ha", "output_filename", "clear_pixel_coverage",
    "mean_usable_observations", "source_scene_ids", "suitability_classification",
]
diffs = []
for eid, p0 in pre_by_id.items():
    p1 = post_by_id.get(eid)
    if p1 is None:
        diffs.append({"export_id": eid, "issue": "missing after regeneration"})
        continue
    for k in invariant_keys:
        if p0.get(k) != p1.get(k):
            diffs.append({"export_id": eid, "field": k, "before": p0.get(k), "after": p1.get(k)})

ser_ok = all(
    p["data_type"] == "float32"
    and p["nodata_value"] == -9999.0
    and p["reflectance_scale_factor"] == 0.0001
    and p["reflectance_scaling_applied_once"] is True
    and p["destination_configuration"]["format_options"] == {"cloudOptimized": True, "noData": -9999.0}
    for p in manifest["export_products"]
)

# Cross-store checksum agreement
recomputed = compute_canonical_manifest_sha256({k: v for k, v in manifest.items() if k != "manifest_sha256"})
mgr = StatusManager()
with mgr._connect() as conn:
    row = conn.execute(
        "SELECT manifest_sha256 FROM phase1e_manifests WHERE manifest_id = ?", (manifest["manifest_id"],)
    ).fetchone()
db_sha = row[0] if row else None
suit = json.loads((OUT / "phase1e_temporal_suitability.json").read_text(encoding="utf-8"))
with DEFAULT_PHASE1E_INVENTORY_CSV.open(encoding="utf-8") as f:
    inv_rows = list(csv.DictReader(f))

review = sorted(p["export_id"] for p in manifest["export_products"] if p["suitability_classification"] == "REVIEW_REQUIRED")
summary = manifest["summary"]
checks = {
    "invariant_fields_unchanged": len(diffs) == 0,
    "serialization_fields_present_all_20": ser_ok,
    "manifest_sha256_recomputes": recomputed == manifest["manifest_sha256"],
    "sqlite_sha256_matches": db_sha == manifest["manifest_sha256"],
    "suitability_json_sha256_matches": suit.get("manifest_sha256") == manifest["manifest_sha256"],
    "suitability_live_measurements_preserved": suit["live_ee_session_status"].get("live_ee_initialized") is True,
    "inventory_csv_20_rows": len(inv_rows) == 20,
    "counts_18_ready_2_review_0_insufficient": (
        summary["ready_for_export_preparation_count"], summary["review_required_count"],
        summary["insufficient_observations_count"]) == (18, 2, 0),
    "prakasam_window_a_review_required": review == [
        "EXP_AP_TILE_R0037_C0028_WINDOW_A_10m", "EXP_AP_TILE_R0037_C0028_WINDOW_A_20m"],
    "exports_submitted_zero": manifest["exports_submitted"] == 0 and manifest["tasks_created"] == 0,
    "approval_status_awaiting": manifest["approval_record"]["approval_status"] == "AWAITING_APPROVAL",
}
audit = {
    "audit_version": "2.0.0-phase1e-serialization",
    "manifest_id": manifest["manifest_id"],
    "manifest_sha256_before": PRE_SHA,
    "manifest_sha256_after": manifest["manifest_sha256"],
    "manifest_raw_file_sha256_after": hashlib.sha256(DEFAULT_PHASE1E_MANIFEST_JSON.read_bytes()).hexdigest(),
    "serialization_policy": manifest["serialization_policy"],
    "ee_composite_chain": "col.map(select+updateMask(SCL[4,5] & QA60 bits 10,11)).median().multiply(0.0001).toFloat().clip(tile_geom)",
    "unmask_called": False,
    "summary": summary,
    "review_required_products": review,
    "invariant_field_diffs": diffs,
    "checks": checks,
    "status": "EXPORT_IMPLEMENTATION_VERIFIED" if all(checks.values()) else "EXPORT_IMPLEMENTATION_NOT_VERIFIED",
}
out = OUT / "phase1e_export_serialization_audit.json"
out.write_text(json.dumps(audit, indent=2, default=str), encoding="utf-8")
(V2 / "phase1e_export_serialization_audit.json").write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
print(json.dumps({"checks": checks, "status": audit["status"], "sha_after": audit["manifest_sha256_after"],
                  "diffs": diffs[:5]}, indent=2, default=str))
