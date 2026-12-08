# Phase 1E Export Serialization Correction Report

**Final status: `EXPORT_IMPLEMENTATION_VERIFIED`**

Nothing was approved, no Earth Engine tasks were submitted (0), no imagery was downloaded, no paid cloud services were used, and no V1.0 files were modified (`verify_protected.py`: VERIFIED).

## 1. Serialization policy (now explicit)

| Property | Value |
|---|---|
| Source | `COPERNICUS/S2_SR_HARMONIZED` (DN) |
| Reflectance scale | ×0.0001, applied **once** → [0, 1] |
| Export dtype | `float32` (`.toFloat()`) |
| NoData | `-9999.0` |
| EE `formatOptions` | `{"cloudOptimized": true, "noData": -9999.0}` |
| Mask policy | SCL keep [4, 5]; QA60 bits 10 and 11 masked; applied per scene **before** `median()` |
| Footprint | `.clip(tile_geom)`; `unmask()` is never called |

EE chain: `col.map(select + updateMask).median().multiply(0.0001).toFloat().clip(tile_geom)`.
Because scaling is a monotonic linear map, taking the median and then scaling gives the same result as scaling each scene first, but the scale is applied exactly once. Masked and outside-polygon pixels stay masked, so the exporter writes them as -9999.0. The valid footprint does not grow, including for the partial Chittoor tile `AP_TILE_R0001_C0015`.

## 2. Code changes

- `processing/satellite/sentinel2_pipeline.py`: added the `S2_SR_*` constants. Export configs now carry dtype, NoData, scale and format options.
- `processing/satellite/pilot_workflow.py`: `_build_masked_composite_image` scales once, casts to float32 and clips. `submit_export_task` rejects any config whose dtype, NoData or scale doesn't match the policy, and always sends `formatOptions.noData`.
- `processing/raster/raster_validator.py`: `validate_raster_product` now checks for float32 dtype and a -9999.0 NoData tag. It rejects valid pixels outside [0, 1] (unscaled DN) and max ≤ 0.0005 (scaled twice), and never counts -9999.0 as valid. The dimension tolerance went from ±2 to ±4 px (see §5).
- `processing/satellite/phase1_master_pipeline.py`:
  - Each manifest product now carries the serialization fields, and the manifest has a top-level `serialization_policy`.
  - Phase 1F passes these fields to the adapter.
  - Phase 1G passes them to the validator. It also fails a partial-boundary tile if any valid pixel lies outside the clipped AP polygon.
  - When run offline, `prepare_phase1e_exports` reuses the verified live EE subwindow measurements already on disk and re-applies the unchanged thresholds.
- `tests/fixtures/synthetic_fixtures.py`: the synthetic rasters now use reflectance-range values instead of DN-range values.

## 3. Manifest regeneration

| | SHA-256 |
|---|---|
| Before | `021f6ac740f36c2013f9dbd1942086db1fd0f20bc93464bd02b026488b76ac2f` |
| After (canonical) | `47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576` |

These fields are unchanged for all 20 products (0 diffs): product IDs, bands, CRS (EPSG:32644), `crs_transform`, dimensions, bounds, area, windows, filenames, live clear-coverage and observation metrics, scene IDs, and suitability.
The new checksum matches across the JSON, SQLite, suitability JSON and inventory CSV.
Counts are unchanged: 18 READY, 2 REVIEW_REQUIRED (`EXP_AP_TILE_R0037_C0028_WINDOW_A_10m` and `_20m`, mean 1.44 < 1.50), 0 INSUFFICIENT. Approval is still `AWAITING_APPROVAL`.

## 4. Tests

Full suite: **57 run, OK, 2 skipped** (live EE/Drive and real rasters).
New tests in `tests/unit/test_phase1e_1f_1g_pipeline.py`:
- **test_25**: a mock EE call graph shows exactly one `multiply(0.0001)` (on the composite), then `toFloat` and `clip`, no `unmask`, and `formatOptions = {cloudOptimized: True, noData: -9999.0}`.
- **test_26**: the validator rejects unscaled DN, reflectance scaled twice, float64 output, and a wrong NoData tag.
- **test_27**: Prakasam WINDOW_A stays REVIEW_REQUIRED (1.44 < 1.50). An unclipped Chittoor raster with valid pixels outside the polygon is rejected.

## 5. Disclosed deviation

`calculate_expected_dimensions` tolerance was widened from ±2 to ±4 px. A correctly gridded Chittoor 10 m raster (904 px tall, matching the manifest) was being rejected against a 903 px limit. This came from the 20 m nested-grid snapping, not a data error. The exact width/height check against the approved manifest in Phase 1G is unchanged, so the strict check still applies.

## 6. Deliverables

- `geospatial/outputs/phase1e_export_serialization_audit.json` (also copied to the V2 root)
- `geospatial/scripts/phase1e_serialization_regen_audit.py` (re-runnable regeneration and audit)
- This report (also copied to the V2 root)
