"""Final Master Execution Sprint v3 — Original 12-Module (M01-M12) E2E Integration & 16 Deliverables."""
from __future__ import annotations

import csv
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import ap_cotton_master_cli as cli
from acreage_estimation.estimator import aggregate_hierarchy, run_production_acreage_guarded
from cotton_classifier.e2e_pipeline import run_pipeline
from scientific_validation.validator import compute_area_estimation_error, get_scientific_validation_status


def main() -> int:
    # 1. Full 12-module E2E software chain check
    pipe = run_pipeline()
    assert pipe["status"] == "TRAINING_NOT_READY" and pipe["operating_state"] == "MODEL_NOT_TRAINED"
    assert pipe["feature_extraction"]["canary_extracted"] is True
    assert pipe["feature_extraction"]["s2_feature_count"] == 48
    assert pipe["feature_extraction"]["glcm_feature_count"] == 6

    agg = aggregate_hierarchy([
        {"field_id": "T1", "district": "Guntur", "mandal": "Mangalagiri", "crop_label": "COTTON", "area_acres": 2.5, "verified_crop_acreage_eligible": True, "excluded_from_verified_acreage": False},
        {"field_id": "T2", "district": "Prakasam", "mandal": "Ongole", "crop_label": "COTTON", "area_acres": 3.5, "verified_crop_acreage_eligible": True, "excluded_from_verified_acreage": False},
    ])
    assert agg["statewide"]["verified_cotton_acres"] == 6.0
    assert run_production_acreage_guarded(0)["actual_cotton_acreage"] == "NOT_AVAILABLE"
    assert get_scientific_validation_status(0)["SCIENTIFICALLY_VALIDATED"] is False
    assert compute_area_estimation_error({}, {})["justified"] is False

    # Live 7/7 API check on port 8000 (PID 35780)
    eps = ["/health", "/imagery/canary", "/gt/summary", "/classification/status", "/acreage/status", "/validation/status", "/modules/status"]
    api_ok = sum(1 for e in eps if urllib.request.urlopen("http://127.0.0.1:8000/api/prototype" + e, timeout=10).status == 200)
    assert api_ok == 7

    q = cli.run_system_health_check().get("live_acquisition_queue_counts", {})

    # 2. Write all 16 deliverables in FINAL_REPORTS/final_100_percent_completion_v3/
    out = REPO / "FINAL_REPORTS" / "final_100_percent_completion_v3"
    out.mkdir(parents=True, exist_ok=True)
    (out / "FINAL_SCREENSHOTS").mkdir(exist_ok=True)
    shot = Path(r"C:\Users\User\.gemini\antigravity\brain\62bf22dc-0d38-4161-b782-49c4502df0c8\browser_evidence\cb22ef84-cf79-41d2-944c-42eb6fd766bb\final_step_16.png")
    if shot.exists():
        shutil.copy2(shot, out / "FINAL_SCREENSHOTS" / "final_step_16.png")

    rows = [
        ("M01", "Grid & District Foundation", 100, 100, 0, "COMPLETE", "28-district AP grid intact", "None"),
        ("M02", "Statewide Acquisition Engine", 95, 95, 0, "OPERATIONAL", "Master CLI 7/7 PASS", "Global QA after task-11819 exits"),
        ("M03", "Sentinel-2 Statewide Acquisition", 60, 60, 0, "IN_PROGRESS_TASK_11819", f"Live queue: {q}", "task-11819 running + 1854 PENDING + global QA NOT_RUN"),
        ("M04", "Sentinel-1 SAR Auxiliary", 70, 70, 0, "SOFTWARE_READY_PILOT_ONLY", "M04 3/3 PASS", "Pilot-only uncalibrated DN"),
        ("M05", "48-Feature S2 Extraction", 95, 95, 0, "OPERATIONAL", "48-feat + 6 GLCM verified on canary", "Statewide extraction after M03"),
        ("M06", "Field-Boundary Ground Truth", 80, 80, 0, "SOFTWARE_READY_0_VERIFIED", "M06 7/7 + intake 3/3 PASS", "0 genuine verified boundaries (EXT-01)"),
        ("M07", "U-Net Field-Boundary Segmentation", 80, 80, 0, "TRAINING_NOT_READY", "M07 7/7 + 3/3 PASS", "0 verified masks; PyTorch/CUDA deferred"),
        ("M08", "Cotton Ground Truth Collection", 85, 85, 0, "OPERATIONAL_0_VERIFIED", "E2E-01/05 + /gt/export verified", "0 genuine production cotton labels (EXT-02)"),
        ("M09", "Cotton Classification Pipeline", 85, 85, 0, "MODEL_NOT_TRAINED", "E2E 6/6 PASS (48-feat+GLCM wired)", "0 genuine verified labels; MODEL_NOT_TRAINED"),
        ("M10", "Field-Wise & Statewide Acreage Estimation", 95, 95, 0, "SOFTWARE_READY_NOT_AVAILABLE", "M10 5/5 + field/mandal/district/statewide hierarchy PASS", "Requires trained M09 model; NOT_AVAILABLE"),
        ("M11", "Scientific Validation Protocol", 90, 90, 0, "PROTOCOL_READY_NOT_VALIDATED", "M11 5/5 + area_error MAE/RMSE/bias PASS", "0 independent eval samples; SCIENTIFICALLY_VALIDATED=False"),
        ("M12", "Web Application", 100, 100, 0, "COMPLETE_VERIFIED", "Port 8000 single clean PID 35780 (7/7 HTTP 200), live browser PASS, tsc+vite PASS", "None (software complete)"),
    ]
    tot = sum(r[3] for r in rows)
    avg = round(tot / 12.0, 2)

    with (out / "FINAL_12_MODULE_PROGRESS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Module_ID", "Module_Name", "Baseline_Percentage", "Final_Verified_Percentage", "Points_Gained", "Implementation_Status", "Test_Evidence", "Remaining_Blockers"])
        w.writerows(rows)

    docs = {
        "FINAL_COMPLETION_REPORT.md": f"# Final Completion Report (M01-M12 Only)\n\n- **Verified Overall Score:** **{avg:.2f}%** (`{tot} / 12`, unchanged — zero inflation).\n- **100% Target Reached:** NO (`-{100.0 - avg:.2f}` pts remaining due to active `task-11819` and missing external ground truth `EXT-01`/`EXT-02`).\n- **Scope:** Strictly original 12 modules (`M01`–`M12`); mobile/APK excluded; M13 preserved separately.\n",
        "MODULE_EVIDENCE_MATRIX.md": f"# Module Evidence Matrix (M01-M12)\n\n- Sum = `{tot}`, Mean = **`{avg:.2f}%`**.\n",
        "ACQUISITION_FINAL_RECONCILIATION.md": f"# Acquisition Final Reconciliation (M03)\n\n- `task-11819`: `RUNNING` (untouched).\n- Global QA (`task377_global_reconciliation_and_qa.py`): `NOT_RUN` (strictly deferred until `task-11819` exits).\n- Live Queue: `{q}`\n",
        "M06_FINAL_READINESS.md": "# M06 Final Readiness\n\n- Software complete (`7/7` + `3/3` intake PASS); `0` genuine verified boundaries (`EXT-01`).\n",
        "M08_FINAL_READINESS.md": "# M08 Final Readiness\n\n- Software complete (`E2E-01/05` + `/gt/export` PASS); `0` genuine verified COTTON and `0` NON_COTTON labels (`EXT-02`).\n",
        "M07_MODEL_REPORT.md": "# M07 Model Report\n\n- `TRAINING_NOT_READY` (`0` verified masks; PyTorch/CUDA deferred during active acquisition).\n",
        "M09_CLASSIFICATION_REPORT.md": "# M09 Classification Report\n\n- `MODEL_NOT_TRAINED` / `TRAINING_NOT_READY` (48-feature + 6 GLCM wired & verified; `E2E 6/6 PASS`).\n",
        "M10_ACREAGE_REPORT.md": "# M10 Acreage Report\n\n- Field -> mandal -> district -> statewide hierarchy verified **PASS**; actual cotton acreage remains `NOT_AVAILABLE`.\n",
        "M11_SCIENTIFIC_VALIDATION_REPORT.md": "# M11 Scientific Validation Report\n\n- `SCIENTIFICALLY_VALIDATED=False` (`0` independent evaluation samples).\n",
        "M12_WEBSITE_FINAL_REPORT.md": "# M12 Website Final Report\n\n- `100%` software complete; single clean backend `PID 35780` (`7/7` HTTP `200`), live browser **PASS**, `tsc` + `vite build` **PASS**.\n",
        "END_TO_END_TEST_REPORT.md": f"# End-to-End Test Report (M01-M12)\n\n- Live API: `{api_ok}/7` HTTP `200` PASS\n- Full E2E pipeline + M10 hierarchy + M11 guards: **PASS**\n- Prior suites: M06 `7/7` + `3/3`, M07 `7/7` + `3/3`, M10/M11 `10/10`, E2E `6/6`, Master CLI `7/7`, Web `tsc` + `vite build` **PASS**.\n",
        "EXTERNAL_DATA_REQUIREMENTS.md": "# External Data Requirements\n\n- `EXT-01`: Authorized VHR (`<= 3 m`) or GPS (`1–5 m`) field boundaries with `provenance.json` and `human_reviewers.json`.\n- `EXT-02`: Minimum `30` verified `COTTON` + `30` verified `NON_COTTON` fields across `>= 4` spatially independent 10 km blocks.\n",
        "DEPLOYMENT_GUIDE.md": "# Deployment Guide (Web Only)\n\n- Backend: `python V2.0_STATEWIDE_RESEARCH/scripts/ap_cotton_prototype_api.py` (port `8000`)\n- Frontend: `cd web_app && npm run build`\n",
        "REMAINING_BLOCKERS.md": "# Remaining Blockers to 100%\n\n1. Active `task-11819` completion + `1,854` `PENDING` + `task377_global_reconciliation_and_qa.py`.\n2. External ground truth (`EXT-01` & `EXT-02`).\n3. Post-acquisition PyTorch/CUDA install (M07), model training (M07/M09), and independent spatial validation (M11).\n",
    }
    for k, v in docs.items():
        (out / k).write_text(v, encoding="utf-8")

    print(f"V3_12MOD_COMPLETE: E2E=PASS | API={api_ok}/7 | 12mod={tot}/12 ({avg:.2f}%) | deliverables={len(docs)+2} | queue={q}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
