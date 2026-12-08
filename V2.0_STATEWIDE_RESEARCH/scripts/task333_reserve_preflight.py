"""TASK 333 — Four Reserve Cells Bounded Sentinel-2 Preflight.

Metadata-only bounded STAC preflight (16 queries) for:
  1. CELL_0672 (R029_C030, Central)
  2. CELL_0705 (R030_C030, Central)
  3. CELL_1679 (R067_C061, Southern)
  4. CELL_1645 (R065_C061, Southern)

Combined with verified Task 332 Northern cells (CELL_0427, CELL_0335).
Zero imagery downloads, zero raster/inventory edits.
"""
from __future__ import annotations

import csv
import json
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

T331_INV = ROOT / "results" / "task331_200_cell_expansion_plan" / "TASK331_CURRENT_INVENTORY_AUDIT.csv"
T331_CANDS = ROOT / "results" / "task331_200_cell_expansion_plan" / "TASK331_NOT_ACQUIRED_CANDIDATES.csv"
T332_SUIT = ROOT / "results" / "task332_batch1_preflight" / "TASK332_CELL_WINDOW_SUITABILITY.csv"
OUT_DIR = ROOT / "results" / "task333_reserve_preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
REQ_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")
WINDOWS = {
    "W1": "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z",
    "W2": "2024-09-01T00:00:00Z/2024-10-31T23:59:59Z",
    "W3": "2024-11-01T00:00:00Z/2024-12-31T23:59:59Z",
    "W4": "2025-01-01T00:00:00Z/2025-02-28T23:59:59Z",
}

NORTHERN_VERIFIED = [
    ("AP_GRID_10K_CELL_0427", "AP_GRID_10K_R022_C019", "Northern"),
    ("AP_GRID_10K_CELL_0335", "AP_GRID_10K_R019_C024", "Northern"),
]

RESERVE_TARGETS = [
    ("AP_GRID_10K_CELL_0672", "AP_GRID_10K_R029_C030", "Central"),
    ("AP_GRID_10K_CELL_0705", "AP_GRID_10K_R030_C030", "Central"),
    ("AP_GRID_10K_CELL_1679", "AP_GRID_10K_R067_C061", "Southern"),
    ("AP_GRID_10K_CELL_1645", "AP_GRID_10K_R065_C061", "Southern"),
]

BASE_STORAGE_B = 693_833_467
HARD_CEILING_B = 1_000_000_000
HEADROOM_B = HARD_CEILING_B - BASE_STORAGE_B


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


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
        headers={"Content-Type": "application/json", "User-Agent": "Task333-ReservePreflight/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8")).get("features", [])


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    geom_by_gid = {str(row[id_col]): row.geometry for _, row in gdf.iterrows()}
    proj_4326_to_6933 = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True).transform
    proj_6933_to_4326 = pyproj.Transformer.from_crs("EPSG:6933", "EPSG:4326", always_xy=True).transform

    inv_map = {r["cell_id"]: r for r in load_csv(T331_INV)}
    t286_cands = load_csv(T331_CANDS)
    t286_set = {r["cell_id"] for r in t286_cands}
    existing_tifs = [p.name for p in (ROOT / "data").rglob("*.tif")]

    # Phase 1: Inventory verification
    inv_rows = []
    target_geoms = {}
    for cid, gid, zone in RESERVE_TARGETS:
        ir = inv_map.get(cid, {})
        st = ir.get("optical_status", "MISSING")
        hits = [fn for fn in existing_tifs if (cid in fn or gid in fn)]
        g6933 = geom_by_gid.get(gid)
        target_geoms[cid] = (g6933, shp_transform(proj_6933_to_4326, g6933))
        inv_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone,
            "gpkg_verified": g6933 is not None, "inventory_status": st,
            "existing_disk_rasters": len(hits), "in_t286_reserve_pool": cid in t286_set,
            "eligible": (st == "NOT_ACQUIRED") and (len(hits) == 0) and (g6933 is not None) and (cid in t286_set),
        })

    # Phase 2: Bounded STAC preflight (16 queries)
    def run_query(cid: str, gid: str, zone: str, win: str, dt_range: str):
        g6933, g4326 = target_geoms[cid]
        c_area = g6933.area
        feats = stac_search(g4326.__geo_interface__, dt_range)
        srows = []
        by_op: dict[str, list[tuple[dict, object]]] = {}
        for f in feats:
            props = f.get("properties", {})
            acq_date = props.get("datetime", "")[:10]
            plat = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
            rel_orb = props.get("sat:relative_orbit", "")
            orb = f"R{int(rel_orb):03d}" if str(rel_orb).isdigit() else str(rel_orb)
            mgrs = props.get("s2:mgrs_tile", "")
            cloud = float(props.get("eo:cloud_cover", 100.0) or 100.0)
            op_key = f"{acq_date}_{plat}_{orb}"
            assets = f.get("assets", {})
            missing = [a for a in REQ_ASSETS if a not in assets]
            all_req = len(missing) == 0
            sgeom = shp_transform(proj_4326_to_6933, shape(f["geometry"]))
            fp_cov = round(g6933.intersection(sgeom).area / c_area * 100.0, 2)
            rec = {
                "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": win,
                "scene_id": f["id"], "acquisition_date": acq_date, "platform": plat,
                "relative_orbit": orb, "mgrs_tile": mgrs, "overpass_group": op_key,
                "eo_cloud_cover_pct": round(cloud, 2), "granule_footprint_cov_pct": fp_cov,
                "all_required_assets": all_req, "assets_missing": ",".join(missing) if missing else "NONE",
            }
            by_op.setdefault(op_key, []).append((rec, sgeom))

        union_all = None
        max_op_cov = 0.0
        for op_key, lst in by_op.items():
            u_op = lst[0][1]
            for _, g in lst[1:]:
                u_op = u_op.union(g)
            op_cov = round(g6933.intersection(u_op).area / c_area * 100.0, 2)
            max_op_cov = max(max_op_cov, op_cov)
            union_all = u_op if union_all is None else union_all.union(u_op)
            for rec, _ in lst:
                rec["overpass_union_cov_pct"] = op_cov
                srows.append(rec)

        tot_cov = round(g6933.intersection(union_all).area / c_area * 100.0, 2) if union_all is not None else 0.0
        n_ops = len(by_op)
        all_ok = any(r["all_required_assets"] for r in srows) if srows else False
        min_cl = round(min(r["eo_cloud_cover_pct"] for r in srows), 2) if srows else 100.0

        if len(srows) == 0:
            suit = "INSUFFICIENT_SCENE_EVIDENCE"
        elif not all_ok:
            suit = "MISSING_REQUIRED_ASSETS"
        elif tot_cov < 95.0:
            suit = "PARTIAL_SWATH_RISK"
        else:
            suit = "STRONG_METADATA_COVERAGE"

        return srows, {
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": win,
            "scenes_found": len(srows), "independent_overpasses": n_ops,
            "min_cloud_pct": min_cl, "max_single_overpass_cov_pct": max_op_cov,
            "window_union_cov_pct": tot_cov, "all_required_assets_ok": all_ok,
            "suitability_class": suit,
        }

    scene_rows = []
    win_rows = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(run_query, cid, gid, z, w, dt) for cid, gid, z in RESERVE_TARGETS for w, dt in WINDOWS.items()]
        for fut in as_completed(futs):
            sr, ws = fut.result()
            scene_rows.extend(sr)
            win_rows.append(ws)

    c_ord = {cid: i for i, (cid, _, _) in enumerate(RESERVE_TARGETS)}
    win_rows.sort(key=lambda r: (c_ord[r["cell_id"]], r["window"]))
    scene_rows.sort(key=lambda r: (c_ord[r["cell_id"]], r["window"], r["overpass_group"], r["scene_id"]))

    # Phase 3 & 4: Swath risk & Combined 6-cell batch
    used_ids = {c[0] for c in NORTHERN_VERIFIED + RESERVE_TARGETS} | {"AP_GRID_10K_CELL_0773", "AP_GRID_10K_CELL_0859", "AP_GRID_10K_CELL_1597", "AP_GRID_10K_CELL_1661"}
    rem_pool = [r for r in t286_cands if r["cell_id"] not in used_ids]

    swath_rows = []
    qualified_reserves = []
    failed_reserves = []
    for cid, gid, zone in RESERVE_TARGETS:
        cw = [r for r in win_rows if r["cell_id"] == cid]
        w1 = next(r for r in cw if r["window"] == "W1")
        ok4 = all(r["suitability_class"] == "STRONG_METADATA_COVERAGE" for r in cw)
        if ok4:
            qualified_reserves.append((cid, gid, zone))
        else:
            failed_reserves.append((cid, gid, zone, w1["window_union_cov_pct"], w1["suitability_class"]))
        same_z = [r for r in rem_pool if r["zone"] == zone]
        next_rep = f"{same_z[0]['cell_id']} ({same_z[0]['gpkg_cell_id']})" if (not ok4 and same_z) else "NONE"
        swath_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone,
            "w1_overpasses": w1["independent_overpasses"],
            "w1_union_cov_pct": w1["window_union_cov_pct"],
            "all_4w_strong": ok4,
            "status": "QUALIFIED" if ok4 else "EXCLUDED_SWATH_RISK",
            "fallback_from_t286_pool": next_rep,
        })

    # Combined batch table
    t332_suit_rows = [r for r in load_csv(T332_SUIT) if r["cell_id"] in {c[0] for c in NORTHERN_VERIFIED}]
    combined_rows = []
    for cid, gid, zone in NORTHERN_VERIFIED + qualified_reserves:
        src = "TASK332" if any(c[0] == cid for c in NORTHERN_VERIFIED) else "TASK333"
        src_wins = [r for r in (t332_suit_rows if src == "TASK332" else win_rows) if r["cell_id"] == cid]
        w1 = next(r for r in src_wins if r["window"] == "W1")
        combined_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "verified_in": src,
            "w1_overpasses": w1["independent_overpasses"], "w1_union_cov_pct": w1["window_union_cov_pct"],
            "all_4w_strong": True,
        })

    write_csv(OUT_DIR / "TASK333_INVENTORY_VERIFICATION.csv", inv_rows, list(inv_rows[0].keys()))
    write_csv(OUT_DIR / "TASK333_EXACT_SCENE_MANIFEST.csv", scene_rows, list(scene_rows[0].keys()))
    write_csv(OUT_DIR / "TASK333_CELL_WINDOW_SUITABILITY.csv", win_rows, list(win_rows[0].keys()))
    write_csv(OUT_DIR / "TASK333_SWATH_RISK_ANALYSIS.csv", swath_rows, list(swath_rows[0].keys()))
    write_csv(OUT_DIR / "TASK333_COMBINED_SIX_CELL_BATCH.csv", combined_rows, list(combined_rows[0].keys()))

    # Storage validation
    n_comb = len(combined_rows)
    exp_b = n_comb * 34_229_788 + 500_000
    worst_b = n_comb * int(37_405_309 * 1.08) + 5_000_000
    st_md = f"""# TASK 333 — Combined Batch Storage Validation (Decimal Bytes)

- **Hard Ceiling:** `{HARD_CEILING_B:,}` bytes
- **Current Baseline (Task 330):** `{BASE_STORAGE_B:,}` bytes | **Remaining Headroom:** `{HEADROOM_B:,}` bytes
- **Qualified Combined Batch Size:** `{n_comb}` cells (`{n_comb * 4}` windows)
- **Expected Storage:** `{exp_b:,}` bytes | **Worst-Case Storage (incl. QA, temp, cache, logs, retries):** **`{worst_b:,}` bytes** (within `247,386,398` B cap: `{worst_b <= 247_386_398}`)
- **Projected Worst-Case Cumulative:** **`{BASE_STORAGE_B + worst_b:,}` bytes** (`{HARD_CEILING_B - (BASE_STORAGE_B + worst_b):,}` bytes remaining headroom).
"""
    (OUT_DIR / "TASK333_STORAGE_VALIDATION.md").write_text(st_md, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    rec_md = f"""# TASK 333 — Final Recommendation

- **Reserve Preflight Outcome:** **`{len(qualified_reserves)} / 4` reserve cells qualified** (`STRONG_METADATA_COVERAGE` across all 4 windows `W1–W4`); `{len(failed_reserves)} / 4` failed.
- **Combined Verified Batch (`{n_comb}` cells):** `{', '.join(r['cell_id'] + ' (' + r['zone'] + ')' for r in combined_rows)}`
- **Storage:** Worst-case `{worst_b:,}` B (`<= 247,386,398` B cap), leaving `{HARD_CEILING_B - (BASE_STORAGE_B + worst_b):,}` B headroom under `1,000,000,000` B.
- **Runtime:** `{elapsed:.2f}s` | **Stopped before download; awaiting explicit user approval.**
"""
    (OUT_DIR / "TASK333_FINAL_RECOMMENDATION.md").write_text(rec_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task333_reserve_preflight.py\n"
        f"Mode: METADATA-ONLY BOUNDED PREFLIGHT (16 queries, 0 downloads, 0 edits)\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Qualified reserves: {len(qualified_reserves)}/4 | Combined batch: {n_comb} cells | Scenes: {len(scene_rows)}\n"
    )
    (OUT_DIR / "TASK333_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 333 COMPLETE] Elapsed={elapsed:.2f}s | QualifiedReserves={len(qualified_reserves)}/4 | CombinedBatch={n_comb} cells | WorstCase={worst_b:,} B")
    for r in swath_rows:
        print(f"  RESERVE {r['cell_id']} ({r['zone']}): W1_cov={r['w1_union_cov_pct']}% ops={r['w1_overpasses']} -> {r['status']} (fallback={r['fallback_from_t286_pool']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
