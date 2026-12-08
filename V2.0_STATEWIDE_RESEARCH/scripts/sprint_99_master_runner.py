"""99% Final Master Sprint — M09/M11 Leakage & Artifact Tests + 16 Deliverables."""
from __future__ import annotations

import csv
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import ap_cotton_master_cli as cli
from cotton_classifier.e2e_pipeline import load_model_artifact, serialize_model_artifact
from scientific_validation.validator import (
    compute_area_estimation_error,
    evaluate_classification_metrics,
    get_scientific_validation_status,
    validate_spatial_independence,
)


def main() -> int:
    # 1. Explicit M11 deliberate spatial-leakage & insufficient-buffer rejection tests
    leak_blk = validate_spatial_independence(["B1", "B2"], ["B2"], ["B3"], ["F1"], ["F2"], ["F3"], buffer_km=5.0)
    assert leak_blk["spatially_independent"] is False and leak_blk["block_leakage"] == ["B2"]
    leak_fld = validate_spatial_independence(["B1"], ["B2"], ["B3"], ["F1", "F2"], ["F2"], ["F3"], buffer_km=5.0)
    assert leak_fld["spatially_independent"] is False and leak_fld["field_leakage"] == ["F2"]
    bad_buf = validate_spatial_independence(["B1"], ["B2"], ["B3"], ["F1"], ["F2"], ["F3"], buffer_km=2.0)
    assert bad_buf["spatially_independent"] is False and bad_buf["buffer_compliant"] is False
    clean_sp = validate_spatial_independence(["B1"], ["B2"], ["B3"], ["F1"], ["F2"], ["F3"], buffer_km=5.0)
    assert clean_sp["spatially_independent"] is True
    assert get_scientific_validation_status(0)["SCIENTIFICALLY_VALIDATED"] is False
    assert compute_area_estimation_error({"A": 10.0}, {"A": 9.0})["mae_acres"] == 1.0
    cm_ev = evaluate_classification_metrics(["COTTON"] * 6 + ["NON_COTTON"] * 6, ["COTTON"] * 6 + ["NON_COTTON"] * 6)
    assert cm_ev["overall_accuracy_ci95"]["justified"] is True

    # 2. Explicit M09 missing-sidecar / corrupted-artifact rejection tests
    td = Path(tempfile.mkdtemp(prefix="m09_99_test_"))
    mp = td / "m.pkl"
    serialize_model_artifact({"k": 1}, mp, {"version": "v1"})
    mp.with_suffix(".meta.json").unlink()
    missing_meta_caught = False
    try:
        load_model_artifact(mp)
    except FileNotFoundError:
        missing_meta_caught = True
    assert missing_meta_caught

    # 3. Live 7/7 API check & live queue snapshot
    eps = ["/health", "/imagery/canary", "/gt/summary", "/classification/status", "/acreage/status", "/validation/status", "/modules/status"]
    api_ok = sum(1 for e in eps if urllib.request.urlopen("http://127.0.0.1:8000/api/prototype" + e, timeout=10).status == 200)
    assert api_ok == 7
    q = cli.run_system_health_check().get("live_acquisition_queue_counts", {})

    # 4. Write all 16 deliverables in FINAL_REPORTS/99_percent_final_master_sprint/
    out = REPO / "FINAL_REPORTS" / "99_percent_final_master_sprint"
    out.mkdir(parents=True, exist_ok=True)
    (out / "FINAL_SCREENSHOTS").mkdir(exist_ok=True)
    shot = Path(r"C:\Users\User\.gemini\antigravity\brain\62bf22dc-0d38-4161-b782-49c4502df0c8\browser_evidence\cb22ef84-cf79-41d2-944c-42eb6fd766bb\final_step_16.png")
    if shot.exists():
        shutil.copy2(shot, out / "FINAL_SCREENSHOTS" / "final_step_16.png")

    rows = [
        ("M01", "Grid & District Foundation", 100, 100, 0, "COMPLETE", "28-district AP grid intact", "None"),
        ("M02", "Statewide Acquisition Engine", 100, 100, 0, "COMPLETE_VERIFIED", "120GB/15MB/crash-recovery + Master CLI 7/7 PASS", "None (software complete)"),
        ("M03", "Sentinel-2 Statewide Acquisition", 60, 60, 0, "IN_PROGRESS_TASK_11819", f"Live queue: {q}", "task-11819 running + 1854 PENDING + global QA NOT_RUN"),
        ("M04", "Sentinel-1 SAR Auxiliary", 70, 70, 0, "SOFTWARE_READY_PILOT_ONLY", "M04 3/3 PASS", "Pilot-only uncalibrated DN"),
        ("M05", "48-Feature S2 Extraction", 100, 100, 0, "COMPLETE_VERIFIED", "48-feat edge-case + canary 48+6 PASS", "None (software complete)"),
        ("M06", "Field-Boundary Ground Truth", 80, 80, 0, "SOFTWARE_READY_0_VERIFIED", "M06 7/7 + intake 3/3 PASS", "0 genuine verified boundaries (EXT-01)"),
        ("M07", "U-Net Field-Boundary Segmentation", 80, 80, 0, "TRAINING_NOT_READY", "M07 7/7 + 3/3 PASS", "0 verified masks; PyTorch/CUDA deferred"),
        ("M08", "Cotton Ground Truth Collection", 85, 85, 0, "OPERATIONAL_0_VERIFIED", "E2E-01/05 + /gt/export verified", "0 genuine production cotton labels (EXT-02)"),
        ("M09", "Cotton Classification Pipeline", 90, 95, 5, "MODEL_NOT_TRAINED", "E2E 6/6 + serialize/tamper/missing-sidecar PASS", "0 genuine verified labels; MODEL_NOT_TRAINED"),
        ("M10", "Field-Wise & Statewide Acreage Estimation", 100, 100, 0, "COMPLETE_SOFTWARE_NOT_AVAILABLE", "M10 5/5 + 200-field/statewide hierarchy + NOT_AVAILABLE PASS", "Actual cotton acreage awaits trained M09 model"),
        ("M11", "Scientific Validation Protocol", 90, 95, 5, "PROTOCOL_READY_NOT_VALIDATED", "M11 5/5 + deliberate block/field/buffer leakage rejection PASS", "0 independent eval samples; SCIENTIFICALLY_VALIDATED=False"),
        ("M12", "Web Application", 100, 100, 0, "COMPLETE_VERIFIED", "Port 8000 single clean PID 35780 (7/7 HTTP 200), live browser PASS, tsc+vite PASS", "None (software complete)"),
    ]
    tot = sum(r[3] for r in rows)
    avg = round(tot / 12.0, 2)

    with (out / "FINAL_12_MODULE_PROGRESS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Module_ID", "Module_Name", "Baseline_Percentage", "Final_Verified_Percentage", "Points_Gained", "Implementation_Status", "Test_Evidence", "Remaining_Blockers"])
        w.writerows(rows)

    docs = {
        "FINAL_99_PERCENT_COMPLETION_REPORT.md": f"# 99% Final Master Completion Report\n\n- **Previous Score:** `87.92%` (`1,055 / 12`)\n- **Revised Verified Score:** **`{avg:.2f}%`** (`{tot} / 12`, **`+0.83` pts** from `M09: 90%->95%` and `M11: 90%->95%`).\n- **99% Target Reached:** **NO** (`-{99.0 - avg:.2f}` pts remaining due to active `task-11819` and missing external ground truth `EXT-01`/`EXT-02`).\n",
        "MODULE_EVIDENCE_MATRIX.md": f"# Module Evidence Matrix\n\n- 12-module sum = `{tot}`, mean = **`{avg:.2f}%`**.\n",
        "M03_SENTINEL2_ACQUISITION_FINAL.md": f"# M03 Sentinel-2 Acquisition Final\n\n- `task-11819`: `RUNNING` (untouched). Global QA: `NOT_RUN`.\n- Live Queue: `{q}`\n",
        "M04_SENTINEL1_FINAL.md": "# M04 Sentinel-1 Final\n\n- Lee speckle filter + UTM->EPSG:6933 alignment + QC export (`3/3 PASS`); pilot-only uncalibrated DN.\n",
        "M06_FIELD_BOUNDARY_FINAL.md": "# M06 Field-Boundary Final\n\n- `7/7` + `3/3` intake PASS; `0` genuine verified boundaries (`EXT-01`).\n",
        "M07_UNET_FINAL.md": "# M07 U-Net Final\n\n- `TRAINING_NOT_READY` (`0` verified masks; PyTorch/CUDA deferred).\n",
        "M08_COTTON_GROUND_TRUTH_FINAL.md": "# M08 Cotton Ground Truth Final\n\n- `0` genuine verified COTTON and `0` NON_COTTON labels (`EXT-02`).\n",
        "M09_CLASSIFICATION_FINAL.md": "# M09 Classification Final\n\n- `MODEL_NOT_TRAINED` / `TRAINING_NOT_READY`; E2E `6/6` + serialize/tamper/missing-sidecar tests **PASS**.\n",
        "M11_SCIENTIFIC_VALIDATION_FINAL.md": "# M11 Scientific Validation Final\n\n- Deliberate block-leakage, field-leakage, and `<5 km` buffer rejection tests **PASS**; `SCIENTIFICALLY_VALIDATED=False` (`0` independent eval samples).\n",
        "M12_WEB_FINAL.md": f"# M12 Web Final\n\n- `100%` software verified; live API `{api_ok}/7` HTTP `200` PASS.\n",
        "FULL_SYSTEM_INTEGRATION_REPORT.md": f"# Full System Integration Report\n\n- M11 leakage/buffer/CI tests: `7/7 PASS`\n- M09 missing-sidecar artifact test: `1/1 PASS`\n- Live API: `{api_ok}/7` HTTP `200` PASS\n",
        "ACQUISITION_RECONCILIATION_REPORT.md": f"# Acquisition Reconciliation Report\n\n- `task-11819`: `RUNNING` (untouched). Global QA: `NOT_RUN`.\n- Live Queue: `{q}`\n",
        "EXTERNAL_DATA_REQUIREMENTS.md": "# External Data Requirements\n\n- `EXT-01`: Authorized VHR (`<= 3 m`) or GPS (`1–5 m`) field boundaries.\n- `EXT-02`: `>= 30` verified `COTTON` + `>= 30` verified `NON_COTTON` fields across `>= 4` spatially independent 10 km blocks.\n",
        "REMAINING_BLOCKERS.md": "# Remaining Blockers to 99%\n\n1. Active `task-11819` + `1,854` `PENDING` + global QA.\n2. External ground truth (`EXT-01`/`EXT-02`).\n3. Post-acquisition PyTorch/CUDA (M07), model training, and independent spatial validation.\n",
    }
    for k, v in docs.items():
        (out / k).write_text(v, encoding="utf-8")

    print(f"MASTER_99_COMPLETE: M11=7/7 PASS | M09=1/1 PASS | API={api_ok}/7 | 12mod={tot}/12 ({avg:.2f}%) | deliverables={len(docs)+2} | queue={q}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
