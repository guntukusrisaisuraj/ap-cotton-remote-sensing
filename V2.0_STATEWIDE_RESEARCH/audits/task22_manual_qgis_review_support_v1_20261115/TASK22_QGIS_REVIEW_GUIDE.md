# TASK 22 — QGIS MANUAL REVIEW GUIDE (`AP_GRID_10K_R075_C073`)

1. Open `V2.0_STATEWIDE_RESEARCH/audits/task21_primary_pilot_polygon_verification_v1_20261115/primary_pilot_reference_review.qgs` in QGIS.
2. Load `task22_editable_review.gpkg` (layer `reference_review`) if editing in Task 22.
3. For each of the 15 polygons:
   - Zoom to the polygon using the Attribute Table (`Zoom to Feature`).
   - Toggle `W1_JUN_JUL_RGB`, `W2_AUG_SEP_RGB`, `W3_OCT_NOV_RGB`, and `W4_DEC_JAN_RGB` to inspect boundary visibility across the 2024–2025 season.
   - Record `reviewer_decision` as one of: `ACCEPT`, `REJECT`, `UNCERTAIN`, `NEEDS_HIGH_RESOLUTION`, `NEEDS_FIELD_VERIFICATION`.
   - Fill `confidence`, `review_notes`, `review_date`, and `reviewer_id`.
4. Do NOT classify any polygon as cotton or generate masks during this review.
