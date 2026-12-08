# Phase 4B Byte Accounting and Live Acquisition Readiness

**Acquisition status: NOT READY.** The controlled range transport and persistent byte ledger pass the mocked transport tests, and the unmetered acquisition entry point now fails closed. The ledger is not yet connected to a COG window decoder, so no scene can currently be acquired through the accounted path. Do not enable downloads until the COG range reader is integrated and tested end to end.

## Actual byte accounting definition

The ledger counts HTTP response-body bytes yielded by the streaming HTTP client to the acquisition code. For each streamed chunk, it atomically writes the increased count to the persistent ledger JSON before yielding that chunk to a consumer. Requests are range-bounded to the remaining ledger allowance, serialized by a run-wide transfer lock, and checked against status, `Content-Range`, and optional `Content-Length`.

HTTP headers, TLS records, TCP/IP headers, retransmissions below the HTTP client, connection setup and other protocol overhead are excluded. This is HTTP response-body accounting, not network-interface traffic accounting. A malformed server that violates a valid range response’s advertised length is rejected; bytes that the underlying socket may already have buffered before the HTTP client yields a chunk are outside the ledger’s measurement boundary.

## Hard-limit, retry, and resume behavior

- A range request larger than the remaining budget is refused before opening the request.
- Each accepted body chunk is added durably to the ledger before the consumer receives it. The limit is checked before the ledger accepts a chunk; a refused chunk does not increase accepted bytes.
- The ledger is run-level and persistent. Restart reloads its accepted count and refuses malformed/corrupt state. Counts are not reset when an asset or run is retried.
- Every retry and duplicate range request is charged again because its response body is received again. Failed and interrupted responses retain bytes already yielded and recorded; resume must request only the missing range, and those resumed bytes are charged normally.
- Automatic redirects are disabled. One explicit HTTPS redirect is validated; cross-host redirects require an allowlisted host. Additional redirects fail closed. Requests uses explicit connect/read timeouts and does not configure hidden retries.
- Workers sharing the same ledger in one process share its lock. Transport requests are serialized around the ledger so simultaneous attempts cannot race past the cap. Cross-process simultaneous acquisition is not supported; one process must own a run directory. Production Requests adapters with hidden retry settings are rejected.

## Test results

Executed using the project Python 3.12 interpreter. **16 tests passed**: 12 acquisition helper/transport tests and 4 existing Phase 3 tests.

Transport coverage includes one byte below the cap, exactly at the cap, one byte above, HTTP 200 rejection, malformed/inconsistent `Content-Range`, unknown `Content-Length`, unknown total length rejection, interrupted response plus restart, retry and duplicate range charging, ledger corruption, HTTPS-only validation, redirect validation, and simultaneous range requests against one shared ledger. Existing tests also cover corrupt TIFF handling and local NoData/georeferencing preservation.

No public COG, satellite scene, or live test endpoint was contacted. Live transport compatibility remains unverified.

## Remaining integration work and risk

The current `run()` acquisition entry point is disabled with an explicit error. Its old Rasterio `/vsicurl/` implementation is unreachable because it does not expose or debit actual response-body bytes. The new transport can safely stream specified byte ranges, but the helper still needs a controlled TIFF/COG metadata and tile-range reader that:

1. obtains COG headers/IFDs through `accounted_range`;
2. validates image layout, CRS, geotransform, dimensions and NoData without GDAL network access;
3. calculates only the source tile byte ranges needed for a 64×64 window;
4. decodes those tiles locally and passes their metadata/pixels to the existing output/QC path; and
5. checkpoints requested/completed ranges and verifies restart behavior across a process restart.

Until those pieces and their mocked end-to-end tests exist, the transport unit tests do not establish live acquisition readiness. No actual imagery downloads, project output changes, model changes, or database changes occurred.

The prior authorization remains capped at 12 scenes, 2 GB of accepted HTTP response-body data, and public STAC sources only. No external communications or submissions were made.
