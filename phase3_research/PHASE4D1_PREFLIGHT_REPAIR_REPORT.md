# Phase 4D.1 Preflight Repair Report

**Preflight status: PASSED. Acquisition runner is ready for the separately authorized Phase 4D workflow. No public catalogue requests or downloads were made in this phase.**

## Defect fixed

The CLI previously referenced the removed `charged_source_bytes` field. It now reports `run_accepted_response_body_bytes`, validates that the persistent `byte_ledger.json` exists and is readable, checks that its accepted entry totals reconcile, and requires the state snapshot to equal the ledger count. Missing, corrupt, malformed, or mismatched accounting fails closed; no accounting field defaults to zero.

The summary reports selected scene count, scenes with completed assets, asset counts, failure count, byte-limit status, cumulative accepted response-body bytes, and configured cap. CLI acquisition failures and incomplete/ceiling-stopped runs return a nonzero exit status with a JSON status record.

## Ledger and field consistency

- Authoritative cumulative count: `byte_ledger.json` → `accepted_bytes`.
- Required acquisition-state snapshot and CLI output: `run_accepted_response_body_bytes`.
- `build_cli_summary` verifies exact equality and validates the sum of ledger entries against `accepted_bytes`.
- `charged_source_bytes`, `observed_response_bytes`, and `download_bytes` are absent from the acquisition implementation.
- The only discovered project ledger is `phase3_research/unused/byte_ledger.json`, an empty test ledger with a zero count. No active acquisition run was resumed.

## Offline preflight and tests

Executed with the project Python 3.12 interpreter: **33 tests passed** across CLI/ledger regressions, COG integration, acquisition transport, and Phase 3 regressions. Python compilation also passed.

Coverage includes:

- Successful CLI summaries with zero and nonzero ledger counts.
- Missing, corrupt, mismatched and internally inconsistent ledger rejection; missing state accounting rejection.
- Zero-byte run; budget-blocked run and nonzero CLI result.
- Interrupted acquisition resumed after restart with persistent accounting.
- Exact byte boundaries, retries, duplicate ranges, malformed ranges and concurrent workers from the prior suites.
- 2 GiB cap validation and rejection above the cap; maximum 12-scene validation and rejection above 12.
- Metered transport integration, local-only Rasterio paths, COG/TIFF compatibility checks, ledger persistence, legacy resume refusal and preservation of existing outputs.

All tests used temporary directories and synthetic or mocked data. No public endpoint was contacted.

## Files changed

- `phase3_research/phase4_acquisition.py`
- `phase3_research/tests/test_phase4d1_cli.py`
- `phase3_research/PHASE4D1_PREFLIGHT_REPAIR_REPORT.md`

No models, historical rasters, candidate IDs, Candidate Review V1, Ground-Truth V1/V2, or production dashboard files were modified.

## Remaining limitations

Actual STAC asset compatibility and endpoint redirect behavior have not been checked because discovery was explicitly out of scope for this repair phase. The decoder will reject unsupported TIFF compression or geospatial layouts. Live discovery/acquisition remains subject to the existing limits of 12 scenes and 2 GiB of accounted HTTP response-body bytes.
