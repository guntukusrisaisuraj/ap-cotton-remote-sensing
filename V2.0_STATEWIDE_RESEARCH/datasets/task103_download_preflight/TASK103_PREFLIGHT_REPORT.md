# TASK 103 — Sentinel-1 RTC Download Preflight Report

- **Approved Scenes:** `8` (from Task 102 `validated_rtc_candidates.csv`, 2 per window across W1–W4).
- **Exact Asset Sizes:** `UNKNOWN` (not queried over network; estimated clipped COG size ~`0.064 GB` for 16 VV/VH 1000x1000 float32 bands).
- **Download Script:** `download_sentinel1_rtc.py` (dry-run by default; `--execute` required for live download).
- **Baseline Integrity:** All 113 protected baseline files, Task 99, and Task 93 outputs remain untouched.
