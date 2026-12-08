# Prototype V1 Field Visualization Diagnosis and Repair

## Diagnosis

The earlier Candidate map rendered only `ScatterplotLayer` centroid markers from `PROTOTYPE_V1_CANDIDATES.csv`. It did not load or draw any candidate raster pixels or candidate-region geometries. The stored candidate points were also a separate dataset from the 64×64 pilot raster: **none of the 128 in-state stored candidate centroids falls within the pilot raster bounds**. This spatial mismatch explains why the point map did not show the pilot imagery-derived regions.

The existing June pilot classification raster is a valid 64×64, EPSG:32643 grid at 20 m resolution. It aligns with the seven index rasters and the probability raster. Its geographic bounds are approximately 78.093927–78.105982°E, 14.994213–15.005930°N, inside the available 2021 Andhra Pradesh boundary. Reflectance inputs have valid values on this grid; the existing June scene's B2/B3/B4/B8 rasters share the grid. The October 2024 pilot window is separately recorded as all no-data after masking and is not used to create a candidate region.

The Central Asian Random Forest output has **4,096 valid pixels, all class 0, and zero class-1 cotton pixels**. The matching probability raster ranges from 0 to about 0.299, while the existing pilot inference threshold is 0.5. Thus there are no RF-class cotton pixels to polygonize. Lowering the RF threshold would be an unsupported change and was not done. The RF results do not support a cotton-region layer in this pilot.

There is a distinct existing `spectral_candidate_class.tif` aligned to the pilot grid. Its source pipeline documents a relative spectral-temporal score and an 80th-percentile within-pilot cutoff. The binary raster has 819 selected pixels out of 4,096 (20% by the stored rule). These pixels form 26 components with 8-neighbor connectivity. This is a relative candidate screen, not an RF class, calibrated probability or independent cotton classification. All 26 component centroids fall within the available state boundary.

The dashboard already showed selected-scene RGB as an un-georeferenced quicklook and showed index rasters in a separate tab. It did not provide a false-colour selector, an SCL class visualization, or a geographic raster-region layer. The 2024-06-16 raster footprint and the stored candidate-centroid set are therefore not interchangeable map layers.

## Changes

- Added `prototype_v1/raster_regions.py` to validate matching class/score grids, label 4- or 8-connected regions, polygonize selected raster pixels, transform geometries and centroids to EPSG:4326, and calculate pixel-based approximate area in hectares only on projected metre grids.
- Updated the master dashboard map to show the 2024-06-16 relative spectral candidate regions as selectable filled polygons. It retains the existing 128 candidate points as a distinct layer. Users can switch between pilot-region detail and statewide candidate context.
- Added GeoJSON and CSV downloads for the displayed region geometries and their attributes.
- Added an area filter with a 0.04 ha default that retains every selected pixel at 20 m. The dashboard reports the requested and effective thresholds and component counts. Connectivity can be switched between 4 and 8.
- Added true-colour and false-colour local composites, plus a native-grid SCL quality visualization with retained, cloud/cirrus, shadow, other-excluded and no-data classes. Band-grid mismatches fail visibly instead of triggering resampling.
- Added an explicit RF class summary. It displays zero RF cotton-class pixels and does not manufacture RF polygons.
- Added offline tests for polygon regions, centroid/CRS/bounds, pixel-area calculation, connectivity, minimum-area filtering, grid mismatch rejection, RF zero-class reporting and map feature selection.
- For 8-connected components whose diagonal cells polygonize into separate pieces, each feature uses a GeoJSON GeometryCollection so all component pixels remain represented.

## Current region output

With 8-connected pixels and the default 0.04 ha minimum, the current existing raster yields **26 selectable relative spectral candidate regions**, comprising **819 pixels**. Pixel area is 0.04 ha at 20 m; the sum of selected raster pixel area is 32.76 ha. This is only the area covered by the relative screening pixels in this small pilot window; it is **not cotton acreage, verified field area, or a statewide estimate**. Individual component areas range from 0.04 to 10.8 ha. The default area filter retains all components; higher settings remove smaller components from the display only.

## Tests and integrity

- Prototype suite: **14 passed**.
- Phase 3/4 research suite: **52 passed**.
- Dashboard Streamlit AppTest: no application exceptions; map, tabs and exports rendered. PyDeck click interaction is covered by selection-helper tests but was not automated in a real browser.
- PyDeck GeoJSON serialization check: passed for all 26 region features, including diagonal multi-part GeometryCollections.
- Existing RF model, candidate/review/ground-truth databases and historical pilot rasters were not written by this repair. No network requests or imagery downloads were made.

## Scientific and coverage limits

The regions are connected pixels selected by a relative within-pilot screen, not verified cotton fields or parcel boundaries. RF class-1 coverage is zero in the existing tile. The pilot covers only one valid 64×64 window for this region layer. The stored 386-object candidate registry remains separate; its 128 in-state centroids do not overlap this tile's bounds, so the dashboard shows those objects as point markers independently. No AP accuracy, cotton acreage, or statewide completeness is claimed.
