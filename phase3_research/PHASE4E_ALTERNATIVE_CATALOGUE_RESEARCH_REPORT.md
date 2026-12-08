# Phase 4E — Official Sentinel-2 Alternative Catalogue Research

**Scope:** Documentation-based comparison only. No live catalogue/API requests, scene searches, imagery requests, or downloads were performed. Phase 4D acquisition was not started.

## Executive summary

The best technical fit is **Earth Search v1 paired with its AWS-hosted Sentinel-2 L2A COG assets**. It provides STAC metadata search separately from imagery, describes the L2A COG collection, and AWS documents byte-range object reads. The previous Phase 4D request to this exact Earth Search endpoint did not return within the recorded attempt; documentation review cannot establish current reachability. Treat it as a promising but unverified route, not as a repaired or available connection.

Microsoft Planetary Computer is a viable alternate metadata/asset catalogue with public anonymous STAC access and Sentinel-2 L2A GeoTIFF/TIFF assets. Whether a particular asset is a COG with a decoder-supported layout must be confirmed from that asset's metadata. Raw Azure assets require short-lived SAS signing; the data reads could still use the existing metered range transport if it accepts the signed HTTPS URL and the response passes its existing range checks. SAS acquisition/expiry and throttling add operational work.

Copernicus Data Space Ecosystem (CDSE) is the authoritative provider route. Its STAC API explicitly lists Sentinel-2 L2A and supports spatial/temporal filtering, but its native L2A bands and SCL are JPEG2000 assets, which the current decoder rejects. CDSE object storage also requires an account-generated S3 credential. It is suitable for authoritative discovery, but not a direct imagery source for this decoder without a separately authorized format/conversion change.

## Existing project constraints and evidence

- `PHASE4D2_STAC_CONNECTIVITY_REPORT.md` records one metadata-only `requests.post` to `https://earth-search.aws.element84.com/v1/search`, with connect/read timeout `(10, 30)`, no automatic retries and no response-stage trace. DNS, TLS, connection establishment and response reading could not be distinguished. Root cause was not established.
- `PHASE4D_SATELLITE_ACQUISITION_REPORT.md` records zero selected scenes and zero imagery bytes accepted.
- `PHASE4D1_PREFLIGHT_REPAIR_REPORT.md` reports a successful offline preflight (33 tests).
- `PHASE4C_COG_DECODER_INTEGRATION_REPORT.md` says the custom decoder supports a restricted subset: tiled, one-sample classic TIFF/BigTIFF; no compression or Deflate; supported integer/float sample formats; predictor 1 or supported integer predictor 2; and supported EPSG GeoTIFF georeferencing. It rejects JPEG2000, LZW, JPEG, ZSTD, striped/multisample and unsupported GeoTIFF layouts. Every proposed asset must be checked against this exact subset.
- Existing transport accepts only metered range reads. It rejects unexpected full-file HTTP 200 responses, validates `Content-Range`, disallows redirects by default and enforces the persistent 2 GiB response-body ceiling. The authorization remains at most 12 scenes and 2 GiB; this research does not change either limit.

## Provider comparison

| Catalogue / service | Authority and discovery interface | Authentication / public access | Sentinel-2 L2A and asset format | Window-read and metered-transport fit | Reliability evidence and limitations |
|---|---|---|---|---|---|
| **Earth Search v1 + AWS Registry of Open Data** | Element 84-maintained STAC API at `https://earth-search.aws.element84.com/v1`; search supports STAC Item Search. The AWS Registry documents the dataset and links the collection. | STAC search is documented as a public community service. The Registry lists the Sentinel COG bucket as requiring no AWS account for access. | L2A available globally since Dec 2018. Earth Search v1 combines source JP2 assets and separate COG assets per spectral band; COG asset keys and source JP2 keys are distinct. | **Best fit, conditional on asset checks.** COG structure is designed for HTTP range reads, and S3 GetObject accepts a `Range` header. Individual COG asset URLs can be fetched exclusively through the existing metered transport. Decoder support is narrower than “COG”; inspect TIFF/BigTIFF header, tiling, compression, sample layout, GeoKeys, nodata and range behavior before any acquisition. | AWS Registry states data are added regularly, usually within hours of Copernicus availability, and lists open Sentinel terms. This is evidence of the documented dataset and operating model, **not a live availability/SLA test**. The exact STAC endpoint previously stalled in this environment; no current reachability claim is made. |
| **Microsoft Planetary Computer (open data service)** | Public STAC API; supports GET and POST Item Search. Collection ID is `sentinel-2-l2a`. | STAC metadata is anonymous. Azure Blob asset access uses SAS URLs/tokens; tokens expire. Provider documentation also notes throttling/rate limits. | Sentinel-2 L2A assets include band TIFFs and SCL; the public STAC item examples provide TIFF asset links. The source item describes individual band assets. COG suitability is plausible but must be confirmed from actual asset metadata and headers during a separately authorized preflight; do not infer compression/layout from `.tif` alone. | **Potentially compatible, with signing work.** Metadata discovery is separate from asset reads. If an asset is a supported tiled TIFF/COG and the HTTPS signed URL serves exact byte ranges, its ranges can pass through `accounted_range`; SAS signing itself must not become a route for image bytes. Redirects, signed query parameters, expiry and URL redaction need careful handling. | Official docs describe anonymous STAC access and token-based Azure asset access, but say data access can be throttled. No project-specific request has been made and no live compatibility/reachability is asserted. |
| **Copernicus Data Space Ecosystem (CDSE) STAC + S3/OData** | Official Copernicus STAC endpoint `https://stac.dataspace.copernicus.eu/v1/`; collection `sentinel-2-l2a`. It supports core STAC search and query/filter, fields and sort extensions. CDSE also documents OData. | Catalogue discovery is separate from downloading. CDSE S3 access requires a registered account and generated access/secret keys; OData product download requires an access token. | Official L2A products are available. CDSE STAC examples expose assets under `s3://eodata/...`; documented Sentinel-2 product bands and SCL are JPEG2000/JP2 in the SAFE product structure. | **Poor fit for current decoder.** The decoder rejects JPEG2000; S3-compatible object storage may support ranges in principle, but credentials, endpoint behavior and item asset representation require separate verification. Range access cannot make JP2 decodable by the existing TIFF-only decoder. Do not redirect downloads to a full product archive. | Strongest source authority for product identity and official metadata. Its documentation describes catalogue and storage interfaces, but this report did not contact them. No provider uptime or local reachability is claimed. |

## Detailed findings

### 1. Earth Search and AWS-hosted COGs

AWS Registry of Open Data describes the dataset as Sentinel-2 Level-2A where original JP2K files were converted to COGs; it says STAC metadata is available and lists global L2A availability since December 2018. The Registry lists an `e84-earth-search-sentinel-data` S3 bucket in `us-west-2` and says no AWS account is required. Element 84 documents that Earth Search v1 merged L2A COG and source-JP2 assets into one collection, with a COG for each band and JP2K assets identified separately. [AWS Registry dataset page](https://registry.opendata.aws/sentinel-2-l2a-cogs/), [Element 84 Earth Search v1 description](https://element84.com/geospatial/introducing-earth-search-v1-new-datasets-now-available/).

This separates discovery (STAC JSON) from raster retrieval (individual asset hrefs). AWS S3 documents byte-range `GetObject` requests and returns `Content-Range` metadata; the OGC COG standard relies on HTTP ranges so clients can fetch file fragments. These properties make Earth Search the closest match to the current accounting and decoding architecture. [Amazon S3 GetObject API](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html), [OGC COG Standard](https://docs.ogc.org/is/21-026/21-026.html).

Compatibility remains conditional. “COG” does not guarantee that a file uses the decoder’s supported compression, tile layout, sample type, band organization, georeferencing tags or nodata representation. Metadata discovery and small header/tile byte-range reads must still use the project’s metered path; no independent raster reader may open a remote URL. The prior Earth Search timeout means this route is documented as suitable, not known to work from this machine.

### 2. Microsoft Planetary Computer

The open Planetary Computer documents an anonymously accessible STAC API and a Sentinel-2 L2A collection. Its data access documentation states that STAC metadata needs no account/token, while Azure Blob assets use SAS tokens from its token/signing service; tokens expire and throttling applies. The Sentinel-2 collection’s STAC assets are individual GeoTIFF/TIFF assets (including SCL), making it a plausible fit for range-based reading after checking actual TIFF metadata. [Planetary Computer overview](https://planetarycomputer.microsoft.com/docs/), [Sentinel-2 L2A STAC item example](https://github.com/stac-extensions/sentinel-2/blob/main/examples/item.json), [Planetary Computer SAS and data access guide](https://planetarycomputer.microsoft.com/docs/concepts/sas/).

The existing metered transport could remain the only imagery transport if the acquisition process obtains a signed HTTPS asset href, passes only that href to `accounted_range`, and rejects any range/redirect behavior that violates existing rules. The signer request would be metadata/access setup, not imagery, but introducing it would require a future implementation review. Signed query strings are bearer-like secrets and must be excluded from logs. No HTTP call to this provider has been made for this research.

### 3. Copernicus Data Space Ecosystem

CDSE publishes the official STAC product catalogue and documents the `sentinel-2-l2a` collection, STAC Item Search, and spatial/temporal/property filters. Its migration guide shows STAC results with `s3://eodata/Sentinel-2/...` hrefs. [CDSE STAC documentation](https://documentation.dataspace.copernicus.eu/APIs/STAC.html), [CDSE STAC migration example](https://documentation.dataspace.copernicus.eu/notebook-samples/geo/migration_of_opensearch_to_stac_guide.html).

CDSE’s object-storage documentation says S3 access requires registering and generating credentials. CDSE’s official Sentinel-2 product specification describes band imagery and Scene Classification data as JPEG2000 assets in the SAFE product. The current decoder is TIFF-only and rejects JPEG2000; therefore CDSE does not provide a direct drop-in imagery source for this acquisition helper. Catalogue metadata could still serve as authoritative corroboration, but using CDSE imagery requires an independently approved decoder/conversion strategy and authentication handling. [CDSE S3 access documentation](https://documentation.dataspace.copernicus.eu/APIs/S3.html), [Sentinel-2 product specification](https://sentiwiki.copernicus.eu/__attachments/1692737/S2-PDGS-CS-DI-PSD%20-%20S2%20Product%20Specification%20Document%202024%20-%2015.0.pdf?inst-v=0f5b269b-1e8e-45fa-879c-4de81a2a8e80).

## Reliability and compatibility interpretation

“Reliability evidence” here means only published service/dataset documentation: collection support, published access method, update notes, and public/authenticated access requirements. It does not mean a live test, uptime guarantee, successful request from the project environment, or an assessment of current operational status.

The last project evidence for Earth Search is an unclassified timeout: the call used finite connect/read timeouts, but no logs establish whether DNS, TLS, connection establishment or response reading was reached. Therefore this research cannot conclude that Earth Search is down or that another provider will respond. It only establishes that documented alternatives and access patterns exist.

| Requirement | Earth Search + AWS COG | Planetary Computer | CDSE |
|---|---|---|---|
| Metadata-only search before imagery | Yes, STAC | Yes, STAC | Yes, STAC/OData |
| L2A collection documented | Yes | Yes | Yes |
| Public metadata | Yes, documented | Yes, documented anonymous API | Catalogue documented; no live test here |
| Imagery access without credentials | AWS Registry says no AWS account for listed bucket | Anonymous data may be throttled; SAS required for Azure assets | S3 credentials/account required by documentation |
| Explicit COG/TIFF assets | COG available per band | TIFF/GeoTIFF assets documented in collection examples; verify actual COG | Native JP2 in product structure |
| Current decoder suitability | Conditional and likely strongest | Conditional; SAS and actual COG/header checks | No for imagery (JP2 unsupported) |
| Preserve existing metered transport | Yes, if each asset uses existing ranged HTTPS transport | Yes, after signing, subject to current transport URL/redirect validation | Technically possible for object ranges, but format/auth makes it incompatible without separate work |
| Locally verified reachable | **No** | **No** | **No** |

## Recommendation

1. **For the next separately authorized controlled diagnostic, use Earth Search v1 STAC metadata discovery first**, with a single finite-timeout metadata request and stage-specific logging. Do not start scene selection or imagery retrieval merely because documentation describes the service.
2. If Earth Search still fails, separately authorize and preflight **Planetary Computer** as the next acquisition candidate. Keep metadata requests separate from imagery bytes; obtain a SAS URL only as needed, then route every asset range exclusively through the existing metered transport and persistent ledger. Validate actual asset headers and compression offline/through the metered transport before planning windows.
3. Use CDSE as an official metadata/source-of-record cross-check if desired. Do not make it the current raster acquisition route unless a new approved process addresses JP2 decoding and credentials without bypassing the byte ledger.

This prioritizes compatibility and minimal change. It does not assert that Earth Search or either alternative is reachable, and does not alter the existing 12-scene or 2 GiB authorization.

## Restrictions, changes, and status

- Research and documentation only; no live network requests were made.
- No imagery was requested, downloaded, uploaded, selected or acquired.
- No acquisition code, transport, ledger, limits, model, database, candidate ID, historical raster, dashboard or protected output was modified.
- Phase 4D was not started. Existing state remains **blocked pending a separately authorized, diagnosable metadata connectivity test**.
- No tests were run because no code changed and the request was research/documentation only.

