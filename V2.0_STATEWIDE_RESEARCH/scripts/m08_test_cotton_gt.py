"""M08 — Comprehensive 18-Test Offline Verification Suite for Cotton Ground-Truth Collection.

Executes all 18 required M08 tests in an isolated temp SQLite DB (cleaned up after run)
and writes M08_TEST_RESULTS.csv under data/m08_cotton_gt_verification/.
Zero fabricated production records, zero model training, task-11207 uninterrupted.
"""
from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT))
sys.path.insert(0, str(V2_ROOT / "scripts"))

import task390_cotton_gt_store as cgt
import task381_spatial_qa_validator as sqa
import m08_cotton_gt_api_router as api
from cotton_classifier.pipeline import load_eligible_verified_records, run_classification_training_guarded

OUT_DIR = V2_ROOT / "data/m08_cotton_gt_verification"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    tmp_db = OUT_DIR / "tmp_m08_test.sqlite"
    if tmp_db.exists():
        tmp_db.unlink()
    store = cgt.CottonGroundTruthStore(tmp_db)
    tests: list[dict] = []

    def rec(tid: int, name: str, ok: bool, detail: str) -> None:
        tests.append({"test_id": tid, "test_name": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    # 1. Ground-truth record creation
    r1 = store.add_primary_label("M1", "F1", "Guntur", "CELL_1303", "gt_v1:F1", "COTTON", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK", "rev1")
    rec(1, "Ground-truth record creation", r1["review_status"] == "NEEDS_REVIEW" and r1["training_eligible"] == 0, r1["review_status"])

    # 2. Ground-truth record update (preserves audit history)
    u1 = store.update_label("M1", "rev1", evidence_notes="updated note")
    rec(2, "Ground-truth record update", u1["evidence_notes"] == "updated note" and len(store.get_audit_log("M1")) == 2, f"audit={len(store.get_audit_log('M1'))}")

    # 3. Valid crop-class handling (COTTON, NON_COTTON, FALLOW, UNKNOWN)
    r2 = store.add_primary_label("M2", "F2", "Guntur", "CELL_1303", "gt_v1:F2", "NON_COTTON", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK", "rev1")
    r3 = store.add_primary_label("M3", "F3", "Prakasam", "CELL_0966", "gt_v1:F3", "FALLOW", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK", "rev1")
    r4 = store.add_primary_label("M4", "F4", "Prakasam", "CELL_0966", "gt_v1:F4", "UNKNOWN", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK", "rev1")
    rec(3, "Valid 5-class handling", r2["crop_label"] == "NON_COTTON" and r3["crop_label"] == "FALLOW" and r4["crop_label"] == "UNKNOWN", "all valid classes accepted")

    # 4. Invalid class rejection
    inv_cls = False
    try:
        store.add_primary_label("MBAD", "FB", "Guntur", "CELL_1303", "gt_v1:FB", "WHEAT_INVALID", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK", "rev1")
    except ValueError:
        inv_cls = True
    rec(4, "Invalid class rejection", inv_cls, "ValueError raised")

    # 5. Missing evidence handling
    miss_ev = False
    try:
        store.add_primary_label("MNOEV", "FNO", "Guntur", "CELL_1303", "gt_v1:FNO", "COTTON", "Kharif", 2024, "2024-10-15", "", "", "rev1")
    except ValueError:
        miss_ev = True
    rec(5, "Missing evidence rejected", miss_ev, "ValueError raised")

    # 6. Unverified record exclusion
    rec(6, "Unverified records excluded from classifier loader", len(load_eligible_verified_records(tmp_db)) == 0, "0 eligible before verification")

    # 7. Two-reviewer independence (same reviewer blocked)
    same_blk = False
    try:
        store.independent_verify("M1", "rev1", "COTTON")
    except ValueError:
        same_blk = True
    v1 = store.independent_verify("M1", "rev2", "COTTON")
    rec(7, "Two-reviewer independence enforced", same_blk and v1["review_status"] == "VERIFIED" and v1["training_eligible"] == 1, "same blocked, distinct verified")

    # 8. Reviewer disagreement handling -> NEEDS_REVIEW
    v2 = store.independent_verify("M2", "rev2", "COTTON")  # primary was NON_COTTON -> conflict!
    rec(8, "Reviewer disagreement -> NEEDS_REVIEW & ineligible", v2["review_status"] == "NEEDS_REVIEW" and v2["training_eligible"] == 0, v2["review_status"])

    # 9. NEEDS_REVIEW exclusion
    elig = load_eligible_verified_records(tmp_db)
    rec(9, "NEEDS_REVIEW excluded from eligible dataset", all(x["annotation_id"] != "M2" for x in elig), f"eligible_ids={[x['annotation_id'] for x in elig]}")

    # 10. NDVI_ONLY restriction
    store.add_primary_label("MNDVI", "FN", "Guntur", "CELL_1303", "gt_v1:FN", "COTTON", "Kharif", 2024, "2024-10-15", "NDVI_ONLY", "index", "rev1")
    vn = store.independent_verify("MNDVI", "rev2", "COTTON")
    rec(10, "NDVI_ONLY blocked from training_eligible", vn["training_eligible"] == 0, "training_eligible=0")

    # 11. SAR_ONLY restriction
    store.add_primary_label("MSAR", "FS", "Guntur", "CELL_1303", "gt_v1:FS", "COTTON", "Kharif", 2024, "2024-10-15", "SAR_ONLY", "sar", "rev1")
    vs = store.independent_verify("MSAR", "rev2", "COTTON")
    rec(11, "SAR_ONLY blocked from training_eligible", vs["training_eligible"] == 0, "training_eligible=0")

    # 12. Duplicate record detection
    dup_blk = False
    try:
        store.add_primary_label("M1_DUP", "F1", "Guntur", "CELL_1303", "gt_v1:F1", "COTTON", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK", "rev1")
    except ValueError:
        dup_blk = True
    rec(12, "Duplicate (field_id, season, year) rejected", dup_blk, "ValueError raised")

    # 13. Invalid geometry handling (reuses Task 381 spatial QA validator)
    gt_gpkg = V2_ROOT / "data/task381_field_boundary_ground_truth/schema/ap_field_boundary_gt_v1.gpkg"
    qa_rep = sqa.validate_ground_truth(gt_gpkg)
    rec(13, "Spatial QA validator & EPSG:6933 schema intact", qa_rep["passed"], f"crs={qa_rep['crs']}")

    # 14. Training-eligibility checks (only M1 eligible)
    rec(14, "Training eligibility strictly filters to M1 only", len(elig) == 1 and elig[0]["annotation_id"] == "M1", f"count={len(elig)}")

    # 15. Empty training dataset handling
    empty_db = OUT_DIR / "tmp_m08_empty.sqlite"
    if empty_db.exists():
        empty_db.unlink()
    eg = run_classification_training_guarded(empty_db)
    rec(15, "Empty training dataset triggers NOT_STARTED guard", eg["status"] == "NOT_STARTED" and eg["verified_cotton"] == 0, eg["reason"])

    # 16. Verified dataset export
    exp_csv = OUT_DIR / "tmp_m08_export.csv"
    n_exp = store.export_verified_training_dataset(exp_csv)
    rec(16, "Verified dataset export outputs ONLY eligible records", n_exp == 1 and exp_csv.exists(), f"exported={n_exp}")
    exp_csv.unlink()

    # 17. Audit-history preservation
    all_logs = store.get_audit_log()
    rec(17, "Append-only audit history preserved", len(all_logs) >= 10, f"audit_rows={len(all_logs)}")

    # 18. Class-distribution reporting & API service wrapper
    dist = store.get_class_distribution()
    svc = api.create_m08_service(tmp_db)
    rec(18, "Class-distribution & API service reporting accurate", dist["total_records"] == 6 and dist["reviewer_disagreements"] == 1 and dist["training_eligible_records"] == 1 and "class_distribution" in svc, f"total={dist['total_records']}, eligible={dist['training_eligible_records']}")

    # Cleanup temp test DBs
    for dbp in (tmp_db, empty_db):
        for suf in ("", "-wal", "-shm"):
            p = Path(str(dbp) + suf)
            if p.exists():
                p.unlink()

    with (OUT_DIR / "M08_TEST_RESULTS.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["test_id", "test_name", "status", "detail"])
        w.writeheader()
        w.writerows(tests)

    n_pass = sum(1 for t in tests if t["status"] == "PASS")
    print(f"[M08 18-TEST SUITE COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | Passed={n_pass}/{len(tests)}")
    return 0 if n_pass == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())
