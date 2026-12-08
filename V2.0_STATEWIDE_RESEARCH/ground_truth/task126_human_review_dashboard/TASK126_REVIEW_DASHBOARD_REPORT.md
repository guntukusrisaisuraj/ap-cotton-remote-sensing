# TASK 126 — INTERACTIVE AP FIELD CANDIDATE HUMAN REVIEW DASHBOARD

## Final Decision: `PASS_HUMAN_REVIEW_DASHBOARD_READY`

- **Candidates Loaded:** `2,144` (`web_app/public/data/ap_field_candidates.geojson`, `EPSG:4326`).
- **React Page:** `web_app/src/components/FieldCandidateReviewPage.tsx` (`AP Field Review` in Sidebar).
- **Local URL:** Start with `cd web_app && npm run dev` and open `http://127.0.0.1:5173`, then select **AP Field Review** in the sidebar.
- **Safeguards:** Separate Boundary Assessment and Provisional Crop Identity (`UNKNOWN_UNVERIFIED` default), `training_eligible = FALSE` enforced, local persistence + CSV export.
