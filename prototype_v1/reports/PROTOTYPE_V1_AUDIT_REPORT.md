# Prototype V1.0 Existing System Audit

## Scope and evidence

This read-only audit covers the current master dashboard, pilot outputs, candidate review exports and databases, ground-truth reports, model artifact and Phase 4 readiness reports. No dashboard, protected database, model or historical raster was changed for this audit. Phase 4 research code changes are being handled and reported separately.

## Existing implementation

- The master Streamlit dashboard already has eight sections: pilot imagery, indices and temporal outputs, existing RF inference outputs, candidate review, Ground-Truth V2, district GIS, exports and AP research readiness.
- Two pilot acquisition windows are listed in `outputs/pilot_processing_summary.json`. Pilot-derived indices, temporal rasters, candidate score/class rasters and Central Asian model probability/classification rasters are present locally. Dashboard imagery and predictions are therefore precomputed local products; the dashboard does not acquire live imagery or rerun inference.
- The seven expected spectral index rasters are present: NDVI, EVI, SAVI, Gao NDWI, McFeeters NDWI, NDRE and NDBI. Same-footprint temporal rasters are also present.
- Candidate Review V1 contains 386 unique existing candidate records. The CSV `candidate_centroids.csv` has empty latitude/longitude values. The companion GeoPackage contains 386 non-null `field_like_candidates` polygon records in EPSG:4326 and candidate IDs matching the existing registry. Its geometries are candidate-region representations, not verified parcel boundaries.
- A read-only WKB inspection found all 386 GeoPackage geometries parse as polygons and have valid WGS84 centroids. Testing centroids against the existing 2021 Andhra Pradesh state boundary found 128 inside and 258 outside. The outside points cluster near longitude 82.45, latitude 16.69, east of the boundary. Only the 128 in-state points can be included in the AP demonstration map; all 386 source candidate IDs and review records remain intact. The out-of-area records must be called out as a source coverage/data-quality issue.
- Ground-Truth V2 reports zero AP reference records and no candidate-reference matches. Candidate predictions must remain separate from verified field references.
- The configured RF file `fast_training/model_output/cotton_spectral_random_forest.joblib` loads as a scikit-learn Pipeline with 300 trees, median imputation, four features `B2`, `B3`, `B4`, `B8` and classes `cotton`, `other`. Project documentation identifies a Central Asian training origin and prohibits AP validation claims. Existing pilot probability/classification rasters are already available and were generated from this artifact by the local pilot pipeline.
- The local district layer metadata reports 14 polygons, EPSG:4326, sourced from geoBoundaries 2021 under ODbL 1.0. It does not provide 26-district geometry coverage.
- The existing master dashboard contains no candidate point map. Its candidate table and exports are available, and V1 review updates use the existing review package/database.
- Phase 4D final readiness says acquisition is not ready end-to-end: the live runner had not integrated STAC discovery and did not apply SCL masks to bands. Phase 4J calls the no-sort request a candidate, not a live-verified correction. The supplied project area has no locally verifiable Phase 4K success report. Phase 4C and D1 document the metered COG decoder and 12-scene/2-GiB controls.

## Prototype gaps to address

1. Generate a separate 386-row candidate point CSV with preserved IDs and geometry-derived centroids, explicitly flag the 258 out-of-area centroids, map only the 128 inside the state boundary, and avoid calling candidate geometries parcel boundaries.
2. Add a point map and candidate selection/details to the existing master dashboard; preserve existing tabs and review workflow.
3. Make existing model/pilot outputs, scene/date metadata, seven indices and candidate export easier to inspect and download.
4. Keep predictions, relative ranking scores, review states and ground-truth references visibly distinct.
5. Add automated checks for centroid generation, ID preservation, coordinate range, map data and CSV output, then run relevant project suites and a dashboard smoke test.

## Current constraints

No new imagery acquisition is needed for the demonstration. The prototype will use existing local outputs. The Central Asian model remains unchanged and inference outputs will be identified as existing/precomputed. There are no AP references for independent evaluation, and district geometry remains a 14-feature layer. No AP-specific accuracy, verified cotton acreage, or 26-district geometry completeness may be claimed.
