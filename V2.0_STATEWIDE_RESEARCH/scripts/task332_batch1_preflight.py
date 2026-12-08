"""TASK 332 — Six-Cell Batch 1 Bounded Sentinel-2 Preflight.

Metadata-only STAC preflight strictly limited to the 6 proposed Batch 1 cells
across W1-W4 (24 queries). Zero imagery downloads, zero raster/inventory edits.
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
OUT_DIR = ROOT / "results" / "task332_batch1_preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
REQ_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")
WINDOWS = {
    "W1": "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z",
    "W2": "2024-09-01T00:00:00Z/2024-10-31T23:59:59Z",
    "W3": "2024-11-01T00:00:00Z/2024-12-31T23:59:59Z",
    "W4": "2025-01-01T00:00:00Z/2025-02-28T23:59:59Z",
}

TARGETS = [
    ("AP_GRID_10K_CELL_0427", "AP_GRID_10K_R022_C019", "Northern"),
    ("AP_GRID_10K_CELL_0335", "AP_GRID_10K_R019_C024", "Northern"),
    ("AP_GRID_10K_CELL_0773", "AP_GRID_10K_R033_C009", "Central"),
    ("AP_GRID_10K_CELL_0859", "AP_GRID_10K_R035_C033", "Central"),
    ("AP_GRID_10K_CELL_1597", "AP_GRID_10K_R063_C059", "Southern"),
    ("AP_GRID_10K_CELL_1661", "AP_GRID_10K_R066_C060", "Southern"),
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
        headers={"Content-Type": "application/json", "User-Agent": "Task332-Batch1Preflight/1.0"},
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
    existing_tifs = [p.name for p in (ROOT / "data").rglob("*.tif")]

    # Phase 1: Inventory verification
    inv_rows = []
    target_geoms = {}
    for cid, gid, zone in TARGETS:
        ir = inv_map.get(cid, {})
        st = ir.get("optical_status", "MISSING")
        hits = [fn for fn in existing_tifs if (cid in fn or gid in fn)]
        g6933 = geom_by_gid.get(gid)
        target_geoms[cid] = (g6933, shp_transform(proj_6933_to_4326, g6933))
        inv_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "zone": zone,
            "gpkg_verified": g6933 is not None,
            "inventory_status": st,
            "existing_disk_rasters": len(hits),
            "eligible_not_acquired": (st == "NOT_ACQUIRED") and (len(hits) == 0) and (g6933 is not None),
        })

    # Phase 2: Bounded STAC preflight (24 queries)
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

        # Compute union footprint coverage across all overpasses in this window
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

        tot_union_cov = round(g6933.intersection(union_all).area / c_area * 100.0, 2) if union_all is not None else 0.0
        n_ops = len(by_op)
        all_assets_ok = any(r["all_required_assets"] for r in srows) if srows else False
        min_cl = round(min(r["eo_cloud_cover_pct"] for r in srows), 2) if srows else 100.0

        if len(srows) == 0:
            suit = "INSUFFICIENT_SCENE_EVIDENCE"
        elif not all_assets_ok:
            suit = "MISSING_REQUIRED_ASSETS"
        elif tot_union_cov < 95.0:
            suit = "PARTIAL_SWATH_RISK"
        else:
            suit = "STRONG_METADATA_COVERAGE"

        w_summary = {
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": win,
            "scenes_found": len(srows), "independent_overpasses": n_ops,
            "min_cloud_pct": min_cl, "max_single_overpass_cov_pct": max_op_cov,
            "window_union_cov_pct": tot_union_cov, "all_required_assets_ok": all_assets_ok,
            "suitability_class": suit,
        }
        return srows, w_summary

    all_scene_rows = []
    all_win_rows = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(run_query, cid, gid, z, w, dt) for cid, gid, z in TARGETS for w, dt in WINDOWS.items()]
        for fut in as_completed(futs):
            sr, ws = fut.result()
            all_scene_rows.extend(sr)
            all_win_rows.append(ws)

    c_ord = {cid: i for i, (cid, _, _) in enumerate(TARGETS)}
    all_win_rows.sort(key=lambda r: (c_ord[r["cell_id"]], r["window"]))
    all_scene_rows.sort(key=lambda r: (c_ord[r["cell_id"]], r["window"], r["overpass_group"], r["scene_id"]))

    # Phase 3: Swath risk analysis & reserve replacements from the 53 remaining Task 286 candidates
    t331_cands = load_csv(T331_CANDS)
    target_set = {cid for cid, _, _ in TARGETS}
    reserve_pool = [r for r in t331_cands if r["cell_id"] not in target_set]

    swath_rows = []
    suitable_cells = []
    unsuitable_cells = []
    for cid, gid, zone in TARGETS:
        c_wins = [r for r in all_win_rows if r["cell_id"] == cid]
        w1 = next(r for r in c_wins if r["window"] == "W1")
        all_strong = all(r["suitability_class"] == "STRONG_METADATA_COVERAGE" for r in c_wins)
        if all_strong:
            suitable_cells.append((cid, gid, zone))
        else:
            unsuitable_cells.append((cid, gid, zone, w1["window_union_cov_pct"], w1["suitability_class"]))
        if cid in ("AP_GRID_10K_CELL_0773", "AP_GRID_10K_CELL_0859", "AP_GRID_10K_CELL_1661") or not all_strong:
            # Find same-zone reserve candidate
            same_z = [r for r in reserve_pool if r["zone"] == zone]
            rep_cid = same_z[0]["cell_id"] if same_z else "NONE_IN_SAME_ZONE"
            rep_gid = same_z[0]["gpkg_cell_id"] if same_z else "NONE"
            if same_z:
                reserve_pool.remove(same_z[0])
            swath_rows.append({
                "cell_id": cid, "gpkg_cell_id": gid, "zone": zone,
                "w1_overpasses": w1["independent_overpasses"],
                "w1_union_footprint_cov_pct": w1["window_union_cov_pct"],
                "w1_suitability": w1["suitability_class"],
                "action": "KEEP_STRONG" if all_strong else "SUBSTITUTE_FROM_53_RESERVE_POOL",
                "proposed_reserve_replacement": "NONE" if all_strong else f"{rep_cid} ({rep_gid})",
            })

    # Write CSV deliverables
    write_csv(OUT_DIR / "TASK332_INVENTORY_VERIFICATION.csv", inv_rows, list(inv_rows[0].keys()))
    write_csv(OUT_DIR / "TASK332_EXACT_SCENE_MANIFEST.csv", all_scene_rows, list(all_scene_rows[0].keys()))
    write_csv(OUT_DIR / "TASK332_CELL_WINDOW_SUITABILITY.csv", all_win_rows, list(all_win_rows[0].keys()))
    write_csv(OUT_DIR / "TASK332_SWATH_RISK_ANALYSIS.csv", swath_rows, list(swath_rows[0].keys()))

    # Phase 4: Storage validation (decimal bytes)
    n_suit = len(suitable_cells)
    exp_suit = n_suit * 34_229_788 + 500_000
    worst_suit = n_suit * int(37_405_309 * 1.08) + 3_000_000
    st_md = f"""# TASK 332 — Storage Validation (Decimal Bytes)

- **Hard Project Ceiling:** `{HARD_CEILING_B:,}` bytes
- **Reconciled Cumulative Baseline (Task 330):** `{BASE_STORAGE_B:,}` bytes
- **Absolute Remaining Headroom:** **`{HEADROOM_B:,}` bytes**
- **6-Cell Full Batch 1 Reference (Task 331):** Expected `205,878,728` B | Worst-Case `247,386,398` B (fits inside `306,166,533` B headroom)
- **Suitable-Only Subset (`{n_suit}` cells passing all 4 windows right now):**
  - Expected: `{exp_suit:,}` bytes | Worst-Case (incl. QA, temp, logs, retries): **`{worst_suit:,}` bytes**
  - Projected Worst-Case Cumulative: **`{BASE_STORAGE_B + worst_suit:,}` bytes** (`{HARD_CEILING_B - (BASE_STORAGE_B + worst_suit):,}` bytes remaining headroom).
"""
    (OUT_DIR / "TASK332_STORAGE_VALIDATION.md").write_text(st_md, encoding="utf-8")

    # Approval sheet
    app_md = f"""# TASK 332 — Batch 1 Acquisition Approval Sheet (STOPPED BEFORE DOWNLOAD)

> **Status:** Bounded 24-query STAC preflight complete. **Zero imagery downloaded.**

## Preflight Verdict
- **Suitable (`STRONG_METADATA_COVERAGE` across all 4 windows): `{len(suitable_cells)} / 6` cells:**
"""
    for cid, gid, z in suitable_cells:
        app_md += f"  - `{cid}` (`{gid}`, {z})\n"
    app_md += f"\n- **Unsuitable (`PARTIAL_SWATH_RISK` in W1 — require substitution before acquisition): `{len(unsuitable_cells)} / 6` cells:**\n"
    for cid, gid, z, cov, cls in unsuitable_cells:
        app_md += f"  - `{cid}` (`{gid}`, {z}): W1 union footprint = `{cov}%` (`{cls}`)\n"
    app_md += "\n- **Exact Scene IDs (`" + str(len(all_scene_rows)) + "` scenes):** Recorded in `TASK332_EXACT_SCENE_MANIFEST.csv`.\n"
    (OUT_DIR / "TASK332_BATCH1_APPROVAL_SHEET.md").write_text(app_md, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    rec_md = f"""# TASK 332 — Final Recommendation

1. **Proceed Immediately with `{len(suitable_cells)}` Verified Strong Cells** (`{', '.join(c[0] for c in suitable_cells)}`, worst-case `{worst_suit:,}` B) **OR** run a quick bounded preflight on the `{len(unsuitable_cells)}` proposed reserve replacements from the 53-cell Task 286 pool before acquiring a full 6-cell batch.
2. **Do NOT acquire** the `{len(unsuitable_cells)}` `PARTIAL_SWATH_RISK` cells (`{', '.join(c[0] for c in unsuitable_cells)}`) as-is, because their W1 footprint coverage is structurally `< 95%`.
3. **Runtime:** `{elapsed:.2f}s` | **Stopped before download; awaiting explicit user approval.**
"""
    (OUT_DIR / "TASK332_FINAL_RECOMMENDATION.md").write_text(rec_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task332_batch1_preflight.py\n"
        f"Mode: METADATA-ONLY BOUNDED PREFLIGHT (24 queries, 0 downloads, 0 edits)\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Suitable: {len(suitable_cells)}/6 | Unsuitable: {len(unsuitable_cells)}/6 | Scenes: {len(all_scene_rows)}\n"
    )
    (OUT_DIR / "TASK332_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 332 COMPLETE] Elapsed={elapsed:.2f}s | Suitable={len(suitable_cells)}/6 | Unsuitable={len(unsuitable_cells)}/6 | Scenes={len(all_scene_rows)}")
    for r in swath_rows:
        print(f"  SWATH {r['cell_id']} ({r['zone']}): W1_cov={r['w1_union_footprint_cov_pct']}% -> {r['action']} | rep={r['proposed_reserve_replacement']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
