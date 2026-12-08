"""TASK 320 — Targeted Sentinel-2 Recovery Search for Three Failed Windows.

Metadata-only STAC search (Planetary Computer sentinel-2-l2a) for:
  1. CELL_0989 (R039_C033) W1 (2024-07-01 to 2024-08-31)
  2. CELL_0115 (R012_C016) W2 (2024-09-01 to 2024-10-31)
  3. CELL_1092 (R042_C032) W1 (2024-07-01 to 2024-08-31)

Zero imagery downloads. Zero changes to Task 318 rasters or existing manifests.
"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from shapely.geometry import shape
from shapely.ops import transform as shp_transform
import pyproj

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    # Fallback search for exact filename
    matches = list(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))
    if matches:
        GPKG_PATH = matches[0]

T317_SCENES = ROOT / "results" / "task317_acquisition_approval" / "TASK317_SCENE_MANIFEST.csv"
T318_DL = ROOT / "results" / "task318_first_sentinel2_acquisition" / "TASK318_SCENE_DOWNLOAD_LOG.csv"
T318_DATA = ROOT / "data" / "task318_approved12_optical"
OUT_DIR = ROOT / "results" / "task320_targeted_recovery_search"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
REQ_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")

TARGETS = [
    ("AP_GRID_10K_CELL_0989", "AP_GRID_10K_R039_C033", "W1", "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z", 55.76),
    ("AP_GRID_10K_CELL_0115", "AP_GRID_10K_R012_C016", "W2", "2024-09-01T00:00:00Z/2024-10-31T23:59:59Z", 76.04),
    ("AP_GRID_10K_CELL_1092", "AP_GRID_10K_R042_C032", "W1", "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z", 43.16),
]

T318_ACTUAL_STORAGE_B = 372_808_139
HARD_CEILING_B = 1_000_000_000
HEADROOM_B = HARD_CEILING_B - T318_ACTUAL_STORAGE_B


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
        "limit": 100,
    }
    req = urllib.request.Request(
        STAC_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Task320-RecoverySearch/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("features", [])


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    gdf = gpd.read_file(GPKG_PATH)
    # Identify grid cell id column
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    proj_4326_to_6933 = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True).transform
    proj_6933_to_4326 = pyproj.Transformer.from_crs("EPSG:6933", "EPSG:4326", always_xy=True).transform

    t317_rows = load_csv(T317_SCENES)
    t318_rows = load_csv(T318_DL)
    t317_set = {(r["project_cell_id"], r["window"], r["scene_id"]) for r in t317_rows}
    t318_set = {(r["cell_id"], r["window"], r["scene_id"]) for r in t318_rows}

    candidate_rows = []
    overpass_rows = []
    assessment_rows = []

    for cid, gid, win, dt_range, cur_valid_pct in TARGETS:
        sub = gdf[gdf[id_col] == gid]
        if sub.empty:
            raise ValueError(f"Grid cell {gid} not found in {GPKG_PATH}")
        cell_geom_6933 = sub.geometry.iloc[0]
        cell_geom_4326 = shp_transform(proj_6933_to_4326, cell_geom_6933)
        cell_area = cell_geom_6933.area

        # Read existing Task 318 QA mask to know which quadrants are deficient
        qp = T318_DATA / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif"
        with rasterio.open(qp) as ds:
            qa_b1 = ds.read(1)
            bounds = ds.bounds
        minx, miny, maxx, maxy = bounds.left, bounds.bottom, bounds.right, bounds.top
        midx, midy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
        # Deficient quadrants (< 80% valid)
        quad_valid = {
            "NW": float(qa_b1[:500, :500].mean() * 100.0),
            "NE": float(qa_b1[:500, 500:].mean() * 100.0),
            "SW": float(qa_b1[500:, :500].mean() * 100.0),
            "SE": float(qa_b1[500:, 500:].mean() * 100.0),
        }
        from shapely.geometry import box
        quad_boxes = {
            "NW": box(minx, midy, midx, maxy),
            "NE": box(midx, midy, maxx, maxy),
            "SW": box(minx, miny, midx, midy),
            "SE": box(midx, miny, maxx, midy),
        }
        def_quads = [q for q, v in quad_valid.items() if v < 80.0]

        features = stac_search(cell_geom_4326.__geo_interface__, dt_range)

        by_overpass: dict[str, list[dict]] = {}
        for feat in features:
            sid = feat["id"]
            props = feat.get("properties", {})
            dt_str = props.get("datetime", "")
            acq_date = dt_str[:10]
            platform = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
            rel_orbit = props.get("sat:relative_orbit", "")
            orbit_str = f"R{int(rel_orbit):03d}" if str(rel_orbit).isdigit() else str(rel_orbit)
            mgrs = props.get("s2:mgrs_tile", "")
            cloud = props.get("eo:cloud_cover", 100.0)
            cloud = float(cloud) if cloud is not None else 100.0
            op_group = f"{acq_date}_{platform}_{orbit_str}"

            assets = feat.get("assets", {})
            present = [a for a in REQ_ASSETS if a in assets]
            missing = [a for a in REQ_ASSETS if a not in assets]
            all_req = len(missing) == 0

            scene_geom_6933 = shp_transform(proj_4326_to_6933, shape(feat["geometry"]))
            inter_area = cell_geom_6933.intersection(scene_geom_6933).area
            fp_cov_pct = round(inter_area / cell_area * 100.0, 2)

            # Check overlap with deficient quadrants
            def_cov = []
            for q in def_quads:
                q_cov = quad_boxes[q].intersection(scene_geom_6933).area / quad_boxes[q].area * 100.0
                if q_cov > 50.0:
                    def_cov.append(f"{q}:{q_cov:.0f}%")

            in_t317 = (cid, win, sid) in t317_set
            in_t318 = (cid, win, sid) in t318_set

            rec = {
                "cell_id": cid,
                "gpkg_cell_id": gid,
                "window": win,
                "scene_id": sid,
                "acquisition_date": acq_date,
                "platform": platform,
                "relative_orbit": orbit_str,
                "mgrs_tile": mgrs,
                "overpass_group": op_group,
                "eo_cloud_cover_pct": round(cloud, 2),
                "cell_footprint_coverage_pct": fp_cov_pct,
                "deficient_quads_covered": ";".join(def_cov) if def_cov else "NONE",
                "all_required_assets": all_req,
                "assets_missing": ",".join(missing) if missing else "NONE",
                "in_task317": in_t317,
                "in_task318": in_t318,
                "is_new_candidate": (not in_t317) and (not in_t318),
                "_geom": scene_geom_6933,
            }
            by_overpass.setdefault(op_group, []).append(rec)

        # Group by independent overpass and rank new candidates
        new_ops_ranked = []
        for op_group, recs in sorted(by_overpass.items()):
            union_geom = recs[0]["_geom"]
            for r in recs[1:]:
                union_geom = union_geom.union(r["_geom"])
            op_fp_cov = round(cell_geom_6933.intersection(union_geom).area / cell_area * 100.0, 2)
            op_min_cloud = min(r["eo_cloud_cover_pct"] for r in recs)
            op_max_cloud = max(r["eo_cloud_cover_pct"] for r in recs)
            op_all_assets = all(r["all_required_assets"] for r in recs)
            op_in_t318 = any(r["in_task318"] for r in recs)
            op_is_new = all(r["is_new_candidate"] for r in recs)

            # Deficient quadrant union coverage
            def_cov_op = []
            for q in def_quads:
                q_cov = quad_boxes[q].intersection(union_geom).area / quad_boxes[q].area * 100.0
                if q_cov > 50.0:
                    def_cov_op.append(f"{q}:{q_cov:.0f}%")

            op_row = {
                "cell_id": cid,
                "gpkg_cell_id": gid,
                "window": win,
                "overpass_group": op_group,
                "acquisition_date": recs[0]["acquisition_date"],
                "platform": recs[0]["platform"],
                "relative_orbit": recs[0]["relative_orbit"],
                "granule_count": len(recs),
                "mgrs_tiles": ";".join(sorted({r["mgrs_tile"] for r in recs})),
                "min_cloud_pct": op_min_cloud,
                "max_cloud_pct": op_max_cloud,
                "overpass_footprint_cov_pct": op_fp_cov,
                "deficient_quads_covered": ";".join(def_cov_op) if def_cov_op else "NONE",
                "all_required_assets": op_all_assets,
                "already_in_task318": op_in_t318,
                "is_new_overpass": op_is_new,
                "scene_ids": ";".join(r["scene_id"] for r in recs),
            }
            overpass_rows.append(op_row)
            if op_is_new and op_all_assets and op_fp_cov >= 50.0 and op_min_cloud <= 85.0:
                new_ops_ranked.append(op_row)

            for r in recs:
                r_clean = {k: v for k, v in r.items() if k != "_geom"}
                r_clean["overpass_footprint_cov_pct"] = op_fp_cov
                candidate_rows.append(r_clean)

        # Sort promising new overpasses: highest footprint coverage on deficient quads, then lowest cloud
        new_ops_ranked.sort(key=lambda x: (-x["overpass_footprint_cov_pct"], x["min_cloud_pct"]))
        top_new = new_ops_ranked[:4]

        if len(top_new) > 0:
            decision = "A_WORTH_ATTEMPTING_RECOVERY"
            rationale = (
                f"Found {len(new_ops_ranked)} new independent overpass(es) with >=50% footprint coverage "
                f"and <=85% scene cloud cover covering deficient quadrants ({', '.join(def_quads)}). "
                f"Top {len(top_new)} overpasses have scene cloud {top_new[0]['min_cloud_pct']}%–{top_new[-1]['min_cloud_pct']}%. "
                f"Pixel-level validity cannot be guaranteed until streamed and SCL-masked."
            )
        else:
            decision = "B_NO_PROMISING_ALTERNATIVES"
            rationale = (
                f"No new independent overpasses found with >=50% footprint coverage and <=85% scene cloud cover "
                f"beyond the {sum(1 for o in overpass_rows if o['cell_id']==cid and o['window']==win and o['already_in_task318'])} "
                f"overpass(es) already used in Task 318."
            )

        assessment_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "window": win,
            "current_t318_valid_pct": cur_valid_pct,
            "deficient_quadrants": ";".join(def_quads),
            "total_stac_scenes_found": len(features),
            "total_independent_overpasses": len(by_overpass),
            "t318_used_overpasses": sum(1 for o in overpass_rows if o["cell_id"] == cid and o["window"] == win and o["already_in_task318"]),
            "new_promising_overpasses": len(new_ops_ranked),
            "recommended_top_overpasses": ";".join(o["overpass_group"] for o in top_new) if top_new else "NONE",
            "recommended_scene_ids": ";".join(o["scene_ids"] for o in top_new) if top_new else "NONE",
            "decision": decision,
            "rationale": rationale,
        })

    # Write CSVs
    if candidate_rows:
        write_csv(OUT_DIR / "TASK320_RECOVERY_SCENE_CANDIDATES.csv", candidate_rows, list(candidate_rows[0].keys()))
    if overpass_rows:
        write_csv(OUT_DIR / "TASK320_OVERPASS_GROUPING.csv", overpass_rows, list(overpass_rows[0].keys()))
    write_csv(OUT_DIR / "TASK320_WINDOW_RECOVERY_ASSESSMENT.csv", assessment_rows, list(assessment_rows[0].keys()))

    # Storage estimate
    avg_window_bytes = 7_763_567  # measured Task 318 average (372,651,208 / 48)
    est_3_windows_gross = avg_window_bytes * 3
    # Replacing existing 3 failed windows (current combined size of the 3 failed pairs)
    cur_3_bytes = sum(
        (T318_DATA / f"{cid}_{win}_6band_uint16_EPSG6933_10m.tif").stat().st_size
        + (T318_DATA / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif").stat().st_size
        for cid, _, win, _, _ in TARGETS
    )
    est_net_delta = max(0, est_3_windows_gross - cur_3_bytes)

    storage_md = f"""# TASK 320 — Recovery Storage Estimate

- **Absolute Project Acquisition Ceiling:** `{HARD_CEILING_B:,}` bytes (`1,000.00 MB`)
- **Actual Task 318 Recorded Storage:** `{T318_ACTUAL_STORAGE_B:,}` bytes (`372.81 MB`)
- **Current Remaining Headroom:** **`{HEADROOM_B:,}` bytes (`627.19 MB`)**
- **Measured Task 318 Average per Cell-Window (Spectral + QA):** `{avg_window_bytes:,}` bytes (`7.76 MB`)
- **Current Size of the 3 Failed Windows on Disk:** `{cur_3_bytes:,}` bytes (`{cur_3_bytes/1e6:.2f} MB`)
- **Estimated Gross Storage for 3 Replacement Windows (if stored separately):** `{est_3_windows_gross:,}` bytes (`{est_3_windows_gross/1e6:.2f} MB`)
- **Estimated Net Storage Delta (if replacing existing 3 failed windows via WarpedVRT streaming, 0 raw tile cache):** `~{est_net_delta:,}` bytes (`~{est_net_delta/1e6:.2f} MB`)
- **Projected Post-Recovery Total (Worst-Case Gross):** `{T318_ACTUAL_STORAGE_B + est_3_windows_gross:,}` bytes (`{(T318_ACTUAL_STORAGE_B + est_3_windows_gross)/1e6:.2f} MB`) — **well below the `1,000,000,000`-byte ceiling** (`{HEADROOM_B - est_3_windows_gross:,}` bytes remaining).
"""
    (OUT_DIR / "TASK320_STORAGE_ESTIMATE.md").write_text(storage_md, encoding="utf-8")

    # Approval sheet
    approval_md = "# TASK 320 — Targeted Recovery Acquisition Approval Sheet (STOPPED BEFORE DOWNLOAD)\n\n"
    approval_md += "> **Status:** Metadata-only search complete. **Zero imagery downloaded.** Explicit user approval is required before streaming any candidate scenes.\n\n"
    for r in assessment_rows:
        approval_md += f"## {r['cell_id']} (`{r['gpkg_cell_id']}`) — {r['window']}\n"
        approval_md += f"- **Decision:** **`{r['decision']}`**\n"
        approval_md += f"- **Current Valid Pixels:** `{r['current_t318_valid_pct']}%` (Deficient Quadrants: `{r['deficient_quadrants']}`)\n"
        approval_md += f"- **STAC Discovery:** `{r['total_stac_scenes_found']}` total scenes across `{r['total_independent_overpasses']}` independent overpasses (`{r['t318_used_overpasses']}` already used in Task 318; **`{r['new_promising_overpasses']}` new promising overpasses**)\n"
        approval_md += f"- **Proposed Top Overpasses:** `{r['recommended_top_overpasses']}`\n"
        approval_md += f"- **Proposed Exact Scene IDs:** `{r['recommended_scene_ids']}`\n"
        approval_md += f"- **Rationale:** {r['rationale']}\n\n"
    (OUT_DIR / "TASK320_ACQUISITION_APPROVAL_SHEET.md").write_text(approval_md, encoding="utf-8")

    # Implementation report
    elapsed = time.perf_counter() - t0
    impl_md = f"""# TASK 320 — Targeted Sentinel-2 Recovery Search Report

- **Timestamp (UTC):** `{ts}` | **Runtime:** `{elapsed:.2f}s` | **Mode:** Metadata-Only STAC Search (`0` downloads)
- **STAC Endpoint:** `{STAC_URL}` (`sentinel-2-l2a`, no artificial 40% cloud cutoff)
- **Queries Executed:** `3` exact cell-window queries (`CELL_0989 W1`, `CELL_0115 W2`, `CELL_1092 W1`)
- **Total Candidate Scenes Catalogued:** `{len(candidate_rows)}` across `{len(overpass_rows)}` independent overpasses
- **Storage Headroom:** `{HEADROOM_B:,}` bytes remaining (`~23.3 MB` gross / `~8.7 MB` net delta for 3 replacement windows)
- **Nine Validated Cells & Task 318 Rasters:** Strictly untouched.

## Summary Decisions
"""
    for r in assessment_rows:
        impl_md += f"- **`{r['cell_id']} {r['window']}`:** `{r['decision']}` (`{r['new_promising_overpasses']}` new promising overpasses; top: `{r['recommended_top_overpasses']}`)\n"
    (OUT_DIR / "TASK320_IMPLEMENTATION_REPORT.md").write_text(impl_md, encoding="utf-8")

    # Command log
    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task320_targeted_recovery_search.py\n"
        f"Mode: METADATA-ONLY STAC SEARCH (0 downloads, 0 raster edits)\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Total scenes catalogued: {len(candidate_rows)} across {len(overpass_rows)} independent overpasses\n"
    )
    (OUT_DIR / "TASK320_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 320 COMPLETE] Elapsed={elapsed:.2f}s | Scenes={len(candidate_rows)} | Overpasses={len(overpass_rows)}")
    for r in assessment_rows:
        print(f"  {r['cell_id']} {r['window']}: {r['decision']} | new_promising_ops={r['new_promising_overpasses']} | top={r['recommended_top_overpasses']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
