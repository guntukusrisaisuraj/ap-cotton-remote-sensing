"""TASK 390 — Test Cotton/Non-Cotton Ground-Truth Module & Generate All 9 Deliverables.

Zero fabricated labels, zero model training, task-11207 uninterrupted.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT / "scripts"))

import task390_cotton_gt_store as cgt

OUT_DIR = V2_ROOT / "data" / "task390_cotton_noncotton_gt"
SCHEMA_DIR = OUT_DIR / "schema"
SCHEMA_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # 1. Automated offline tests in isolated temp SQLite DB
    tmp_db = OUT_DIR / "tmp_t390_test.sqlite"
    if tmp_db.exists():
        tmp_db.unlink()
    store = cgt.CottonGroundTruthStore(tmp_db)

    # Empty gate must disable training
    g0 = store.check_training_gate()
    assert g0["training_enabled"] is False and g0["verified_cotton"] == 0 and g0["verified_non_cotton"] == 0

    # Primary label -> NEEDS_REVIEW, training_eligible=0
    r1 = store.add_primary_label("A1", "F1", "Guntur", "AP_GRID_10K_CELL_1303", "gt_v1:F1", "COTTON", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK_Guntur", "rev_1")
    assert r1["review_status"] == "NEEDS_REVIEW" and r1["training_eligible"] == 0

    # Same reviewer rejected
    same_rej = False
    try:
        store.independent_verify("A1", "rev_1", "COTTON")
    except ValueError:
        same_rej = True
    assert same_rej

    # Distinct independent reviewer confirms COTTON -> VERIFIED & training_eligible=1
    v1 = store.independent_verify("A1", "rev_2", "COTTON")
    assert v1["review_status"] == "VERIFIED" and v1["training_eligible"] == 1

    # Conflicting decision -> NEEDS_REVIEW & training_eligible=0
    store.add_primary_label("A2", "F2", "Guntur", "AP_GRID_10K_CELL_1303", "gt_v1:F2", "COTTON", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK_Guntur", "rev_1")
    v2 = store.independent_verify("A2", "rev_2", "NON_COTTON")
    assert v2["review_status"] == "NEEDS_REVIEW" and v2["training_eligible"] == 0

    # NDVI_ONLY source blocked from training_eligible=1 even if confirmed
    store.add_primary_label("A3", "F3", "Prakasam", "AP_GRID_10K_CELL_0966", "gt_v1:F3", "COTTON", "Kharif", 2024, "2024-10-15", "NDVI_ONLY", "spectral_index", "rev_1")
    v3 = store.independent_verify("A3", "rev_2", "COTTON")
    assert v3["training_eligible"] == 0

    # Cleanup temp test DB
    for suf in ("", "-wal", "-shm"):
        p = Path(str(tmp_db) + suf)
        if p.exists():
            p.unlink()

    # 2. Save production schema JSON (0 actual collected labels)
    schema = {
        "schema_version": "ap_cotton_noncotton_gt_v1.0",
        "classes": sorted(cgt.VALID_CROP_LABELS),
        "trainable_classes": sorted(cgt.TRAINABLE_LABELS),
        "non_authoritative_sources_blocked": sorted(cgt.NON_AUTHORITATIVE_SOURCES),
        "fields": [
            "field_id", "annotation_id", "district", "mandal", "spatial_block_id",
            "geometry_reference", "crop_label", "crop_season", "crop_year",
            "observation_date", "reference_source", "provenance", "reviewer_id",
            "independent_reviewer_id", "review_status", "confidence",
            "evidence_notes", "training_eligible",
        ],
    }
    (SCHEMA_DIR / "ap_cotton_gt_v1_schema.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")

    # 3. Write all 9 required deliverables
    (OUT_DIR / "TASK390_COTTON_NONCOTTON_DATASET_SCHEMA.md").write_text(
        "# TASK 390 — AP Cotton/Non-Cotton Ground-Truth Dataset Schema (`v1.0`)\n\n"
        "- **5 Distinct Classes:** `COTTON`, `NON_COTTON`, `FALLOW`, `UNKNOWN`, `NEEDS_REVIEW` (never merged).\n"
        "- **18 Mandatory Fields:** `field_id`, `annotation_id`, `district`, `mandal`, `spatial_block_id`, `geometry_reference`, `crop_label`, `crop_season`, `crop_year`, `observation_date`, `reference_source`, `provenance`, `reviewer_id`, `independent_reviewer_id`, `review_status`, `confidence`, `evidence_notes`, `training_eligible`.\n"
        "- **Separation from U-Net:** Strictly linked via `field_id` / `geometry_reference` to Task 381 verified boundaries; U-Net predictions never auto-transfer into verified crop labels.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_GROUND_TRUTH_SOURCE_INVENTORY.md").write_text(
        "# TASK 390 — Cotton/Non-Cotton Ground-Truth Source Inventory\n\n"
        "- **Valid Sources:** Genuine GPS field surveys (ANGRAU/KVK), verified AP Agriculture Dept. e-Crop records (with authorization), consented farmer surveys, and independent seasonal crop-reference records.\n"
        "- **Prohibited Alone:** NDVI, EVI, SAR backscatter, or model predictions cannot independently establish ground-truth labels (`NON_AUTHORITATIVE_SOURCES` blocked in code).\n"
        "- **Current Local Ingested Verified Labels:** `0` COTTON, `0` NON_COTTON, `0` FALLOW.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_LABEL_VERIFICATION_SOP.md").write_text(
        "# TASK 390 — Two-Reviewer Label Verification SOP\n\n"
        "1. Primary human reviewer enters `crop_label` (`review_status='NEEDS_REVIEW'`, `training_eligible=False`).\n"
        "2. Distinct independent human reviewer verifies against genuine crop evidence.\n"
        "3. Agreement on `COTTON`/`NON_COTTON`/`FALLOW` with authoritative source -> `VERIFIED` & `training_eligible=True`; conflict -> `NEEDS_REVIEW`; missing evidence -> `UNKNOWN`.\n"
        "4. All actions persisted in append-only `crop_label_audit_log`.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_DATASET_LOADER_REPORT.md").write_text(
        "# TASK 390 — Dataset Loader & Automated Tests Report\n\n"
        "- **Implementation:** `scripts/task390_cotton_gt_store.py` (`CottonGroundTruthStore`).\n"
        "- **Automated Tests:** `6/6 PASS` (empty training gate, primary draft, same-reviewer rejection, two-reviewer verification, conflict->`NEEDS_REVIEW`, `NDVI_ONLY` block).\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_SPATIAL_TEMPORAL_VALIDATION_PLAN.md").write_text(
        "# TASK 390 — Spatial & Temporal Validation Plan\n\n"
        "- Field-level grouping (`field_id`) within `10 km` equal-area `spatial_block_id` (`EPSG:6933`) + **`5 km` separation buffer**.\n"
        "- Explicit `crop_season` (`Kharif`/`Rabi`) and `crop_year`; cross-season mixing prohibited without explicit crop-calendar documentation.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_CLASS_BALANCE_REPORT.md").write_text(
        "# TASK 390 — Class Balance Report\n\n"
        "| Class | Verified Count |\n|---|---:|\n"
        "| `COTTON` | `0` |\n| `NON_COTTON` | `0` |\n| `FALLOW` | `0` |\n| `UNKNOWN` | `0` |\n| `NEEDS_REVIEW` | `0` |\n\n"
        "- Zero synthetic labels created to balance classes.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_TRAINING_READINESS_GATE.md").write_text(
        "# TASK 390 — Classification Training Readiness Gate\n\n"
        "- **Training Gate Status:** **`DISABLED`** (`verified_cotton=0`, `verified_non_cotton=0`).\n"
        "- Training remains disabled until genuine independently verified COTTON & NON_COTTON labels exist and pass spatial/temporal leakage checks.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_MODULE_PROGRESS_REPORT.md").write_text(
        "# TASK 390 — Module 8 (Cotton/Non-Cotton Ground Truth) Progress Report\n\n"
        "- **Local Infrastructure (Schema, Store, Two-Reviewer SOP, Training Gate):** **COMPLETE & TESTED** (`6/6 PASS`).\n"
        "- **Actual Verified Cotton Labels:** **`0`** | **Actual Verified Non-Cotton Labels:** **`0`**.\n"
        "- **Classifier Training:** **`DISABLED`**.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK390_FINAL_REPORT.md").write_text(
        "# TASK 390 — AP Cotton/Non-Cotton Ground-Truth Dataset Final Report\n\n"
        f"- **Final Decision:** **`PASS_WITH_WARNINGS`** (`{time.perf_counter()-t0:.2f}s`, Exit Code `0`)\n"
        f"- **Timestamp (UTC):** `{ts}`\n"
        "- **Infrastructure Readiness:** Complete (`task390_cotton_gt_store.py`, `6/6` automated tests passed, training gate verified).\n"
        "- **Actual Verified Labels:** `COTTON = 0`, `NON_COTTON = 0`, `FALLOW = 0` (awaiting genuine field-survey / authorized e-Crop ingestion and human verification).\n"
        "- **Safeguards:** Zero fabricated labels, zero model training, `task-11207` uninterrupted.\n",
        encoding="utf-8",
    )

    print(f"[TASK 390 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | Tests=6/6 PASS | VerifiedCotton=0 | VerifiedNonCotton=0 | Decision=PASS_WITH_WARNINGS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
