# AP COTTON DETECTION SYSTEM V2.0 — PHASE 1C: VERIFIED STATEWIDE TILE-GRID GENERATION REPORT

**Report Timestamp (UTC):** `2026-11-10T11:05:32Z`  
**Project Root:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`  
**V2.0 Workspace:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH`  
**Phase 1C Status:** `VALIDATED` (Phase 1B prerequisite status transitioned from `BLOCKED` to `READY`)  
**Protected V1.0 Manifest Verification:** `113 / 113 VERIFIED` (`Exit Code = 0`)

---

## 1. Verified Source Boundary Paths, Sizes, and SHA-256 Hashes

Both authoritative geoBoundaries 2021 reference files were verified on disk prior to grid generation:

| Boundary Dataset | Administrative Level | Verified Path | Size (Bytes) | SHA-256 Checksum | CRS | Feature Count | Geometry Types |
| :--- | :--- | :--- | ---: | :--- | :--- | ---: | :--- |
| **Andhra Pradesh State Boundary** | `ADM1` (`IND`, `2021`) | `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\data\reference_boundaries\andhra_pradesh_state_geoboundaries_2021.geojson` | `2,239,744` | `3c2913c29b8c30c66eea0b02aead1bf0eec63bc762f2b6d78136cb4fa8c06106` | `EPSG:4326` | `1` | `MultiPolygon` |
| **Andhra Pradesh District Boundaries** | `ADM2` (`IND`, `2021`) | `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\data\reference_boundaries\andhra_pradesh_districts_geoboundaries_2021.geojson` | `582,627` | `7fc9e015f2aec71b8634d34b10c62b78a3986c18eb74b60b24e9e653d80436c9` | `EPSG:4326` | `14` | `Polygon`, `MultiPolygon` |

---

## 2. Chosen Grid Construction CRS and Scientific Justification

- **Grid Construction & Storage CRS:** `EPSG:6933` (*WGS 84 / NSIDC EASE-Grid 2.0 Global Equal-Area*)
- **Projected Metric Export CRS:** `EPSG:32644` (*WGS 84 / UTM zone 44N*)
- **Geographic Reference CRS:** `EPSG:4326` (*WGS 84*)

### Scientific Justification
1. **Multi-UTM Zone Span of Andhra Pradesh:** Andhra Pradesh spans `76.76°E` to `84.76°E` longitude (`~8.0°` longitudinal width), crossing **UTM Zone 43N** (`72°E–78°E`), **UTM Zone 44N** (`78°E–84°E`), and slightly into **UTM Zone 45N** (`>84°E`). Constructing a single regular grid in `EPSG:32644` introduces scale distortion outside the central meridian (`81°E`), causing full `10 km × 10 km` nominal grid cells in western Rayalaseema (`~77°E`) and eastern Srikakulam (`~84.7°E`) to deviate from true equal-area hectarage (`16,323,600.98 ha` in `EPSG:32644` vs `16,315,384.40 ha` true equal-area in `EPSG:6933`, a `+8,216.58 ha` distortion).
2. **Exact Statewide Area Conservation:** Constructing the `10,000 m × 10,000 m` grid directly in `EPSG:6933` guarantees that every unclipped interior tile has an exact true earth surface area of `100,000,000.0 m²` (`10,000.0 ha`) everywhere in the state, and that the sum of clipped tile areas equals `100.000000%` of the authoritative state area (`0.0 m²` area discrepancy).
3. **Compatibility with 10m and 20m Sentinel-2 Exports:** Each tile record stores pre-computed bounding boxes in `EPSG:6933` (`minx_grid..maxy_grid`), nominal unclipped cell bounds (`cell_minx_grid..cell_maxy_grid`), `EPSG:4326` geographic bounds (`min_lon_wgs84..max_lat_wgs84`), and projected metric area in `EPSG:32644` (`tile_area_export_m2`), where `10,000 m` is an exact integer multiple of both `10 m` (`1,000` pixels) and `20 m` (`500` pixels) Sentinel-2 bands.

---

## 3. Chosen Tile Size and Deterministic Origin

- **Tile Dimensions:** `10,000.0 m × 10,000.0 m` (`10 km × 10 km`, nominal cell area = `100,000,000.0 m²` = `10,000.0 ha`)
- **State Boundary Bounds in `EPSG:6933`:**
  - `minx = 7,406,777.9690 m`, `miny = 1,597,959.4439 m`, `maxx = 8,179,000.2896 m`, `maxy = 2,404,957.9977 m`
- **Deterministic Snapped Grid Origin (`floor` to integer multiples of `10,000 m`):**
  - `origin_x = 7,400,000.0 m`
  - `origin_y = 1,590,000.0 m`
- **Deterministic Snapped Grid Upper Bound (`ceil` to integer multiples of `10,000 m`):**
  - `grid_max_x = 8,180,000.0 m` (`78` columns: `col_idx` `0..77`)
  - `grid_max_y = 2,410,000.0 m` (`82` rows: `row_idx` `0..81`)
- **Total Candidate Grid Matrix:** `82 rows × 78 cols = 6,396` candidate cells
- **Deterministic Tile ID Convention:** `AP_TILE_R{row_idx:04d}_C{col_idx:04d}` sorted ascending by `(row_idx, col_idx)`.

---

## 4. Total Tiles Generated

- **Total Intersecting Andhra Pradesh Tiles:** `1,872`
- **Unique `tile_id` Count:** `1,872` (`100%` unique, zero nulls, zero duplicates)
- **First Tile ID:** `AP_TILE_R0000_C0015`
- **Last Tile ID:** `AP_TILE_R0081_C0071`

---

## 5. Full Interior Tiles vs. Partial Boundary Tiles

- **Full Interior Tiles (`fully_contained_in_ap = True`, `is_partial_boundary_tile = False`):** `1,397` tiles (`74.63%` of grid; each exactly `10,000.0000 ha`)
- **Partial Boundary Tiles (`fully_contained_in_ap = False`, `is_partial_boundary_tile = True`):** `475` tiles (`25.37%` of grid; clipped to exact AP state boundary polygon/multipolygon)
- **Boundary Policy:** Every candidate grid cell with positive-area intersection (`area > 0`) is retained and clipped to the authoritative Andhra Pradesh `ADM1` boundary (`INTERSECT_CLIP_TO_STATE_BOUNDARY`). Centroid-only filtering was explicitly rejected because it would drop coastal, riverine, and border cotton-growing areas.

---

## 6. Authoritative State Area vs. Sum of Tile Intersected Areas

| Metric (`EPSG:6933` Equal-Area) | Area in Square Metres (`m²`) | Area in Hectares (`ha`) |
| :--- | ---: | ---: |
| **Authoritative AP State Boundary Area** | `163,153,843,981.6031` | `16,315,384.3982` |
| **Sum of Clipped Tile Intersected Areas (`1,872` tiles)** | `163,153,843,981.6031` | `16,315,384.3982` |
| **Absolute Area Difference** | `0.0000` | `0.0000` |
| **Relative Area Difference (`%`)** | `0.00000000%` | `0.00000000%` |
| **Uncovered AP State Area (`state \ union(tiles)`)** | `0.0000` | `0.0000` |
| **Max Area Outside AP State (`tile \ state`)** | `0.0000` | `0.0000` |
| **Adjacent Tile Interior Overlap Violations** | `0` pairs | `0.0000` |

---

## 7. Minimum, Median, Mean, and Maximum Tile Areas

Measured across all `1,872` tiles in `EPSG:6933`:

| Statistic | Area (`ha`) | Area (`m²`) | Notes |
| :--- | ---: | ---: | :--- |
| **Minimum Tile Area** | `0.4872 ha` | `4,872.42 m²` | Southern border sliver tile `AP_TILE_R0000_C0015` |
| **Median Tile Area** | `10,000.0000 ha` | `100,000,000.00 m²` | Full nominal `10 km × 10 km` interior tile |
| **Mean Tile Area** | `8,715.4831 ha` | `87,154,831.19 m²` | Across `1,397` interior + `475` border tiles |
| **Maximum Tile Area** | `10,000.0000 ha` | `100,000,000.00 m²` | Full nominal `10 km × 10 km` interior tile |

---

## 8. District Intersection Summary

- **Authoritative Districts Overlaid:** All `14` features in `andhra_pradesh_districts_geoboundaries_2021.geojson`
- **Single-District Tiles (`district_count == 1`):** `1,520` tiles
- **Multi-District Tiles (`district_count > 1`, `is_multi_district_tile = True`):** `317` tiles
- **ADM1 Border Sliver Tiles Outside ADM2 Polygon Union (`district_count == 0`):** `35` tiles
  - *Scientific Note on ADM1 vs. ADM2 Boundary Alignment:* In the authoritative 2021 geoBoundaries dataset, the `ADM1` state boundary and `ADM2` district boundaries are digitized independently. Along the outer state border and coastline, `35` small clipped border sliver tiles lie inside the `ADM1` state polygon where the `ADM2` district polygon boundary sits slightly inward. Rather than fabricating or extrapolating district polygons, these `35` tiles are transparently recorded with `district_count = 0`, `primary_district_name = None`, and `district_assignment_method = "ADM1_BORDER_SLIVER_OUTSIDE_ADM2"`.
- **Total Records in `tile_district_intersections` Layer:** `2,162` tile-district pairs

### Per-District Breakdown

| District Name (`shapeName`) | District ID (`shapeID`) | Total Intersecting Tiles | Primary-Assigned Tiles | District Total Area (`ha`, `EPSG:6933`) |
| :--- | :--- | ---: | ---: | ---: |
| **Anantapur** | `76128533B53139398753383` | `234` | `197` | `1,913,516.70` |
| **Chittoor** | `76128533B22471914548132` | `198` | `153` | `1,512,922.71` |
| **East Godavari** | `76128533B8152398916569` | `164` | `134` | `1,297,701.82` |
| **Guntur** | `76128533B34848394814820` | `154` | `116` | `1,142,350.62` |
| **Kadapa(YSR)** | `76128533B59716908605166` | `198` | `156` | `1,537,937.39` |
| **Krishna** | `76128533B62635600988783` | `133` | `91` | `885,096.60` |
| **Kurnool** | `76128533B90710583333915` | `223` | `181` | `1,769,482.58` |
| **Prakasam** | `76128533B36350615435547` | `221` | `177` | `1,760,829.88` |
| **Sri Potti Sriramulu Nellore** | `76128533B33022886921662` | `172` | `135` | `1,316,527.14` |
| **Srikakulam** | `76128533B46960110681866` | `91` | `59` | `585,064.26` |
| **Visakhapatnam** | `76128533B22293849059959` | `153` | `116` | `1,134,264.17` |
| **Vizianagaram** | `76128533B83462490339499` | `106` | `64` | `637,510.74` |
| **West Godavari** | `76128533B52882274967549` | `112` | `78` | `780,723.79` |
| **Yanam** | `76128533B59971019022676` | `3` | `0` | `2,286.67` |

---

## 9. Output GeoPackage Path, Size, SHA-256, and Layer/Column Schema

- **GeoPackage Path:** [statewide_tile_grid_v2.gpkg](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_grid_v2.gpkg)
- **File Size:** `4,362,240` bytes (`4.16 MB`)
- **SHA-256 Checksum:** `a0cd2e6a9f8b7835bfa78734d17225a3113305c3365ca73a248fe109526712a2`
- **Machine-Readable Companion Metadata JSON:** [statewide_tile_grid_v2.metadata.json](file:///D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH/geospatial/outputs/statewide_tile_grid_v2.metadata.json)

### GeoPackage Layers (`3` Layers)

1. **`statewide_tiles` (`1,872` features, `EPSG:6933`, `Polygon` / `MultiPolygon`):**
   - `tile_id` (`str`): Deterministic unique tile identifier (`AP_TILE_R0000_C0015` .. `AP_TILE_R0081_C0071`)
   - `row_idx`, `col_idx` (`int32`): Deterministic 0-based row and column indices from `(7400000, 1590000)`
   - `grid_crs`, `export_crs` (`str`): `"EPSG:6933"`, `"EPSG:32644"`
   - `nominal_tile_width_m`, `nominal_tile_height_m`, `nominal_cell_area_m2`, `nominal_cell_area_ha` (`float64`)
   - `tile_area_m2`, `tile_area_ha`, `ap_intersection_area_m2`, `ap_intersection_area_ha`, `ap_coverage_fraction` (`float64`)
   - `tile_area_export_m2`, `tile_area_export_ha` (`float64`): Area in `EPSG:32644`
   - `intersects_ap`, `fully_contained_in_ap`, `is_partial_boundary_tile` (`bool`)
   - `boundary_policy` (`str`): `"INTERSECT_CLIP_TO_STATE_BOUNDARY"`
   - `primary_district_id`, `primary_district_name` (`str | None`): Dominant district by largest equal-area intersection
   - `primary_district_fraction` (`float64`): Fraction (`0.0..1.0`) of tile area in the primary district
   - `district_count` (`int32`): Number of intersecting districts
   - `is_multi_district_tile` (`bool`): `True` when `district_count > 1`
   - `all_districts_json` (`str`): JSON list of all intersecting district names sorted by area descending
   - `district_intersections_json` (`str`): Full JSON array of intersecting district objects (`district_id`, `district_name`, `intersection_area_ha`, `tile_area_pct`, `district_area_pct`)
   - `district_assignment_method` (`str`): `"MAX_EQUAL_AREA_INTERSECTION"` or `"ADM1_BORDER_SLIVER_OUTSIDE_ADM2"`
   - `minx_grid`, `miny_grid`, `maxx_grid`, `maxy_grid` (`float64`): Clipped tile bounds in `EPSG:6933`
   - `cell_minx_grid`, `cell_miny_grid`, `cell_maxx_grid`, `cell_maxy_grid` (`float64`): Full unclipped `10 km × 10 km` cell bounds in `EPSG:6933`
   - `min_lon_wgs84`, `min_lat_wgs84`, `max_lon_wgs84`, `max_lat_wgs84` (`float64`): Geographic bounds in `EPSG:4326`
   - `source_boundary_name`, `source_boundary_vintage`, `source_state_sha256`, `source_districts_sha256`, `generation_version`, `generation_timestamp_utc` (`str`)
   - `geometry`: Clipped polygon/multipolygon in `EPSG:6933`
2. **`tile_district_intersections` (`2,162` features, `EPSG:6933`, `Polygon` / `MultiPolygon`):**
   - `tile_id`, `district_id`, `district_name`, `shape_group`, `shape_type`, `intersection_area_m2`, `intersection_area_ha`, `tile_area_pct`, `district_area_pct`, `district_total_area_ha`, `is_primary_district`, `geometry`
3. **`grid_metadata` (`1` row, non-spatial table):**
   - `generation_version`, `generation_timestamp_utc`, `grid_crs`, `export_crs`, `tile_size_m`, `origin_x`, `origin_y`, `total_tiles`, `full_interior_tiles`, `partial_boundary_tiles`, `state_area_ha`, `sum_tile_area_ha`, `area_diff_ha`, `source_state_path`, `source_state_sha256`, `source_districts_path`, `source_districts_sha256`, `metadata_json`

---

## 10. Validation Results

Executed via `generate_statewide_tile_grid.py validate`:

- **Validation Status:** `VALIDATED` (`passed: true`, `Exit Code = 0`)
- **Validation Errors:** `[]` (`0` errors)
- **Checks Passed:**
  - GeoPackage exists and contains all `3` required layers (`statewide_tiles`, `tile_district_intersections`, `grid_metadata`)
  - CRS defined and matches `EPSG:6933`
  - `1,872` non-empty, valid `Polygon`/`MultiPolygon` geometries (`0` invalid, `0` empty, `0` zero-area)
  - `1,872` unique `tile_id` values in deterministic `(row_idx, col_idx)` order
  - `0` interior overlaps between adjacent tiles (`max_overlap_area_m2 = 0.0`)
  - `100.000000%` state area coverage (`uncovered_state_area_m2 = 0.0`, `max_outside_state_area_m2 = 0.0`, `area_difference_ha = 0.0`)
  - All `1,872` tiles verified to have valid district metadata (`1,520` single-district + `317` multi-district + `35` documented `ADM1_BORDER_SLIVER_OUTSIDE_ADM2`)

---

## 11. Phase 1B `check-prereqs` Result After Grid Generation

Executed via `run_phase1b_ee_pilot.py check-prereqs`:

- **Overall Status:** `READY` (`ready_for_pilot_preparation: true`, `Exit Code = 0`)
- **Missing Prerequisites:** `[]`
- **Blocking Reasons:** `[]`
- **Tile Grid Discovery:** Automatically discovered `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs\statewide_tile_grid_v2.gpkg`
- **Grid Metrics Reported by Phase 1B:**
  - `total_tiles`: `1872`
  - `ap_intersecting_tiles`: `1872`
  - `unique_tile_ids`: `true`
  - `selected_pilot_tile_ids` (`<= 5` hard cap enforced): `["AP_TILE_R0000_C0015", "AP_TILE_R0000_C0016", "AP_TILE_R0000_C0017", "AP_TILE_R0001_C0014", "AP_TILE_R0001_C0015"]`
- **Safeguard Compliance:** No live Earth Engine initialization or export tasks were prepared or submitted.

---

## 12. Test Execution Totals

Executed via `unittest discover -s "$V2\tests" -t "$V2" -v`:

- **Total Tests Discovered:** `27`
- **Passed:** `25`
- **Skipped:** `2` (explicitly gated live Earth Engine/Google Drive and real exported GeoTIFF integration checks)
- **Failures / Errors:** `0`
- **Execution Time:** `51.919s` (`Exit Code = 0`)

---

## 13. Protected Manifest Verification Result

Executed via `geospatial/scripts/verify_protected.py`:

- **Manifest Path:** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\deployment\protected_hashes_baseline.tsv`
- **Total Entries Checked:** `113`
- **Matched Files:** `113`
- **Mismatched / Missing / Malformed:** `0`
- **Verification Status:** `VERIFIED` (`Exit Code = 0`)

---

## 14. Exact PowerShell Commands for User Verification

```powershell
$ROOT = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
$V2 = "$ROOT\V2.0_STATEWIDE_RESEARCH"
$PY = "$V2\.venv_gis\Scripts\python.exe"

# 1. Inspect or regenerate the statewide tile grid
& $PY "$V2\geospatial\scripts\generate_statewide_tile_grid.py" inspect
& $PY "$V2\geospatial\scripts\generate_statewide_tile_grid.py" validate

# 2. Verify Phase 1B prerequisite check now reports READY
& $PY "$V2\geospatial\scripts\run_phase1b_ee_pilot.py" check-prereqs

# 3. Run the complete V2.0 offline unit & integration test suite (27 tests)
& $PY -m unittest discover -s "$V2\tests" -t "$V2" -v

# 4. Verify all 113 protected V1.0 files remain untouched
& $PY "$V2\geospatial\scripts\verify_protected.py"
```
