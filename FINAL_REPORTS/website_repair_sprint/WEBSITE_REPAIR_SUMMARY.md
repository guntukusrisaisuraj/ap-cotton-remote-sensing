# Website Repair Summary (`WEBSITE_REPAIR_SUMMARY.md`)

- Repaired `web_app/src/components/PrototypeDashboardPage.tsx`:
  - Replaced contradictory badges with `Browser: Online/Offline` and `Backend API: Reachable/Offline`.
  - Added a **Retry Connection** button inside the error banner.
  - Removed hardcoded `task-11207` heading and replaced empty `{}` queue display & blank `—` Canary dashes with clear offline explanations.
  - Humanized UI status labels (`Model not yet trained`, `Acreage estimate unavailable`, `Awaiting independent validation`) while keeping machine-readable codes intact in the API and JSON export.
- Updated `web_app/src/components/CottonStatisticsPage.tsx`:
  - Added `HUMAN_STATUS_LABELS` inside `StatusBadge` (`Data not yet available`, `Awaiting independent validation`, `Acreage estimate unavailable`, `Model not yet trained`), preserving machine-readable codes in `title` and data model.
