# TASK 104 — Sentinel-1 RTC Download Script Audit

- **Script Audit:** `download_sentinel1_rtc.py` defaults to `DRY_RUN`, requires `--execute`, restricts to the `8` Task 102 scenes and `VV/VH`, and checks disk space before downloading.
- **Dry-Run Test:** Passed (`exit code 0`, `approved_scenes: 8`).
- **Storage:** Estimated clipped output `~0.064 GB` (exact remote sizes not queried).
