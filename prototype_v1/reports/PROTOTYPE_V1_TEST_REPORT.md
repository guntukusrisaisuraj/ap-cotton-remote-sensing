# Prototype V1.0 Test Report

## Results

All Python commands used the project interpreter:

`D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe`

| Suite/check | Result |
|---|---:|
| Phase 3/4 research offline suite (`phase3_research/tests`) | **52 passed** |
| Prototype V1 candidate/map/dashboard/region suite | **14 passed** |
| Prototype dashboard smoke tests | **2 passed** (included in the 14-test run) |
| Existing AP/fast-training suite | **14 passed** |
| Candidate Review V1 rank and database tests | **2 passed** using a temporary database path |
| Ground-Truth V2 tests | **Passed** |
| Ground-Truth V1 tests | **Blocked at import**: `geopandas` is not installed in the project venv |
| Master dashboard AppTest | **0 app exceptions**, 11 tabs, map/data tabs, exports present |
| Existing model load in dashboard smoke test | **Passed** |
| Local dashboard HTTP/restart smoke check | **HTTP 200** after initial launch and after restart |
| Candidate CSV validation | **386 rows**, 386 unique preserved IDs and WGS84 points; 128 are inside the state polygon and 258 are explicitly flagged outside and excluded from the map |
| Protected artifact hashes | **11/11 matched** against recorded baselines, including the preserved pre-change master dashboard backup |
| Acquisition ledger | **Valid; 0 accepted bytes; 0 entries; 2,147,483,648-byte limit** |

Ground-Truth V1’s import blocker was not repaired by installing packages or changing the environment. Its tests could not proceed in the required interpreter. The V1 review test was redirected to a temporary database because writing to the protected review database would change project state.

## Coverage details

- Candidate geometry WKB parsing, polygon centroid math, state-boundary inclusion/exclusion status, ID uniqueness, CSV columns and safe no-overwrite export.
- Candidate map event selection handlers for points and GeoJSON regions, candidate filters/data, dashboard tabs and download controls.
- Existing pilot raster component labeling, WGS84 geometry/centroid transform, approximate projected pixel-area calculation, 4/8 connectivity, minimum-area filter, grid mismatch rejection and RF class summary.
- Real pilot integration check: 819 selected cells, 26 8-connected regions, all region centroids inside the AP state boundary, matching class/score/NDVI grids, and no RF class-1 pixels.
- PyDeck serialized the candidate GeoJSON, including GeometryCollections used for diagonal multi-part components.
- True/false-colour composite and SCL mask rendering through the dashboard smoke run.
- V1 review persistence on a disposable database clone; original database hash unchanged.
- Seven index rasters and existing model loading/output availability.
- Phase 4 mocked STAC request/response validation and no-asset-fetch behavior; no catalogue request was made.
- SCL keep classes 4/5/6, cloud/shadow/cirrus/snow/nodata masking across reflectance bands, grid mismatch rejection, index and temporal mask propagation, existing RF input masking, nodata outputs and ledger regression.
- Phase 4C/4D metered transport, COG decoding, byte-cap, resume and CLI regression tests.

## Limitations of verification

- The map renders in Streamlit AppTest and its selection handler is unit-tested. A real browser click was not automated in this run.
- No public STAC request, COG request, imagery download or live acquisition was performed.
- Existing pilot image/model/index products are precomputed; no new pilot-wide RF run or AP validation was produced.
- The current RF pilot class raster has no cotton-class pixels; relative spectral candidate components are shown in a distinct layer and are not model detections.
- Streamlit’s chart path emits a pandas deprecation warning from the installed library; it does not prevent rendering or raise an app exception.
