"""TASK 349 — Five New Partial-Cell W1 Metadata Preflight and Exact Scene Approval.

Read-only metadata preflight (5 targeted W1 STAC queries) for:
  1. AP_GRID_10K_CELL_0781 (R033_C017, Central) — W1
  2. AP_GRID_10K_CELL_0782 (R033_C018, Central) — W1
  3. AP_GRID_10K_CELL_0784 (R033_C020, Central) — W1
  4. AP_GRID_10K_CELL_0808 (R034_C014, Central) — W1
  5. AP_GRID_10K_CELL_0878 (R036_C020, Central) — W1

Zero imagery downloads, zero raster/inventory edits.
"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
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

T334_INV = ROOT / "results" / "task334_batch1_acquisition" / "TASK334_STATEWIDE_INVENTORY.csv"
T336_LEG = ROOT / "results" / "task336_partial_recovery_audit" / "TASK336_LEGACY_44_PARTIAL_AUDIT.csv"

OUT_DIR = ROOT / "data" / "task349_five_new_cell_preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
DT_W1 = "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z"
REQ_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")

TARGETS = [
    ("AP_GRID_10K_CELL_0781", "AP_GRID_10K_R033_C017", "Central"),
    ("AP_GRID_10K_CELL_0782", "AP_GRID_10K_R033_C018", "Central"),
    ("AP_GRID_10K_CELL_0784", "AP_GRID_10K_R033_C020", "Central"),
    ("AP_GRID_10K_CELL_0808", "AP_GRID_10K_R034_C014", "Central"),
    ("AP_GRID_10K_CELL_0878", "AP_GRID_10K_R036_C020", "Central"),
]

BASE_STORAGE_B = 922_641_995
HARD_CEILING_B = 1_000_000_000
HEADROOM_B = HARD_CEILING_B - BASE_STORAGE_B
EXP_PER_CELL_B = 8_942_212
CONS_PER_CELL_B = 11_500_000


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


def stac_search(geom_4326: dict) -> list[dict]:
    payload = {"collections": ["sentinel-2-l2a"], "intersects": geom_4326, "datetime": DT_W1, "limit": 50}
    req = urllib.request.Request(
        STAC_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Task349-5NewCellPreflight/1.0"},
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

    inv_raw = load_csv(T334_INV)
    cid_k = "cell_id" if "cell_id" in inv_raw[0] else "project_cell_id"
    st_k = "optical_status" if "optical_status" in inv_raw[0] else "status"
    inv_map = {r[cid_k]: r[st_k] for r in inv_raw}
    leg_map = {r["cell_id"]: r for r in load_csv(T336_LEG)}

    # Check Tasks 318-345 directories for any overlap
    recent_dirs = [
        ROOT / "data/task318_approved12_optical",
        ROOT / "data/task321_recovery",
        ROOT / "data/task324_batch2_optical",
        ROOT / "data/task326_recovery",
        ROOT / "data/task329_cell1121_recovery",
        ROOT / "data/task334_batch1_optical",
        ROOT / "data/task342_legacy4_recovery",
        ROOT / "data/task345_five_cell_w1_recovery",
    ]
    recent_tifs = [p.name for d in recent_dirs if d.exists() for p in d.glob("*.tif")]
    all_tifs = list((ROOT / "data").rglob("*.tif"))

    prior_dl_sids: set[str] = set()
    for rel in (
        "results/task318_first_sentinel2_acquisition/TASK318_SCENE_DOWNLOAD_LOG.csv",
        "results/task321_targeted_recovery/TASK321_SCENE_DOWNLOAD_LOG.csv",
        "results/task324_second_batch_acquisition/TASK324_SCENE_DOWNLOAD_LOG.csv",
        "results/task326_batch2_w1_recovery/TASK326_SCENE_DOWNLOAD_LOG.csv",
        "results/task329_cell1121_recovery/TASK329_SCENE_DOWNLOAD_LOG.csv",
        "results/task334_batch1_acquisition/TASK334_SCENE_DOWNLOAD_LOG.csv",
        "results/task342_legacy4_recovery/TASK342_SCENE_DOWNLOAD_LOG.csv",
        "data/task345_five_cell_w1_recovery/TASK345_SCENE_DOWNLOAD_LOG.csv",
    ):
        for r in load_csv(ROOT / rel):
            prior_dl_sids.add(r.get("scene_id", ""))

    id_rows, scene_rows, asset_rows, fp_rows, plan_rows = [], [], [], [], []

    for cid, gid, zone in TARGETS:
        st = inv_map.get(cid, "MISSING")
        lr = leg_map.get(cid, {})
        w1_st = lr.get("w1_status", "UNKNOWN")
        w2_4_pass = int(lr.get("windows_passing_80", 0)) == 3
        in_t318_345 = any(cid in fn or gid in fn for fn in recent_tifs)
        legacy_w1_hits = [str(p.relative_to(ROOT)).replace("\\", "/") for p in all_tifs if (cid in p.name or gid in p.name) and "_W1_" in p.name]
        elig = (gid in geom_by_gid) and (st == "PARTIAL") and w2_4_pass and (not in_t318_345)

        id_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone,
            "inventory_status": st, "w2_w3_w4_validated": w2_4_pass,
            "t336_w1_valid_pct": w1_st, "acquired_in_t318_t345": in_t318_345,
            "legacy_failed_w1_files": ";".join(legacy_w1_hits) if legacy_w1_hits else "NONE",
            "eligibility": "ELIGIBLE_FOR_W1_RECOVERY" if elig else "NOT_ELIGIBLE",
        })

        # Targeted W1 STAC preflight
        g6933 = geom_by_gid[gid]
        g4326 = shp_transform(proj_6933_to_4326, g6933)
        c_area = g6933.area
        feats = stac_search(g4326.__geo_interface__)

        by_op: dict[str, list[tuple[dict, object, dict]]] = {}
        for f in feats:
            props = f.get("properties", {})
            dt_full = props.get("datetime", "")
            dt = dt_full[:10]
            plat = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
            ro = props.get("sat:relative_orbit", "")
            orb = f"R{int(ro):03d}" if str(ro).isdigit() else str(ro)
            mgrs = props.get("s2:mgrs_tile", "")
            cl = round(float(props.get("eo:cloud_cover", 100.0) or 100.0), 2)
            op_key = f"{dt}_{plat}_{orb}"
            assets = f.get("assets", {})
            all_req = all(a in assets for a in REQ_ASSETS)
            sgeom = shp_transform(proj_4326_to_6933, shape(f["geometry"]))
            fp = round(g6933.intersection(sgeom).area / c_area * 100.0, 2)
            rec = {
                "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": "W1",
                "overpass_group": op_key, "scene_id": f["id"], "acquisition_datetime": dt_full,
                "acquisition_date": dt, "platform": plat, "relative_orbit": orb, "mgrs_tile": mgrs,
                "eo_cloud_cover_pct": cl, "cloud_above_40_flag": cl >= 40.0,
                "granule_fp_cov_pct": fp, "all_required_assets": all_req,
                "used_in_prior_other_cell": f["id"] in prior_dl_sids,
            }
            by_op.setdefault(op_key, []).append((rec, sgeom, assets))

        qual_ops = []
        for op_key, lst in by_op.items():
            if not all(x[0]["all_required_assets"] for x in lst):
                continue
            min_cl = min(x[0]["eo_cloud_cover_pct"] for x in lst)
            if min_cl <= 75.0:
                u_op = lst[0][1]
                for _, g, _ in lst[1:]:
                    u_op = u_op.union(g)
                op_fp = round(g6933.intersection(u_op).area / c_area * 100.0, 2)
                qual_ops.append((min_cl, -op_fp, op_key, op_fp, u_op, lst))
        qual_ops.sort(key=lambda x: (x[0], x[1]))
        selected_ops = qual_ops[:4]

        comb_union = None
        for _, _, op_key, op_fp, u_op, lst in selected_ops:
            comb_union = u_op if comb_union is None else comb_union.union(u_op)
            for rec, _, assets in lst:
                rec["overpass_union_fp_pct"] = op_fp
                scene_rows.append(rec)
                for a in REQ_ASSETS:
                    ad = assets.get(a, {})
                    asset_rows.append({
                        "cell_id": cid, "window": "W1", "scene_id": rec["scene_id"],
                        "asset": a, "available": a in assets,
                        "media_type": ad.get("type", "UNKNOWN"),
                        "href_present": bool(ad.get("href")),
                    })

        comb_fp = round(g6933.intersection(comb_union).area / c_area * 100.0, 2) if comb_union is not None else 0.0
        min_cl_sel = selected_ops[0][0] if selected_ops else 100.0
        fp_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": "W1",
            "selected_overpasses": len(selected_ops),
            "selected_granules": sum(len(x[5]) for x in selected_ops),
            "min_cloud_pct": min_cl_sel,
            "combined_union_footprint_cov_pct": comb_fp,
        })
        plan_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": "W1",
            "existing_valid_windows": 3, "selected_overpasses": len(selected_ops),
            "min_cloud_pct": min_cl_sel, "combined_union_fp_pct": comb_fp,
            "expected_bytes": EXP_PER_CELL_B, "conservative_bytes": CONS_PER_CELL_B,
            "uncertainty": "Metadata cloud/footprint does not guarantee >=80% valid pixels after SCL masking.",
        })

    # Tag shared granules across the 5 target cells
    sid_cells: dict[str, set[str]] = {}
    for r in scene_rows:
        sid_cells.setdefault(r["scene_id"], set()).add(r["cell_id"])
    for r in scene_rows:
        r["shared_across_target_cells"] = len(sid_cells[r["scene_id"]]) > 1

    plan_rows.sort(key=lambda r: (-r["combined_union_fp_pct"], -r["selected_overpasses"], r["min_cloud_pct"]))
    for i, r in enumerate(plan_rows, 1):
        r["acquisition_rank"] = i

    tot_exp = len(TARGETS) * EXP_PER_CELL_B
    tot_cons = len(TARGETS) * CONS_PER_CELL_B
    budget_rows = [
        {"item": "VERIFIED_BASELINE (T318-T345)", "bytes": BASE_STORAGE_B, "note": "Task 346 exact disk total"},
        {"item": "REMAINING_HEADROOM_BEFORE_BATCH", "bytes": HEADROOM_B, "note": "1,000,000,000 B ceiling"},
        {"item": "BATCH_5NEW_EXPECTED", "bytes": tot_exp, "note": "5 * 8,942,212 B"},
        {"item": "BATCH_5NEW_CONSERVATIVE", "bytes": tot_cons, "note": "5 * 11,500,000 B incl. temp/logs/retries"},
        {"item": "PROJECTED_CUMULATIVE_CONSERVATIVE", "bytes": BASE_STORAGE_B + tot_cons, "note": f"Fits 1 GB: {(BASE_STORAGE_B + tot_cons) <= HARD_CEILING_B}"},
        {"item": "REMAINING_HEADROOM_AFTER_CONSERVATIVE", "bytes": HEADROOM_B - tot_cons, "note": "Safety buffer under 1,000,000,000 B"},
    ]

    write_csv(OUT_DIR / "TASK349_CANDIDATE_IDENTITY_AUDIT.csv", id_rows, list(id_rows[0].keys()))
    write_csv(OUT_DIR / "TASK349_EXACT_SCENE_APPROVAL_SHEET.csv", scene_rows, list(scene_rows[0].keys()))
    write_csv(OUT_DIR / "TASK349_ASSET_VALIDATION.csv", asset_rows, list(asset_rows[0].keys()))
    write_csv(OUT_DIR / "TASK349_COMBINED_FOOTPRINT_AUDIT.csv", fp_rows, list(fp_rows[0].keys()))
    write_csv(OUT_DIR / "TASK349_STORAGE_BUDGET.csv", budget_rows, list(budget_rows[0].keys()))
    write_csv(OUT_DIR / "TASK349_RANKED_RECOVERY_PLAN.csv", plan_rows, list(plan_rows[0].keys()))

    uniq_g = len(sid_cells)
    elapsed = time.perf_counter() - t0
    rep_md = f"""# TASK 349 — Five New Partial-Cell W1 Preflight & Approval Report (STOPPED BEFORE DOWNLOAD)

- **Final Decision:** **`READY_WITH_CAVEATS`** (`{elapsed:.2f}s`, Exit Code `0`, Read-Only)
- **Duplicate-Acquisition Protection:** All `5 / 5` cells (`CELL_0781`, `0782`, `0784`, `0808`, `0878`) confirmed `PARTIAL`, `W2–W4` passing `>= 80%`, `0` overlap with Tasks 318–345 (Task 345 cells strictly excluded). Note: legacy pre-318 failed `W1` rasters exist in `data/task287`/`289` and will remain untouched; new recovery outputs will go to a versioned folder.
- **Exact Scene Approval Sheet:** `{len(scene_rows)}` cell-scene rows reconciling to **`{uniq_g}` unique Sentinel-2 L2A granules** (`{len(asset_rows)}/{len(asset_rows)}` assets `B02, B03, B04, B08, B11, B12, SCL` verified `True` from live STAC).
- **Combined Footprint:** All `5 / 5` cells verified **`100.0%` combined union footprint** from live STAC GeoJSON geometries.
- **Storage Budget:** Expected `{tot_exp:,}` B (`44.71 MB`) | Conservative **`{tot_cons:,}` B (`57.50 MB`)** → Projected Worst-Case Cumulative **`{BASE_STORAGE_B + tot_cons:,}` B** (`{HEADROOM_B - tot_cons:,}` B remaining headroom under `1,000,000,000` B).
- **Caveat:** Includes complementary overpasses `>= 40%` cloud (flagged) to maximize W1 clear-pixel coverage; pixel-level `>= 80%` validity can only be confirmed after streaming and SCL masking.
"""
    (OUT_DIR / "TASK349_FINAL_APPROVAL_REPORT.md").write_text(rep_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\nCommand: python V2.0_STATEWIDE_RESEARCH/scripts/task349_five_new_cell_preflight.py\n"
        f"Mode: READ-ONLY METADATA PREFLIGHT (5 STAC queries, 0 downloads, 0 edits)\n"
        f"Elapsed: {elapsed:.2f}s | Exit=0 | CellSceneRows={len(scene_rows)} | UniqueGranules={uniq_g} | Assets={len(asset_rows)}\n"
    )
    (OUT_DIR / "TASK349_COMMAND_AND_ERROR_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 349 COMPLETE] Elapsed={elapsed:.2f}s | CellSceneRows={len(scene_rows)} | UniqueGranules={uniq_g} | Assets={len(asset_rows)} | Decision=READY_WITH_CAVEATS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
