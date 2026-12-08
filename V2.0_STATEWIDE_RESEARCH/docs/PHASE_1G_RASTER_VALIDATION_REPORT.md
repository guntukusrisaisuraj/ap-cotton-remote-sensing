# AP COTTON DETECTION SYSTEM V2.0 — PHASE 1G DOWNLOAD & RASTER VALIDATION REPORT

**Report Version:** `2.0.0-phase1g`  
**Implementation Status:** `IMPLEMENTED_AND_UNIT_TESTED — AWAITING COMPLETED PHASE 1F EXPORTS`  
**Validated Products Count:** `0 / 20` (awaiting Phase 1F export completion and local GeoTIFF staging)  
**Validation JSON Path:** [`geospatial/outputs/phase1g_raster_validation.json`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1g_raster_validation.json)  
**Inventory CSV Path:** [`geospatial/outputs/phase1g_raster_inventory.csv`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1g_raster_inventory.csv)  
**Checksums File Path:** [`geospatial/outputs/phase1g_checksums.sha256`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1g_checksums.sha256)

---

## 1. Phase 1G Architecture & Strict Validation Pipeline

Phase 1G is implemented in [`phase1_master_pipeline.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/satellite/phase1_master_pipeline.py#L1870-L2379) (`download_and_validate_phase1g_products`, `compute_clipped_polygon_valid_pixel_fraction`, `verify_10m_20m_spatial_consistency`) and [`raster_validator.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/raster/raster_validator.py).

### Directory Organization
Recovered GeoTIFFs are staged atomically via `.part` temporary files ([`download_adapter.py`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/processing/raster/download_adapter.py)) and organized into:
`geospatial/outputs/rasters/{tile_id}/{temporal_window}/{product_resolution}/{output_filename}`

### Comprehensive 12-Point Raster Validation Suite
Every downloaded GeoTIFF must pass all of the following checks before its database lifecycle state can transition from `VALIDATING` to `VALIDATED`:
1. **Prerequisite Export Completion Check:** Product must be in `EXPORT_COMPLETED` (or retrying from `DOWNLOAD_PENDING` / `DOWNLOAD_FAILED` / `VALIDATION_FAILED`).
2. **Physical File & Non-Zero Size Verification:** File must exist on disk with `file_size_bytes > 0`.
3. **Actual Byte-Stream SHA-256 Checksum:** 64-character lowercase hex SHA-256 computed over the complete local file (`compute_file_sha256`) and written to [`phase1g_checksums.sha256`](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/phase1g_checksums.sha256).
4. **CRS Verification:** Exact match with `EPSG:32644` (`WGS 84 / UTM Zone 44N`).
5. **Band Count & Band Order Verification:**
   - `10m`: Exactly 4 bands (`B2`, `B3`, `B4`, `B8`).
   - `20m`: Exactly 6 bands (`B5`, `B6`, `B7`, `B8A`, `B11`, `B12`).
6. **Pixel Resolution & Affine Transform Verification:** Exact `10.0 m × 10.0 m` or `20.0 m × 20.0 m` pixel size with north-up orientation and exact dimensions matching the approved Phase 1E manifest (`expected_width × expected_height`).
7. **NoData & Finite Value Verification:** Rejects rasters where `valid_pixel_fraction == 0.0` (all-NoData) or below threshold.
8. **Constant-Value Raster Rejection:** Rejects corrupted exports where `min == max` (`std == 0.0`) across any spectral band.
9. **Clipped Polygon Valid-Pixel Coverage (`compute_clipped_polygon_valid_pixel_fraction`):** Rasterizes the authoritative `EPSG:6933` clipped tile polygon transformed into `EPSG:32644` (`rasterio.features.geometry_mask`) and measures the valid-pixel fraction **strictly inside the clipped Andhra Pradesh polygon**. This ensures that for partial border tiles like Chittoor (`AP_TILE_R0001_C0015`, `5,783.9568 ha`, `57.84%` of bounding box), NoData pixels outside the state border are never miscounted as missing data inside Andhra Pradesh, and bounding-box pixels outside the state border are never counted as Andhra Pradesh land.
10. **Dual 10m / 20m Spatial Consistency (`verify_10m_20m_spatial_consistency`):** Verifies that for every `(tile_id, temporal_window)` pair, the `10m` and `20m` rasters share the exact same CRS, bounding box `(left, bottom, right, top)` within `1 mm`, and exact `2:1` pixel dimensions (`width_10m == 2 × width_20m`, `height_10m == 2 × height_20m`).

---

## 2. Exact Command to Execute Phase 1G Validation (After Exports Complete)

Once Phase 1F polling reports `EXPORT_COMPLETED` and the exported GeoTIFFs have been synced/downloaded from Google Drive folder `AP_Cotton_V2_Sentinel2_Pilot` into a local staging directory (e.g., `D:\Downloads\AP_Cotton_V2_Sentinel2_Pilot`):

```powershell
& "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe" "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\scripts\run_phase1_master_pipeline.py" phase1g-validate --manifest-sha256 <APPROVED_MANIFEST_SHA256> --staging-dir "D:\Downloads\AP_Cotton_V2_Sentinel2_Pilot"
```
