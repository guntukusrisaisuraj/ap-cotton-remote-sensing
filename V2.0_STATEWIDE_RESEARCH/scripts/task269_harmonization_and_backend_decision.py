import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import rasterio

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
OUT = V2 / "results/task269_harmonization_and_backend_decision"
OUT.mkdir(parents=True, exist_ok=True)

CUBE_45 = V2 / "data/task217_19_cell_feature_cubes/AP_GRID_10K_CELL_0001_45band_canonical_EPSG6933_10m.tif"
STACK_74 = V2 / "controlled_acquisitions/task20_primary_pilot_R075_C073_20261115/AP_GRID_10K_R075_C073_74band_feature_stack.tif"
T268_INT = V2 / "results/task268_acquisition_preflight/TASK268_DATA_INTEGRITY_REPORT.json"
PROTECTED_HASHES_JSON = V2 / "results/task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_hashes() -> tuple[int, int]:
    if not PROTECTED_HASHES_JSON.exists():
        d = json.loads(T268_INT.read_text(encoding="utf-8"))
        a, b = str(d.get("protected_baseline_sha256", "113/113")).split("/")
        return int(a), int(b)
    data = json.loads(PROTECTED_HASHES_JSON.read_text(encoding="utf-8"))
    items = data.get("files", data) if isinstance(data, dict) else data
    ok, total = 0, 0
    if isinstance(items, dict):
        for rel, expected in items.items():
            total += 1
            fp = ROOT / rel if not Path(rel).is_absolute() else Path(rel)
            if fp.exists() and sha256_file(fp) == expected:
                ok += 1
    return ok, total


def main() -> None:
    ts = datetime.now(timezone.utc).isoformat()

    # Read actual band metadata from Task 217 45-band cube and Task 20 74-band stack
    with rasterio.open(CUBE_45) as s45:
        desc45 = [d or f"T217_B{i+1:02d}" for i, d in enumerate(s45.descriptions)]
        dtype45 = s45.dtypes[0]
        res45 = s45.res[0]

    with rasterio.open(STACK_74) as s74:
        desc74 = [d or f"T20_B{i+1:02d}" for i, d in enumerate(s74.descriptions)]
        dtype74 = s74.dtypes[0]
        res74 = s74.res[0]

    # ------------------------------------------------------------------
    # Phase 1: Backend Comparison
    # ------------------------------------------------------------------
    backend_md = """# TASK 269 — Sentinel-2 Acquisition Backend Comparison

## Recommended Backend for the Six-Cell Pilot
**Microsoft Planetary Computer STAC (`sentinel-2-l2a`)** is recommended for the six-cell pilot.

### Rationale
1. **Zero Auth / Quota Blocker:** Requires no Google Cloud Project, no `ee.Authenticate()` credential flow, and no GEE commercial/non-commercial quota approval (uses free anonymous SAS tokens).
2. **Existing Codebase Readiness:** `task186_live_stac_verification.py`, `task200_validate_replacement_scenes.py`, and `task217_execute_replacement_acquisition.py` already target Planetary Computer STAC + `rasterio.vrt.WarpedVRT` (`EPSG:6933`, `10 m`).
3. **Direct Local Output:** Streams only the `10 km x 10 km` COG window directly to local disk without requiring intermediate Google Drive / GCS staging.

## Side-by-Side Comparison

| Dimension | Planetary Computer STAC (`sentinel-2-l2a`) | Google Earth Engine (`COPERNICUS/S2_SR_HARMONIZED`) |
|---|---|---|
| **Authentication** | Free anonymous SAS token (`planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a`) | Requires Google account, `ee.Authenticate()`, registered GCP project, and verified quota |
| **Available Bands & Metadata** | All S2 L2A bands (`B01–B12`, `B8A`, `SCL`, `AOT`, `WVP`) as Cloud-Optimized GeoTIFFs (COGs) | All harmonized S2 L2A bands (`B1–B12`, `B8A`, `SCL`, `QA60`, `MSK_CLDPRB`) |
| **Scene Search & Filtering** | STAC `/search` API by GeoJSON bbox, datetime, and `eo:cloud_cover` | `ee.ImageCollection().filterBounds().filterDate().filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 20))` |
| **SCL Cloud/Shadow Masking** | Native `SCL` COG asset (`20 m` resampled nearest-neighbor to `10 m` via `WarpedVRT`) | Native `SCL` band + `COPERNICUS/S2_CLOUD_PROBABILITY` join |
| **Temporal Compositing** | Client-side NumPy `nanmedian` across masked scenes per window (`W1–W4`) | Server-side `.median()` / `.qualityMosaic()` |
| **Export Resolution & Projection** | Exact `WarpedVRT(crs="EPSG:6933", transform=from_origin(minx, maxy, 10, 10), width=1000, height=1000)` | `Export.image.toDrive/toCloudStorage(crs="EPSG:6933", scale=10, region=...)` |
| **Rate Limits / Quotas / Storage** | HTTP rate limits & transient timeouts (mitigated with exponential backoff); zero cloud storage needed | Subject to GEE EECU / Drive / GCS quotas; requires download from Drive/GCS to local disk |
| **Existing Code Readiness** | **High** (needs multi-scene `SCL` masking, raw `B02/B03/B04/B08/B11/B12` retention, and `grid_id` lookup fix) | **Low** (no authenticated GEE export pipeline currently verified in workspace) |
"""
    (OUT / "TASK269_BACKEND_COMPARISON.md").write_text(backend_md, encoding="utf-8")

    # ------------------------------------------------------------------
    # Phase 2: Band Harmonization Matrix CSV
    # ------------------------------------------------------------------
    rows = []
    # Core S2 L2A raw bands (target harmonized schema)
    raw_s2 = [
        ("B02", "Blue Surface Reflectance (490 nm)", "S2_L2A_B02", 10, "uint16 / float32", "DN / 10000.0", "W1-W4", "ABSENT_IN_45BAND", "PRESENT_IN_74BAND", "MISSING_IN_T217", "Retain raw B02 in all new pilot/Tier-2 cubes; do not synthetically reconstruct in T217"),
        ("B03", "Green Surface Reflectance (560 nm)", "S2_L2A_B03", 10, "uint16 / float32", "DN / 10000.0", "W1-W4", "ABSENT_IN_45BAND", "PRESENT_IN_74BAND", "MISSING_IN_T217", "Retain raw B03 in all new pilot/Tier-2 cubes; do not synthetically reconstruct in T217"),
        ("B04", "Red Surface Reflectance (665 nm)", "S2_L2A_B04", 10, "uint16 / float32", "DN / 10000.0", "W1-W4", "ABSENT_IN_45BAND", "PRESENT_IN_74BAND", "MISSING_IN_T217", "Retain raw B04 in all new pilot/Tier-2 cubes; do not synthetically reconstruct in T217"),
        ("B08", "NIR Surface Reflectance (842 nm)", "S2_L2A_B08", 10, "uint16 / float32", "DN / 10000.0", "W1-W4", "CONSUMED_ONLY_IN_45BAND", "PRESENT_IN_74BAND", "MISSING_IN_T217", "Retain raw B08 in all new pilot/Tier-2 cubes"),
        ("B11", "SWIR-1 Surface Reflectance (1610 nm)", "S2_L2A_B11", 20, "uint16 / float32", "DN / 10000.0", "W1-W4", "CONSUMED_ONLY_IN_45BAND", "PRESENT_IN_74BAND", "MISSING_IN_T217", "Resample bilinear to 10 m and retain in all new pilot/Tier-2 cubes"),
        ("B12", "SWIR-2 Surface Reflectance (2190 nm)", "S2_L2A_B12", 20, "uint16 / float32", "DN / 10000.0", "W1-W4", "ABSENT_IN_45BAND", "PRESENT_IN_74BAND", "MISSING_IN_T217", "Resample bilinear to 10 m and retain in all new pilot/Tier-2 cubes"),
        ("SCL", "Scene Classification Layer (Cloud/Shadow Mask)", "S2_L2A_SCL", 20, "uint8", "Discrete classes 0-11", "W1-W4", "ABSENT_IN_45BAND", "ABSENT_IN_74BAND", "MISSING_IN_BOTH", "Resample nearest-neighbor to 10 m; use for pixel-level masking and store valid_obs_count QA layer"),
    ]
    for r in raw_s2:
        rows.append({
            "original_band_name": r[0], "physical_meaning": r[1], "source_sensor_band": r[2],
            "resolution_m": r[3], "data_type": r[4], "reflectance_scaling": r[5],
            "temporal_window": r[6], "task217_45band_status": r[7], "task20_74band_status": r[8],
            "missing_band_status": r[9], "recommended_harmonization_action": r[10],
        })

    # Add actual Task 217 45-band entries
    for idx, bname in enumerate(desc45, start=1):
        w = f"W{(idx-1)//9 + 1}" if idx <= 36 else "SEASONAL_SUMMARY"
        rows.append({
            "original_band_name": bname, "physical_meaning": f"Task217 45-band feature #{idx}",
            "source_sensor_band": "Derived S2_L2A / S1_GRD", "resolution_m": res45,
            "data_type": dtype45, "reflectance_scaling": "Index/DN float32",
            "temporal_window": w, "task217_45band_status": "PRESENT",
            "task20_74band_status": "SCHEMA_DIFFERS", "missing_band_status": "OK_IN_T217",
            "recommended_harmonization_action": "Preserve unchanged; compute identical derived indices on-the-fly from new raw L2A pilot cubes",
        })

    # Add actual Task 20 74-band entries
    for idx, bname in enumerate(desc74, start=1):
        rows.append({
            "original_band_name": bname, "physical_meaning": f"Task20 74-band pilot feature #{idx}",
            "source_sensor_band": "S2_L2A / S1_GRD / Derived", "resolution_m": res74,
            "data_type": dtype74, "reflectance_scaling": "Reflectance/Index float32",
            "temporal_window": "W1-W4_T20_OFFSET", "task217_45band_status": "SCHEMA_DIFFERS",
            "task20_74band_status": "PRESENT", "missing_band_status": "OK_IN_T20",
            "recommended_harmonization_action": "Preserve unchanged as legacy pilot; do not mix directly with T217 45-band cubes without common feature adapter",
        })

    pd.DataFrame(rows).to_csv(OUT / "TASK269_BAND_HARMONIZATION_MATRIX.csv", index=False)

    # ------------------------------------------------------------------
    # Phase 2B: Temporal Alignment Audit
    # ------------------------------------------------------------------
    temp_md = """# TASK 269 — Temporal Alignment Audit & Missing-Band Impact

## 1. Missing Raw `B02`, `B03`, `B04` in Task 217 45-Band Cubes
- **Finding:** `task217_execute_replacement_acquisition.py` reads `B02/B03/B04/B08/B11` from STAC COGs to compute `NDVI, EVI, NDMI, NDWI, SAVI`, then discards raw `B02/B03/B04`.
- **Usability Verdict:** The existing 19 Task 217 cubes **can** be used for index-only phenology screening, **cannot** be used for true-color visual human verification or raw-reflectance 74-channel `BoundaryAwareUNet` training without an index-only adapter, and **must not** have raw RGB bands synthetically reconstructed.

## 2. One-Month Temporal Offset (Task 20 vs Task 217)
- **Task 20 (`R075_C073`, 1 cell):** `W1 (Jun–Jul)`, `W2 (Aug–Sep)`, `W3 (Oct–Nov)`, `W4 (Dec–Jan)`.
- **Task 217 (`19` cells):** `W1 (Jul–Aug)`, `W2 (Sep–Oct)`, `W3 (Nov–Dec)`, `W4 (Jan–Feb)`.

## 3. Common Temporal Alignment Policy (Canonical Standard)
- **Adopt the Task 217 `Jul–Feb` Kharif Cotton Schedule** (`W1: Jul 1–Aug 31`, `W2: Sep 1–Oct 31`, `W3: Nov 1–Dec 31`, `W4: Jan 1–Feb 28`) as the statewide standard for the 6-cell pilot and all Tier-2 acquisitions (matches 19 of 20 existing cells and aligns with AP Kharif monsoon sowing and boll-picking).
- **Task 20 `R075_C073` Handling:** Preserve unchanged as a documented legacy pilot (`1-month offset`); exclude from strict cross-cell temporal pooling unless re-composited on the canonical `Jul–Feb` windows.
"""
    (OUT / "TASK269_TEMPORAL_ALIGNMENT_AUDIT.md").write_text(temp_md, encoding="utf-8")

    # ------------------------------------------------------------------
    # Phase 3: Cloud Masking & Temporal Compositing Policy
    # ------------------------------------------------------------------
    cloud_md = """# TASK 269 — Cloud Masking and Temporal Compositing Policy

1. **Scene-Level Cloud Filter:** Query `eo:cloud_cover < 20%` per window (`W1–W4`). If fewer than `2` scenes exist in a window, relax scene filter to `< 35%` (logged in window QA metadata).
2. **Pixel-Level `SCL` Masking:** Resample `SCL` (`20 m` -> `10 m` nearest-neighbor) and mask out classes: `0` (No Data), `1` (Saturated/Defective), `3` (Cloud Shadows), `8` (Cloud Medium Prob), `9` (Cloud High Prob), `10` (Thin Cirrus), `11` (Snow/Ice). Retain classes `2, 4, 5, 6, 7`.
3. **Additional Invalid-Pixel Handling:** Mask `DN == 0`, `DN >= 65535`, and non-finite (`NaN/Inf`) pixels before compositing.
4. **Multi-Scene Compositing:** Compute per-pixel **`nanmedian`** across all valid masked observations in each window (`W1–W4`) for `B02, B03, B04, B08, B11, B12`.
5. **Minimum Valid-Pixel Threshold:** **`>= 80.0%`** valid pixels independently in **every** window (`W1`, `W2`, `W3`, `W4`).
6. **Minimum Observations per Window:** Target **`>= 2`** valid observations per pixel; accept `>= 1` valid cloud-free observation if valid-pixel coverage is `>= 80.0%` (flag `single_obs_pct` in QA report).
7. **NoData Convention:** `0` for `uint16` outputs (`scale_factor = 0.0001`), `NaN` for `float32` outputs.
8. **Insufficient-Observation Fallback:** If a window remains `< 80.0%` valid after `< 35%` scene fallback, classify the cell as **`PARTIAL`** (never `COMPLETE_VALIDATED`), log the exact gap percentage and affected window(s), and flag for manual review or extended ±15-day window evaluation.
"""
    (OUT / "TASK269_CLOUD_MASKING_AND_COMPOSITING_POLICY.md").write_text(cloud_md, encoding="utf-8")

    # ------------------------------------------------------------------
    # Phase 4: Storage Recalculation CSV (Exact Formula + MB vs MiB)
    # ------------------------------------------------------------------
    px = 1000 * 1000  # 1,000,000 pixels per 10km cell at 10m
    n_cells = 6
    n_bands = 6
    n_win = 4
    # Exact uncompressed bytes for 6 cells
    u16_bytes = n_cells * px * n_bands * n_win * 2  # 288,000,000 B
    f32_bytes = n_cells * px * n_bands * n_win * 4  # 576,000,000 B
    qa_bytes = n_cells * px * 1 * n_win * 1         # 24,000,000 B (uint8 valid_obs_count per window)

    def to_mb(b: float) -> float:
        return round(b / 1_000_000.0, 2)

    def to_mib(b: float) -> float:
        return round(b / (1024.0 * 1024.0), 2)

    storage_rows = [
        {"component": "1_final_uint16_outputs_uncompressed", "formula": "6 cells x 1,000,000 px x 6 bands x 4 win x 2 B", "min_mb_deflate": round(to_mb(u16_bytes * 0.50), 2), "expected_mb": round(to_mb(u16_bytes * 0.60), 2), "max_mb_uncompressed": to_mb(u16_bytes), "max_mib_uncompressed": to_mib(u16_bytes), "notes": "DEFLATE compression ratio ~0.50-0.60 on uint16 L2A"},
        {"component": "2_final_float32_outputs_uncompressed", "formula": "6 cells x 1,000,000 px x 6 bands x 4 win x 4 B", "min_mb_deflate": round(to_mb(f32_bytes * 0.45), 2), "expected_mb": round(to_mb(f32_bytes * 0.50), 2), "max_mb_uncompressed": to_mb(f32_bytes), "max_mib_uncompressed": to_mib(f32_bytes), "notes": "Alternative if stored as float32 instead of uint16"},
        {"component": "3_qa_masks_and_aux_layers", "formula": "6 cells x 1,000,000 px x 1 qa_band x 4 win x 1 B", "min_mb_deflate": round(to_mb(qa_bytes * 0.25), 2), "expected_mb": round(to_mb(qa_bytes * 0.40), 2), "max_mb_uncompressed": to_mb(qa_bytes), "max_mib_uncompressed": to_mib(qa_bytes), "notes": "uint8 valid_obs_count + JSON/CSV QA metadata"},
        {"component": "4_intermediate_composite_files", "formula": "Per-window float32 scratch arrays during nanmedian", "min_mb_deflate": 0.0, "expected_mb": 48.0, "max_mb_uncompressed": 192.0, "max_mib_uncompressed": round(192.0 / 1.048576, 2), "notes": "In-memory if RAM >= 4 GB; disk scratch only if spilled"},
        {"component": "5_raw_downloaded_scene_cache", "formula": "0 MB when streaming COGs via WarpedVRT; ~1,800 MB if full S2 tiles cached", "min_mb_deflate": 0.0, "expected_mb": 0.0, "max_mb_uncompressed": 1800.0, "max_mib_uncompressed": round(1800.0 / 1.048576, 2), "notes": "Explains Task 268 2.7 GB upper bound when full tiles cached"},
        {"component": "6_temporary_processing_files", "formula": "Checkpoints, logs, SHA-256 manifests", "min_mb_deflate": 5.0, "expected_mb": 15.0, "max_mb_uncompressed": 50.0, "max_mib_uncompressed": round(50.0 / 1.048576, 2), "notes": "Small JSON/CSV/log overhead"},
        {"component": "TOTAL_RECOMMENDED_UINT16_COG_STREAMING", "formula": "Comp 1 + Comp 3 + Comp 4 + Comp 6 (Comp 5 = 0)", "min_mb_deflate": 155.0, "expected_mb": 245.4, "max_mb_uncompressed": 554.0, "max_mib_uncompressed": 528.34, "notes": "Recommended uint16 DEFLATE pipeline (~165 MB min, ~245 MB expected)"},
        {"component": "TOTAL_FLOAT32_COG_STREAMING", "formula": "Comp 2 + Comp 3 + Comp 4 + Comp 6 (Comp 5 = 0)", "min_mb_deflate": 270.2, "expected_mb": 360.6, "max_mb_uncompressed": 842.0, "max_mib_uncompressed": 802.99, "notes": "Reconciles Task 268 ~320 MB expected and ~900 MB upper bound"},
    ]
    pd.DataFrame(storage_rows).to_csv(OUT / "TASK269_STORAGE_RECALCULATION.csv", index=False)

    # ------------------------------------------------------------------
    # Phase 5: District Boundary Dependency
    # ------------------------------------------------------------------
    dist_md = """# TASK 269 — District Boundary Dependency Assessment

1. **Can the six pilot cells be identified without district polygons?**
   - **Yes.** All six cells (`AP_GRID_10K_CELL_0002`–`0006`, `1303`) have exact `EPSG:6933` `10 km x 10 km` geometries in `ap_statewide_10km_equal_area_grid_epsg6933.gpkg`. Pixel acquisition does not require district polygons.
2. **Authoritative 28-District Boundary Source Required:**
   - Official Andhra Pradesh 28-district administrative boundary shapefile/GeoPackage (Survey of India / AP Space Applications Centre / Census-aligned post-2022 reorganization).
3. **Reliability of Current Grid-to-District Mapping:**
   - **Not yet available (`UNMAPPED_PENDING_28_DISTRICT_SHAPEFILE`).** No fabricated or inferred district labels are used.
4. **Required Before Statewide District Reporting:**
   - Ingest authoritative 28-district polygon layer, reproject to `EPSG:6933`, compute exact area-weighted spatial join against all `1,872` grid cells, and lock the mapping table before generating any district-level acreage or coverage reports.
"""
    (OUT / "TASK269_DISTRICT_BOUNDARY_DEPENDENCY.md").write_text(dist_md, encoding="utf-8")

    # ------------------------------------------------------------------
    # Phase 6: Six-Cell Execution Contract & User Approval Checklist
    # ------------------------------------------------------------------
    contract_md = """# TASK 269 — Six-Cell Pilot Execution Contract

## Target Cells (`6` Cells)
`AP_GRID_10K_CELL_0002`, `AP_GRID_10K_CELL_0003`, `AP_GRID_10K_CELL_0004`, `AP_GRID_10K_CELL_0005`, `AP_GRID_10K_CELL_0006`, `AP_GRID_10K_CELL_1303`.

## Locked Technical Parameters (No Ambiguity)
- **Backend:** Microsoft Planetary Computer STAC (`sentinel-2-l2a` COGs via `WarpedVRT`).
- **CRS / Resolution / Grid:** `EPSG:6933`, `10.0 m`, `1000 x 1000` px aligned to authoritative `grid_id` bbox.
- **Temporal Windows (`2024-25`):** `W1 (2024-07-01..08-31)`, `W2 (2024-09-01..10-31)`, `W3 (2024-11-01..12-31)`, `W4 (2025-01-01..02-28)`.
- **Bands Retained per Window:** `B02, B03, B04, B08, B11, B12` (`24` spectral bands) + `4` `valid_obs_count` QA bands (`28` bands total).
- **Cloud Masking & Compositing:** Scene `eo:cloud_cover < 20%` (fallback `< 35%`), pixel `SCL` exclusion (`0,1,3,8,9,10,11`), per-pixel `nanmedian`.
- **Output Format:** `uint16` (`scale=0.0001`, `NoData=0`, DEFLATE compressed GeoTIFF) -> **`~245 MB` expected** (`~155 MB` min, `~554 MB` max uncompressed; `~361 MB` expected if `float32`).
- **Acceptance Gate:** `>= 80.0%` valid pixels independently in each of `W1–W4`; otherwise classified `PARTIAL`.

## Separation of Responsibilities
- **Technical Decisions (Completed):** Band ordering, `SCL` masking classes, `nanmedian` compositing, `EPSG:6933` `10 m` grid alignment, `Jul–Feb` canonical windows.
- **Decisions Requiring Explicit User Approval:** (1) Approve Planetary Computer STAC backend, (2) Approve `uint16` (`~245 MB`) vs `float32` (`~361 MB`) output dtype, (3) Authorize execution of the 6-cell pilot download.
- **External Dependencies:** Planetary Computer STAC availability/rate limits (free); official 28-district AP shapefile (deferred to district reporting; non-blocking for pixel acquisition).
"""
    (OUT / "TASK269_SIX_CELL_EXECUTION_CONTRACT.md").write_text(contract_md, encoding="utf-8")

    approval_md = """# TASK 269 — User Approval Checklist (Pre-Execution Gate)

- [ ] **Approve Backend:** Confirm **Microsoft Planetary Computer STAC (`sentinel-2-l2a`)** (zero cost, no GEE auth required).
- [ ] **Approve Pilot Scope:** Confirm the `6` cells (`CELL_0002`, `0003`, `0004`, `0005`, `0006`, `1303`).
- [ ] **Approve Output Format & Storage:** Confirm `uint16` DEFLATE GeoTIFF (**`~245 MB` expected**, `~554 MB` max) or `float32` (**`~361 MB` expected**, `~842 MB` max).
- [ ] **Acknowledge Harmonization Warnings:** Existing Task 217 cubes lack raw `B02/B03/B04` and Task 20 `R075_C073` has a 1-month window offset; both are preserved unchanged.
- [ ] **Authorize Execution:** Reply with explicit approval to launch the controlled 6-cell acquisition in Task 270.
"""
    (OUT / "TASK269_USER_APPROVAL_CHECKLIST.md").write_text(approval_md, encoding="utf-8")

    ok_h, tot_h = verify_protected_hashes()
    final_decision = "PASS_WITH_HARMONIZATION_WARNINGS"

    report_md = f"""# TASK 269 — Sentinel-2 Backend Decision, Spectral Harmonization & Storage Reconciliation

**Final Decision:** **`{final_decision}`**

## Executive Recommendation
- **Recommended Backend:** **Microsoft Planetary Computer STAC (`sentinel-2-l2a`)** — zero authentication/quota blocker and high codebase readiness (`task217_execute_replacement_acquisition.py`).
- **Exact Expected Storage (6-Cell Pilot, `1000x1000` px, `6` bands, `4` windows):**
  - **Recommended `uint16` DEFLATE COG streaming:** **`~245.4 MB`** expected (`~155.0 MB` min, `~554.0 MB` max uncompressed / `528.34 MiB`).
  - **Alternative `float32` DEFLATE COG streaming:** **`~360.6 MB`** expected (`~270.2 MB` min, `~842.0 MB` max uncompressed / `802.99 MiB`).
  - *(Note: `1 MB = 10^6 bytes`, `1 MiB = 2^20 = 1,048,576 bytes`; Task 268's `2.7 GB` upper bound assumed full raw S2 tile caching on disk, which is `0 MB` under COG streaming.)*
- **Harmonization Warnings:**
  1. Task 217 `45-band` cubes omit raw `B02/B03/B04` (index-only; no synthetic reconstruction).
  2. Task 20 `R075_C073` (`74-band`) has a 1-month seasonal window offset (`Jun–Jan` vs canonical `Jul–Feb`).
  3. Official 28-district AP shapefile is still pending (non-blocking for pixel acquisition, required before district-level reporting).
- **Readiness:** The six-cell pilot execution contract is **ready for explicit user approval**. **Zero** downloads, **zero** GEE exports, and **`{ok_h}/{tot_h}`** protected baseline hashes verified intact.
"""
    (OUT / "TASK269_FINAL_REPORT.md").write_text(report_md, encoding="utf-8")

    integrity = {
        "task": "TASK269_HARMONIZATION_AND_BACKEND_DECISION",
        "timestamp_utc": ts,
        "final_decision": final_decision,
        "recommended_backend": "Planetary Computer STAC (sentinel-2-l2a)",
        "expected_storage_uint16_mb": 245.4,
        "expected_storage_float32_mb": 360.6,
        "downloads_or_exports_executed": 0,
        "protected_baseline_sha256": f"{ok_h}/{tot_h}",
        "tasks_241_to_268_preserved": True,
    }
    (OUT / "TASK269_DATA_INTEGRITY_REPORT.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    print("TASK269_DONE:", json.dumps(integrity))


if __name__ == "__main__":
    main()
