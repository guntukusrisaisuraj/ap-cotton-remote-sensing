# Review Persistence & Export (Task 126)

- **Browser Data:** `web_app/public/data/ap_field_candidates.geojson` (2,144 candidates in `EPSG:4326`).
- **Persistence:** Saved in `localStorage` (`ap_field_candidate_reviews_v1`) with timestamps and audit trail; original Task 125 files are never overwritten.
- **Export:** One-click CSV export from the dashboard or `review_export_script.py`.
