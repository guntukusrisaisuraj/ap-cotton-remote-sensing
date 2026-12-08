# Phase 4A Acquisition Helper Repair Report

**Status: NOT READY for the separately authorized capped acquisition.** The window-reading and resume implementation passes its mocked tests, but exact transferred-byte enforcement is not yet possible through the current GDAL `/vsicurl/` transport. It hides response-byte totals and internal retries. The current full-object-size reservation is a conservative planning estimate per unique asset, not a hard cap on all bytes transferred over the network. Do not start the public acquisition until transport-level accounting is implemented and tested.

## Changes

- Replaced the previous whole-asset path with public HTTP range capability probing and GDAL COG window reads. A server returning anything other than HTTP 206, invalid `Content-Range`, or incomplete probe bytes is rejected; there is no full-object fallback.
- Reads a fixed 64×64 source pixel window, requires preselected `col_off` and `row_off`, validates bounds, checks COG layout/tiled overviews, and writes a small georeferenced output with source CRS, transform, resolution, dtype and NoData retained. Output is validated and atomically renamed; SHA-256 is stored in the acquisition manifest.
- Persists `acquisition_manifest.json`, attempt count, source length reservation, per-asset states and failure messages. A complete asset is skipped if its output checksum matches. Missing or checksum-mismatched completion output is retried. Resume requires the same scene manifest, scene limit and cap.
- Records scene and acquisition identifiers, asset, source window, output dimensions, CRS, resolution, NoData and valid-pixel counts, cloud/shadow counts for SCL, checksum, and processing status.
- Removed the misleading `download_bytes=0` claim. Entries state that wire bytes are unmeasured and report only their full source-object reservation.

## Byte-accounting behavior and limitation

The helper currently obtains the total object size from a valid `Content-Range` and reserves that entire size once per unique asset before opening the COG in GDAL. The cumulative reservation is checked against the configured cap and never released on failure. Unknown or malformed total size is rejected. This is conservative relative to a single read of an asset, includes failed assets in the reservation, and avoids relying on `Content-Length` alone.

It does **not** account for actual probe-body bytes, repeated range responses, GDAL internal retries, or transfer traffic on a later retry as observed wire bytes. Thus it does not prove that total bytes received across retries stay below 2 GB. The previous authorized acquisition must remain stopped until the HTTP transport is changed to expose and checkpoint every response chunk and debit the budget before writing/accepting it. Existing acquired assets and partial remote transfers cannot be counted from this helper's state unless a transport checkpoint recorded them.

The run directory supports restart through the persistent manifest. Interrupted assets remain failed with their attempt and error recorded; a later invocation retries them while retaining their prior reservation. Temporary output windows are discarded before a rewrite and only atomically published outputs count as complete. Existing `.tmp` files are not silently treated as successful downloads.

## Test results

Executed with the project interpreter (`fast_training/.venv`, Python 3.12). No real public downloads or network calls were made.

- Acquisition helper tests: **7 passed**. Covered HTTP range headers, unsupported range server, invalid Content-Range, short body, unknown length rejection, cap rejection, interrupted attempt/resume, completed-asset duplicate skip, partial output file handling, corrupt TIFF rejection, and NoData/CRS/transform/dimension preservation.
- Existing Phase 3 tests: **4 passed**. Covered area-estimation reference requirement, available model algorithms, spatial block leakage, and insufficient-data training block.
- A true public COG was not fetched; live COG layout compatibility and actual GDAL HTTP behavior remain unverified by design.

## Remaining limitations

- Exact hard wire-byte ceiling across probes, GDAL requests, retries and resumed execution is unresolved; helper is not ready for capped acquisition.
- Current manifests must provide reproducible source pixel window coordinates; helper does not choose a geographic window from a scene footprint.
- The COG fallback check (tiled plus overviews) is compatibility evidence, not a complete independent structural COG conformance audit.
- `CHUNK_SIZE` and the old acquisition tracker are not part of the implemented GDAL transfer accounting.
- No existing acquisition outputs, models, historical rasters, dashboards, candidate IDs, or review/ground-truth databases were changed. No acquisition was started.

## Files changed

- `phase3_research/phase4_acquisition.py`
- `phase3_research/tests/test_phase4_acquisition.py`

The previously authorized limits remain unchanged: at most 12 selected scenes, at most 2 GB, and public STAC sources only. This repair does not expand that authorization.
