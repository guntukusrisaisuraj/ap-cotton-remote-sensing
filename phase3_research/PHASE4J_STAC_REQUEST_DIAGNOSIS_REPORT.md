# Phase 4J — Earth Search HTTP 400 Request Diagnosis

**Conclusion: exact server-side cause is undetermined.** The standalone Phase 4I diagnostic did not capture the HTTP 400 response body, so there is no server error detail to identify a failing field. No network request was made in Phase 4J.

## Original request body

The Phase 4I script passed this Python object to Requests using the `json=` argument (Requests JSON serialization):

```json
{
  "collections": ["sentinel-2-l2a"],
  "bbox": [76.7, 12.6, 84.8, 19.2],
  "datetime": "2026-06-01T00:00:00Z/2026-11-04T23:59:59Z",
  "query": {
    "eo:cloud_cover": {"lt": 30}
  },
  "sortby": [
    {"field": "eo:cloud_cover", "direction": "asc"}
  ],
  "limit": 100
}
```

Other request details in the script were:

- Endpoint: `https://earth-search.aws.element84.com/v1/search`
- Method: `POST`
- Headers: `Accept: application/geo+json`; `Content-Type: application/json`
- Timeout: connect 10 seconds, read 30 seconds
- TLS verification enabled; automatic retries set to zero; redirects disabled
- No explicit `page` or pagination token was sent. The request asks for the first page with `limit: 100` and does not follow pagination links.

## Local conformance review

Using only the Phase 4E report and source, the request is structurally plausible:

- `sentinel-2-l2a` is the documented Earth Search v1 collection identifier.
- `bbox` contains four numeric coordinates in west/south/east/north order; values are within longitude/latitude ranges and minima are below maxima.
- The datetime is an ISO 8601 interval with UTC `Z` endpoints in increasing order.
- The cloud-cover query uses the documented Query-extension style (`eo:cloud_cover` with `lt: 30`).
- `limit: 100` is within the Earth Search Item Search limit described by the local Phase 4E documentation.
- `application/json` is used for the POST body, and `application/geo+json` is accepted as the response media type.
- Requests receives the body as `json=REQUEST_JSON`, so it performs JSON serialization rather than sending a hand-built form or raw string.

The local documentation reviewed here does not establish the precise sort-field path accepted by the running Earth Search service. The original sort field was `eo:cloud_cover`; a STAC API implementation may require a property path such as `properties.eo:cloud_cover`. This is the strongest specific suspect in the local request, but **it is an inference and is not a confirmed cause**. Other server-side validation could also have produced HTTP 400.

## HTTP 400 response body

The Phase 4I script did **not** capture the response body. Its non-200 branch set only a generic `HTTPStatusError` message and returned; therefore the exact error response is unavailable in the project evidence. No response body was fabricated or inferred.

The diagnostic was updated so a future non-200 response records at most 2,000 characters of the response body and indicates truncation. This change remains metadata-only and does not follow response links.

## Conservative corrected request candidate

The standalone diagnostic now omits the optional sort extension clause while preserving the documented collection, bbox, date interval, cloud filter, and page size. This avoids the only locally identified questionable field path without changing the acquisition system. It is a **diagnostic candidate, not a verified fix**; it must not be described as accepted by Earth Search until the user manually executes a separately authorized connectivity test.

```json
{
  "collections": ["sentinel-2-l2a"],
  "bbox": [76.7, 12.6, 84.8, 19.2],
  "datetime": "2026-06-01T00:00:00Z/2026-11-04T23:59:59Z",
  "query": {
    "eo:cloud_cover": {"lt": 30}
  },
  "limit": 100
}
```

If a later authorized execution still returns 400, its bounded response body should identify the next field to investigate. No request was made to test this candidate during Phase 4J.

## Files changed

- Modified `phase4f2_earth_search_metadata_test.py`: removed the optional `sortby` clause from the candidate request and added bounded non-200 response-body capture.
- Modified `tests/test_phase4i_connectivity_script_static.py`: added offline assertions for request fields, bbox/date validity, serialization inputs, headers, pagination absence, and error-body capture.
- Modified `PHASE4I_MANUAL_CONNECTIVITY_TEST_GUIDE.md`: updated the described request to match the current conservative candidate.
- Created this report. The prior Phase 4I report remains as the historical record of the original preparation.

No acquisition-pipeline code was changed. Scene and byte limits are unchanged.

## Offline validation

Ran the static-only suite with the project venv:

```powershell
& 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe' -m unittest discover -s tests -p 'test_phase4i_connectivity_script_static.py' -v
```

**7 tests passed.** Syntax compilation of the diagnostic source also passed. The static tests parse and inspect source; they do not import or execute the connectivity script.

## Network, ledger, and protection status

- No network requests, Earth Search retries, connectivity-script execution, asset access, imagery downloads, scene selection, or acquisition occurred.
- `phase3_research\unused\byte_ledger.json` was validated read-only after the checks: schema `phase4_byte_ledger_v1`, limit **2,147,483,648 bytes**, accepted bytes **0**, entries **0**. The ledger remains unchanged.
- No models, databases, candidate IDs, historical rasters, dashboard, or production acquisition outputs were modified.

