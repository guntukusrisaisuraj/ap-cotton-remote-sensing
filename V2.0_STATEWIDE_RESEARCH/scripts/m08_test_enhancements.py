"""M08 Enhancements Unit Tests (Sections 13-21) — Isolated Temp DB Only."""
from __future__ import annotations

import sys
import time
from pathlib import Path

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT / "scripts"))

import task390_cotton_gt_store as cgt
import m08_cotton_gt_enhancements as enh

OUT_DIR = V2_ROOT / "data/m08_cotton_gt_verification"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    tmp_db = OUT_DIR / "tmp_m08_enh.sqlite"
    if tmp_db.exists():
        tmp_db.unlink()
    store = cgt.CottonGroundTruthStore(tmp_db)

    # 1. Multi-season temporal records for same field (Kharif 2024 COTTON -> Rabi 2025 FALLOW)
    r1 = store.add_primary_label("E1", "F10", "Guntur", "B1", "gt:F10", "COTTON", "Kharif", 2024, "2024-10-15", "GPS_FIELD_SURVEY", "KVK", "rev1")
    store.independent_verify("E1", "rev2", "COTTON")
    r2 = store.add_primary_label("E2", "F10", "Guntur", "B1", "gt:F10", "FALLOW", "Rabi", 2025, "2025-02-10", "GPS_FIELD_SURVEY", "KVK", "rev1")
    store.independent_verify("E2", "rev2", "FALLOW")
    trans = enh.detect_crop_transitions(store.list_records())
    assert trans["multi_season_fields"] == 1

    # 2. Satellite-to-field temporal matching (valid vs invalid offset)
    m_ok = enh.match_satellite_observation(r1, "S2A_G1", "2024-10-20", "L2A", "path.tif", 5.0, 98.0)
    m_bad = enh.match_satellite_observation(r1, "S2A_G2", "2025-02-20", "L2A", "path2.tif", 5.0, 98.0)
    assert m_ok["temporal_match_valid"] is True and m_bad["temporal_match_valid"] is False

    # 3. Dataset sufficiency & M09 export guard -> TRAINING_NOT_READY
    suff = enh.assess_dataset_sufficiency(store, target_districts=["Guntur", "Prakasam", "Kurnool"])
    assert suff["training_ready"] is False and "Prakasam" in suff["underrepresented_districts"]
    exp = enh.export_m09_training_manifests(store, OUT_DIR / "tmp_m09_exp")
    assert exp["status"] == "TRAINING_NOT_READY" and len(exp["exported_files"]) == 0

    # 4. Spatially independent block split (0 block/field overlap across 5 blocks)
    synth_recs = [{"field_id": f"F{i}", "spatial_block_id": f"BLK_{i}", "crop_label": "COTTON"} for i in range(5)]
    sp = enh.split_spatially_independent(synth_recs, seed=42)
    b_tr = {x["spatial_block_id"] for x in sp["train"]}
    b_va = {x["spatial_block_id"] for x in sp["val"]}
    b_te = {x["spatial_block_id"] for x in sp["test"]}
    assert sp["status"] == "SPLIT_READY" and len(b_tr & b_va) == 0 and len(b_tr & b_te) == 0 and len(b_va & b_te) == 0

    for suf in ("", "-wal", "-shm"):
        p = Path(str(tmp_db) + suf)
        if p.exists():
            p.unlink()

    print(f"[M08 ENHANCEMENTS TESTS COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | Passed=4/4 | ExportGuard=TRAINING_NOT_READY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
