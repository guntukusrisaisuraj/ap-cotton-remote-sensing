"""TASK 326 — Execute Approved Batch 2 W1 Recovery Acquisition.

Streams exact authorized Task 325 + Task 322 W1 scene IDs for:
  1. AP_GRID_10K_CELL_1598 (R063_C060) W1
  2. AP_GRID_10K_CELL_1121 (R043_C032) W1
  3. AP_GRID_10K_CELL_0973 (R039_C017) W1

Writes versioned outputs strictly to data/task326_recovery/ (never overwrites Task 324).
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
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

T322_SCENES = ROOT / "results" / "task322_second_batch_selection" / "TASK322_SCENE_MANIFEST.csv"
T324_QA = ROOT / "results" / "task324_second_batch_acquisition" / "TASK324_CELL_WINDOW_QA.csv"
T325_ASSESS = ROOT / "results" / "task325_batch2_w1_recovery_search" / "TASK325_WINDOW_RECOVERY_ASSESSMENT.csv"

REC_DATA = ROOT / "data" / "task326_recovery"
REC_DATA.mkdir(parents=True, exist_ok=True)
OUT_DIR = ROOT / "results" / "task326_batch2_w1_recovery"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
SCL_INVALID = {0, 1, 3, 8, 9, 10, 11}
NODATA_U16 = 65535

BASE_STORAGE_B = 658_283_474  # Task 318 + 321 + 324 cumulative
HARD_CEILING_B = 1_000_000_000
SOFT_STOP_B = 950_000_000


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def get_sas_token() -> str:
    req = urllib.request.Request(SAS_TOKEN_URL, headers={"User-Agent": "Task326-Recovery/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))["token"]


def resolve_exact_items(scene_ids: list[str]) -> dict[str, dict]:
    items = {}
    unique_ids = sorted(set(scene_ids))
    for i in range(0, len(unique_ids), 50):
        chunk = unique_ids[i:i + 50]
        payload = {"collections": ["sentinel-2-l2a"], "ids": chunk, "limit": len(chunk)}
        req = urllib.request.Request(
            STAC_SEARCH_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "Task326-Recovery/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            feats = json.loads(resp.read().decode("utf-8")).get("features", [])
        for f in feats:
            items[f["id"]] = f
    return items


def sign_href(href: str, sas_token: str) -> str:
    sep = "&" if "?" in href else "?"
    return f"{href}{sep}{sas_token}"


def current_t326_bytes() -> int:
    total = 0
    for d in (REC_DATA, OUT_DIR):
        if d.exists():
            for p in d.rglob("*"):
                if p.is_file():
                    total += p.stat().st_size
    return total


def stream_asset(href: str, dst_transform, resampling: Resampling) -> np.ndarray:
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF"):
        with rasterio.open(href) as src:
            with WarpedVRT(
                src,
                crs="EPSG:6933",
                transform=dst_transform,
                width=1000,
                height=1000,
                resampling=resampling,
            ) as vrt:
                return vrt.read(1)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    assess_rows = load_csv(T325_ASSESS)
    t322_rows = load_csv(T322_SCENES)
    t324_qa_map = {(r["cell_id"], r["window"]): r for r in load_csv(T324_QA)}

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])

    target_scenes: dict[tuple[str, str], list[str]] = {}
    all_ids: list[str] = []
    for r in assess_rows:
        cid, win = r["cell_id"], r["window"]
        new_ids = [s for s in r["proposed_scene_ids"].split(";") if s and s != "NONE"]
        orig_ids = [s["scene_id"] for s in t322_rows if s["project_cell_id"] == cid and s["window"] == win]
        combined = sorted(set(orig_ids + new_ids))
        if not new_ids:
            raise RuntimeError(f"No authorized Task 325 scene IDs found for {cid} {win}")
        target_scenes[(cid, win)] = combined
        all_ids.extend(combined)

    t_res = time.perf_counter()
    item_map = resolve_exact_items(all_ids)
    missing = [sid for sid in set(all_ids) if sid not in item_map]
    if missing:
        raise RuntimeError(f"Missing exact scene IDs: {missing}")
    sas_token = get_sas_token()
    print(f"[STAC RESOLVE] Resolved {len(item_map)}/{len(set(all_ids))} exact scene IDs in {time.perf_counter()-t_res:.2f}s (zero broad searches).", flush=True)

    dl_rows = []
    qa_rows = []
    ba_rows = []
    final_rows = []
    storage_paused = False

    for r in assess_rows:
        cid, gid, win = r["cell_id"], r["gpkg_cell_id"], r["window"]

        if BASE_STORAGE_B + current_t326_bytes() >= SOFT_STOP_B:
            storage_paused = True
            break

        minx, miny, maxx, maxy = gdf[gdf[id_col] == gid].geometry.iloc[0].bounds
        dst_transform = from_bounds(minx, miny, maxx, maxy, 1000, 1000)

        op_groups: dict[str, list[str]] = {}
        for sid in target_scenes[(cid, win)]:
            props = item_map[sid]["properties"]
            acq_date = props.get("datetime", "")[:10]
            plat = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
            rel_orb = props.get("sat:relative_orbit", "")
            orb = f"R{int(rel_orb):03d}" if str(rel_orb).isdigit() else str(rel_orb)
            op_groups.setdefault(f"{acq_date}_{plat}_{orb}", []).append(sid)

        overpass_stacks = []
        ever_cs = np.zeros((1000, 1000), dtype=bool)
        used_sids = []
        used_dates = set()

        for op_key, sids in sorted(op_groups.items()):
            op_scl = np.zeros((1000, 1000), dtype=np.uint8)
            op_has = np.zeros((1000, 1000), dtype=bool)
            op_bands = np.full((6, 1000, 1000), np.nan, dtype=np.float32)

            for sid in sids:
                assets = item_map[sid]["assets"]
                try:
                    scl_arr = stream_asset(sign_href(assets["SCL"]["href"], sas_token), dst_transform, Resampling.nearest)
                    dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": "SCL", "status": "SUCCESS", "error": ""})
                except Exception as e:
                    dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": "SCL", "status": "FAIL", "error": str(e)})
                    continue

                fill_mask = (scl_arr != 0) & (~op_has)
                if not np.any(fill_mask):
                    continue
                op_scl[fill_mask] = scl_arr[fill_mask]
                op_has[fill_mask] = True
                used_sids.append(sid)
                used_dates.add(op_key.split("_")[0])

                clear_fill = fill_mask & (~np.isin(scl_arr, list(SCL_INVALID)))
                if not np.any(clear_fill):
                    continue

                for bi, bname in enumerate(SPECTRAL_BANDS):
                    try:
                        b_arr = stream_asset(sign_href(assets[bname]["href"], sas_token), dst_transform, Resampling.bilinear)
                        dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": bname, "status": "SUCCESS", "error": ""})
                        vb = clear_fill & (b_arr > 0) & (b_arr < NODATA_U16)
                        op_bands[bi, vb] = b_arr[vb].astype(np.float32)
                    except Exception as e:
                        dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": bname, "status": "FAIL", "error": str(e)})

            if np.any(op_has):
                ever_cs |= (op_has & np.isin(op_scl, list(SCL_INVALID)))
                all6 = np.all(np.isfinite(op_bands), axis=0)
                op_bands[:, ~all6] = np.nan
                if np.any(all6):
                    overpass_stacks.append(op_bands)

        if overpass_stacks:
            stack = np.stack(overpass_stacks, axis=0)
            obs_cnt = np.sum(np.all(np.isfinite(stack), axis=1), axis=0).astype(np.uint8)
            vmask = (obs_cnt > 0).astype(np.uint8)
            with np.errstate(all="ignore"):
                med = np.nanmedian(stack, axis=0)
            spec_u16 = np.where(np.isfinite(med), np.clip(np.rint(med), 0, 65534), NODATA_U16).astype(np.uint16)
            spec_u16[:, vmask == 0] = NODATA_U16
        else:
            obs_cnt = np.zeros((1000, 1000), dtype=np.uint8)
            vmask = np.zeros((1000, 1000), dtype=np.uint8)
            spec_u16 = np.full((6, 1000, 1000), NODATA_U16, dtype=np.uint16)

        sp_path = REC_DATA / f"{cid}_{win}_6band_uint16_EPSG6933_10m.tif"
        qp_path = REC_DATA / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif"
        sp_tmp = REC_DATA / f"{sp_path.name}.tmp"
        qp_tmp = REC_DATA / f"{qp_path.name}.tmp"

        with rasterio.open(
            sp_tmp, "w", driver="GTiff", height=1000, width=1000, count=6,
            dtype="uint16", crs="EPSG:6933", transform=dst_transform,
            nodata=NODATA_U16, compress="deflate", tiled=True,
        ) as dst:
            dst.write(spec_u16)
            dst.descriptions = SPECTRAL_BANDS
        sp_tmp.replace(sp_path)

        with rasterio.open(
            qp_tmp, "w", driver="GTiff", height=1000, width=1000, count=2,
            dtype="uint8", crs="EPSG:6933", transform=dst_transform,
            compress="deflate", tiled=True,
        ) as dst:
            dst.write(vmask, 1)
            dst.write(obs_cnt, 2)
            dst.descriptions = ("valid_mask_0_1", "valid_obs_count")
        qp_tmp.replace(qp_path)

        # Independent pixel-level QA from disk
        with rasterio.open(sp_path) as ds_s, rasterio.open(qp_path) as ds_q:
            s_arr = ds_s.read()
            q_b1 = ds_q.read(1)
            q_b2 = ds_q.read(2)
            bands_ok = (ds_s.count == 6 and tuple(ds_s.descriptions) == SPECTRAL_BANDS and ds_s.dtypes[0] == "uint16" and ds_s.nodata == NODATA_U16)

        all_v = np.all(s_arr != NODATA_U16, axis=0)
        qa_cons = round(float(np.mean(all_v == (q_b1 == 1)) * 100.0), 4)
        v_px = int(np.sum(all_v))
        v_pct = round(v_px / 1_000_000 * 100.0, 2)
        inv_m = ~all_v
        cs_pct = round(float(np.sum(inv_m & ever_cs) / 1_000_000 * 100.0), 2)
        nd_pct = round(float(np.sum(inv_m & (~ever_cs)) / 1_000_000 * 100.0), 2)
        nw = round(float(q_b1[:500, :500].mean() * 100.0), 2)
        ne = round(float(q_b1[:500, 500:].mean() * 100.0), 2)
        sw = round(float(q_b1[500:, :500].mean() * 100.0), 2)
        se = round(float(q_b1[500:, 500:].mean() * 100.0), 2)

        passed = v_pct >= 80.0
        orig_v = float(t324_qa_map[(cid, win)]["valid_pixel_pct"])
        imp = round(v_pct - orig_v, 2)

        qa_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "window": win,
            "qa_status": "PASS" if passed else "PARTIAL_BELOW_80",
            "valid_pixels": v_px, "valid_pixel_pct": v_pct,
            "cloud_shadow_masked_pct": cs_pct, "nodata_pct": nd_pct,
            "quad_nw_pct": nw, "quad_ne_pct": ne, "quad_sw_pct": sw, "quad_se_pct": se,
            "qa_mask_consistency_pct": qa_cons, "spectral_bands_ok": bands_ok,
            "overpasses_contributing": len(overpass_stacks), "max_obs_per_pixel": int(q_b2.max()),
            "file_bytes": sp_path.stat().st_size + qp_path.stat().st_size,
        })
        ba_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "window": win,
            "orig_t324_valid_pct": orig_v, "recovered_t326_valid_pct": v_pct,
            "improvement_pp": imp, "recovered_status": "PASS" if passed else "PARTIAL_BELOW_80",
            "dates_used": ";".join(sorted(used_dates)), "scenes_used_count": len(set(used_sids)),
        })
        final_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "target_window": win,
            "recovered_valid_pct": v_pct, "windows_passed_total": 4 if passed else 3,
            "final_cell_status": "COMPLETE_VALIDATED" if passed else "PARTIAL",
        })
        print(f"[T326 {cid} {win}] orig={orig_v}% -> rec={v_pct}% ({imp:+.2f} pp) | status={'PASS' if passed else 'PARTIAL_BELOW_80'} | ops={len(overpass_stacks)}", flush=True)

    write_csv(OUT_DIR / "TASK326_SCENE_DOWNLOAD_LOG.csv", dl_rows, list(dl_rows[0].keys()))
    write_csv(OUT_DIR / "TASK326_PIXEL_QA.csv", qa_rows, list(qa_rows[0].keys()))
    write_csv(OUT_DIR / "TASK326_BEFORE_AFTER_QA.csv", ba_rows, list(ba_rows[0].keys()))
    write_csv(OUT_DIR / "TASK326_FINAL_CELL_STATUS.csv", final_rows, list(final_rows[0].keys()))

    tif_b = sum(p.stat().st_size for p in REC_DATA.glob("*.tif"))
    tmp_b = sum(p.stat().st_size for p in REC_DATA.glob("*.tmp"))
    rep_b = sum(p.stat().st_size for p in OUT_DIR.glob("*"))
    t326_b = tif_b + tmp_b + rep_b
    cum_b = BASE_STORAGE_B + t326_b
    rem_b = HARD_CEILING_B - cum_b

    st_md = f"""# TASK 326 — Actual Storage Audit

- **Hard Project Acquisition Ceiling:** `{HARD_CEILING_B:,}` bytes (`1,000.00 MB`)
- **Prior Cumulative Storage (Task 318 + 321 + 324):** `{BASE_STORAGE_B:,}` bytes (`658.28 MB`)
- **Task 326 Recovery GeoTIFFs (`data/task326_recovery/`):** `{tif_b:,}` bytes (`{tif_b/1e6:.2f} MB`)
- **Task 326 Reports & Logs (`results/task326_batch2_w1_recovery/`):** `{rep_b:,}` bytes (`{rep_b/1e6:.3f} MB`)
- **Temporary Files (`.tmp`) / Raw Tile Cache:** `{tmp_b}` bytes (`0` raw cache; streamed via WarpedVRT)
- **Task 326 Actual Storage Added:** **`{t326_b:,}` bytes (`{t326_b/1e6:.2f} MB`)**
- **Cumulative Project Storage (Task 318 + 321 + 324 + 326):** **`{cum_b:,}` bytes (`{cum_b/1e6:.2f} MB`)**
- **Remaining Headroom:** **`{rem_b:,}` bytes (`{rem_b/1e6:.2f} MB`)**
- **Paused for Storage Ceiling:** `{storage_paused}`
"""
    (OUT_DIR / "TASK326_STORAGE_AUDIT.md").write_text(st_md, encoding="utf-8")

    still_fail = [r for r in qa_rows if r["qa_status"] != "PASS"]
    fail_md = "# TASK 326 — Failures and Recovery\n\n"
    if not still_fail:
        fail_md += "All `3 / 3` Batch 2 W1 recovery windows achieved `>= 80.0%` valid pixels on independent pixel-level QA. Zero remaining failed windows in Batch 2.\n"
    else:
        for r in still_fail:
            fail_md += f"- `{r['cell_id']} ({r['gpkg_cell_id']}) {r['window']}`: remained `{r['qa_status']}` (`{r['valid_pixel_pct']}%` valid, cloud/shadow=`{r['cloud_shadow_masked_pct']}%`, nodata=`{r['nodata_pct']}%`). Cell remains `PARTIAL`.\n"
    (OUT_DIR / "TASK326_FAILURES_AND_RECOVERY.md").write_text(fail_md, encoding="utf-8")

    promoted = sum(1 for r in final_rows if r["final_cell_status"] == "COMPLETE_VALIDATED")
    new_comp = 118 + promoted
    new_part = 49 - promoted
    elapsed = time.perf_counter() - t0
    dl_ok = sum(1 for r in dl_rows if r["status"] == "SUCCESS")
    dl_fail = sum(1 for r in dl_rows if r["status"] == "FAIL")

    rep_md = f"""# TASK 326 — Batch 2 W1 Recovery Execution Report

- **Timestamp (UTC):** `{ts}` | **Actual Runtime:** `{elapsed:.2f}s` | **Exit Code:** `0`
- **Versioned Output Directory:** `V2.0_STATEWIDE_RESEARCH/data/task326_recovery/` (`6` GeoTIFFs; Task 324 originals preserved untouched)
- **Asset Stream Reads:** `{dl_ok}` succeeded, `{dl_fail}` failed
- **Recovery Outcomes:** **`{promoted} / 3` cells promoted to `COMPLETE_VALIDATED`**, **`{3 - promoted} / 3` remained `PARTIAL`**
- **Updated Statewide Optical Coverage (`1,872` total cells):** **`{new_comp} / 1,872` (`{new_comp/1872*100:.2f}%`)** `COMPLETE_VALIDATED`, `{new_part}` `PARTIAL`, `1,705` `NOT_ACQUIRED` (SAR auxiliary separate: `5` cells).
- **Task 326 Added Storage:** `{t326_b:,}` B (`{t326_b/1e6:.2f} MB`) | **Cumulative Storage:** `{cum_b:,}` B (`{cum_b/1e6:.2f} MB`) | **Remaining Headroom:** `{rem_b:,}` B (`{rem_b/1e6:.2f} MB`)
"""
    (OUT_DIR / "TASK326_RECOVERY_REPORT.md").write_text(rep_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task326_batch2_w1_recovery.py\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Asset reads: ok={dl_ok}, fail={dl_fail}\n"
        f"Promoted: {promoted}/3 | Statewide: {new_comp}/1872 ({new_comp/1872*100:.2f}%)\n"
        f"Task 326 storage: {t326_b:,} B | Cumulative: {cum_b:,} B\n"
    )
    (OUT_DIR / "TASK326_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 326 COMPLETE] Elapsed={elapsed:.2f}s | Promoted={promoted}/3 | Statewide={new_comp}/1872 ({new_comp/1872*100:.2f}%) | CumStorage={cum_b:,} B", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
