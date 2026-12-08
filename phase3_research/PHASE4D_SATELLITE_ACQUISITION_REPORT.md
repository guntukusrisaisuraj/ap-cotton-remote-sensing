# Phase 4D Satellite Acquisition Report

**Status: stopped during public catalogue discovery. No scenes were selected and no satellite data was downloaded.** The required local preflight passed. The single metadata-only STAC POST did not return within the configured request timeout; it was interrupted, and no alternate transport or endpoint retry was attempted.

## Preflight results

- Verified the Phase 4D.1 report and reran the relevant CLI, decoder, transport and Phase 3 suites: **33 tests passed**.
- Read the available `unused/byte_ledger.json`: valid `phase4_byte_ledger_v1`, 2 GiB limit, accepted count 0 and no entries. It is a test ledger, not an acquisition run ledger.
- Confirmed runner limit is at most 12 scenes and byte cap at most 2 GiB.
- Confirmed `run_accepted_response_body_bytes` is the state/CLI snapshot and is reconciled against persistent ledger `accepted_bytes`. No obsolete accounting field remains in the implementation.
- Audited remote access: acquisition range requests use `accounted_range`; Rasterio input helpers require existing local files. Output creation/validation uses local paths.
- Confirmed 221,850,165,248 bytes free on D: before discovery.

## Catalogue discovery

- Catalogue queried: Earth Search STAC API, collection `sentinel-2-l2a`.
- Search area: Andhra Pradesh bounding box `[76.7, 12.6, 84.8, 19.2]`.
- Date window: 2026-06-01 through 2026-11-04; cloud filter requested below 30%; maximum response size requested: 100 items.
- Result: the request did not return a response in the execution environment. **Catalogue matches retrieved: none.** This does not mean the catalogue contains no matching scenes.
- The CDSE Sentinel-2 L2A collection advertises JP2 assets in its collection metadata; JP2 is outside the current decoder’s supported TIFF subset and would be rejected. [CDSE Sentinel-2 L2A collection metadata](https://stac.dataspace.copernicus.eu/v1/collections/sentinel-2-l2a)

## Acquisition and processing results

- Discovered scenes: **0 retrieved**.
- Selected scenes: **0**.
- Downloaded scenes/assets/windows: **0**.
- Successfully processed windows: **0**.
- Accepted response-body bytes for satellite data: **0**. No imagery ranges were requested; the test ledger remains at zero.
- Valid pixels, cloud/shadow and NoData statistics: **not applicable**.
- Geographic coverage and same-footprint temporal coverage: **not assessed**.
- Spectral indices, temporal stacks and dashboard integration: **not attempted**.

No models, candidate IDs, databases, historical rasters, production dashboards, or existing acquisition outputs were modified. No AP model was trained. No external communications or submissions were made. The 12-scene and 2 GiB authorization limits were not approached.

## Remaining blocker

Catalogue access from the execution environment did not complete. The next acquisition attempt requires a working public STAC metadata connection. Once available, scene and asset compatibility must be verified before any window reads; unsupported JP2 or other TIFF-incompatible assets must be skipped. No acquisition was started in this phase.
