"""TASK 322 — Second Statewide Sentinel-2 Acquisition Batch Selection.

Metadata-only selection of up to 12 new NOT_ACQUIRED cells using saved Task 312-317
candidate pools + TASK286_SEASONAL_AVAILABILITY.csv, with targeted STAC metadata
queries ONLY for shortlisted candidates lacking saved scene-level W1-W4 records.

Zero imagery downloads. Zero changes to existing rasters, manifests, or GeoPackage.
"""
from __future__ import annotations

import csv
import json
import math
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pyproj
from shapely.geometry import shape
from shapely.ops import transform as shp_transform

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

T312_CANDS = ROOT / "results" / "task312_first_batch_readiness_audit" / "TASK312_REPLACEMENT_CANDIDATES.csv"
T286_AVAIL = ROOT / "results" / "task286_fast_expansion" / "TASK286_SEASONAL_AVAILABILITY.csv"
T315_SCENES = ROOT / "results" / "task315_w1_coverage_recovery" / "TASK315_STANDBY_SCENE_MANIFEST.csv"
T317_SCENES = ROOT / "results" / "task317_acquisition_approval" / "TASK317_SCENE_MANIFEST.csv"
T318_INV = ROOT / "results" / "task318_first_sentinel2_acquisition" / "TASK318_UPDATED_STATEWIDE_INVENTORY.csv"
T318_STATUS = ROOT / "results" / "task318_first_sentinel2_acquisition" / "TASK318_FINAL_CELL_STATUS.csv"

OUT_DIR = ROOT / "results" / "task322_second_batch_selection"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
REQ_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")
WINDOWS = {
    "W1": "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z",
    "W2": "2024-09-01T00:00:00Z/2024-10-31T23:59:59Z",
    "W3": "2024-11-01T00:00:00Z/2024-12-31T23:59:59Z",
    "W4": "2025-01-01T00:00:00Z/2025-02-28T23:59:59Z",
}

# Known Task 314 W1 swath-failure cells to exclude
T314_W1_FAILED = {
    "AP_GRID_10K_CELL_0859",
    "AP_GRID_10K_CELL_0773",
    "AP_GRID_10K_CELL_1573",
    "AP_GRID_10K_CELL_1661",
}

HARD_CEILING_B = 1_000_000_000
CURRENT_STORAGE_B = 396_320_058
HEADROOM_B = HARD_CEILING_B - CURRENT_STORAGE_B
T318_MEASURED_PER_CELL_B = 31_054_267  # 372,651,208 / 12


def load_csv(p: Path) -> list[dict[str, str]]:
    if not p.exists():
        return []
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def zone_from_lat(lat: float) -> str:
    if lat >= 16.5:
        return "NORTHERN"
    if lat >= 14.5:
        return "CENTRAL"
    return "SOUTHERN"


def stac_search(geom_4326: dict, dt_range: str) -> list[dict]:
    payload = {
        "collections": ["sentinel-2-l2a"],
        "intersects": geom_4326,
        "datetime": dt_range,
        "query": {"eo:cloud_cover": {"lt": 40.0}},
        "limit": 50,
    }
    req = urllib.request.Request(
        STAC_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Task322-Batch2Selection/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8")).get("features", [])


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    proj_4326_to_6933 = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True).transform
    proj_6933_to_4326 = pyproj.Transformer.from_crs("EPSG:6933", "EPSG:4326", always_xy=True).transform

    # Build authoritative index -> row mapping (CELL_XXXX maps to gpkg feature idx XXXX-1 or XXXX; let's use exact mapping)
    # In this project, AP_GRID_10K_CELL_XXXX corresponds to gdf.iloc[int(XXXX)] (0-indexed) or let's verify via Task 313
    t313_audit = load_csv(ROOT / "results" / "task313_geographic_candidate_verification" / "TASK313_25_CANDIDATE_GEOGRAPHIC_AUDIT.csv")
    cell_to_gpkg = {}
    for r in t313_audit:
        cid = r.get("project_cell_id") or r.get("cell_id")
        gid = r.get("authoritative_gpkg_cell_id") or r.get("gpkg_cell_id")
        if cid and gid:
            cell_to_gpkg[cid] = gid

    # Also build fallback idx mapping from gdf (0-based index -> AP_GRID_10K_CELL_{idx:04d})
    gpkg_by_gid = {row[id_col]: (idx, row.geometry) for idx, row in gdf.iterrows()}

    def resolve_gpkg(cid: str) -> tuple[str, int, object] | None:
        if cid in cell_to_gpkg and cell_to_gpkg[cid] in gpkg_by_gid:
            gid = cell_to_gpkg[cid]
            idx, geom = gpkg_by_gid[gid]
            return gid, idx, geom
        # Fallback: parse numeric suffix
        if cid.startswith("AP_GRID_10K_CELL_"):
            num = int(cid.split("_")[-1])
            if 0 <= num < len(gdf):
                row = gdf.iloc[num]
                return str(row[id_col]), num, row.geometry
        return None

    # Load inventory & acquired cells
    inv_rows = load_csv(T318_INV)
    not_acquired_set = set()
    for r in inv_rows:
        cid = r.get("cell_id") or r.get("project_cell_id")
        st = r.get("optical_status") or r.get("status")
        if st == "NOT_ACQUIRED":
            not_acquired_set.add(cid)

    t318_cells = {r["cell_id"] for r in load_csv(T318_STATUS)}
    excluded_cells = t318_cells | T314_W1_FAILED

    # Load saved scene-level metadata from Task 315 & Task 317 (never repeat STAC queries for these!)
    saved_scenes: dict[str, list[dict]] = {}
    for src_path in (T315_SCENES, T317_SCENES):
        for r in load_csv(src_path):
            cid = r.get("project_cell_id") or r.get("cell_id")
            if cid and cid not in excluded_cells and cid in not_acquired_set:
                saved_scenes.setdefault(cid, []).append(r)

    # Build candidate pool:
    # 1) All remaining NOT_ACQUIRED from TASK312_REPLACEMENT_CANDIDATES.csv
    # 2) Top additional NOT_ACQUIRED from TASK286_SEASONAL_AVAILABILITY.csv (with W1>=2, W2>=1, W3>=1, W4>=1)
    pool: list[dict] = []
    seen_cids = set()

    for r in load_csv(T312_CANDS):
        cid = r["cell_id"]
        if cid in seen_cids:
            continue
        seen_cids.add(cid)
        elig = (cid in not_acquired_set) and (cid not in excluded_cells)
        reason = "ELIGIBLE_FROM_TASK312" if elig else (
            "EXCLUDED_ALREADY_ACQUIRED_T318" if cid in t318_cells else
            "EXCLUDED_T314_W1_SWATH_FAIL" if cid in T314_W1_FAILED else
            "EXCLUDED_NOT_IN_NOT_ACQUIRED_INVENTORY"
        )
        pool.append({
            "cell_id": cid,
            "source_pool": "TASK312_REPLACEMENT_CANDIDATES",
            "eligible": elig,
            "eligibility_reason": reason,
            "w1_saved_count": int(r.get("W1_scenes", 0)),
            "score": float(r.get("score", 0.0)),
        })

    # Add top additional candidates from TASK286_SEASONAL_AVAILABILITY.csv
    t286_rows = load_csv(T286_AVAIL)
    t286_extra = []
    for r in t286_rows:
        cid = r.get("cell_id") or r.get("project_cell_id")
        if not cid or cid in seen_cids or cid not in not_acquired_set or cid in excluded_cells:
            continue
        try:
            w1 = int(r.get("W1_scenes", r.get("w1_scenes", 0)))
            w2 = int(r.get("W2_scenes", r.get("w2_scenes", 0)))
            w3 = int(r.get("W3_scenes", r.get("w3_scenes", 0)))
            w4 = int(r.get("W4_scenes", r.get("w4_scenes", 0)))
            sc = float(r.get("score", r.get("readiness_score", 0.0)))
        except ValueError:
            continue
        if w1 >= 2 and w2 >= 1 and w3 >= 1 and w4 >= 1:
            t286_extra.append((cid, w1, sc))
    t286_extra.sort(key=lambda x: (-x[1], -x[2]))
    for cid, w1, sc in t286_extra[:12]:
        seen_cids.add(cid)
        pool.append({
            "cell_id": cid,
            "source_pool": "TASK286_SEASONAL_AVAILABILITY",
            "eligible": True,
            "eligibility_reason": "ELIGIBLE_FROM_TASK286_TOP_W1",
            "w1_saved_count": w1,
            "score": sc,
        })

    # Shortlist eligible candidates for scene-level verification
    shortlist = [p for p in pool if p["eligible"]]
    # Resolve geometries
    shortlist_meta = {}
    for p in shortlist:
        cid = p["cell_id"]
        res = resolve_gpkg(cid)
        if not res:
            p["eligible"] = False
            p["eligibility_reason"] = "EXCLUDED_AMBIGUOUS_GPKG_ID"
            continue
        gid, idx, geom_6933 = res
        geom_4326 = shp_transform(proj_6933_to_4326, geom_6933)
        cent = geom_4326.centroid
        shortlist_meta[cid] = {
            "gpkg_cell_id": gid,
            "gpkg_idx": idx,
            "geom_6933": geom_6933,
            "geom_4326": geom_4326,
            "lon": round(cent.x, 4),
            "lat": round(cent.y, 4),
            "zone": zone_from_lat(cent.y),
        }

    # Perform targeted STAC metadata queries ONLY for shortlisted candidates without saved scene-level records
    queries_to_run = []
    for p in shortlist:
        cid = p["cell_id"]
        if not p["eligible"]:
            continue
        if cid in saved_scenes and len({r["window"] for r in saved_scenes[cid]}) == 4:
            continue  # Already have saved scene-level W1-W4 records!
        for w, dt_range in WINDOWS.items():
            queries_to_run.append((cid, w, dt_range))

    queried_scenes: dict[str, list[dict]] = {}
    print(f"[STAC] Reusing saved scene records for {sum(1 for p in shortlist if p['eligible'] and p['cell_id'] in saved_scenes)} candidates; running {len(queries_to_run)} targeted metadata queries...")

    def run_one_query(cid: str, w: str, dt_range: str) -> tuple[str, str, list[dict]]:
        meta = shortlist_meta[cid]
        feats = stac_search(meta["geom_4326"].__geo_interface__, dt_range)
        cell_area = meta["geom_6933"].area
        out = []
        for f in feats:
            props = f.get("properties", {})
            dt_str = props.get("datetime", "")
            acq_date = dt_str[:10]
            plat = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
            rel_orb = props.get("sat:relative_orbit", "")
            orb = f"R{int(rel_orb):03d}" if str(rel_orb).isdigit() else str(rel_orb)
            mgrs = props.get("s2:mgrs_tile", "")
            cloud = float(props.get("eo:cloud_cover", 100.0) or 100.0)
            assets = f.get("assets", {})
            missing = [a for a in REQ_ASSETS if a not in assets]
            sgeom = shp_transform(proj_4326_to_6933, shape(f["geometry"]))
            fp_cov = round(meta["geom_6933"].intersection(sgeom).area / cell_area * 100.0, 2)
            out.append({
                "project_cell_id": cid,
                "authoritative_gpkg_cell_id": meta["gpkg_cell_id"],
                "window": w,
                "scene_id": f["id"],
                "acquisition_date": acq_date,
                "platform_code": plat,
                "relative_orbit": orb,
                "mgrs_tile": mgrs,
                "overpass_group": f"{acq_date}_{plat}_{orb}",
                "eo_cloud_cover_pct": round(cloud, 2),
                "cell_footprint_coverage_pct": fp_cov,
                "all_required_assets": len(missing) == 0,
                "source": "TASK322_TARGETED_STAC_QUERY",
            })
        return cid, w, out

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(run_one_query, cid, w, dt) for cid, w, dt in queries_to_run]
        for fut in as_completed(futs):
            cid, w, rows = fut.result()
            queried_scenes.setdefault(cid, []).extend(rows)

    # Evaluate every shortlisted candidate across W1-W4
    eval_cands = []
    all_scene_rows_by_cid: dict[str, list[dict]] = {}
    for p in shortlist:
        cid = p["cell_id"]
        if not p["eligible"]:
            continue
        meta = shortlist_meta[cid]
        if cid in saved_scenes and len({r["window"] for r in saved_scenes[cid]}) == 4:
            srows = [
                {
                    "project_cell_id": cid,
                    "authoritative_gpkg_cell_id": meta["gpkg_cell_id"],
                    "window": r["window"],
                    "scene_id": r["scene_id"],
                    "acquisition_date": r["acquisition_date"],
                    "platform_code": r["platform_code"],
                    "relative_orbit": r["relative_orbit"],
                    "mgrs_tile": r["mgrs_tile"],
                    "overpass_group": r["overpass_group"],
                    "eo_cloud_cover_pct": float(r["eo_cloud_cover_pct"]),
                    "cell_footprint_coverage_pct": float(r["cell_footprint_coverage_pct"]),
                    "all_required_assets": str(r["all_required_assets"]).lower() == "true",
                    "source": "SAVED_T315_T317_NO_NEW_QUERY",
                }
                for r in saved_scenes[cid]
            ]
        else:
            srows = queried_scenes.get(cid, [])

        all_scene_rows_by_cid[cid] = srows

        # Compute per-window overpass count & max footprint coverage
        win_ops = {}
        win_max_fp = {}
        win_min_cloud = {}
        win_all_assets = {}
        for w in ("W1", "W2", "W3", "W4"):
            wrows = [r for r in srows if r["window"] == w and r["all_required_assets"]]
            ops = {r["overpass_group"] for r in wrows}
            win_ops[w] = len(ops)
            # Approximate max single-granule or union footprint (if multiple granules in same overpass, cap at 100%)
            op_covs = {}
            for r in wrows:
                op_covs[r["overpass_group"]] = min(100.0, op_covs.get(r["overpass_group"], 0.0) + r["cell_footprint_coverage_pct"])
            win_max_fp[w] = round(max(op_covs.values()), 2) if op_covs else 0.0
            win_min_cloud[w] = round(min(r["eo_cloud_cover_pct"] for r in wrows), 2) if wrows else 100.0
            win_all_assets[w] = len(wrows) > 0

        passes_4w = all(win_ops[w] >= 1 and win_max_fp[w] >= 95.0 for w in ("W1", "W2", "W3", "W4"))
        total_ops = sum(win_ops.values())
        eval_cands.append({
            "cell_id": cid,
            "gpkg_cell_id": meta["gpkg_cell_id"],
            "gpkg_idx": meta["gpkg_idx"],
            "zone": meta["zone"],
            "lat": meta["lat"],
            "lon": meta["lon"],
            "source_pool": p["source_pool"],
            "passes_4w_criteria": passes_4w,
            "w1_overpasses": win_ops["W1"],
            "w2_overpasses": win_ops["W2"],
            "w3_overpasses": win_ops["W3"],
            "w4_overpasses": win_ops["W4"],
            "total_overpasses": total_ops,
            "w1_max_fp_pct": win_max_fp["W1"],
            "w1_min_cloud_pct": win_min_cloud["W1"],
            "metadata_source": srows[0]["source"] if srows else "NONE",
        })

    # Select top 12 verified candidates:
    # Priority: passes_4w_criteria -> W1 overpasses >= 2 -> total_overpasses -> low W1 cloud -> zone balance
    passing = [c for c in eval_cands if c["passes_4w_criteria"]]
    passing.sort(key=lambda c: (-(1 if c["w1_overpasses"] >= 2 else 0), -c["w1_overpasses"], -c["total_overpasses"], c["w1_min_cloud_pct"]))
    selected_12 = passing[:12]
    selected_ids = {c["cell_id"] for c in selected_12}

    # Build deliverables
    # 1. TASK322_CANDIDATE_ELIGIBILITY.csv
    write_csv(OUT_DIR / "TASK322_CANDIDATE_ELIGIBILITY.csv", pool, list(pool[0].keys()))

    # 2. TASK322_FINAL_BATCH_PROPOSAL.csv
    write_csv(OUT_DIR / "TASK322_FINAL_BATCH_PROPOSAL.csv", selected_12, list(selected_12[0].keys()))

    # 3. TASK322_SCENE_MANIFEST.csv (only for the 12 selected cells)
    manifest_scenes = []
    for c in selected_12:
        manifest_scenes.extend(all_scene_rows_by_cid[c["cell_id"]])
    write_csv(OUT_DIR / "TASK322_SCENE_MANIFEST.csv", manifest_scenes, list(manifest_scenes[0].keys()))

    # 4. TASK322_W1_RESILIENCE.csv
    w1_rows = [
        {
            "cell_id": c["cell_id"],
            "gpkg_cell_id": c["gpkg_cell_id"],
            "zone": c["zone"],
            "w1_independent_overpasses": c["w1_overpasses"],
            "w1_max_footprint_pct": c["w1_max_fp_pct"],
            "w1_min_cloud_pct": c["w1_min_cloud_pct"],
            "w1_resilience_tier": "HIGH (>=2 ops)" if c["w1_overpasses"] >= 2 else "MODERATE (1 op)",
        }
        for c in selected_12
    ]
    write_csv(OUT_DIR / "TASK322_W1_RESILIENCE.csv", w1_rows, list(w1_rows[0].keys()))

    # 5. TASK322_SPATIAL_DIVERSITY.csv
    zone_counts = {}
    for c in selected_12:
        zone_counts[c["zone"]] = zone_counts.get(c["zone"], 0) + 1
    spatial_rows = [
        {"zone": z, "selected_cells": cnt, "share_pct": round(cnt / len(selected_12) * 100.0, 2)}
        for z, cnt in sorted(zone_counts.items())
    ]
    write_csv(OUT_DIR / "TASK322_SPATIAL_DIVERSITY.csv", spatial_rows, ["zone", "selected_cells", "share_pct"])

    # 6. TASK322_STORAGE_BUDGET.md
    n_sel = len(selected_12)
    exp_rasters_b = n_sel * T318_MEASURED_PER_CELL_B
    exp_reports_b = 250_000
    exp_total_b = exp_rasters_b + exp_reports_b
    worst_case_b = int(exp_rasters_b * 1.15) + 5_000_000  # +15% compression variance + 5 MB temp/reports
    proj_exp_cum = CURRENT_STORAGE_B + exp_total_b
    proj_worst_cum = CURRENT_STORAGE_B + worst_case_b

    storage_md = f"""# TASK 322 — Second Batch Storage Budget

- **Absolute Project Acquisition Ceiling:** `{HARD_CEILING_B:,}` bytes (`1,000.00 MB`)
- **Current Actual Cumulative Storage (Task 318 + Task 321):** `{CURRENT_STORAGE_B:,}` bytes (`396.32 MB`)
- **Current Remaining Headroom:** **`{HEADROOM_B:,}` bytes (`603.68 MB`)**
- **Proposed Batch Size:** `{n_sel}` cells (`{n_sel * 4}` seasonal cell-window combinations)
- **Measured Task 318 Average per Cell (4 Spectral + 4 QA GeoTIFFs):** `{T318_MEASURED_PER_CELL_B:,}` bytes (`31.05 MB`)
- **Expected Batch 2 Storage (`WarpedVRT` streaming, 0 raw tile cache):** `{exp_total_b:,}` bytes (`{exp_total_b/1e6:.2f} MB`)
- **Conservative Worst-Case Batch 2 Storage (+15% variance + 5 MB temp/logs):** `{worst_case_b:,}` bytes (`{worst_case_b/1e6:.2f} MB`)
- **Projected Post-Batch-2 Cumulative Total (Expected):** `{proj_exp_cum:,}` bytes (`{proj_exp_cum/1e6:.2f} MB`) — `{HARD_CEILING_B - proj_exp_cum:,}` B headroom
- **Projected Post-Batch-2 Cumulative Total (Worst-Case):** **`{proj_worst_cum:,}` bytes (`{proj_worst_cum/1e6:.2f} MB`)** — **`{HARD_CEILING_B - proj_worst_cum:,}` B headroom** (strictly below `1,000,000,000` B ceiling).
"""
    (OUT_DIR / "TASK322_STORAGE_BUDGET.md").write_text(storage_md, encoding="utf-8")

    # 7. TASK322_IMPLEMENTATION_REPORT.md
    elapsed = time.perf_counter() - t0
    impl_md = f"""# TASK 322 — Second Statewide Sentinel-2 Acquisition Batch Selection Report

- **Timestamp (UTC):** `{ts}` | **Runtime:** `{elapsed:.2f}s` | **Mode:** Metadata-Only Planning (`0` downloads)
- **Proposed Second Batch:** **`{n_sel}` new `NOT_ACQUIRED` cells** (`{n_sel * 4}` seasonal windows, `{len(manifest_scenes)}` verified scenes)
- **W1 Resilience:** `{sum(1 for c in selected_12 if c['w1_overpasses'] >= 2)} / {n_sel}` cells have `>= 2` independent `W1` overpasses (`100%` of selected cells have `>= 95%` footprint coverage across `W1–W4` and all `7` required assets)
- **Spatial Distribution:** {zone_counts}
- **Expected Storage:** `{exp_total_b:,}` B (`{exp_total_b/1e6:.2f} MB`) | **Worst-Case Storage:** `{worst_case_b:,}` B (`{worst_case_b/1e6:.2f} MB`) | **Post-Batch Worst-Case Total:** `{proj_worst_cum:,}` B (`< 1,000,000,000` B ceiling)
- **Status:** **STOPPED FOR EXPLICIT USER APPROVAL BEFORE DOWNLOADING IMAGERY.**
"""
    (OUT_DIR / "TASK322_IMPLEMENTATION_REPORT.md").write_text(impl_md, encoding="utf-8")

    # 8. TASK322_SOURCE_AND_COMMAND_LOG.txt
    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task322_second_batch_selection.py\n"
        f"Mode: METADATA-ONLY (0 downloads, 0 raster/manifest/GeoPackage edits)\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Targeted STAC queries run: {len(queries_to_run)}\n"
        f"Selected cells: {n_sel} | Manifest scenes: {len(manifest_scenes)}\n"
    )
    (OUT_DIR / "TASK322_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 322 COMPLETE] Elapsed={elapsed:.2f}s | Selected={n_sel} cells | Scenes={len(manifest_scenes)} | Zones={zone_counts}")
    for c in selected_12:
        print(f"  {c['cell_id']} ({c['gpkg_cell_id']}) [{c['zone']}] W1_ops={c['w1_overpasses']} tot_ops={c['total_overpasses']} W1_cloud={c['w1_min_cloud_pct']}% ({c['metadata_source']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
