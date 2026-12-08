# Phase 4C COG Decoder Integration Report

**Readiness: READY for the separately authorized capped acquisition, limited to supported TIFF assets.** The acquisition entry point now routes remote metadata and tile reads through `accounted_range` and the persistent byte ledger. The full acquisition path passed mocked, offline integration tests. No live satellite asset or public endpoint was contacted, so compatibility with the actual selected STAC assets remains unverified; unsupported encodings will fail closed.

## Decoder architecture

`cog_window_decoder.py` parses TIFF/BigTIFF headers and the first image directory from exact byte-range callbacks. It reads only metadata ranges and the compressed tiles that overlap the selected 64×64 source window. It does not use Rasterio/GDAL for remote access. Decoded pixels are written to local GeoTIFF output with CRS, pixel transform, resolution and NoData preserved.

`RangeCache` connects decoder range requests to `accounted_range`. Completed ranges have SHA-256 markers. Interrupted ranges retain chunk-level hashes and a durable partial checkpoint; a restarted run validates the partial data and requests only the missing suffix. Acquisition state and outputs use atomic replacement, and the output hash is recorded before a completion state is trusted. Existing outputs without the Phase 4C state and ledger are preserved and cause a safe refusal rather than being silently adopted.

## Supported TIFF/COG subset

- Classic TIFF and BigTIFF, little-endian or big-endian.
- Single-sample, black-is-zero grayscale, top-left orientation, tiled imagery.
- 8, 16, 32 or 64-bit integer samples, and 32 or 64-bit floating-point samples.
- No compression or Deflate compression (TIFF compression codes 1, 8 and 32946).
- Predictor 1, or horizontal predictor 2 for supported integer samples.
- GeoTIFF ModelPixelScale/ModelTiepoint georeferencing and EPSG projected/geographic GeoKeys.
- 64×64 in-bounds windows. Only required tiles are fetched; tile and image dimensions have decoder safety bounds.
- COG overview IFD chains are tolerated while decoding the first, full-resolution image directory. Synthetic tiled GeoTIFF and GDAL-generated COG fixtures were both exercised.

## Metered byte accounting

All remote range calls originate from `accounted_range`. It enforces HTTPS, explicit connect/read timeouts, disabled automatic redirects, no configured hidden Requests retries, HTTP 206, exact requested `Content-Range`, and consistent `Content-Length` when present. Cross-host redirects require an allowlist; the acquisition runner does not allow cross-host redirects by default.

The persistent run ledger counts HTTP response-body chunks accepted by the helper across scenes, assets, retries, repeated ranges and resumed requests. It durably updates the ledger before passing each chunk to the range cache. Requests larger than the remaining budget are refused before they are sent. Concurrent range operations are serialized within the single owning process. The default hard cap is 2 GiB and the scene limit is at most 12.

The count excludes HTTP headers, TLS/TCP/IP framing, retransmissions below Requests, and connection overhead. It is accepted HTTP response-body accounting, not network-interface traffic measurement. Unknown `Content-Length` is allowed only when the required range and total object size are validated by `Content-Range`.

## Test results

Executed with the project Python 3.12 interpreter. **26 tests passed** across decoder, acquisition transport and Phase 3 regression suites.

- Synthetic local tiled TIFF: uncompressed and Deflate/predictor decoding, tile-edge window extraction, NoData, CRS, transform and resolution.
- Synthetic BigTIFF and GDAL-generated tiled COG with overview directories.
- Invalid TIFF metadata and tile offsets, corrupt Deflate tile, unsupported LZW compression and striped TIFF rejection.
- Metered mocked HTTP integration, interrupted tile range, process restart/resume, byte ledger checks, cap rejection and full pipeline output generation.
- HTTP boundary tests below, exactly at and above the cap; retries, duplicate ranges, unknown content length, malformed range responses, HTTP 200 rejection, redirect checks, concurrent workers and corrupt-ledger refusal.
- Static audit confirms remote raster access does not use `/vsicurl/`, Rasterio remote URLs, `urlopen`, or another HTTP client. Rasterio is used only for local input fixtures, local output creation and local output validation.

No live HTTPS compatibility probe was run. No satellite imagery was downloaded.

## Unsupported assets and limitations

The decoder rejects striped TIFFs; multi-sample/RGB/palette imagery; non-top-left orientations; LZW, JPEG/JPEG2000, ZSTD, LERC and other compression; floating-point predictor 3; unsupported GeoTIFF matrix transforms or non-EPSG user-defined CRS; and malformed, oversized or out-of-bounds metadata/tile payloads. These assets fail with a recorded error and do not trigger an alternate reader.

This implementation validates the TIFF structures it consumes but is not a complete independent OGC COG conformance validator. It uses only the first image directory and does not use overview levels. Cross-process concurrent writers are unsupported; one process must own each run directory. Actual public endpoint redirect behavior and selected-scene compression/metadata remain to be verified during the separately authorized capped acquisition.

## Preservation and acquisition status

No public downloads, model training, dashboard changes, database changes, or modifications to historical rasters or existing project outputs occurred. No external communications or submissions were made. The 12-scene and 2 GiB authorization is unchanged.

The existing acquisition helper can now be run against a new run directory using its `--manifest`, `--out`, `--limit` and `--byte-cap` arguments. Legacy run directories without a Phase 4C byte ledger are intentionally rejected for resume because their historical response bytes cannot be accounted reliably.
