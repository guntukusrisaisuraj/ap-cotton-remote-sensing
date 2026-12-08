"""Phase 1F pre-export readiness audit (READ-ONLY). Approves nothing, submits nothing."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2))

from database.status_manager import StatusManager  # noqa: E402
from processing.satellite.phase1_master_pipeline import compute_canonical_manifest_sha256  # noqa: E402

OUT = V2 / "geospatial" / "outputs"
man_path = OUT / "phase1e_export_manifest.json"
raw = man_path.read_bytes()
m = json.loads(raw)
canon = compute_canonical_manifest_sha256({k: v for k, v in m.items() if k != "manifest_sha256"})

mgr = StatusManager()
with mgr._connect() as conn:
    mrow = dict(conn.execute("SELECT * FROM phase1e_manifests WHERE manifest_id=?", (m["manifest_id"],)).fetchone())
    prows = {r["export_id"]: dict(r) for r in conn.execute("SELECT * FROM phase1_export_products").fetchall()}
suit = json.loads((OUT / "phase1e_temporal_suitability.json").read_text(encoding="utf-8"))
ser_audit = json.loads((OUT / "phase1e_export_serialization_audit.json").read_text(encoding="utf-8"))
with (OUT / "phase1e_export_inventory.csv").open(encoding="utf-8") as f:
    inv = {r["export_id"]: r for r in csv.DictReader(f)}

products = []
issues = []
for p in m["export_products"]:
    eid = p["export_id"]
    db = prows.get(eid, {})
    cls = p["suitability_classification"]
    nested_partner = next(
        (q for q in m["export_products"] if q["tile_id"] == p["tile_id"]
         and q["temporal_window"] == p["temporal_window"] and q["export_id"] != eid), None)
    if db.get("suitability_classification") not in (None, cls):
        issues.append(f"{eid}: SQLite classification {db.get('suitability_classification')} != manifest {cls}")
    if inv.get(eid, {}).get("suitability_classification") != cls:
        issues.append(f"{eid}: CSV classification mismatch")
    if db.get("ee_task_id"):
        issues.append(f"{eid}: unexpected ee_task_id present")
    ser_ok = (p.get("data_type") == "float32" and p.get("nodata_value") == -9999.0
              and p.get("reflectance_scale_factor") == 0.0001
              and p["destination_configuration"].get("format_options") == {"cloudOptimized": True, "noData": -9999.0})
    if not ser_ok:
        issues.append(f"{eid}: serialization fields missing/incorrect")
    products.append({
        "export_id": eid,
        "tile_id": p["tile_id"],
        "district": p["district"],
        "partial_or_full_tile_status": p["partial_or_full_tile_status"],
        "temporal_window": p["temporal_window"],
        "date_start": p["date_start"],
        "date_end_inclusive": p["date_end_inclusive"],
        "product_resolution": p["product_resolution"],
        "width_px": p["expected_image_dimensions"]["width_px"],
        "height_px": p["expected_image_dimensions"]["height_px"],
        "crs": p["crs"],
        "crs_transform": p["crs_transform"],
        "spectral_bands": p["spectral_bands"],
        "clear_pixel_coverage": p["clear_pixel_coverage"],
        "mean_usable_observations": p["mean_usable_observations"],
        "unique_acquisition_dates": p["acquisition_date_count"],
        "suitability_classification": cls,
        "suitability_reasons": p["suitability_reasons"],
        "export_approval_status": p["export_approval_status"],
        "sqlite_lifecycle_state": db.get("lifecycle_state"),
        "nested_10m_20m_partner": nested_partner["export_id"] if nested_partner else None,
        "serialization_ok": ser_ok,
        "eligible_for_future_user_authorized_export": cls == "READY_FOR_EXPORT_PREPARATION",
        "requires_scientific_review": cls == "REVIEW_REQUIRED",
    })

ready = [x["export_id"] for x in products if x["eligible_for_future_user_authorized_export"]]
review = [x["export_id"] for x in products if x["requires_scientific_review"]]
checks = {
    "manifest_canonical_sha256_recomputed_matches_embedded": canon == m["manifest_sha256"],
    "sqlite_manifest_sha256_matches": mrow.get("manifest_sha256") == canon,
    "suitability_json_sha256_matches": suit.get("manifest_sha256") == canon,
    "serialization_audit_sha256_matches": ser_audit.get("manifest_sha256_after") == canon,
    "serialization_audit_raw_sha256_matches_file": ser_audit.get("manifest_raw_file_sha256_after") == hashlib.sha256(raw).hexdigest(),
    "inventory_csv_has_20_products": len(inv) == 20 and set(inv) == {x["export_id"] for x in products},
    "product_count_20": len(products) == 20,
    "ready_count_18": len(ready) == 18,
    "review_count_2": len(review) == 2,
    "review_products_are_prakasam_window_a": sorted(review) == [
        "EXP_AP_TILE_R0037_C0028_WINDOW_A_10m", "EXP_AP_TILE_R0037_C0028_WINDOW_A_20m"],
    "no_tasks_submitted": m["exports_submitted"] == 0 and not any(r.get("ee_task_id") for r in prows.values()),
    "manifest_approval_awaiting": m["approval_record"]["approval_status"] == "AWAITING_APPROVAL"
                                   and mrow.get("approval_status") == "AWAITING_APPROVAL",
    "all_products_awaiting_approval": all(x["export_approval_status"] == "AWAITING_APPROVAL" for x in products),
    "no_consistency_issues": not issues,
}
out = {
    "audit_version": "2.0.0-phase1f-pre-export-readiness",
    "manifest_id": m["manifest_id"],
    "manifest_canonical_sha256_recomputed": canon,
    "manifest_raw_file_sha256": hashlib.sha256(raw).hexdigest(),
    "sqlite_manifest_sha256": mrow.get("manifest_sha256"),
    "sqlite_manifest_approval_status": mrow.get("approval_status"),
    "eligible_for_future_user_authorized_export": ready,
    "requires_scientific_review": review,
    "products": products,
    "consistency_issues": issues,
    "checks": checks,
    "approval_performed": False,
    "export_tasks_submitted": 0,
    "status": "PHASE_1F_PRE_EXPORT_READY" if all(checks.values()) else "PHASE_1F_PRE_EXPORT_NOT_READY",
    "note": "Pre-export readiness is NOT export approval. Approval requires an explicit user action.",
}
(OUT / "phase1f_pre_export_readiness_audit.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
print(json.dumps({k: out[k] for k in ("manifest_canonical_sha256_recomputed", "manifest_raw_file_sha256",
                                      "checks", "consistency_issues", "status")}, indent=2))
for x in products:
    print("|", " | ".join(str(v) for v in (x["export_id"], x["product_resolution"], x["tile_id"], x["district"],
          x["temporal_window"], f'{x["width_px"]}x{x["height_px"]}', x["crs"], ",".join(x["spectral_bands"]),
          x["clear_pixel_coverage"], x["mean_usable_observations"], x["suitability_classification"])), "|")
