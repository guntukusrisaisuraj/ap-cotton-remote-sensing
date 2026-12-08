# Prototype V1.0 — Known Limitations

## Data and geography

- The dashboard uses local/precomputed pilot data. It does not retrieve live Sentinel-2 scenes.
- There are two existing pilot windows; the 2024-10-04 T44QMD window has zero valid pixels after masking. The pilot is not statewide coverage.
- The existing candidate registry has 386 unique records. The stored candidate-region geometries yield 128 centroids inside the available 2021 AP state polygon and 258 outside. The CSV retains all 386 IDs and coordinates with an explicit `study_area_status`; only the 128 inside points are mapped as AP locations. All V1 IDs and review records remain preserved. The cause of out-of-boundary geometries requires source-data investigation.
- Candidate points are centroids of stored candidate-region geometries. They do not represent verified field locations or exact field boundaries.
- The map now also displays 26 connected components from the existing 2024-06-16 spectral candidate raster. That screen selected 819 pixels (the source pipeline's within-pilot 80th percentile) in one 64×64 tile. Components are unverified relative spectral regions, not RF predictions, cotton labels, or parcel geometries. Their pixel-area sum is not cotton acreage.
- The corresponding Central Asian RF classification tile contains 4,096 valid class-0 pixels and zero class-1 cotton pixels at the existing 0.5 threshold. No RF-derived candidate region can be shown from that output. The map reports this instead of lowering the threshold.
- The 128 in-state stored candidate centroids are spatially separate from the 2024-06-16 64×64 pilot raster; none lies inside that raster's bounds. The map provides a pilot-detail extent and a separate statewide candidate context.
- Coordinates use EPSG:4326. District names are assigned only from the available 14-feature 2021 boundary layer; this is not the current 26-district geometry layer.
- Some pilot source bands use different native grids/resolutions. RGB is shown only for matching B2/B3/B4 grids. The new Phase 4 processing path rejects mismatched grids and does not resample them.

## Model and scientific claims

- Existing pilot inference rasters were generated from the preserved 300-tree Central Asian Random Forest using B2/B3/B4/B8. The dashboard displays these precomputed products; it does not rerun inference on the pilot during normal use.
- The model is out-of-domain for AP. `predict_proba` outputs are uncalibrated for AP and are not accuracy estimates.
- Existing candidate scores are relative persistence-ranking values, not calibrated probabilities or cotton labels.
- Ground-Truth V2 has zero authorized verified AP reference records. Independent AP accuracy, statewide cotton acreage and accuracy-adjusted area cannot be reported.
- Candidate-level valid-observation counts are blank when the source record has no such field-level value.
- The existing `candidate_review.gpkg` contains candidate-region geometries and must not be presented as verified parcel polygons.

## Phase 4 acquisition status

- The no-sort Earth Search request builder and metadata manifest validation are offline-tested but not live-tested. No Phase 4K success artifact was found locally.
- No public STAC/asset request or image acquisition occurred in this work.
- The existing 12-scene and 2 GiB accepted-response-body caps remain in place. The ledger is still at zero bytes.
- Standard Sentinel-2 assets vary in native resolution. Until a compatible common-grid/window strategy is established, Phase 4D image processing remains blocked by the required strict no-resampling grid check.
- Ground-Truth V1 tests could not import in the project venv because `geopandas` is unavailable; the venv was not modified.

## Demonstration behavior

- Candidate map rendering and selection logic were tested in Streamlit AppTest/unit tests, but a real browser point click was not automated.
- Review persistence was verified on a temporary database copy. The protected live V1 database was not changed.
- Streamlit emits a pandas deprecation warning while rendering the index comparison chart; the app still renders and its smoke tests report no app exceptions.
