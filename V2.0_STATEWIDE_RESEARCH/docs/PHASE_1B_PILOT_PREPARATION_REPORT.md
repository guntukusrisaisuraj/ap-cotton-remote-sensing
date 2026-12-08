# AP COTTON DETECTION SYSTEM V2.0 — PHASE 1B EARTH ENGINE PILOT PREPARATION REPORT

**Report Date:** 2026-11-10T16:19:38+05:30  
**Project Root (`$ROOT`):** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system`  
**V2.0 Workspace (`$V2`):** `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH`  
**Pilot Prerequisite Gate Status:** **BLOCKED** (Authoritative AP boundaries exist and are verified, but no statewide AP tile grid GeoPackage exists in `V2.0_STATEWIDE_RESEARCH\geospatial\outputs\`).  
**Software & Runner Readiness:** **READY** (`processing\satellite\pilot_workflow.py` and `geospatial\scripts\run_phase1b_ee_pilot.py` implemented and verified with 24 offline unit/integration tests; `22 passed, 2 skipped, 0 failed`).

---

## 1. Actual Prerequisites Found on Disk

| Prerequisite | Status | Details / Exact Path |
|---|---|---|
| 1. Authoritative AP State Boundary | **VERIFIED** | `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\data\reference_boundaries\andhra_pradesh_state_geoboundaries_2021.geojson` (`2,239,744` bytes, `EPSG:4326`, 1 valid `MultiPolygon`). |
| 2. Authoritative AP District Boundaries | **VERIFIED** | `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\data\reference_boundaries\andhra_pradesh_districts_geoboundaries_2021.geojson` (`582,627` bytes, `EPSG:4326`, 14 valid district features: `Prakasam`, `Krishna`, `East Godavari`, `Visakhapatnam`, `Sri Potti Sriramulu Nellore`, `Chittoor`, `Srikakulam`, `Kurnool`, `Guntur`, `Vizianagaram`, `Anantapur`, `West Godavari`, `Kadapa(YSR)`, `Yanam`). |
| 3. Verified AP Boundary Geometry & Area | **VERIFIED** | Topologically valid (`is_valid = True`). Equal-area (`EPSG:6933`) area = `163,153,843,981.60 m2` (`16,315,384.40 ha`); Projected metric (`EPSG:32644`) area = `163,236,009,804.24 m2` (`16,323,600.98 ha`). |
| 4. Valid AP Tile Grid GeoPackage | **MISSING (`BLOCKED`)** | Checked `V2.0_STATEWIDE_RESEARCH\geospatial\outputs\statewide_tile_grid_v2.gpkg` and `statewide_tile_grid.gpkg` — **neither file exists on disk**. Per strict instructions ("Do not invent administrative boundaries or tile geometries. If the boundary or tile grid is unavailable, report BLOCKED and specify the exact missing input"), no tile grid was fabricated. |
| 5. Unique Tile IDs and Tile Geometries | **MISSING (`BLOCKED`)** | Blocked pending generation or placement of a verified AP tile grid GeoPackage (`statewide_tile_grid_v2.gpkg`) containing unique `tile_id` values and valid polygonal geometries. |
| 6. Documented Pilot Area & Date Window | **CONFIGURED** | Max 5 tiles (`MAX_PILOT_TILES = 5`), collection `COPERNICUS/S2_SR_HARMONIZED`, Kharif cotton window `2024-09-01` to `2024-11-30` (or full season `2024-06-01` to `2024-12-31`), max scene cloud cover `60.0%`. |

---

## 2. Files Created & Modified Inside `V2.0_STATEWIDE_RESEARCH`

| Relative Path (from `$V2`) | Action | Size (Bytes) | Purpose |
|---|---|---:|---|
| `processing\satellite\pilot_workflow.py` | Created | 29,634 | Implements `check_pilot_prerequisites()`, `LiveEarthEngineBackendAdapter`, `prepare_pilot_exports()` (hard-capped at 5 tiles), `submit_approved_pilot_exports()` (requires explicit `user_approved=True`), `update_export_task_statuses_from_ee()`, and `recover_and_validate_pilot_tile()`. |
| `processing\satellite\__init__.py` | Modified | 1,750 | Exports Phase 1B pilot workflow symbols alongside Phase 1A pipeline functions. |
| `geospatial\scripts\run_phase1b_ee_pilot.py` | Created | 13,517 | Dedicated CLI runner supporting `check-prereqs`, `probe-ee`, `prepare-pilot`, `submit-pilot`, `poll-tasks`, and `validate-local`. |
| `tests\unit\test_phase1b_pilot_workflow.py` | Created | 6,625 | Unit tests for missing tile grid `BLOCKED` status, 5-tile hard cap, offline live-adapter block, unapproved submission rejection, and dual-product (`10m` + `20m`) local validation gate. |
| `docs\PHASE_1B_PILOT_PREPARATION_REPORT.md` | Created | This file | Phase 1B pilot preparation report and PowerShell operator guide. |

---

## 3. Pilot Export Design & Safeguards

### 3.1 Separate 10m and 20m Products
For each pilot tile (maximum `5` tiles), `prepare_pilot_exports()` generates two independent export configurations preserving native spatial resolution:
- **10m Product (`10m`):** Bands `["B2", "B3", "B4", "B8"]`, `scale = 10.0` meters, `crs = "EPSG:32644"`, filename `<tile_id>_S2_SR_10m_<start>_<end>.tif`.
- **20m Product (`20m`):** Bands `["B5", "B6", "B7", "B8A", "B11", "B12"]`, `scale = 20.0` meters, `crs = "EPSG:32644"`, filename `<tile_id>_S2_SR_20m_<start>_<end>.tif`.

### 3.2 Cloud & Shadow Masking (SCL + Verified QA60)
- **SCL Masking:** Excludes classes `0` (No Data), `1` (Saturated/Defective), `3` (Cloud Shadows), `8` (Cloud Medium Prob), `9` (Cloud High Prob), `10` (Thin Cirrus), and `11` (Snow/Ice). Retains `4` (Vegetation) and `5` (Bare Soils). Class `6` (Water), Class `2` (Dark Area Pixels), and Class `7` (Unclassified) remain configurable via `SCLMaskPolicy` and are explicitly documented in the export manifest.
- **QA60 Bitmask:** Checks whether `QA60` is actually present in the filtered collection (`qa60_available`) before applying bitwise masking for bit `10` (`1024`, opaque clouds) and bit `11` (`2048`, cirrus).

### 3.3 Separation of Stages & Safeguards
1. **Export Preparation (`prepare-pilot`):** Inspects collection metadata, builds export specifications for at most 5 tiles, records `BLOCKED` (awaiting user approval) in SQLite, and writes `phase1b_pilot_export_manifest.json`. Never starts Earth Engine tasks.
2. **User-Approved Submission (`submit-pilot`):** Refuses to run unless `--enable-live-ee` and `--confirm-submit` are explicitly passed by the user. Enforces `len(tile_plans) <= 5`.
3. **Task Monitoring (`poll-tasks`):** Polls `ee.batch.Task.list()` and transitions completed EE tasks to `EXPORT_COMPLETED` in `export_tasks`. Never marks a product `DOWNLOADED` or `VALIDATED` from EE task completion alone.
4. **Local Download & Raster Validation (`validate-local`):** Stages downloaded GeoTIFFs from a local folder, runs `validate_raster_product()`, computes 64-character `hashlib.sha256()` digests, refuses to overwrite existing validated rasters, and marks a tile `VALIDATED` only when **both** its `10m` and `20m` products pass local Rasterio validation.

---

## 4. Exact PowerShell Commands for the User

```powershell
# 0. Set verified workspace variables
$ROOT = "D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
$V2   = "$ROOT\V2.0_STATEWIDE_RESEARCH"
$PY   = "$V2\.venv_gis\Scripts\python.exe"

# 1. Verify V1.0 protected files (113 files) before running any commands
& $PY "$V2\geospatial\scripts\verify_protected.py"

# 2. Check Earth Engine authentication & initialize Earth Engine in your normal PowerShell session
#    (Optional: pass --project YOUR_GCP_PROJECT_ID if required by your Earth Engine account)
& $PY "$V2\geospatial\scripts\run_phase1b_ee_pilot.py" probe-ee --enable-live-ee --start-date 2024-09-01 --end-date 2024-11-30

# 3. Check pilot prerequisites (boundaries + tile grid GeoPackage)
& $PY "$V2\geospatial\scripts\run_phase1b_ee_pilot.py" check-prereqs --max-tiles 5 --start-date 2024-09-01 --end-date 2024-11-30

# 4. Prepare the 5-tile pilot manifest (once a verified tile grid GPKG is provided via --tile-grid or placed at
#    $V2\geospatial\outputs\statewide_tile_grid_v2.gpkg). This does NOT submit exports.
& $PY "$V2\geospatial\scripts\run_phase1b_ee_pilot.py" prepare-pilot `
    --run-id PHASE1B_PILOT_RUN_001 `
    --tile-grid "$V2\geospatial\outputs\statewide_tile_grid_v2.gpkg" `
    --max-tiles 5 `
    --start-date 2024-09-01 `
    --end-date 2024-11-30 `
    --enable-live-ee

# 5. Review the prepared export manifest before submitting
Get-Content "$V2\geospatial\outputs\phase1b_pilot_export_manifest.json"

# 6. Submit the 5-tile pilot exports ONLY after reviewing and confirming
& $PY "$V2\geospatial\scripts\run_phase1b_ee_pilot.py" submit-pilot `
    --manifest "$V2\geospatial\outputs\phase1b_pilot_export_manifest.json" `
    --enable-live-ee `
    --confirm-submit

# 7. Poll live Earth Engine export task status (updates DB to EXPORT_COMPLETED when Drive export finishes)
& $PY "$V2\geospatial\scripts\run_phase1b_ee_pilot.py" poll-tasks `
    --run-id PHASE1B_PILOT_RUN_001 `
    --enable-live-ee

# 8. After downloading the exported 10m and 20m GeoTIFFs from Google Drive folder
#    'AP_Cotton_V2_Sentinel2_Pilot' into "$V2\geospatial\outputs\drive_downloads",
#    run local Rasterio validation, SHA-256 checksum computation, and SQLite status update:
& $PY "$V2\geospatial\scripts\run_phase1b_ee_pilot.py" validate-local `
    --manifest "$V2\geospatial\outputs\phase1b_pilot_export_manifest.json" `
    --staging-dir "$V2\geospatial\outputs\drive_downloads" `
    --outputs-dir "$V2\geospatial\outputs"

# 9. Re-verify V1.0 protected files after pilot operations
& $PY "$V2\geospatial\scripts\verify_protected.py"
```
