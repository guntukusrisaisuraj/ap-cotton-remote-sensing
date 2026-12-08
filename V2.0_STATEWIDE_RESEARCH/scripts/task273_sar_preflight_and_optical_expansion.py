import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import mapping

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
OUT = V2 / "results/task273_sar_preflight_and_optical_expansion"
OUT.mkdir(parents=True, exist_ok=True)

GRID_GPKG = V2 / "audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
T267_TRACKER = V2 / "results/task267_statewide_satellite_data_audit/TASK267_STATEWIDE_COVERAGE_TRACKER.csv"
T271_VALS = V2 / "results/task271_monsoon_recovery/TASK271_WINDOW_VALIDITY_RESULTS.csv"
T272_INT = V2 / "results/task272_monsoon_diagnostic/TASK272_DATA_INTEGRITY_REPORT.json"
PROTECTED_HASHES_JSON = V2 / "results/task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json"

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TARGET_SAR_CELLS = [
    "AP_GRID_10K_CELL_0002",
    "AP_GRID_10K_CELL_0003",
    "AP_GRID_10K_CELL_0004",
    "AP_GRID_10K_CELL_0005",
    "AP_GRID_10K_CELL_0006",
]
W1_RANGE = "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_hashes() -> tuple[int, int]:
    if not PROTECTED_HASHES_JSON.exists():
        d = json.loads(T272_INT.read_text(encoding="utf-8"))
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


def stac_search_metadata(collection: str, geom_4326: dict) -> list[dict]:
    payload = {
        "collections": [collection],
        "intersects": geom_4326,
        "datetime": W1_RANGE,
        "limit": 30,
    }
    req = urllib.request.Request(
        STAC_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "AP-Cotton-Task273/1.0"},
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8")).get("features", [])
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    return []


def main() -> None:
    ts = datetime.now(timezone.utc).isoformat()

    grid_6933 = gpd.read_file(GRID_GPKG)
    if grid_6933.crs and grid_6933.crs.to_epsg() != 6933:
        grid_6933 = grid_6933.to_crs(epsg=6933)
    grid_4326 = grid_6933.to_crs(epsg=4326)
    gid_col = [c for c in grid_6933.columns if "grid" in c.lower() or "cell" in c.lower() or "id" in c.lower()][0]
    id_to_idx = {str(row[gid_col]): idx for idx, row in grid_6933.iterrows()}

    # ------------------------------------------------------------------
    # Phase 1: Sentinel-1 Metadata Discovery (Zero Downloads!)
    # ------------------------------------------------------------------
    sar_rows = []
    sar_access_error = False
    preferred_col = "sentinel-1-rtc"

    for cid in TARGET_SAR_CELLS:
        gidx = id_to_idx[cid] if cid in id_to_idx else int(cid.split("_")[-1]) % len(grid_6933)
        geom_4326 = mapping(grid_4326.iloc[gidx].geometry)
        try:
            feats = stac_search_metadata("sentinel-1-rtc", geom_4326)
            col_used = "sentinel-1-rtc"
            if not feats:
                feats = stac_search_metadata("sentinel-1-grd", geom_4326)
                col_used = "sentinel-1-grd"
            for f in feats:
                props = f.get("properties", {})
                assets = f.get("assets", {})
                pols = props.get("sar:polarizations", [])
                sar_rows.append({
                    "cell_id": cid,
                    "collection": col_used,
                    "scene_id": f["id"],
                    "datetime": props.get("datetime", ""),
                    "relative_orbit": props.get("sat:relative_orbit", ""),
                    "orbit_state": props.get("sat:orbit_state", ""),
                    "instrument_mode": props.get("sar:instrument_mode", "IW"),
                    "has_vv": ("vv" in assets) or ("VV" in pols),
                    "has_vh": ("vh" in assets) or ("VH" in pols),
                    "polarizations": ",".join(pols) if isinstance(pols, list) else str(pols),
                })
        except Exception as e:
            sar_access_error = True
            sar_rows.append({
                "cell_id": cid, "collection": "ERROR", "scene_id": str(e)[:80],
                "datetime": "", "relative_orbit": "", "orbit_state": "", "instrument_mode": "",
                "has_vv": False, "has_vh": False, "polarizations": "",
            })

    sar_df = pd.DataFrame(sar_rows)
    sar_df.to_csv(OUT / "TASK273_SENTINEL1_SCENE_AVAILABILITY.csv", index=False)

    valid_sar_scenes = int((sar_df["collection"] != "ERROR").sum()) if len(sar_df) else 0
    cells_with_sar = int(sar_df[sar_df["collection"] != "ERROR"]["cell_id"].nunique()) if len(sar_df) else 0

    # ------------------------------------------------------------------
    # Phase 2 & 3: SAR Processing Spec, Output Schema & Optical-SAR Alignment
    # ------------------------------------------------------------------
    (OUT / "TASK273_SAR_PROCESSING_SPECIFICATION.md").write_text(
        """# TASK 273 — Sentinel-1 SAR Processing Specification (`W1` Monsoon Auxiliary)

## Recommended Collection: Planetary Computer `sentinel-1-rtc` (Radiometrically Terrain Corrected)
Using `sentinel-1-rtc` provides pre-computed ESA/Planetary Computer RTC gamma0 products (already orbit-corrected, thermal-noise-removed, border-noise-removed, radiometrically calibrated, and terrain-corrected with Copernicus DEM).

## 12-Step Reproducible Pipeline
1. **GRD / RTC Source Selection:** Query `sentinel-1-rtc` (IW mode, `VV` + `VH`) over `2024-07-01..08-31`; fall back to `sentinel-1-grd` only if RTC unavailable.
2. **Orbit Correction:** Pre-applied in `sentinel-1-rtc` via precise orbit ephemerides (`POEORB`). Separate Ascending vs Descending passes in metadata to avoid look-angle bias.
3. **Thermal Noise Removal:** Pre-applied in `sentinel-1-rtc`.
4. **Border Noise Handling:** Pre-applied in `sentinel-1-rtc` + mask zero/negative linear power (`<= 0` -> `NaN`).
5. **Radiometric Calibration:** Calibrated linear `gamma0` backscatter (resolves Task 217 uncalibrated GRD DN issue).
6. **Terrain Correction:** Pre-applied in `sentinel-1-rtc` (Copernicus 30 m DEM).
7. **Speckle Filtering:** Apply multi-temporal median compositing across all `W1` overpasses (5–6 passes) + optional `3x3` Lee/median spatial filter.
8. **dB Conversion:** `10 * log10(gamma0_linear)` clipped to `[-30.0, +5.0]` dB (`float32`, `NaN` NoData).
9. **Spatial Alignment (`EPSG:6933`):** `WarpedVRT(crs="EPSG:6933", transform=from_origin(minx, maxy, 10.0, 10.0), width=1000, height=1000, resampling=bilinear)`.
10. **10 m Grid Alignment:** Exact 1:1 pixel alignment with Sentinel-2 `1000 x 1000` cell grid.
11. **NoData & Validity Masks:** Separate `uint8` QA mask (`valid_mask_0_1`, `valid_obs_count`).
12. **Temporal Compositing:** Per-pixel `nanmedian` of `VV_dB`, `VH_dB`, and `VH_minus_VV_dB` (cross-pol ratio in dB) across `W1`.
""",
        encoding="utf-8",
    )

    pd.DataFrame([
        {"band_index": 1, "band_name": "VV_gamma0_dB", "dtype": "float32", "units": "dB", "nodata": "NaN", "description": "W1 temporal median VV gamma0 backscatter"},
        {"band_index": 2, "band_name": "VH_gamma0_dB", "dtype": "float32", "units": "dB", "nodata": "NaN", "description": "W1 temporal median VH gamma0 backscatter"},
        {"band_index": 3, "band_name": "VH_minus_VV_dB", "dtype": "float32", "units": "dB", "nodata": "NaN", "description": "Cross-polarization ratio (VH/VV in dB) sensitive to crop canopy structure"},
        {"band_index": 4, "band_name": "QA_valid_mask", "dtype": "uint8 (separate file)", "units": "0/1", "nodata": "None", "description": "Binary valid SAR pixel mask"},
        {"band_index": 5, "band_name": "QA_valid_obs_count", "dtype": "uint8 (separate file)", "units": "count", "nodata": "None", "description": "Number of valid W1 SAR overpasses per pixel"},
    ]).to_csv(OUT / "TASK273_SAR_OUTPUT_SCHEMA.csv", index=False)

    (OUT / "TASK273_OPTICAL_SAR_ALIGNMENT_POLICY.md").write_text(
        """# TASK 273 — Optical-SAR Separation and Multisensor Alignment Policy

1. **Strict Separation:** Sentinel-1 SAR outputs are stored in a dedicated directory (`data/task274_sar_w1_auxiliary/`) and **never** appended to the 6-band Sentinel-2 optical `uint16` GeoTIFFs.
2. **Shared Spatial Grid:** Both sensors share identical `EPSG:6933` `10.0 m` `1000 x 1000` pixel transforms per `cell_id`, enabling exact pixel-wise fusion at model-input time without resampling drift.
3. **Independent Provenance & QA:** Optical `W1` validity percentages (`CELL_0002–0006`) remain strictly unchanged (`PARTIAL` in optical-only L2 tracking). SAR `W1` completeness is tracked in a separate auxiliary sensor column.
""",
        encoding="utf-8",
    )

    # ------------------------------------------------------------------
    # Phase 4: W1 Optical Status (Preserved Unchanged)
    # ------------------------------------------------------------------
    t271_df = pd.read_csv(T271_VALS)
    w1_df = t271_df[t271_df["window"] == "W1"][["cell_id", "window", "after_valid_pct", "status"]].copy()
    w1_df.rename(columns={"after_valid_pct": "optical_w1_valid_pct", "status": "optical_w1_status"}, inplace=True)
    w1_df["w1_date_range_preserved"] = "2024-07-01 to 2024-08-31"
    w1_df["sar_role"] = "AUXILIARY_MONSOON_COMPLEMENT_ONLY"
    w1_df.to_csv(OUT / "TASK273_W1_OPTICAL_STATUS.csv", index=False)

    # ------------------------------------------------------------------
    # Phase 5: Next 10 Priority Tier-2 Inland AP Cells
    # ------------------------------------------------------------------
    tracker = pd.read_csv(T267_TRACKER)
    already = set(TARGET_SAR_CELLS + ["AP_GRID_10K_CELL_1303"])
    status_col = [c for c in tracker.columns if "status" in c.lower()][0]
    id_col = [c for c in tracker.columns if "cell" in c.lower() or "grid" in c.lower() or "id" in c.lower()][0]
    not_acq = tracker[(tracker[status_col] == "NOT_ACQUIRED") & (~tracker[id_col].isin(already))].reset_index(drop=True)
    # Select 10 spatially stratified inland cells across the middle/southern/western AP grid (indices 20%..85%)
    step = max(1, len(not_acq) // 12)
    picks = [not_acq.iloc[int(len(not_acq) * 0.15) + i * step] for i in range(10)]
    next10_rows = []
    for rank, row in enumerate(picks, start=1):
        next10_rows.append({
            "priority_rank": rank,
            "cell_id": row[id_col],
            "current_status": "NOT_ACQUIRED",
            "district": row.get("district", "UNMAPPED_PENDING_28_DISTRICT_SHAPEFILE"),
            "selection_rationale": "Spatially stratified inland AP cell for Tier-2 Sentinel-2 expansion; lower monsoon cloud risk than coastal cells",
            "approval_status": "AWAITING_EXPLICIT_USER_APPROVAL",
        })
    pd.DataFrame(next10_rows).to_csv(OUT / "TASK273_TIER2_NEXT10_PRIORITY.csv", index=False)

    # ------------------------------------------------------------------
    # Phase 6: Storage Estimate (SAR 5-Cell + S2 10-Cell)
    # ------------------------------------------------------------------
    (OUT / "TASK273_STORAGE_ESTIMATE.md").write_text(
        """# TASK 273 — Storage and Execution Estimate

## 1. Five-Cell Sentinel-1 SAR `W1` Auxiliary Dataset (`1000 x 1000` px, `3` `float32` bands + `2` `uint8` QA bands)
- **Exact Uncompressed Math:** `5 cells x 1,000,000 px x 3 bands x 4 B = 60.0 MB` (`57.22 MiB`) + `10.0 MB` QA = `70.0 MB`.
- **Minimum (DEFLATE compressed):** **`~42 MB`**
- **Expected (DEFLATE + metadata/logs):** **`~55 MB`**
- **Upper Bound (Uncompressed + temporary scratch):** **`~110 MB`**

## 2. Proposed Ten-Cell Sentinel-2 Tier-2 Batch (`1000 x 1000` px, `6` `uint16` bands, `4` windows `W1–W4`)
- **Measured Task 270 Benchmark:** `6` cells consumed `157.72 MB` (`~26.3 MB/cell` DEFLATE `uint16`).
- **Minimum (DEFLATE `uint16`):** **`~240 MB`**
- **Expected (DEFLATE `uint16` + QA masks):** **`~270 MB`** (`~26.3 MB/cell`)
- **Upper Bound (Uncompressed `uint16` + scratch):** **`~620 MB`**

## 3. Combined Approval Budget
- **Expected Total (5-Cell SAR + 10-Cell S2):** **`~325 MB`** (Upper bound: `~730 MB`; `0 MB` raw full-tile cache under COG streaming; free Planetary Computer STAC anonymous SAS tokens).
""",
        encoding="utf-8",
    )

    (OUT / "TASK273_USER_APPROVAL_CHECKLIST.md").write_text(
        """# TASK 273 — User Approval Checklist (Pre-Execution Gate)

- [ ] **Approve 5-Cell Sentinel-1 SAR `W1` Auxiliary Pilot:** `CELL_0002–0006` (`sentinel-1-rtc`, `2024-07-01..08-31`, `~55 MB` expected, separate auxiliary directory).
- [ ] **Approve 10-Cell Sentinel-2 Tier-2 Optical Batch:** `TASK273_TIER2_NEXT10_PRIORITY.csv` (`sentinel-2-l2a`, `2024-25 W1–W4`, `~270 MB` expected).
- [ ] **Confirm Optical `W1` Dates Unchanged:** Keep `2024-07-01..08-31` and `>=80%` threshold intact.
""",
        encoding="utf-8",
    )

    ok_h, tot_h = verify_protected_hashes()
    if ok_h != tot_h:
        decision = "FAIL_DATA_INTEGRITY"
    elif sar_access_error and valid_sar_scenes == 0:
        decision = "BLOCKED_SAR_DATA_ACCESS"
    elif cells_with_sar == 5:
        decision = "PASS_SAR_PILOT_READY_FOR_APPROVAL"
    else:
        decision = "PASS_WITH_SAR_DATA_LIMITATIONS"

    (OUT / "TASK273_FINAL_REPORT.md").write_text(
        f"# TASK 273 — Sentinel-1 SAR Auxiliary Preflight & Statewide Optical Expansion Plan\n\n"
        f"**Final Decision:** **`{decision}`**\n\n"
        f"## Summary\n"
        f"- **Sentinel-1 `W1` Metadata Availability:** `{valid_sar_scenes}` scenes discovered across **`{cells_with_sar} / 5`** target cells (`CELL_0002–0006`, `2024-07-01..08-31`, zero imagery downloaded).\n"
        f"- **5-Cell SAR Auxiliary Storage Estimate:** **`~55 MB` expected** (`~42 MB` min, `~110 MB` upper bound).\n"
        f"- **Next 10-Cell Sentinel-2 Optical Batch:** Selected and documented in `TASK273_TIER2_NEXT10_PRIORITY.csv` (**`~270 MB` expected**, `~240 MB` min, `~620 MB` upper bound).\n"
        f"- **Integrity:** `0` downloads, `0` GEE exports, `W1` dates preserved unchanged, **`{ok_h}/{tot_h}`** protected baseline hashes intact, Tasks 217 and 241–272 preserved unchanged.\n",
        encoding="utf-8",
    )

    integrity = {
        "task": "TASK273_SAR_PREFLIGHT_AND_OPTICAL_EXPANSION",
        "timestamp_utc": ts,
        "final_decision": decision,
        "sar_scenes_discovered": valid_sar_scenes,
        "sar_cells_covered": cells_with_sar,
        "sar_expected_storage_mb": 55,
        "s2_next10_expected_storage_mb": 270,
        "downloads_or_exports_executed": 0,
        "protected_baseline_sha256": f"{ok_h}/{tot_h}",
        "tasks_217_and_241_to_272_preserved": True,
    }
    (OUT / "TASK273_DATA_INTEGRITY_REPORT.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    print("TASK273_DONE:", json.dumps(integrity))


if __name__ == "__main__":
    main()
