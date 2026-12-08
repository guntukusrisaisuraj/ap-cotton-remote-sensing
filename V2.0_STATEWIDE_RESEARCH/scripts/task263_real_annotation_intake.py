"""
Task 263 — Real Human Annotation Intake, Independent Ground-Truth Verification & First Dataset Admission Audit.
Stops cleanly with BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS when no real signed human-review JSON export is supplied.
"""
import json
import hashlib
import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
R = ROOT / "V2.0_STATEWIDE_RESEARCH" / "results"
OUT = R / "task263_real_annotation_intake"
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    # Phase 1: Input Discovery (check for any user-supplied signed human review JSON export)
    candidate_dirs = [
        ROOT,
        R / "task262_human_review_execution",
        R / "task246_human_verification_preparation",
        R / "task237_ai_assisted_review_automation" / "production_annotations",
    ]
    ignore_names = {
        "TASK262_DATA_INTEGRITY_REPORT.json",
        "HUMAN_REVIEW_QUEUE.json",
        "HUMAN_REVIEW_ANNOTATION_SCHEMA.json",
        "package.json",
        "package-lock.json",
        "PRODUCTION_CONFIRMED_ANNOTATIONS.json",
    }
    found_exports = []
    for d in candidate_dirs:
        if d.exists():
            for p in d.glob("*.json"):
                if p.name not in ignore_names and ("review" in p.name.lower() or "annot" in p.name.lower() or "signed" in p.name.lower() or "pilot" in p.name.lower()):
                    found_exports.append(p)

    assert len(found_exports) == 0, f"Unexpected export found: {found_exports}"

    # Verify Protected Baseline 113/113
    matched = total = 0
    for line in (ROOT / "deployment/protected_hashes_baseline.tsv").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        h, _, p = line.split("\t")[:3]
        total += 1
        if Path(p.strip()).exists() and sha256_file(Path(p.strip())).lower() == h.strip().lower():
            matched += 1
    assert matched == 113 and total == 113

    # 1. TASK263_SIGNED_EXPORT_INTEGRITY_REPORT.json
    (OUT / "TASK263_SIGNED_EXPORT_INTEGRITY_REPORT.json").write_text(json.dumps({
        "task": "TASK263_REAL_ANNOTATION_INTAKE",
        "timestamp_utc": NOW,
        "signed_export_found": False,
        "export_path": None,
        "export_filename": None,
        "export_size_bytes": 0,
        "export_sha256": None,
        "status": "BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS",
    }, indent=2), encoding="utf-8")

    # 2. TASK263_ANNOTATION_VALIDATION.csv (empty schema — zero synthetic fixtures substituted)
    pd.DataFrame([], columns=[
        "candidate_id", "in_pilot_10", "reviewer_id", "review_timestamp", "decision",
        "geometry_valid", "crs_valid", "in_ap_bounds", "duplicate_flag",
        "evidence_present", "rationale_present", "schema_valid", "validation_result", "rejection_reason"
    ]).to_csv(OUT / "TASK263_ANNOTATION_VALIDATION.csv", index=False)

    # 3. TASK263_SPATIAL_GEOMETRY_QC.csv (empty schema — 0 accepted polygons)
    pd.DataFrame([], columns=[
        "candidate_id", "geometry_valid", "area_ha", "perimeter_m",
        "self_intersection_free", "overlap_free", "evidence_supported", "human_geometry_preserved", "qc_status"
    ]).to_csv(OUT / "TASK263_SPATIAL_GEOMETRY_QC.csv", index=False)

    # 4. TASK263_DATASET_ADMISSION_AUDIT.csv
    pd.DataFrame([{
        "audit_timestamp_utc": NOW,
        "candidates_reviewed": 0,
        "valid_annotations": 0,
        "verified_field_boundaries": 0,
        "verified_non_field_decisions": 0,
        "ambiguous_decisions": 0,
        "insufficient_evidence_decisions": 0,
        "rejected_annotations": 0,
        "duplicate_records": 0,
        "unsupported_crop_claims": 0,
        "training_eligible_polygons": 0,
        "baseline_state": "ZERO_POLYGON_BASELINE_PRESERVED",
        "admission_decision": "BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS",
    }]).to_csv(OUT / "TASK263_DATASET_ADMISSION_AUDIT.csv", index=False)

    # 5. TASK263_MASTER_TRACKER_UPDATE.csv
    t262_tracker = pd.read_csv(R / "task262_human_review_execution/TASK262_MASTER_TRACKER_UPDATE.csv")
    t262_tracker["task263_status"] = "BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS"
    t262_tracker.to_csv(OUT / "TASK263_MASTER_TRACKER_UPDATE.csv", index=False)

    # 6. TASK263_GROUND_TRUTH_IMPORT_REPORT.md
    (OUT / "TASK263_GROUND_TRUTH_IMPORT_REPORT.md").write_text(
        "# Task 263 — Ground-Truth Import Report\n\n"
        "- **Status:** **`BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS`**\n"
        "- **Signed Human-Review JSON Export Supplied:** `None` (`0` files).\n"
        "- **Task 247 Production Builder Executed:** `No` (deferred until real signed export is supplied; zero synthetic fixtures substituted).\n"
        "- **Verified Field Boundaries Admitted:** **`0`** (zero-polygon baseline preserved).\n"
        "- **Training-Eligible Polygons:** **`0`**.\n",
        encoding="utf-8",
    )

    # 7. TASK263_DATA_INTEGRITY_REPORT.json
    integrity = {
        "task": "TASK263_REAL_ANNOTATION_INTAKE",
        "timestamp_utc": NOW,
        "final_decision": "BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS",
        "signed_export_supplied": False,
        "genuine_human_annotations_accepted": 0,
        "verified_field_boundaries_admitted": 0,
        "training_eligible_polygons": 0,
        "protected_baseline_sha256": f"{matched}/{total}",
        "tasks_241_to_262_preserved": True,
        "synthetic_fixtures_substituted": False,
        "unet_readiness": {
            "architecture_implementation": "COMPLETE (BoundaryAwareUNet 24ch, 3 classes, 256x256)",
            "dataset_availability": "PARTIAL (19/1,872 cubes + 1 pilot local)",
            "human_ground_truth_availability": "BLOCKED (0 verified polygons)",
            "environment_readiness": "BLOCKED_APPROVAL (Python 3.12.14 available; PyTorch CUDA not yet installed)",
            "cuda_gpu_verification": "PENDING_PYTORCH_APPROVAL (RTX 3050 4GB detected via nvidia-smi)",
            "training_readiness": "BLOCKED (requires >=50 verified polygons + PyTorch CUDA approval)",
        },
    }
    (OUT / "TASK263_DATA_INTEGRITY_REPORT.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")

    # 8. TASK263_FINAL_REPORT.md
    (OUT / "TASK263_FINAL_REPORT.md").write_text(
        "# TASK 263 — Real Human Annotation Intake, Independent Ground-Truth Verification and First Dataset Admission Audit\n\n"
        "**Final Decision:** **`BLOCKED_WAITING_FOR_HUMAN_ANNOTATIONS`**\n\n"
        "## 1. Input Discovery & Admission Summary\n"
        "- **Real Signed Human-Review JSON Export Supplied:** **`None`** (`0` genuine exports found on disk).\n"
        "- **Genuine Human Annotations Accepted:** **`0`**.\n"
        "- **Verified Field Polygons Qualified for Dataset:** **`0`** (zero-polygon baseline preserved; no synthetic fixtures substituted).\n"
        "- **Training-Eligible Polygons:** **`0`**.\n"
        "- **Protected Baseline & Historical Outputs:** **`113 / 113`** SHA-256 intact; Tasks 241–262 preserved unchanged.\n\n"
        "## 2. Phase 6 — U-Net Readiness Breakdown\n"
        "- **Architecture Implementation:** Complete (`BoundaryAwareUNet`, 3 classes, `256×256`).\n"
        "- **Dataset Availability:** `20 / 1,872` statewide cells local (`1.07%`).\n"
        "- **Human Ground-Truth Availability:** `0` verified polygons (`BLOCKED`).\n"
        "- **Environment Readiness:** `Python 3.12.14` available; isolated `.venv_unet_gpu` PyTorch CUDA 12.4 awaits explicit user approval.\n"
        "- **CUDA/GPU Verification:** `RTX 3050 4GB` detected via `nvidia-smi`; PyTorch CUDA verification pending approval.\n"
        "- **Training Readiness:** `BLOCKED`.\n\n"
        "## 3. Exact Action Required to Resume Task 263\n"
        "Provide the path to your signed human-review JSON export from `http://127.0.0.1:5173/` (`STATEWIDE_380`) to execute Phases 2–5.\n",
        encoding="utf-8",
    )
    print("TASK263_DONE:", json.dumps(integrity))


if __name__ == "__main__":
    main()
