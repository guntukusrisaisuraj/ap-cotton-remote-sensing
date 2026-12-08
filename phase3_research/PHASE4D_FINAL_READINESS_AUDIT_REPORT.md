# Final Phase 4D Acquisition Readiness Audit

**Decision: NOT READY to start Phase 4D as an end-to-end Earth Search acquisition.** The metered TIFF window path and its limits pass offline tests, but the live runner is manifest-only, does not issue the corrected STAC query, and the claimed Phase 4K success cannot be verified from a local report or response record. Cloud/shadow percentages are computed from SCL windows, but the runner does not apply an SCL mask to spectral bands.

No network request or acquisition was started during this audit. No production code was changed.

## Phase 4K result and request comparison

The supplied project area contains no Phase 4K report, saved JSON response, request log, or other result record. A local search for Phase 4K and a successful Earth Search response found none. Consequently the claimed successful response, status, collection identifier, and exact request payload cannot be independently verified here.

The Phase 4J corrected candidate is the Phase 4I metadata diagnostic with its optional `sortby` field removed. That candidate posts collection `sentinel-2-l2a`, AP bbox `[76.7, 12.6, 84.8, 19.2]`, date interval `2026-06-01T00:00:00Z/2026-11-04T23:59:59Z`, cloud query `eo:cloud_cover < 30`, and limit 100. Phase 4J explicitly says this is unverified and that the HTTP 400 body from the earlier run was not captured.

**The live acquisition runner does not use this configuration.** `phase4_acquisition.py` contains no Earth Search URL, STAC search call, catalog parser, or function that turns STAC Items into a manifest. Its CLI requires a local `--manifest`; `run()` consumes `manifest['scenes']`, asset URLs and preselected source pixel windows. The standalone `phase4f2_earth_search_metadata_test.py` is not imported or called by the acquisition runner. The runner can process an already prepared manifest, but it cannot currently obtain one from the corrected catalogue request.

| Check | Finding |
|---|---|
| Phase 4K success independently verifiable | **No** — no local result artifact found |
| Corrected request body validated against Earth Search by local live evidence | **No** — Phase 4J marks it unverified |
| Live acquisition runner uses corrected STAC request | **No** — it accepts a local manifest only |
| Explicit venv compatibility | **Pass** — all offline tests ran with `fast_training\\.venv\\Scripts\\python.exe` (Python 3.12.10); Requests 2.34.2 is installed |

## Metered acquisition controls

The offline implementation review and tests confirm these controls for COG window reads:

- `DEFAULT_LIMIT` is 12; `run()` rejects a limit outside 1–12 and slices the input manifest to that limit.
- `DEFAULT_CAP` is 2 GiB; `run()` rejects larger or nonpositive caps. The run ledger is checked against the chosen cap.
- `RangeCache` obtains TIFF headers/IFD/tile bytes only through `accounted_range` and the Phase 4C `TiledTIFF` decoder.
- `accounted_range` requests HTTPS byte ranges with finite timeouts, disables automatic redirects, rejects full-file HTTP 200 responses, validates exact HTTP 206 `Content-Range` and charges each yielded chunk durably before delivering it to the decoder.
- Interrupted valid range chunks, duplicate requests and explicit retries are charged again; the cache checkpoints partial data and verifies hashes on resume. This is accepted HTTP response-body accounting, not network-interface traffic accounting. Headers and TCP/TLS framing are outside the ledger. Rejected status/error bodies are not read into the helper or ledger. The standalone STAC metadata diagnostic is outside the acquisition ledger.
- Local Rasterio helpers require `Path(url).is_file()` before opening. Tests reject HTTPS URLs, `/vsicurl/` and `/vsis3/` for Rasterio reads. Remote raster access in the actual run path uses `TiledTIFF` through `RangeCache`; no remote GDAL/Rasterio open or whole-TIFF download path was found.
- Resume state binds the run to the input manifest hash, scene limit and byte cap. Completed outputs require a matching completion record and hash; pre-existing output without a valid metered completion marker is refused and preserved.

The 12-scene and 2 GiB caps are enforced by the processing runner. The byte ledger counts accepted range response chunks; it does not account for catalog metadata because the runner currently has no catalog request. If catalog discovery is later integrated under an authorization that caps every HTTP response body, that metadata response must be included in the same accounting policy or explicitly scoped by the authorization.

## Raster quality and masking

- The decoder returns a masked array for source NoData and preserves the source NoData value and georeferencing in the local 64×64 output when that metadata is present. Offline tests cover NoData, dimensions, CRS and transform. When a source omits a NoData declaration, the decoder cannot infer which values should be masked.
- The acquisition runner handles SCL by calculating counts for cloud classes 8/9/10 and shadow class 3. It stores these as `cloud_shadow_statistics` only. **It does not apply an SCL-derived cloud/shadow mask to the reflectance-band windows or remove those pixels from subsequent spectral processing.** No cloud-masked index/temporal outputs are generated by this runner.
- No actual Earth Search COG was retrieved or validated in this audit. The Phase 4C decoder remains a restricted subset (tiled, single-sample TIFF/BigTIFF, no compression or Deflate, supported GeoKeys/sample layouts); unsupported COGs fail closed.

## Offline tests, ledger and protected files

Ran the full offline test suite twice from `phase3_research` using the explicit project venv interpreter. The final run reported **40 tests passed** in 2.203 seconds. Coverage includes Phase 4C decoder fixtures, Phase 4B/4D metered range and ledger tests, Phase 4D.1 CLI tests, Phase 3 regressions, and Phase 4I/4J static request checks. The connectivity diagnostic was not executed; test transports are mocked/local.

Validated `phase3_research\\unused\\byte_ledger.json` through `read_ledger`:

- Schema: `phase4_byte_ledger_v1`
- Limit: **2,147,483,648 bytes**
- Accepted bytes: **0**
- Entries: **0**

Captured SHA-256 hashes immediately before and after the final test run for the following protected artifacts; all matched:

- `baseline_model\\agrifieldnet_random_forest.joblib`
- `experimental_sentinel2_detection\\candidate_review_v1\\data\\review_database\\reviews.sqlite`
- `experimental_sentinel2_detection\\ground_truth_v1_20261104\\outputs\\ap_ground_truth_reference.gpkg`
- `experimental_sentinel2_detection\\pilot_outputs\\model\\central_asian_model_probability.tif`
- `experimental_sentinel2_detection\\pilot_outputs\\candidate\\spectral_temporal_score.tif`

The tests use temporary directories for generated rasters, ledgers and run outputs. No models, databases, candidate IDs, historical rasters, or production dashboards were modified. Only this audit report was added.

## Readiness decision and remaining prerequisites

The metered window-download subsystem is **offline-ready for a compatible, already prepared manifest** under the existing limits. The complete Phase 4D acquisition workflow is **not ready to start** because:

1. No Phase 4K evidence is present to verify the claimed successful request or its collection response.
2. Corrected Phase 4J STAC configuration is not connected to the live runner, which only accepts a manifest and preselected windows.
3. Cloud/shadow statistics are recorded, but cloud/shadow masking is not applied to spectral bands.
4. Actual public asset COG/TIFF compatibility remains unverified.

No changes were made to address these integration gaps because they require additional acquisition-path work and are beyond a read-only readiness audit. No network requests, imagery downloads, or scene acquisition occurred.

