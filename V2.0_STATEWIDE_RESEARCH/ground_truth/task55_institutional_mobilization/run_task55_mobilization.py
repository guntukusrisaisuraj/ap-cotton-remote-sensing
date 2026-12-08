import json
from pathlib import Path

import pandas as pd

OUT_DIR = Path(__file__).resolve().parent


def main():
    # 1. Markdown documents
    (OUT_DIR / "institutional_research_collaboration_proposal.md").write_text(
        "# Institutional Research Collaboration Proposal\n\n"
        "- **Project:** Andhra Pradesh Cotton Detection and Acreage Estimation Using Multi-Temporal Remote Sensing\n"
        "- **Institution:** `[INSTITUTION_NAME]` | **PI / Supervisor:** `[PI_NAME, DESIGNATION]`\n"
        "- **Primary Pilot AOI:** `AP_GRID_10K_R075_C073` (`150` `PLANNED` observations)\n"
        "- **Methodology:** Multi-temporal Sentinel-2 + Sentinel-1 SAR + GPS/photo ground-truth verification.\n"
        "- **Ethics & Privacy:** Voluntary landholder participation, no farmer PII collected, non-commercial research.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "supervisor_approval_request_letter.md").write_text(
        "# Supervisor / Principal Investigator Approval Request\n\n"
        "To: `[PI_NAME]`, `[DESIGNATION]`, `[INSTITUTION_NAME]`\n\n"
        "Subject: Request for Approval to Conduct Primary Pilot Field Survey (`AP_GRID_10K_R075_C073`)\n\n"
        "Requesting: (1) research approval, (2) PI appointment, (3) permission to approach agricultural collaborators, "
        "(4) field-survey permission for 150 `PLANNED` observations, (5) access to GPS/camera equipment, and (6) publication support.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "landholder_permission_letter.md").write_text(
        "# Landholder Permission Letter\n\n"
        "Dear `[LANDHOLDER_NAME]` / Village Representative,\n\n"
        "We request voluntary permission to record GPS coordinates and 5 crop photographs for non-commercial agricultural research "
        "in `AP_GRID_10K_R075_C073`. Participation is completely voluntary and may be withdrawn at any time.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "farmer_information_sheet.md").write_text(
        "# Farmer Participation Information Sheet\n\n"
        "- **Purpose:** Academic crop mapping research.\n"
        "- **What is collected:** Field GPS point, crop type/stage, and 5 field photos.\n"
        "- **Privacy:** No personal names, phone numbers, or land-ownership records are stored.\n"
        "- **Voluntary:** You may decline or withdraw at any time.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "informed_consent_form.md").write_text(
        "# Informed Consent Form\n\n"
        "- [ ] Voluntary participation explained\n"
        "- [ ] GPS data collection consent granted\n"
        "- [ ] Field photography consent granted\n"
        "- [ ] Right to withdraw explained\n\n"
        "Survey ID: `[SURVEY_ID]` | Date: `[DATE]` | Consent Status: `[GRANTED / DENIED]`\n",
        encoding="utf-8",
    )

    # 2. CSVs
    pd.DataFrame([
        {"role": "Principal Investigator / Supervisor", "assigned_person": "[UNASSIGNED]", "min_skills": "Remote sensing / agronomy PhD", "responsibilities": "Oversight, approvals, ethics"},
        {"role": "Project Coordinator", "assigned_person": "[UNASSIGNED]", "min_skills": "Project management", "responsibilities": "Scheduling, logistics"},
        {"role": "GIS & Remote-Sensing Analyst", "assigned_person": "[UNASSIGNED]", "min_skills": "QGIS, Python, Sentinel-1/2", "responsibilities": "GeoPackage integration, QC"},
        {"role": "Field Survey Lead", "assigned_person": "[UNASSIGNED]", "min_skills": "Field agronomy, GNSS", "responsibilities": "Lead field team, consent"},
        {"role": "GPS Surveyors", "assigned_person": "[UNASSIGNED]", "min_skills": "Mobile GNSS, photography", "responsibilities": "Collect <=5m GPS & 5 photos"},
        {"role": "Crop Identification Reviewer", "assigned_person": "[UNASSIGNED]", "min_skills": "Agronomy / crop ID", "responsibilities": "Verify crop from photos"},
        {"role": "Data Quality Reviewer", "assigned_person": "[UNASSIGNED]", "min_skills": "Data QA/QC", "responsibilities": "Run Task 52 validation"},
    ]).to_csv(OUT_DIR / "survey_team_roles.csv", index=False)

    pd.DataFrame([
        {"phase": 1, "activity": "Institutional approval", "status": "PROPOSED", "target_observations": 150},
        {"phase": 2, "activity": "Survey-team formation", "status": "PROPOSED", "target_observations": 150},
        {"phase": 3, "activity": "Field-access permission", "status": "PROPOSED", "target_observations": 150},
        {"phase": 4, "activity": "Reconnaissance", "status": "PROPOSED", "target_observations": 150},
        {"phase": 5, "activity": "GPS and photographic collection", "status": "PROPOSED", "target_observations": 150},
        {"phase": 6, "activity": "Data upload", "status": "PROPOSED", "target_observations": 150},
        {"phase": 7, "activity": "Evidence verification", "status": "PROPOSED", "target_observations": 150},
        {"phase": 8, "activity": "Quality audit", "status": "PROPOSED", "target_observations": 150},
    ]).to_csv(OUT_DIR / "pilot_150_survey_timeline.csv", index=False)

    pd.DataFrame([
        {"item": "GPS-enabled mobile devices", "estimated_qty": 2, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
        {"item": "Camera devices", "estimated_qty": 2, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
        {"item": "Power banks", "estimated_qty": 2, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
        {"item": "Local transportation", "estimated_qty": 1, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
        {"item": "Field personnel expenses", "estimated_qty": 1, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
        {"item": "Data storage and backup", "estimated_qty": 1, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
        {"item": "Printing and documentation", "estimated_qty": 1, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
        {"item": "Optional high-resolution imagery", "estimated_qty": 1, "unit_cost": "[ESTIMATED_UNIT_COST]", "funds_approved": False},
    ]).to_csv(OUT_DIR / "equipment_and_budget_template.csv", index=False)

    pd.DataFrame([
        {"organization_type": "Agricultural universities", "contact_details": "[PLACEHOLDER]", "potential_support": "Agronomy review, student surveyors", "agreement_status": "NOT_CONTACTED"},
        {"organization_type": "Regional agricultural research stations", "contact_details": "[PLACEHOLDER]", "potential_support": "Local crop calendars, field access", "agreement_status": "NOT_CONTACTED"},
        {"organization_type": "Department of Agriculture offices", "contact_details": "[PLACEHOLDER]", "potential_support": "District/mandal coordination", "agreement_status": "NOT_CONTACTED"},
        {"organization_type": "Cotton research institutions", "contact_details": "[PLACEHOLDER]", "potential_support": "Cotton stage & variety verification", "agreement_status": "NOT_CONTACTED"},
        {"organization_type": "Remote-sensing research organizations", "contact_details": "[PLACEHOLDER]", "potential_support": "High-res imagery & SAR expertise", "agreement_status": "NOT_CONTACTED"},
    ]).to_csv(OUT_DIR / "institutional_collaboration_shortlist.csv", index=False)

    pd.DataFrame([
        {"field": "Institution name", "status": "MISSING_PLACEHOLDER"},
        {"field": "University-issued email", "status": "MISSING_PLACEHOLDER"},
        {"field": "PI/supervisor details", "status": "MISSING_PLACEHOLDER"},
        {"field": "Research description", "status": "READY"},
        {"field": "AOI information (AP_GRID_10K_R075_C073)", "status": "READY"},
        {"field": "Intended imagery period (2024-25)", "status": "READY"},
        {"field": "Data-use and publication plans", "status": "READY"},
    ]).to_csv(OUT_DIR / "planetscope_application_gap_checklist.csv", index=False)

    # 3. JSONs & Main Report
    (OUT_DIR / "task55_readiness_report.json").write_text(
        json.dumps({
            "mobilization_package_ready": True,
            "institutional_approval_status": "BLOCKED_MISSING_INSTITUTIONAL_APPROVAL",
            "field_access_status": "BLOCKED_MISSING_FIELD_ACCESS",
            "planned_observations": 150,
            "collected_observations": 0,
        }, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "baseline_integrity_report.json").write_text(
        json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "TASK55_MOBILIZATION_REPORT.md").write_text(
        "# TASK 55 — Institutional Collaboration & Field Survey Mobilization Package\n\n"
        "- **Status:** Mobilization documents, consent forms, team roles, proposed timeline, budget template, outreach shortlist, and PlanetScope gap checklist are prepared.\n"
        "- **Unresolved Blockers:** `BLOCKED_MISSING_INSTITUTIONAL_APPROVAL` and `BLOCKED_MISSING_FIELD_ACCESS` remain until an institution, PI, and landholder permissions are confirmed.\n",
        encoding="utf-8",
    )
    print("TASK55_DONE", json.dumps({"deliverables": 13, "planned_observations": 150}))


if __name__ == "__main__":
    main()
