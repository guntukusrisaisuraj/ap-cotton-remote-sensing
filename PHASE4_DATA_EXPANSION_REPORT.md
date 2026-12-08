# Phase 4 Data Expansion Report

## Execution state

Local acquisition audit completed. Public STAC searches and new satellite downloads are awaiting the requested consolidated user authorization. No external communication or government submission was performed. The audit and all new infrastructure are confined to `phase3_research`; protected historical outputs remain unchanged.

## Existing scene inventory and quality

Three pilot/expansion manifests were found. The existing pilot manifest has two scenes: Sentinel-2A T43PHS acquired 2024-06-16 (catalog cloud cover 15.470009%) and Sentinel-2A T44QMD acquired 2024-10-04 (catalog cloud cover 0.147238%). Existing local QA found 4096/4096 valid pixels in the June T43PHS 64×64 window, and 0/4096 valid pixels in every October T44QMD asset after nodata masking. The October window remains excluded from valid temporal analysis; masking was not relaxed.

Three same-footprint v4 stacks are present with 5, 4, and 4 selected dates. They are distinct footprints and are kept as separate temporal groups. Existing processing uses 20 m UTM grids and SCL masking; no new processing was run during this audit. Existing spectral outputs comprise seven indices. The statewide V1 acquisition status and public catalog inventory are included in the audit source set.

## District coverage

The preserved geoBoundaries derivative has 14 AP district features, EPSG:4326, 2021 vintage and ODbL 1.0 metadata. The registry lists 26 district names and explicitly marks 26-feature geometry as pending. No new geometry was acquired, and the 14-feature layer is not presented as full 26-district coverage.

## Ground truth

The six existing tracker routes remain Not submitted; Ground-Truth V2 has zero reference records. A new Phase 4 tracker copy adds five identified routes plus a reserved row for other authorized research sources. User review and explicit authorization are needed before any submission. Reference template and Phase 3 validation remain the ingestion path. Crowdsourced and model-predicted records stay distinct from expert or officially verified records.

## Expansion strategy and resumption

The new acquisition helper accepts a selected-scene manifest, saves each asset beneath a new run directory, writes a per-asset resumable manifest and SHA-256 checksum, and defaults to at most 12 scenes and 2 GiB. It requests B2/B3/B4/B5/B8/B8A/B11/B12/SCL assets, records scene date and bbox, and does not weaken SCL masking. Only scenes with repeated dates over a matched footprint are eligible for temporal stacks. Source imagery is processed on a fixed 20 m template grid per footprint. This downloader has not been invoked pending authorization.

## Model readiness

AP model training remains blocked: no verified AP fields are present. The Phase 3 builder requires authorized polygons, season/date compatibility, provenance and verification status, and the model runner gates on class counts and independent spatial blocks. The Central Asian RF remains inference-only. No accuracy or acreage estimates were produced.

## Tests and limitations

Prior Phase 3 tests pass 4/4 and existing AP system tests pass 14/14. Dashboard integration previously passed AppTest with zero exceptions; Phase 4 audit now feeds its existing readiness tab. New acquisition-specific tests and live download validation are pending authorization and execution. No project external sources were contacted.

Remaining blockers: pending public-download authorization; 26-district licensed geometry; authorized dated AP cotton/non-cotton references; adequate independent spatial and seasonal coverage; date-matched validated field-feature tables.
