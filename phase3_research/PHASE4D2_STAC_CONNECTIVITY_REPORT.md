# Phase 4D.2 STAC Connectivity Diagnosis

**Status: unresolved; Phase 4D remains blocked.** No endpoint retry or second connectivity test was made. No code or configuration change was justified by the available evidence.

## Reports and prior evidence reviewed

Reviewed `PHASE4D1_PREFLIGHT_REPAIR_REPORT.md`, `PHASE4D_SATELLITE_ACQUISITION_REPORT.md`, and `PHASE4C_COG_DECODER_INTEGRATION_REPORT.md`. The Phase 4D report records one public STAC metadata-only POST that produced no response before it was interrupted. It records no stage-level trace or exception. This diagnosis did not repeat that request.

## Exact request used in Phase 4D

- Client: Python `requests.post` from the project's Python 3.12 environment; no `pystac-client` or other STAC client was used.
- Endpoint: `https://earth-search.aws.element84.com/v1/search`.
- Method/body: POST with JSON and `Accept: application/geo+json`, `Content-Type: application/json`.
- Collection: `sentinel-2-l2a`.
- Spatial/time/filter parameters: bbox `[76.7, 12.6, 84.8, 19.2]`; datetime `2026-06-01T00:00:00Z/2026-11-04T23:59:59Z`; `eo:cloud_cover < 30`; sort ascending by cloud cover; limit 100.
- Timeout: `timeout=(10, 30)` seconds (connect, read). The request call did not set `allow_redirects`; Requests' default redirect behavior therefore applied.
- Retries: the project Requests session's HTTPS adapter reports `Retry(total=0, connect=None, read=False, redirect=None, status=None)`. No application retry loop was used.

## Local DNS/TLS/proxy/configuration inspection

- `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`, `SSL_CERT_FILE` and `SSL_CERT_DIR` were unset.
- Requests reports `trust_env=True`, but its environment proxy map for the endpoint was empty.
- Requests version was 2.34.2; its default CA bundle is the environment's `certifi` bundle. No custom CA override was present.
- The prior invocation remained without output beyond the configured timeout interval and was interrupted. It printed only after `requests.post` returned, so there is no recorded status, exception, response header, or phase trace.
- **DNS resolution, TLS negotiation, TCP connection establishment, and response reading cannot be distinguished from the available record.** No catalogue request logs were found in the project. The timeout configuration is finite, but it does not prove which network stage stalled or provide an instrumented end-to-end phase diagnosis.

## Root cause and changes

**Root cause not established.** No reproducible local endpoint, proxy, CA, or request-body defect was found. The implicit redirect setting is noted above but is not evidence that a redirect occurred or caused the delay. No production code, endpoint settings, tests, or acquisition limits were changed. The only file created for this diagnosis is this report.

## Offline verification and data protection

- Re-ran the Phase 4D.1 CLI, decoder, transport, and Phase 3 suites: **33 tests passed**.
- Revalidated `phase3_research/unused/byte_ledger.json`: schema `phase4_byte_ledger_v1`, limit 2,147,483,648 bytes, accepted count 0, no entries.
- No imagery request or download occurred; accepted imagery response-body bytes remain 0. No models, databases, candidate IDs, historical outputs, or production dashboards were changed.
- No external communications or submissions were made.

## Resume status

Phase 4D **remains blocked at catalogue connectivity**. Do not select scenes or begin acquisition until a working, diagnosable public STAC metadata connection is available. The authorized limits remain unchanged: at most 12 scenes and 2 GiB accepted response-body bytes.
