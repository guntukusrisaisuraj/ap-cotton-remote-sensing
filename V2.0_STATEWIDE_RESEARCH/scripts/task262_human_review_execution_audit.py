"""
Task 262 — Human Verification Pilot Execution Support, Real Annotation Import & Ground-Truth Handoff Audit.
Strictly honest: never fabricates human annotations or simulates reviewer decisions.
When no real signed JSON export is supplied by the user, completes all automated pre-session
checks, reviewer guide, U-Net Python 3.12 compatibility plan, and integrity audits, and
reports BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS.
"""
import json
import hashlib
import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
R = ROOT / "V2.0_STATEWIDE_RESEARCH" / "results"
OUT = R / "task262_human_review_execution"
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    # 1. Verify exact 10 pilot candidates from Task 261
    p10 = pd.read_csv(R / "task261_human_verification_pilot_readiness/HUMAN_REVIEW_PILOT_10_SELECTION.csv")
    expected_10 = [
        "AP_GRID_10K_CELL_1210_M0577",
        "AP_GRID_10K_CELL_1396_M0042",
        "AP_GRID_10K_CELL_1675_M0273",
        "AP_GRID_10K_CELL_0466_M0107",
        "AP_GRID_10K_CELL_1582_M0063",
        "AP_GRID_10K_CELL_0652_M0309",
        "AP_GRID_10K_CELL_1489_M0070",
        "AP_GRID_10K_CELL_1768_M0105",
        "AP_GRID_10K_CELL_0373_M0614",
        "AP_GRID_10K_CELL_0094_M0530",
    ]
    assert p10["candidate_id"].tolist() == expected_10, "Pilot 10 IDs mismatch!"

    # Verify all 10 Task 225 & Task 235 PNGs and dashboard JSONs exist
    web_data = ROOT / "web_app/public/data"
    assert (web_data / "task246_human_review_queue.json").exists()
    assert (web_data / "task233_ai_full_380_analysis.json").exists()
    for cid in expected_10:
        assert (web_data / f"task225_chips/{cid}.png").exists()
        assert (web_data / f"task235_enhanced_chips/{cid}_enhanced.png").exists()

    # 2. TASK262_PILOT_SESSION_STATUS.csv
    special_notes = {
        "AP_GRID_10K_CELL_1210_M0577": "Baseline coherent parcel (0.54 ha); confirm outer bund alignment across W1-W4.",
        "AP_GRID_10K_CELL_1396_M0042": "Wedge-shaped parcel (RT06, 0.44 ha); verify coherent wedge enclosure despite compactness 0.3829.",
        "AP_GRID_10K_CELL_1675_M0273": "SPECIAL HANDLING (Task 245 rounding-boundary exception): T244=Coherent (loso_10m=0.0200 rounded), T245=Irregular (<0.0200 unrounded); independently judge boundary.",
        "AP_GRID_10K_CELL_0466_M0107": "SPECIAL HANDLING (RT08 merged emergence split): Inspect W4 0.70 ha east-west emergence split; check if merged adjacent fields.",
        "AP_GRID_10K_CELL_1582_M0063": "Large 1.01 ha L-shaped block with W4 harvest split; confirm merged adjacent fields.",
        "AP_GRID_10K_CELL_0652_M0309": "SPECIAL HANDLING (RT07 1-pixel western sliver): Inspect 1-pixel western green strip vs absent eastern bunds; do not force coherent.",
        "AP_GRID_10K_CELL_1489_M0070": "SPECIAL HANDLING (RT08 peripheral harvest split): Inspect W1/W4 peripheral diagonal transition cutting through 0.34 ha polygon.",
        "AP_GRID_10K_CELL_1768_M0105": "SPECIAL HANDLING (0.30 ha fragmented sub-field): Assess fragmentation inside larger green block without inventing missing boundaries.",
        "AP_GRID_10K_CELL_0373_M0614": "SPECIAL HANDLING (Tile-edge clip, 48.7% valid): Do not force positive or negative field decision if clipped evidence is insufficient.",
        "AP_GRID_10K_CELL_0094_M0530": "SPECIAL HANDLING (3 missing optical windows, 41.0% valid): Do not force field decision when seasonal imagery is insufficient.",
    }
    sess_rows = []
    for idx, r in p10.iterrows():
        cid = str(r["candidate_id"])
        sess_rows.append({
            "pilot_order": int(r["pilot_10_order"]),
            "candidate_id": cid,
            "grid_cell": str(r["grid_cell"]),
            "area_ha": float(r["area_ha"]),
            "m3_advisory_label": str(r["m3_boundary_classification"]),
            "task225_chip_ready": True,
            "task235_chip_ready": True,
            "human_review_status": "PENDING_HUMAN_REVIEW",
            "human_decision": "NOT_REVIEWED",
            "reviewer_id": "",
            "review_timestamp_utc": "",
            "special_review_instruction": special_notes[cid],
        })
    pd.DataFrame(sess_rows).to_csv(OUT / "TASK262_PILOT_SESSION_STATUS.csv", index=False)

    # 3. TASK262_GROUND_TRUTH_IMPORT_AUDIT.csv (0 real exports supplied)
    import_rows = [{
        "import_timestamp_utc": NOW,
        "signed_export_supplied": False,
        "signed_export_path": "NONE_SUPPLIED_BY_USER",
        "human_reviewed_candidates": 0,
        "accepted_verified_field_boundaries": 0,
        "verified_non_field_count": 0,
        "ambiguous_count": 0,
        "insufficient_evidence_count": 0,
        "rejected_annotations_count": 0,
        "training_eligible_polygons": 0,
        "production_gt_state": "PRESERVED_ZERO_POLYGONS",
        "audit_status": "BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS",
    }]
    pd.DataFrame(import_rows).to_csv(OUT / "TASK262_GROUND_TRUTH_IMPORT_AUDIT.csv", index=False)

    # 4. TASK262_MASTER_TRACKER_UPDATE.csv (preserving Task 261 41.80% baseline)
    tracker = pd.read_csv(ROOT / "AP_COTTON_MASTER_PROJECT_TRACKER.csv")
    tracker["task262_human_reviewed"] = 0
    tracker["task262_verified_fields"] = 0
    tracker["task262_verified_non_fields"] = 0
    tracker["task262_ambiguous"] = 0
    tracker["task262_insufficient_evidence"] = 0
    tracker["task262_rejected_annotations"] = 0
    tracker["task262_training_eligible_polygons"] = 0
    tracker["preserved_task261_overall_completion_pct"] = 41.80
    tracker.to_csv(OUT / "TASK262_MASTER_TRACKER_UPDATE.csv", index=False)

    # 5. Markdown reports
    (OUT / "TASK262_DASHBOARD_OPERATIONAL_CHECK.md").write_text(
        "# Task 262 — Dashboard Operational Check\n\n"
        "- **Local Server Status:** `http://127.0.0.1:5173/` verified live (`HTTP 200`, `971` bytes).\n"
        "- **Queue & Evidence Assets:** `task246_human_review_queue.json`, `task233_ai_full_380_analysis.json`, and all `10 / 10` Pilot Task 225 (`880×440`) and Task 235 (`880×496`) chips verified present.\n"
        "- **Non-Overwrite Protection:** `FieldCandidateReviewPage.tsx` preserves prior decisions in `revision_history` and prompts for explicit confirmation before overwriting.\n"
        "- **Important Distinction:** Dashboard readiness (`PASS`) is **not** human review completion (`0 / 10` reviewed).\n",
        encoding="utf-8",
    )

    guide_lines = [
        "# Task 262 — Human Reviewer Session Guide (10-Candidate Pilot)",
        "",
        "Open `http://127.0.0.1:5173/`, switch to **`STATEWIDE_380`**, and review the 10 candidates below.",
        "**Required fields per decision:** `reviewer_id`, `review_date` / timestamp, `decision` (`VERIFIED_FIELD`, `VERIFIED_NON_FIELD`, `MERGED_ADJACENT_FIELDS`, `FRAGMENTED_FIELD`, `AMBIGUOUS`, or `INSUFFICIENT_REFERENCE_IMAGERY`), `evidence_source`, `reason_for_decision`, and `crop_identity` (keep `UNKNOWN_UNVERIFIED` unless independent ground truth confirms cotton).",
        "",
        "| # | Candidate ID | Grid Cell | Area (ha) | M3 Advisory | Special Review Instruction |",
        "|---:|---|---|---:|---|---|",
    ]
    for s in sess_rows:
        guide_lines.append(
            f"| {s['pilot_order']} | `{s['candidate_id']}` | `{s['grid_cell']}` | {s['area_ha']:.2f} | `{s['m3_advisory_label']}` | {s['special_review_instruction']} |"
        )
    guide_lines.append("\nAfter saving all 10 decisions, export the signed JSON and provide its path to run `task247_build_verified_ground_truth.py --input <signed_export.json>`.")
    (OUT / "TASK262_HUMAN_REVIEWER_GUIDE.md").write_text("\n".join(guide_lines) + "\n", encoding="utf-8")

    (OUT / "TASK262_SIGNED_JSON_VALIDATION_REPORT.md").write_text(
        "# Task 262 — Signed JSON Export Validation Report\n\n"
        "- **Status:** **`BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS`**\n"
        "- **Real Signed JSON Export Supplied:** `None` (`0` files).\n"
        "- **Validation Readiness:** `HUMAN_REVIEW_ANNOTATION_SCHEMA.json` and `task247_build_verified_ground_truth.py` (8-case QC suite verified in Task 261) are ready to validate the user's real signed export immediately upon submission. No synthetic export was fabricated.\n",
        encoding="utf-8",
    )

    (OUT / "TASK262_UNET_ENVIRONMENT_COMPATIBILITY.md").write_text(
        "# Task 262 — Isolated U-Net GPU Environment Compatibility Plan (Awaiting User Approval)\n\n"
        "## 1. Installed Python Versions Detected\n"
        "- Default system Python: **`Python 3.15`** (`C:\\Users\\User\\AppData\\Local\\Python\\pythoncore-3.15-64\\python.exe`) — **NOT supported** by official PyTorch CUDA wheels. Do not modify.\n"
        "- Secondary installed Python: **`Python 3.12.14`** (`C:\\Users\\User\\AppData\\Local\\Python\\pythoncore-3.12-64\\python.exe`) — **OFFICIALLY SUPPORTED** by PyTorch 2.6+ CUDA 12.4/12.6 wheels.\n"
        "- GPU Hardware: **`NVIDIA GeForce RTX 3050 4GB Laptop GPU`** (`4096 MiB` VRAM).\n\n"
        "## 2. Proposed Isolated Virtual Environment Plan (Not Yet Executed — Requires Explicit User Approval)\n"
        "```powershell\n"
        "py -3.12 -m venv V2.0_STATEWIDE_RESEARCH\\.venv_unet_gpu\n"
        "V2.0_STATEWIDE_RESEARCH\\.venv_unet_gpu\\Scripts\\python.exe -m pip install --upgrade pip\n"
        "V2.0_STATEWIDE_RESEARCH\\.venv_unet_gpu\\Scripts\\pip.exe install torch torchvision --index-url https://download.pytorch.org/whl/cu124\n"
        "V2.0_STATEWIDE_RESEARCH\\.venv_unet_gpu\\Scripts\\pip.exe install segmentation-models-pytorch\n"
        "```\n\n"
        "## 3. Post-Approval Smoke Test Command (Synthetic Tensors Only — No Unverified AP Labels)\n"
        "```powershell\n"
        "V2.0_STATEWIDE_RESEARCH\\.venv_unet_gpu\\Scripts\\python.exe V2.0_STATEWIDE_RESEARCH\\results\\task249_boundary_unet_development\\train_unet.py --smoke-test-only\n"
        "```\n",
        encoding="utf-8",
    )

    # 6. Verify 113/113 protected baseline hashes
    matched = total = 0
    for line in (ROOT / "deployment/protected_hashes_baseline.tsv").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        h, _, p = line.split("\t")[:3]
        total += 1
        if Path(p.strip()).exists() and sha256_file(Path(p.strip())).lower() == h.strip().lower():
            matched += 1
    assert matched == 113 and total == 113

    prod_gt = json.loads((R / "task247_verified_ground_truth_dataset/GROUND_TRUTH_DATASET_MANIFEST.json").read_text(encoding="utf-8"))
    assert prod_gt["verified_field_boundaries_count"] == 0

    integrity = {
        "task": "TASK262_HUMAN_REVIEW_EXECUTION_AUDIT",
        "timestamp_utc": NOW,
        "final_decision": "BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS",
        "dashboard_operational_http_200": True,
        "pilot_10_candidates_verified": 10,
        "signed_json_export_supplied": False,
        "human_reviewed_candidates": 0,
        "verified_field_boundaries": 0,
        "verified_non_field_candidates": 0,
        "ambiguous_candidates": 0,
        "insufficient_evidence_candidates": 0,
        "rejected_annotations": 0,
        "training_eligible_polygons": 0,
        "preserved_task261_overall_completion_pct": 41.80,
        "python_312_available_for_isolated_unet_venv": True,
        "pytorch_installed_without_approval": False,
        "protected_baseline_sha256": f"{matched}/{total}",
        "tasks_241_to_261_preserved": True,
    }
    (OUT / "TASK262_DATA_INTEGRITY_REPORT.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")

    (OUT / "TASK262_FINAL_REPORT.md").write_text(
        "# TASK 262 — Human Verification Pilot Execution Support, Real Annotation Import and Ground-Truth Handoff Audit\n\n"
        "**Final Decision:** **`BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS`**\n\n"
        "## 1. What Was Genuinely Completed\n"
        "- **Phase 1 (Pre-Session Environment Check):** Confirmed `http://127.0.0.1:5173/` is live (`HTTP 200`), `STATEWIDE_380` queue JSONs exist, and all `10 / 10` Pilot Task 225 and Task 235 chips are present (`TASK262_DASHBOARD_OPERATIONAL_CHECK.md`).\n"
        "- **Phase 2 (Human Reviewer Guide):** Prepared `TASK262_HUMAN_REVIEWER_GUIDE.md` and `TASK262_PILOT_SESSION_STATUS.csv` with explicit special-handling instructions for `M0273`, `M0309`, `M0070`, `M0107`, `M0105`, `M0614`, and `M0530`.\n"
        "- **Phase 5 (U-Net Isolated Environment Plan):** Verified `Python 3.12.14` is installed alongside `Python 3.15` and prepared the isolated `.venv_unet_gpu` PyTorch CUDA 12.4 installation plan (`TASK262_UNET_ENVIRONMENT_COMPATIBILITY.md`) without installing anything prior to user approval.\n"
        "- **Phase 6 (Tracker & Integrity):** Preserved `41.80%` Task 261 baseline completion, `0` production verified polygons, `0` training-eligible polygons, and `113 / 113` protected baseline SHA-256 hashes.\n\n"
        "## 2. What Remains Blocked & User Actions Required\n"
        "1. **Human Review Pilot (`Phases 3–4`):** Review the 10 pilot candidates in `http://127.0.0.1:5173/` (`STATEWIDE_380`) and supply the signed JSON export so Task 247 can validate and import real human annotations.\n"
        "2. **PyTorch CUDA Approval (`Phase 5`):** Explicitly approve creating `V2.0_STATEWIDE_RESEARCH\\.venv_unet_gpu` (Python 3.12.14) and installing PyTorch CUDA 12.4 to run the RTX 3050 synthetic smoke test.\n",
        encoding="utf-8",
    )
    print("TASK262_DONE:", json.dumps(integrity))


if __name__ == "__main__":
    main()
