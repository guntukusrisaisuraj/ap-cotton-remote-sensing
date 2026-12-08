# Phase 4F — Controlled Earth Search Connectivity Test

**Status: NOT RUN — local Python runtime unavailable. Earth Search reachability remains undetermined, and Phase 4D remains blocked.** No HTTP request was issued.

## Pre-test inspection

Read the Phase 4E, Phase 4D.2, Phase 4D.1 and Phase 4C reports.

- Recommended catalogue: Earth Search v1, `https://earth-search.aws.element84.com`.
- Previously used search route: `POST https://earth-search.aws.element84.com/v1/search`, JSON STAC Item Search body for collection `sentinel-2-l2a`, AP bbox and date interval, `eo:cloud_cover < 30`, sort by cloud cover, limit 100.
- Previously documented request client: Python `requests`; connect/read timeout `(10, 30)` seconds; adapter retries disabled. Phase 4D.2 could not determine whether its interrupted request reached DNS, TLS, TCP connection, or response reading.
- The acquisition runner is not required for a metadata-only request: its CLI reads a local manifest and invokes the scene/asset processing path. It was not run. No asset URL would have been followed by the proposed connectivity test.
- The approved image transport is `accounted_range` for metered HTTPS byte ranges. It is not an STAC metadata client. No alternate HTTP transport was used.

## Why the single request was not issued

The documented project Python 3.12/Requests runtime could not be launched in this environment. `python --version` and `py -0p` both failed with a Windows system-level “file cannot be accessed” error. No workspace `.venv\pyvenv.cfg`, `.venv\Scripts\python.exe`, or project-local Python executable was found. The only available `python.exe` command resolves to the Windows Store app alias and is not executable here.

Because the request was required to use the existing Requests path, no request was substituted through PowerShell, a browser, the web-search service, or another HTTP library. **This phase therefore made zero HTTP requests.** No timeout was allowed to run, and there is no DNS/TCP/TLS/status/content-type/response-time result to report.

## Results

| Check | Result |
|---|---|
| Request count | 0; blocked before request |
| Earth Search reachable | **Undetermined**; not tested |
| STAC response / collection ID | Not available; no response |
| DNS, TCP, TLS, HTTP status | Not reached or not observable because no request was issued |
| Scene selection / asset URL fetch | None |
| Imagery download | None; 0 imagery bytes from this phase |
| Phase 4D acquisition | Not started; remains blocked |

## Ledger, tests, and protection

- Read `phase3_research/unused/byte_ledger.json`: schema `phase4_byte_ledger_v1`, limit `2,147,483,648`, `accepted_bytes: 0`, `entries: []`. The persistent ledger remains valid and empty.
- Relevant offline tests were **not run** because the project Python runtime is unavailable. Previous reports record 33 Phase 4D.1 offline tests passing; this report does not represent a new test run.
- No acquisition code, transport, limits, models, databases, candidate IDs, historical rasters or dashboard files were written or otherwise modified in this phase. Only this additive report was created. Since no test or request process ran, there were no protected-file writes to validate; no new before/after checksum audit was possible.

## Required next condition

Restore access to the existing project Python/Requests runtime, then repeat this phase as exactly one metadata-only request with the documented `(10, 30)` connect/read timeout, TLS verification enabled, redirects disabled, and retries disabled. Parse only the STAC response structure and collection identifier; do not follow asset links. Until that test succeeds, **Earth Search reachability is unverified and Phase 4D must not proceed**. The 12-scene and 2 GiB limits remain unchanged.

