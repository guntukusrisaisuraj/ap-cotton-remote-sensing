# FINAL ACQUISITION RECONCILIATION REPORT (M03)

- **Generated:** `2026-12-08T23:41+05:30`
- **Task-11819 (`task377_post_run_bounded_retry.py`) Status:** **`RUNNING`** (`Last progress: 1s ago`, `294` log lines, `4` active workers).
- **Global Reconciliation (`task377_global_reconciliation_and_qa.py`) Status:** **`NOT_RUN`** (strictly deferred until `task-11819` exits normally).

## Latest Observed Live SQLite Queue Counts
- `COMPLETE_VALIDATED`: **`3,439`** (up `+127` from `3,312` before retry; all `3,439` meet the `>= 80%` valid-pixel gate)
- `PARTIAL`: **`215`**
- `DOWNLOADING`: **`4`** (exact max-4-worker safeguard)
- `RETRY_PENDING`: **`1,343`**
- `PENDING`: **`1,854`**
- `FAILED`: **`0`** currently in terminal `FAILED` while retry pass is in progress (`1,481` were reset to `RETRY_PENDING` by `task-11819`)

## Storage, CRS & Manifest Safeguards
- **Storage Consumption:** `~63 GB` / `120.0 GB` hard ceiling (`~57 GB` headroom; `15 MB` per-job reservation preserved).
- **CRS & Raster Integrity:** Validated canary `AP_GRID_10K_CELL_0966_W4_6band_uint16_EPSG6933_10m.tif` verified `EPSG:6933`, `6` bands, `uint16`, `nodata=65535`, `100.0%` valid pixels. Full-corpus checksum & manifest-to-file reconciliation is **PENDING (`NOT_RUN`)** until `task-11819` exits.

## MISSING_EVIDENCE
- Final post-retry `task377_global_reconciliation_and_qa.py` output is not yet available because `task-11819` is still actively running and must not be interrupted.
