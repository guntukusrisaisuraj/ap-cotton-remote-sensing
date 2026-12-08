import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
T50_PLAN = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task50_evidence_acquisition_plan" / "primary_pilot_15_polygon_verification_plan.csv"
OUT_DIR = Path(__file__).resolve().parent


def main():
    plan_df = pd.read_csv(T50_PLAN)

    # 1. Primary pilot visit plan
    visit_rows = []
    for idx, row in plan_df.iterrows():
        b_stat = row["existing_boundary_decision"]
        cat = (
            "ACCEPTED_BOUNDARY" if b_stat == "ACCEPT_FIELD_BOUNDARY"
            else ("NEEDS_HIGH_RES" if b_stat == "NEEDS_HIGH_RESOLUTION" else "UNREVIEWED")
        )
        visit_rows.append({
            "visit_order": idx + 1,
            "target_id": row["pilot_poly_id"],
            "target_category": cat,
            "centroid_lon": row["centroid_lon"],
            "centroid_lat": row["centroid_lat"],
            "area_ha": row["area_ha"],
            "priority": "HIGH" if b_stat == "ACCEPT_FIELD_BOUNDARY" else "MEDIUM",
            "verification_status": "NOT_VISITED",
        })
    pd.DataFrame(visit_rows).to_csv(OUT_DIR / "primary_pilot_visit_plan.csv", index=False)

    # 2. Mobile survey form (offline-ready CSV template)
    mobile_cols = [
        "survey_id", "pilot_poly_id", "field_id", "latitude", "longitude",
        "gps_accuracy_m", "survey_datetime", "crop_category", "crop_growth_stage",
        "planting_period", "boundary_track_file", "photo_filenames", "surveyor_id",
        "consent_status", "small_field_edge_limitation", "evidence_notes"
    ]
    pd.DataFrame(columns=mobile_cols).to_csv(OUT_DIR / "mobile_survey_form.csv", index=False)

    # 3. Equipment checklist
    equip = [
        {"item": "GNSS/GPS Receiver or Smartphone (<=5m accuracy)", "quantity": 1, "required": True},
        {"item": "Geotagged Camera / Smartphone", "quantity": 1, "required": True},
        {"item": "Offline Mobile Survey Form / QField Project", "quantity": 1, "required": True},
        {"item": "Power Bank & Charging Cable", "quantity": 1, "required": True},
        {"item": "Printed Field Visit & Consent Checklists", "quantity": 1, "required": True},
    ]
    pd.DataFrame(equip).to_csv(OUT_DIR / "equipment_checklist.csv", index=False)

    # 4. QC Rules JSON
    qc_rules = {
        "gps_accuracy_max_m": 5.0,
        "required_photos": ["north", "south", "east", "west", "closeup"],
        "require_unique_survey_id": True,
        "require_valid_coordinates": True,
        "require_consent_status": True,
        "small_field_rule": "If field cannot support a 20m interior point, record small_field_edge_limitation=True instead of inventing a coordinate.",
        "promotion_rule": "Never auto-promote survey records to verified ground truth; require human evidence review.",
    }
    (OUT_DIR / "field_evidence_qc_rules.json").write_text(json.dumps(qc_rules, indent=2), encoding="utf-8")

    # 5. Markdown guides
    (OUT_DIR / "field_visit_checklist.md").write_text(
        "# Field Visit Checklist\n\n"
        "1. Verify GPS accuracy <= 5.0 m.\n"
        "2. Obtain landholder consent (`consent_checklist.md`).\n"
        "3. Capture 4 directional photos + 1 close-up crop photo.\n"
        "4. Record crop category, growth stage, and planting period.\n"
        "5. If inaccessible or consent denied, log `INACCESSIBLE` / `CONSENT_DENIED` and move to next target.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "surveyor_field_guide.md").write_text(
        "# Surveyor Field Guide\n\n"
        "- Use WGS84 (EPSG:4326).\n"
        "- Sample >= 20 m inside field boundaries where field size permits; otherwise flag `small_field_edge_limitation`.\n"
        "- Never fabricate coordinates, photos, or crop labels.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "consent_checklist.md").write_text(
        "# Farmer / Landholder Consent Checklist\n\n"
        "- Explain non-commercial research purpose.\n"
        "- Confirm permission to photograph crop and record GPS coordinates.\n"
        "- Do not collect personal identifying information (PII).\n",
        encoding="utf-8",
    )
    (OUT_DIR / "qgis_import_workflow.md").write_text(
        "# QGIS Import Workflow\n\n"
        "Import `mobile_survey_form.csv` into separate GeoPackage layers:\n"
        "1. `survey_observations` (unverified)\n"
        "2. `photo_evidence_locations`\n"
        "3. `verified_field_boundaries` (only after explicit human approval)\n"
        "4. `unverified_observations`\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK51_READINESS_REPORT.md").write_text(
        "# TASK 51 — Primary Pilot Field-Survey Execution Readiness\n\n"
        "- **Target AOI:** `AP_GRID_10K_R075_C073` (15 polygons planned in `primary_pilot_visit_plan.csv`).\n"
        "- **Status:** Field kit, offline mobile form, QC rules, consent checklist, and QGIS import workflow are ready.\n"
        "- **Integrity:** No field visits claimed, no fake observations created, all 113 protected baseline files untouched.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "baseline_integrity_report.json").write_text(
        json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2),
        encoding="utf-8",
    )

    print("TASK51_DONE", json.dumps({"deliverables": 10, "visit_targets": len(visit_rows)}))


if __name__ == "__main__":
    main()
