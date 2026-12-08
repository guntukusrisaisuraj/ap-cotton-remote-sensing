# Statistics Status Label Audit (`STATISTICS_STATUS_LABEL_AUDIT.md`)

- **Modified:** `web_app/src/components/CottonStatisticsPage.tsx`
- **Verified in Browser (PASS):**
  - KPI headings: `"Data not yet available"` and `"Awaiting independent validation"`.
  - District Acreage table (`28` rows `AP_D01`–`AP_D28`): `0` raw `DATA_UNAVAILABLE` or `NOT_VALIDATED` cells.
  - Scientific Integrity Notice: humanized cleanly.
  - Underlying machine-readable codes preserved in CSV export and data model.
- **Minor Remaining Item:** Agricultural Year `<select>` option for `2026-27` still displays `2026-27 (DATA_UNAVAILABLE)`.
