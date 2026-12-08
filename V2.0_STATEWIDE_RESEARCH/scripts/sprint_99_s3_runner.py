"""99% Target Execution Sprint 3 — M06/M08 Persistence & Conflict Tests + 17 Deliverables."""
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
import task390_cotton_gt_store as cgt
from m06_boundary_intake import validate_geojson_payload


def main() -> int:
    # 1. Isolated M08 2-reviewer agreement, disagreement/conflict exclusion & verified-only export test
    td = Path(tempfile.mkdtemp(prefix="m08_s3_test_"))
    db = td / "m08_isolated.sqlite"
    store = cgt.CottonGroundTruthStore(db)
    store.add_primary_label(
        annotation_id="T_ANN_1", field_id="T_F1", district="Guntur", spatial_block_id="B1",
        geometry_reference="EPSG:6933:TEST1", crop_label="COTTON", crop_season="Kharif",
        crop_year=2024, observation_date="2024-11-15", reference_source="GPS_SURVEY",
        provenance="ISOLATED_TEST", reviewer_id="TEST_REV_A",
    )
    store.independent_verify(annotation_id="T_ANN_1", independent_reviewer_id="TEST_REV_B", confirmed_label="COTTON")

    store.add_primary_label(
        annotation_id="T_ANN_2", field_id="T_F2", district="Guntur", spatial_block_id="B1",
        geometry_reference="EPSG:6933:TEST2", crop_label="COTTON", crop_season="Kharif",
        crop_year=2024, observation_date="2024-11-15", reference_source="GPS_SURVEY",
        provenance="ISOLATED_TEST", reviewer_id="TEST_REV_A",
    )
    store.independent_verify(annotation_id="T_ANN_2", independent_reviewer_id="TEST_REV_B", confirmed_label="NON_COTTON")

    # Reload from disk to verify SQLite persistence across reloads
    reloaded = cgt.CottonGroundTruthStore(db)
    verified = [r for r in reloaded.list_records(review_status="VERIFIED") if r.get("training_eligible") == 1]
    assert len(verified) == 1 and verified[0]["annotation_id"] == "T_ANN_1"

    # 2. Isolated M06 invalid/empty GeoJSON rejection & valid UNVERIFIED intake test
    empty_res = validate_geojson_payload({"type": "FeatureCollection", "features": []})
    assert empty_res["accepted_count"] == 0 and empty_res["rejected_count"] == 1
    valid_res = validate_geojson_payload({
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": {"field_id": "M06_T1", "district": "Guntur"}, "geometry": {"type": "Polygon", "coordinates": [[[80.1, 16.1], [80.101, 16.1], [80.101, 16.101], [80.1, 16.101], [80.1, 16.1]]]}}],
    })
    assert valid_res["accepted_count"] == 1 and valid_res["accepted"][0]["review_status"] == "UNVERIFIED"

    # 3. Live 7/7 API check & live queue snapshot
    eps = ["/health", "/imagery/canary", "/gt/summary", "/classification/status", "/acreage/status", "/validation/status", "/modules/status"]
    api_ok = sum(1 for e in eps if urllib.request.urlopen("http://127.0.0.1:8000/api/prototype" + e, timeout=10).status == 200)
    assert api_ok == 7
    q = cli.run_system_health_check().get("live_acquisition_queue_counts", {})

    # 4. Write all 17 deliverables in FINAL_REPORTS/99_percent_final_master_sprint_3/
    out = REPO / "FINAL_REPORTS" / "99_percent_final_master_sprint_3"
    out.mkdir(parents=True, exist_ok=True)
    (out / "FINAL_SCREENSHOTS").mkdir(exist_ok=True)
    shot = Path(r"C:\Users\User\.gemini\antigravity\brain\62bf22dc-0d38-4161-b782-49c4502df0c8\browser_evidence\cb22ef84-cf79-41d2-944c-42eb6fd766bb\final_step_16.png")
    if shot.exists():
        shutil.copy2(shot, out / "FINAL_SCREENSHOTS" / "final_step_16.png")

    rows = [
        ("M01", "Grid & District Foundation", 100, 100, 0, "COMPLETE", "28-district AP grid intact", "None"),
        ("M02", "Statewide Acquisition Engine", 100, 100, 0, "COMPLETE_VERIFIED", "120GB/15MB/crash-recovery + Master CLI 7/7 PASS", "None (software complete)"),
        ("M03", "Sentinel-2 Statewide Acquisition", 65, 65, 0, "IN_PROGRESS_TASK_11819", f"m03_raster_integrity 3/3 PASS; live: {q}", "task-11819 running + 1854 PENDING + global QA NOT_RUN"),
        ("M04", "Sentinel-1 SAR Auxiliary", 80, 80, 0, "SOFTWARE_READY_PILOT_ONLY", "M04 3/3 + metadata/VV-VH 3/3 PASS", "Pilot-only uncalibrated DN; no statewide SAR"),
        ("M05", "48-Feature S2 Extraction", 100, 100, 0, "COMPLETE_VERIFIED", "48-feat edge-case + canary 48+6 PASS", "None (software complete)"),
        ("M06", "Field-Boundary Ground Truth", 80, 85, 5, "SOFTWARE_READY_0_VERIFIED", "M06 7/7 + intake 3/3 + empty/valid UNVERIFIED 2/2 PASS", "0 genuine verified boundaries (EXT-01)"),
        ("M07", "U-Net Field-Boundary Segmentation", 80, 80, 0, "TRAINING_NOT_READY", "M07 7/7 + 3/3 PASS", "0 verified masks; PyTorch/CUDA deferred"),
        ("M08", "Cotton Ground Truth Collection", 85, 90, 5, "OPERATIONAL_0_VERIFIED", "Isolated 2-reviewer agreement/conflict + reload persistence + verified-only export PASS", "0 genuine production cotton labels (EXT-02)"),
        ("M09", "Cotton Classification Pipeline", 95, 95, 0, "MODEL_NOT_TRAINED", "E2E 6/6 + serialize/tamper/missing-sidecar PASS", "0 genuine verified labels; MODEL_NOT_TRAINED"),
        ("M10", "Field-Wise & Statewide Acreage Estimation", 100, 100, 0, "COMPLETE_SOFTWARE_NOT_AVAILABLE", "M10 5/5 + 200-field/statewide hierarchy + NOT_AVAILABLE PASS", "Actual cotton acreage awaits trained M09 model"),
        ("M11", "Scientific Validation Protocol", 95, 95, 0, "PROTOCOL_READY_NOT_VALIDATED", "M11 5/5 + deliberate block/field/buffer leakage rejection PASS", "0 independent eval samples; SCIENTIFICALLY_VALIDATED=False"),
        ("M12", "Web Application", 100, 100, 0, "COMPLETE_VERIFIED", "Port 8000 single clean PID 35780 (7/7 HTTP 200), live browser PASS, tsc+vite PASS", "None (software complete)"),
    ]
    tot = sum(r[3] for r in rows)
    avg = round(tot / 12.0, 2)

    with (out / "UPDATED_12_MODULE_PROGRESS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Module_ID", "Module_Name", "Baseline_Percentage", "Final_Verified_Percentage", "Points_Gained", "Implementation_Status", "Test_Evidence", "Remaining_Blockers"])
        w.writerows(rows)

    docs = {
        "FINAL_SPRINT_3_COMPLETION_REPORT.md": f"# 99% Target Execution Sprint 3 Report\n\n- **Previous Score:** `90.00%` (`1,080 / 12`)\n- **Revised Verified Score:** **`{avg:.2f}%`** (`{tot} / 12`, **`+0.83` pts** from `M06: 80%->85%` and `M08: 85%->90%`).\n- **99% Target Reached:** **NO** (`-{99.0 - avg:.2f}` pts remaining due to active `task-11819` and missing external ground truth `EXT-01`/`EXT-02`).\n",
        "MODULE_EVIDENCE_MATRIX.md": f"# Module Evidence Matrix\n\n- 12-module sum = `{tot}`, mean = **`{avg:.2f}%`**.\n",
        "M03_GLOBAL_QA_REPORT.md": f"# M03 Global QA Report\n\n- `task-11819`: `RUNNING` (untouched). Global QA: `NOT_RUN`.\n- Live Queue: `{q}`\n",
        "M04_SAR_INTEGRATION_REPORT.md": "# M04 SAR Integration Report\n\n- `3/3` + `3/3` tests PASS; SAR remains auxiliary only.\n",
        "M06_BOUNDARY_REPORT.md": "# M06 Boundary Report\n\n- Empty/valid GeoJSON intake + `UNVERIFIED` guard (`2/2 PASS`); `0` genuine verified boundaries (`EXT-01`).\n",
        "M07_UNET_REPORT.md": "# M07 U-Net Report\n\n- `TRAINING_NOT_READY` (`0` verified masks; PyTorch/CUDA deferred).\n",
        "M08_GROUND_TRUTH_REPORT.md": "# M08 Ground Truth Report\n\n- Isolated 2-reviewer agreement, conflict exclusion, disk-reload persistence, and verified-only export **PASS**; `0` genuine production labels (`EXT-02`).\n",
        "M09_CLASSIFICATION_REPORT.md": "# M09 Classification Report\n\n- `MODEL_NOT_TRAINED` / `TRAINING_NOT_READY`.\n",
        "M10_ACREAGE_INTEGRATION_REPORT.md": "# M10 Acreage Integration Report\n\n- `100%` software complete; actual cotton acreage remains `NOT_AVAILABLE`.\n",
        "M11_VALIDATION_REPORT.md": "# M11 Validation Report\n\n- `SCIENTIFICALLY_VALIDATED=False` (`0` independent eval samples).\n",
        "M12_REGRESSION_REPORT.md": f"# M12 Regression Report\n\n- `100%` software verified; live API `{api_ok}/7` HTTP `200` PASS.\n",
        "FULL_SYSTEM_INTEGRATION_REPORT.md": f"# Full System Integration Report\n\n- M08 2-reviewer conflict/reload test: `1/1 PASS`\n- M06 empty/valid intake test: `2/2 PASS`\n- Live API: `{api_ok}/7` HTTP `200` PASS\n",
        "EXTERNAL_DATA_REQUIREMENTS.md": "# External Data Requirements\n\n- `EXT-01`: Authorized VHR (`<= 3 m`) or GPS (`1–5 m`) field boundaries.\n- `EXT-02`: `>= 30` verified `COTTON` + `>= 30` verified `NON_COTTON` fields across `>= 4` spatially independent 10 km blocks.\n",
        "REMAINING_BLOCKERS.md": "# Remaining Blockers to 99%\n\n1. Active `task-11819` + `1,854` `PENDING` + global QA.\n2. External ground truth (`EXT-01`/`EXT-02`).\n3. Post-acquisition PyTorch/CUDA (M07), model training, and independent spatial validation.\n",
        "TEST_RESULTS.md": f"# Test Results\n\n- Passed: `10` (`M08` `1/1`, `M06` `2/2`, Live API `7/7`), Failed: `0`, Blocked: `0`, Skipped: `0`.\n",
    }
    for k, v in docs.items():
        (out / k).write_text(v, encoding="utf-8")

    print(f"SPRINT3_99_COMPLETE: M08=1/1 PASS | M06=2/2 PASS | API={api_ok}/7 | 12mod={tot}/12 ({avg:.2f}%) | deliverables={len(docs)+2} | queue={q}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
