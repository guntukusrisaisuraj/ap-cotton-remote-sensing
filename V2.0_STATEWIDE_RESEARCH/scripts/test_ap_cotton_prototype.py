"""End-to-End Working Prototype Test Suite (Backend Endpoints + Genuine Canary + M08 + Guards)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT))
sys.path.insert(0, str(V2_ROOT / "scripts"))

import ap_cotton_prototype_api as proto


def main() -> int:
    t0 = time.perf_counter()

    # 1. Health & live task-11207 read-only snapshot
    h = proto.get_health()
    assert h["all_software_checks_passed"] is True and h["operating_state"] == "MODEL_NOT_TRAINED"

    # 2. Genuine CELL_0966/W4 imagery loading & 48-feature extraction
    c = proto.get_canary_imagery_features()
    assert c["metadata"]["valid_pct"] == 100.0 and c["metadata"]["crs"] == "EPSG:6933"
    assert -1.0 <= c["w4_spectral_indicators"]["W4_NDVI"] <= 1.0

    # 3. M08 GT record creation & two-reviewer verification via API handlers (temp DB)
    tmp_db = V2_ROOT / "data/m08_cotton_gt_verification/tmp_proto_api.sqlite"
    if tmp_db.exists():
        tmp_db.unlink()
    req_c = proto.CreateGTRecordReq(
        annotation_id="PA1", field_id="PF1", district="Guntur", spatial_block_id="CELL_1303",
        geometry_reference="gt:PF1", crop_label="COTTON", crop_season="Kharif", crop_year=2024,
        observation_date="2024-10-15", reference_source="GPS_FIELD_SURVEY", provenance="KVK", reviewer_id="rev1",
    )
    created = proto.create_gt_record(req_c, db_path=str(tmp_db))
    assert created["review_status"] == "NEEDS_REVIEW" and created["training_eligible"] == 0
    reviewed = proto.review_gt_record(
        proto.VerifyGTRecordReq(annotation_id="PA1", independent_reviewer_id="rev2", confirmed_label="COTTON"),
        db_path=str(tmp_db),
    )
    assert reviewed["review_status"] == "VERIFIED" and reviewed["training_eligible"] == 1
    summ = proto.get_gt_summary(db_path=str(tmp_db))
    assert summ["distribution"]["verified_records"] == 1

    # 4. Classification State A (MODEL_NOT_TRAINED) & Acreage NOT_AVAILABLE guards
    cl = proto.get_classification_status()
    ac = proto.get_acreage_status()
    assert cl["operating_state"] == "MODEL_NOT_TRAINED" and cl["classification_available"] is False
    assert ac["actual_cotton_acreage"] == "NOT_AVAILABLE"

    # Cleanup temp DB
    for suf in ("", "-wal", "-shm"):
        p = Path(str(tmp_db) + suf)
        if p.exists():
            p.unlink()

    print(
        f"[PROTOTYPE E2E TESTS COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | Passed=6/6 | "
        f"State={cl['operating_state']} | CanaryNDVI={c['w4_spectral_indicators']['W4_NDVI']} | Acreage={ac['actual_cotton_acreage']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
