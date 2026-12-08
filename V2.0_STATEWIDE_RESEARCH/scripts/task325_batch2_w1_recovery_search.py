"""TASK 325 — Targeted W1 Recovery Search for Batch 2.

Metadata-only STAC search (Planetary Computer sentinel-2-l2a) for:
  1. CELL_1598 (R063_C060) W1 (62.73%)
  2. CELL_1121 (R043_C032) W1 (48.32%)
  3. CELL_0973 (R039_C017) W1 (75.83%)

Zero imagery downloads. Zero changes to Task 318, 321, or 324 outputs.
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
import rasterio
from shapely.geometry import box, shape
from shapely.ops import transform as shp_transform

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

T322_SCENES = ROOT / "results" / "task322_second_batch_selection" / "TASK322_SCENE_MANIFEST.csv"
T324_DL = ROOT / "results" / "task324_second_batch_acquisition" / "TASK324_SCENE_DOWNLOAD_LOG.csv"
T324_DATA = ROOT / "data" / "task324_batch2_optical"
OUT_DIR = ROOT / "results" / "task325_batch2_w1_recovery_search"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
DT_RANGE = "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z"
REQ_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")

TARGETS = [
    ("AP_GRID_10K_CELL_1598", "AP_GRID_10K_R063_C060", "W1", 62.73),
    ("AP_GRID_10K_CELL_1121", "AP_GRID_10K_R043_C032", "W1", 48.32),
    ("AP_GRID_10K_CELL_0973", "AP_GRID_10K_R039_C017", "W1", 75.83),
]

CUM_STORAGE_B = 658_283_474
HARD_CEILING_B = 1_000_000_000
HEADROOM_B = HARD_CEILING_B - CUM_STORAGE_B


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def stac_search(geom_4326: dict) -> list[dict]:
    payload = {
        "collections": ["sentinel-2-l2a"],
        "intersects": geom_4326,
        "datetime": DT_RANGE,
        "limit": 100,
    }
    req = urllib.request.Request(
        STAC_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Task325-Batch2W1Recovery/1.0"},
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

    t322_set = {(r["project_cell_id"], r["window"], r["scene_id"]) for r in load_csv(T322_SCENES)}
    t324_set = {(r["cell_id"], r["window"], r["scene_id"]) for r in load_csv(T324_DL)}

    cand_rows = []
    op_rows = []
    assess_rows = []

    for cid, gid, win, cur_valid in TARGETS:
        # Check unused authorized Task 322 scenes first
        t322_w1 = {sid for (c, w, sid) in t322_set if c == cid and w == win}
        t324_w1 = {sid for (c, w, sid) in t324_set if c == cid and w == win}
        unused_t322 = sorted(t322_w1 - t324_w1)

        cell_geom_6933 = gdf[gdf[id_col] == gid].geometry.iloc[0]
        cell_geom_4326 = shp_transform(proj_6933_to_4326, cell_geom_6933)
        cell_area = cell_geom_6933.area

        # Read Task 324 QA mask to identify deficient quadrants
        qp = T324_DATA / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif"
        with rasterio.open(qp) as ds:
            qa_b1 = ds.read(1)
            b = ds.bounds
        midx, midy = (b.left + b.right) / 2.0, (b.bottom + b.top) / 2.0
        q_valid = {
            "NW": float(qa_b1[:500, :500].mean() * 100.0),
            "NE": float(qa_b1[:500, 500:].mean() * 100.0),
            "SW": float(qa_b1[500:, :500].mean() * 100.0),
            "SE": float(qa_b1[500:, 500:].mean() * 100.0),
        }
        q_boxes = {
            "NW": box(b.left, midy, midx, b.top),
            "NE": box(midx, midy, b.right, b.top),
            "SW": box(b.left, b.bottom, midx, midy),
            "SE": box(midx, b.bottom, b.right, midy),
        }
        def_quads = [q for q, v in q_valid.items() if v < 80.0]

        feats = stac_search(cell_geom_4326.__geo_interface__)
        by_op: dict[str, list[dict]] = {}

        for f in feats:
            sid = f["id"]
            props = f.get("properties", {})
            acq_date = props.get("datetime", "")[:10]
            plat = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
            rel_orb = props.get("sat:relative_orbit", "")
            orb = f"R{int(rel_orb):03d}" if str(rel_orb).isdigit() else str(rel_orb)
            mgrs = props.get("s2:mgrs_tile", "")
            cloud = float(props.get("eo:cloud_cover", 100.0) or 100.0)
            op_group = f"{acq_date}_{plat}_{orb}"

            assets = f.get("assets", {})
            missing = [a for a in REQ_ASSETS if a not in assets]
            all_req = len(missing) == 0

            sgeom = shp_transform(proj_4326_to_6933, shape(f["geometry"]))
            fp_cov = round(cell_geom_6933.intersection(sgeom).area / cell_area * 100.0, 2)
            in_t322 = sid in t322_w1
            in_t324 = sid in t324_w1

            rec = {
                "cell_id": cid,
                "gpkg_cell_id": gid,
                "window": win,
                "scene_id": sid,
                "acquisition_date": acq_date,
                "platform": plat,
                "relative_orbit": orb,
                "mgrs_tile": mgrs,
                "overpass_group": op_group,
                "eo_cloud_cover_pct": round(cloud, 2),
                "cell_footprint_coverage_pct": fp_cov,
                "all_required_assets": all_req,
                "in_task322": in_t322,
                "processed_in_task324": in_t324,
                "is_new_candidate": not in_t324,
                "_geom": sgeom,
            }
            by_op.setdefault(op_group, []).append(rec)

        new_ops = []
        for op_group, recs in sorted(by_op.items()):
            ugeom = recs[0]["_geom"]
            for r in recs[1:]:
                ugeom = ugeom.union(r["_geom"])
            op_fp = round(cell_geom_6933.intersection(ugeom).area / cell_area * 100.0, 2)
            min_cl = min(r["eo_cloud_cover_pct"] for r in recs)
            all_ok = all(r["all_required_assets"] for r in recs)
            used_324 = any(r["processed_in_task324"] for r in recs)
            def_cov = [f"{q}:{q_boxes[q].intersection(ugeom).area/q_boxes[q].area*100:.0f}%" for q in def_quads if q_boxes[q].intersection(ugeom).area / q_boxes[q].area > 0.5]

            op_rec = {
                "cell_id": cid,
                "gpkg_cell_id": gid,
                "window": win,
                "overpass_group": op_group,
                "acquisition_date": recs[0]["acquisition_date"],
                "platform": recs[0]["platform"],
                "relative_orbit": recs[0]["relative_orbit"],
                "granule_count": len(recs),
                "mgrs_tiles": ";".join(sorted({r["mgrs_tile"] for r in recs})),
                "min_cloud_pct": min_cl,
                "overpass_footprint_cov_pct": op_fp,
                "deficient_quads_covered": ";".join(def_cov) if def_cov else "NONE",
                "all_required_assets": all_ok,
                "processed_in_task324": used_324,
                "scene_ids": ";".join(r["scene_id"] for r in recs),
            }
            op_rows.append(op_rec)
            if (not used_324) and all_ok and op_fp >= 50.0 and min_cl <= 85.0:
                new_ops.append(op_rec)

            for r in recs:
                rc = {k: v for k, v in r.items() if k != "_geom"}
                rc["overpass_footprint_cov_pct"] = op_fp
                cand_rows.append(rc)

        new_ops.sort(key=lambda x: (-x["overpass_footprint_cov_pct"], x["min_cloud_pct"]))
        top_new = new_ops[:4]

        if len(top_new) >= 3 and top_new[0]["min_cloud_pct"] <= 60.0:
            cls = "A_STRONG_RECOVERY_OPPORTUNITY"
        elif len(top_new) >= 1:
            cls = "B_POSSIBLE_RECOVERY_OPPORTUNITY"
        else:
            cls = "C_NO_PROMISING_ADDITIONAL_OBSERVATIONS"

        assess_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "window": win,
            "current_t324_valid_pct": cur_valid,
            "deficient_quadrants": ";".join(def_quads),
            "unused_t322_authorized_scenes": len(unused_t322),
            "total_stac_scenes": len(feats),
            "total_independent_overpasses": len(by_op),
            "new_promising_overpasses": len(new_ops),
            "top_proposed_overpasses": ";".join(o["overpass_group"] for o in top_new) if top_new else "NONE",
            "top_min_cloud_range": f"{top_new[0]['min_cloud_pct']}%-{top_new[-1]['min_cloud_pct']}%" if top_new else "NONE",
            "proposed_scene_ids": ";".join(o["scene_ids"] for o in top_new) if top_new else "NONE",
            "recovery_classification": cls,
        })

    write_csv(OUT_DIR / "TASK325_RECOVERY_CANDIDATES.csv", cand_rows, list(cand_rows[0].keys()))
    write_csv(OUT_DIR / "TASK325_OVERPASS_ANALYSIS.csv", op_rows, list(op_rows[0].keys()))
    write_csv(OUT_DIR / "TASK325_WINDOW_RECOVERY_ASSESSMENT.csv", assess_rows, list(assess_rows[0].keys()))

    # Storage estimate (gross additional)
    avg_win_b = 9_351_327  # measured Task 324 average per window (261,837,161 / 28)
    est_gross_3 = avg_win_b * 3 + 2_000_000  # 3 windows + 2 MB reports/temp overhead
    proj_cum = CUM_STORAGE_B + est_gross_3

    st_md = f"""# TASK 325 — Batch 2 W1 Recovery Storage Estimate

- **Hard Project Acquisition Ceiling:** `{HARD_CEILING_B:,}` bytes (`1,000.00 MB`)
- **Current Actual Cumulative Storage (Task 318 + 321 + 324):** `{CUM_STORAGE_B:,}` bytes (`658.28 MB`)
- **Current Remaining Headroom:** **`{HEADROOM_B:,}` bytes (`341.72 MB`)**
- **Measured Task 324 Average per Window (Spectral + QA):** `{avg_win_b:,}` bytes (`9.35 MB`)
- **Estimated Gross Additional Storage (3 Recovery Windows + 2 MB Temp/Reports, WarpedVRT streaming, 0 raw tile cache):** **`{est_gross_3:,}` bytes (`{est_gross_3/1e6:.2f} MB`)**
- **Projected Post-Recovery Cumulative Storage:** **`{proj_cum:,}` bytes (`{proj_cum/1e6:.2f} MB`)**
- **Projected Remaining Headroom:** **`{HARD_CEILING_B - proj_cum:,}` bytes (`{(HARD_CEILING_B - proj_cum)/1e6:.2f} MB`)**
"""
    (OUT_DIR / "TASK325_STORAGE_ESTIMATE.md").write_text(st_md, encoding="utf-8")

    app_md = "# TASK 325 — Batch 2 W1 Recovery Acquisition Approval Sheet (STOPPED BEFORE DOWNLOAD)\n\n"
    app_md += "> **Status:** Metadata-only search complete. **Zero imagery downloaded.** Explicit user approval required before streaming any candidate scenes.\n\n"
    for r in assess_rows:
        app_md += f"## {r['cell_id']} (`{r['gpkg_cell_id']}`) — {r['window']}\n"
        app_md += f"- **Classification:** **`{r['recovery_classification']}`**\n"
        app_md += f"- **Current Valid Pixels:** `{r['current_t324_valid_pct']}%` (Deficient Quadrants: `{r['deficient_quadrants']}`)\n"
        app_md += f"- **Unused Task 322 Authorized Scenes:** `{r['unused_t322_authorized_scenes']}`\n"
        app_md += f"- **New Promising Overpasses (`>=50%` footprint, `<=85%` cloud):** `{r['new_promising_overpasses']}` (Top cloud range: `{r['top_min_cloud_range']}`)\n"
        app_md += f"- **Top Proposed Overpasses:** `{r['top_proposed_overpasses']}`\n"
        app_md += f"- **Proposed Exact Scene IDs:** `{r['proposed_scene_ids']}`\n\n"
    (OUT_DIR / "TASK325_ACQUISITION_APPROVAL_SHEET.md").write_text(app_md, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    impl_md = f"""# TASK 325 — Batch 2 W1 Targeted Recovery Search Report

- **Timestamp (UTC):** `{ts}` | **Runtime:** `{elapsed:.2f}s` | **Mode:** Metadata-Only STAC Search (`0` downloads)
- **Targets Audited:** `CELL_1598 W1` (`62.73%`), `CELL_1121 W1` (`48.32%`), `CELL_0973 W1` (`75.83%`)
- **Total Scenes Catalogued:** `{len(cand_rows)}` across `{len(op_rows)}` independent overpasses
- **Gross Additional Storage Estimate:** `{est_gross_3:,}` bytes (`{est_gross_3/1e6:.2f} MB`) → Projected Cumulative `{proj_cum:,}` bytes (`< 1,000,000,000` B ceiling)
- **Status:** **STOPPED BEFORE DOWNLOADING. ALL 118 COMPLETE_VALIDATED CELLS UNTOUCHED.**
"""
    (OUT_DIR / "TASK325_IMPLEMENTATION_REPORT.md").write_text(impl_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task325_batch2_w1_recovery_search.py\n"
        f"Mode: METADATA-ONLY (0 downloads, 0 raster edits)\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Scenes catalogued: {len(cand_rows)} | Overpasses: {len(op_rows)}\n"
    )
    (OUT_DIR / "TASK325_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 325 COMPLETE] Elapsed={elapsed:.2f}s | Scenes={len(cand_rows)} | Overpasses={len(op_rows)}")
    for r in assess_rows:
        print(f"  {r['cell_id']} {r['window']}: {r['recovery_classification']} | new_ops={r['new_promising_overpasses']} | cloud={r['top_min_cloud_range']} | top={r['top_proposed_overpasses']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
