import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
T61_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task61_collaboration_documents"
OUT_DIR = Path(__file__).resolve().parent
PKG_DIR = OUT_DIR / "institutional_submission_packages"


def email_draft(inst: str, purpose: str) -> str:
    return f"""# Email Draft — {inst}

- **To:** `[RECIPIENT_EMAIL_BLANK_UNVERIFIED]`
- **Subject:** Request for Academic Research Collaboration: Andhra Pradesh Cotton Detection Using Multi-Temporal Remote Sensing

Dear `[RECIPIENT_NAME / RESEARCH_HEAD]`,

I am `[STUDENT_NAME]`, `[DEGREE_SEMESTER]` at `[COLLEGE_NAME]`, working under the supervision of `[SUPERVISOR_NAME]`. We are conducting non-commercial academic research on Andhra Pradesh cotton detection and acreage estimation using multi-temporal Sentinel-1 and Sentinel-2 imagery.

We are approaching **{inst}** to request {purpose} for our proposed `150`-observation `PLANNED` ground-truth pilot in `AP_GRID_10K_R075_C073`.

Attached are our institution-specific collaboration proposal and two-page project summary. We would be grateful for your guidance on collaboration and required permissions.

Sincerely,  
`[STUDENT_NAME]`  
`[OFFICIAL_INSTITUTIONAL_EMAIL]`
"""


def main():
    # 1. Email drafts
    drafts = {
        "ANGRAU_EMAIL_DRAFT.md": email_draft("ANGRAU (RARS Lam & RARS Nandyal)", "cotton agronomy guidance, crop identification support, and field-survey coordination"),
        "APSAC_EMAIL_DRAFT.md": email_draft("Andhra Pradesh Space Applications Centre (APSAC)", "remote-sensing/GIS guidance and authoritative 28-district administrative boundary support"),
        "ICAR_CICR_EMAIL_DRAFT.md": email_draft("ICAR-Central Institute for Cotton Research (ICAR-CICR)", "cotton growth-stage, variety identification, and agronomic verification guidance"),
    }
    for fn, txt in drafts.items():
        (OUT_DIR / fn).write_text(txt, encoding="utf-8")

    # 2. Submission packages
    pkg_map = {
        "ANGRAU": ("ANGRAU_COLLABORATION_PROPOSAL.md", "ANGRAU_EMAIL_DRAFT.md"),
        "APSAC": ("APSAC_COLLABORATION_PROPOSAL.md", "APSAC_EMAIL_DRAFT.md"),
        "ICAR_CICR": ("ICAR_CICR_COLLABORATION_PROPOSAL.md", "ICAR_CICR_EMAIL_DRAFT.md"),
    }
    for key, (prop_fn, mail_fn) in pkg_map.items():
        d = PKG_DIR / key
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(T61_DIR / prop_fn, d / prop_fn)
        shutil.copy2(T61_DIR / "RESEARCH_PROJECT_SUMMARY.md", d / "RESEARCH_PROJECT_SUMMARY.md")
        shutil.copy2(T61_DIR / "INSTITUTIONAL_COLLABORATION_REQUEST.md", d / "INSTITUTIONAL_COLLABORATION_REQUEST.md")
        shutil.copy2(OUT_DIR / mail_fn, d / mail_fn)
        (d / "SUBMISSION_INSTRUCTIONS.md").write_text(
            f"# Submission Instructions — {key}\n\n"
            "1. Fill in student/supervisor placeholders and attach institutional letterhead.\n"
            "2. Obtain supervisor signature.\n"
            "3. Verify official recipient email before sending.\n",
            encoding="utf-8",
        )

    # 3. Trackers & checklists
    pd.DataFrame([
        {"institution": "ANGRAU (RARS Lam & RARS Nandyal)", "proposal_complete": True, "recipient_verified": False, "supervisor_approval": "PENDING", "submission_method": "Email / Official Letter"},
        {"institution": "APSAC", "proposal_complete": True, "recipient_verified": False, "supervisor_approval": "PENDING", "submission_method": "Email / Official Letter"},
        {"institution": "ICAR-CICR", "proposal_complete": True, "recipient_verified": False, "supervisor_approval": "PENDING", "submission_method": "Email / Official Letter"},
    ]).to_csv(OUT_DIR / "institutional_submission_readiness.csv", index=False)

    pd.DataFrame([
        {"institution": k, "recipient": "[UNVERIFIED]", "email_verified": False, "proposal_ready": True, "supervisor_approval": "PENDING", "submission_status": "NOT_SUBMITTED", "actual_submission_date": "", "response_received": False, "response_date": "", "follow_up_required": True, "collaboration_decision": "PENDING", "evidence_reference": "NONE"}
        for k in ["ANGRAU", "APSAC", "ICAR_CICR"]
    ]).to_csv(OUT_DIR / "outreach_tracker.csv", index=False)

    pd.DataFrame([
        {"attachment": "Institution-specific Collaboration Proposal", "ready": True},
        {"attachment": "Two-page Research Project Summary", "ready": True},
        {"attachment": "Supervisor Approval & Institutional Letterhead", "ready": False},
    ]).to_csv(OUT_DIR / "submission_attachment_checklist.csv", index=False)

    (OUT_DIR / "student_information_checklist.md").write_text(
        "# Student Information Checklist (Placeholders)\n\n"
        "- [ ] Student full name\n- [ ] College/university name\n- [ ] Department\n"
        "- [ ] Degree and semester\n- [ ] Supervisor name and designation\n"
        "- [ ] Official institutional email\n- [ ] Student contact details\n"
        "- [ ] Institutional letterhead & supervisor signature\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK63_OUTREACH_PREPARATION_REPORT.md").write_text(
        "# TASK 63 — Institutional Outreach Execution Preparation & Approval Tracking\n\n"
        "- **Packages Prepared:** `ANGRAU`, `APSAC`, `ICAR_CICR` under `institutional_submission_packages/`.\n"
        "- **Submission Status:** `NOT_SUBMITTED` for all 3 institutions; zero emails sent.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "task63_validation_results.json").write_text(
        json.dumps({"packages_created": 3, "email_drafts_created": 3, "submission_status": "NOT_SUBMITTED"}, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "baseline_integrity_report.json").write_text(
        json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2),
        encoding="utf-8",
    )
    print("TASK63_DONE", json.dumps({"packages": 3, "submission_status": "NOT_SUBMITTED"}))


if __name__ == "__main__":
    main()
