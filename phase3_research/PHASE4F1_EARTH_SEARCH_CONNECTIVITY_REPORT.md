# Phase 4F.1 — Authorized Earth Search Connectivity Retest

**Result: one request attempted; connection blocked locally before an HTTP response. Earth Search reachability is undetermined. Phase 4D remains blocked.** No retry or acquisition was performed.

## Request details

- Requests attempted: **exactly 1**.
- Python executable: `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe`.
- Python: **3.12.10**; Requests: **2.34.2**.
- Method and endpoint: `POST https://earth-search.aws.element84.com/v1/search`.
- Request format: the existing Phase 4D STAC Item Search JSON configuration: collection `sentinel-2-l2a`; bbox `[76.7, 12.6, 84.8, 19.2]`; datetime `2026-06-01T00:00:00Z/2026-11-04T23:59:59Z`; `eo:cloud_cover < 30`; ascending cloud-cover sort; limit 100. Headers were `Accept: application/geo+json` and `Content-Type: application/json`.
- Timeout: connect **10 seconds**, read **30 seconds**.
- TLS verification: enabled (`verify=True`). Redirects: disabled. Requests adapter retries: **0**. The `Max retries exceeded` phrase in the underlying urllib3 exception is its standard connection-error wrapper; the configured adapter had `Retry(total=0, connect=None, read=False, redirect=None, status=None)`, and no retry was issued.
- Measured request duration: **0.324 seconds**.

## Result and network-stage diagnostics

The single call raised:

```text
requests.exceptions.ConnectionError: HTTPSConnectionPool(host='earth-search.aws.element84.com', port=443): Max retries exceeded with url: /v1/search (Caused by NewConnectionError("HTTPSConnection(host='earth-search.aws.element84.com', port=443): Failed to establish a new connection: [WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions"))
```

The error indicates the local socket connection could not be established because Windows denied socket access. This is consistent with a local execution/network policy restriction, but the underlying cause was not independently diagnosed. DNS was not instrumented, and the exception does not establish whether name resolution completed. TCP connection establishment failed; TLS negotiation and HTTP request/response were not reached. There is no HTTP status, response content type, response time from the server, or STAC payload.

## STAC and acquisition status

- STAC structure validation: **not possible; no response received**.
- `sentinel-2-l2a` collection validation: **not possible; no response received**.
- Asset links fetched: **none**.
- Scenes selected/acquired: **none**.
- Imagery downloads: **none**.
- Phase 4D may proceed: **No.** Earth Search reachability remains unverified, and the connection was blocked in this execution environment. No alternate endpoint or transport was tried.

## Ledger and protected-file integrity

Validated `phase3_research\unused\byte_ledger.json` with the acquisition helper after the request:

- Schema: `phase4_byte_ledger_v1`
- Limit: **2,147,483,648 bytes (2 GiB)**
- Accepted imagery response-body bytes: **0**
- Ledger entries: **0**

SHA-256 digests were captured immediately before and after the request; all matched for these protected files:

- `baseline_model\agrifieldnet_random_forest.joblib`
- `experimental_sentinel2_detection\candidate_review_v1\data\review_database\reviews.sqlite`
- `experimental_sentinel2_detection\ground_truth_v1_20261104\outputs\ap_ground_truth_reference.gpkg`
- `experimental_sentinel2_detection\pilot_outputs\model\central_asian_model_probability.tif`
- `experimental_sentinel2_detection\pilot_outputs\candidate\spectral_temporal_score.tif`

No acquisition code, transport, limits, models, databases, candidate IDs, historical outputs, or dashboards were modified. Only this report was added. No satellite acquisition or offline test suite was run in this phase.

