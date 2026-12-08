# Phase 2 demonstration status — 2026-11-04

## Geometry investigation

Time-boxed investigation completed. The selected geoBoundaries derivative contains 14 unique AP district polygons, EPSG:4326, 2021 vintage, ODbL 1.0, zero invalid geometries, zero empty geometries and zero duplicate names. The full India ADM2 source contains 735 valid features with repeated district names across states; it was not used to manufacture a 26-district AP layer. No authoritative 26-district AP geometry was obtained within the time box. The 26-district requirement remains a clearly labelled blocker.

## Pilot and integration

- Existing pilot assets were audited without new downloads.
- New isolated outputs: `outputs/pilot_processing_summary.json` and `outputs/pilot_coverage.png`.
- Existing spectral indices, temporal rasters, RF inference rasters, 386 candidate objects, Candidate Review V1, Ground-Truth V2 and CSV/GeoPackage exports are integrated by reference.
- The master dashboard reuses the existing V1 SQLite database and V2 SQLite database; no duplicate database was created.

## Demonstration tests

- Streamlit AppTest: 0 exceptions, 7 tabs, 5 export controls.
- Live Streamlit HTTP smoke test: HTTP 200 on port 8531.
- One display-only TIFF conversion issue was fixed in the new dashboard renderer; source rasters were not changed.

## Scientific status

The RF is an out-of-domain Central Asian baseline. Candidate objects are raster-derived field-like objects, not verified parcels. Ground-Truth V2 contains zero verified AP reference records, so AP accuracy and verified acreage remain unavailable.
