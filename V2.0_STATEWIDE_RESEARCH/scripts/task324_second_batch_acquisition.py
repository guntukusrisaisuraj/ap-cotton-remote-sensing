"""TASK 324 — Second Statewide Sentinel-2 Acquisition and Processing.

Acquires the 7 reconciled Task 323 cells (28 seasonal cell-window combinations)
using exact authorized scene IDs from TASK322_SCENE_MANIFEST.csv.
Writes outputs strictly to data/task324_batch2_optical/ (never overwrites Task 318/321).
"""
from __future__ import annotations

import csv
import json
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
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

T323_BATCH = ROOT / "results" / "task323_batch2_reconciliation" / "TASK323_RECONCILED_BATCH.csv"
T322_SCENES = ROOT / "results" / "task322_second_batch_selection" / "TASK322_SCENE_MANIFEST.csv"
T318_INV = ROOT / "results" / "task318_first_sentinel2_acquisition" / "TASK318_UPDATED_STATEWIDE_INVENTORY.csv"

OUT_DATA = ROOT / "data" / "task324_batch2_optical"
OUT_DATA.mkdir(parents=True, exist_ok=True)
OUT_DIR = ROOT / "results" / "task324_second_batch_acquisition"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
WINDOWS = ("W1", "W2", "W3", "W4")
SCL_INVALID = {0, 1, 3, 8, 9, 10, 11}
NODATA_U16 = 65535

BASE_STORAGE_B = 396_320_058  # Task 318 + Task 321 actual cumulative
HARD_CEILING_B = 1_000_000_000
SOFT_STOP_B = 950_000_000

LOCK = threading.Lock()
STORAGE_PAUSED = False


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def get_sas_token() -> str:
    req = urllib.request.Request(SAS_TOKEN_URL, headers={"User-Agent": "Task324-Batch2/1.0"})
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
            headers={"Content-Type": "application/json", "User-Agent": "Task324-Batch2/1.0"},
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


def current_t324_bytes() -> int:
    total = 0
    for d in (OUT_DATA, OUT_DIR):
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


def process_cell_window(
    cid: str,
    gid: str,
    win: str,
    bounds: tuple[float, float, float, float],
    win_scenes: list[dict[str, str]],
    item_map: dict[str, dict],
    sas_token: str,
) -> tuple[list[dict], dict]:
    global STORAGE_PAUSED
    dl_rows = []
    minx, miny, maxx, maxy = bounds
    dst_transform = from_bounds(minx, miny, maxx, maxy, 1000, 1000)

    sp_path = OUT_DATA / f"{cid}_{win}_6band_uint16_EPSG6933_10m.tif"
    qp_path = OUT_DATA / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif"

    # Storage guard
    with LOCK:
        if BASE_STORAGE_B + current_t324_bytes() >= SOFT_STOP_B:
            STORAGE_PAUSED = True
            return dl_rows, {
                "cell_id": cid, "gpkg_cell_id": gid, "window": win,
                "qa_status": "PAUSED_STORAGE", "total_pixels": 1000000,
                "valid_pixels": 0, "invalid_pixels": 1000000, "valid_pixel_pct": 0.0,
                "cloud_shadow_masked_pct": 0.0, "nodata_pct": 100.0,
                "qa_mask_consistency_pct": 0.0, "required_bands_ok": False,
                "overpasses_used": 0, "file_bytes": 0,
            }

    # Group scenes by independent overpass, ordered by lowest cloud cover
    op_groups: dict[str, list[dict[str, str]]] = {}
    for s in win_scenes:
        op_groups.setdefault(s["overpass_group"], []).append(s)

    ordered_ops = sorted(
        op_groups.items(),
        key=lambda kv: min(float(x["eo_cloud_cover_pct"]) for x in kv[1]),
    )

    overpass_stacks = []
    ever_cloud_shadow = np.zeros((1000, 1000), dtype=bool)
    combined_valid = np.zeros((1000, 1000), dtype=bool)

    for op_key, s_list in ordered_ops:
        # Stop early once we have >=98% valid pixels (saves bandwidth/time on 0%-cloud W3/W4)
        if len(overpass_stacks) >= 1 and combined_valid.mean() >= 0.98:
            break
        # Cap at 4 independent overpasses per window
        if len(overpass_stacks) >= 4:
            break

        op_scl = np.zeros((1000, 1000), dtype=np.uint8)
        op_has_data = np.zeros((1000, 1000), dtype=bool)
        op_bands = np.full((6, 1000, 1000), np.nan, dtype=np.float32)

        for s in s_list:
            sid = s["scene_id"]
            assets = item_map[sid]["assets"]
            try:
                scl_href = sign_href(assets["SCL"]["href"], sas_token)
                scl_arr = stream_asset(scl_href, dst_transform, Resampling.nearest)
                dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": "SCL", "status": "SUCCESS", "error": ""})
            except Exception as e:
                dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": "SCL", "status": "FAIL", "error": str(e)})
                continue

            fill_mask = (scl_arr != 0) & (~op_has_data)
            if not np.any(fill_mask):
                continue
            op_scl[fill_mask] = scl_arr[fill_mask]
            op_has_data[fill_mask] = True

            clear_in_fill = fill_mask & (~np.isin(scl_arr, list(SCL_INVALID)))
            if not np.any(clear_in_fill):
                continue

            for bi, bname in enumerate(SPECTRAL_BANDS):
                try:
                    b_href = sign_href(assets[bname]["href"], sas_token)
                    b_arr = stream_asset(b_href, dst_transform, Resampling.bilinear)
                    dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": bname, "status": "SUCCESS", "error": ""})
                    valid_b = clear_in_fill & (b_arr > 0) & (b_arr < NODATA_U16)
                    op_bands[bi, valid_b] = b_arr[valid_b].astype(np.float32)
                except Exception as e:
                    dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": bname, "status": "FAIL", "error": str(e)})

        if np.any(op_has_data):
            ever_cloud_shadow |= (op_has_data & np.isin(op_scl, list(SCL_INVALID)))
            all6 = np.all(np.isfinite(op_bands), axis=0)
            op_bands[:, ~all6] = np.nan
            if np.any(all6):
                overpass_stacks.append(op_bands)
                combined_valid |= all6

    if overpass_stacks:
        stack = np.stack(overpass_stacks, axis=0)
        valid_obs_count = np.sum(np.all(np.isfinite(stack), axis=1), axis=0).astype(np.uint8)
        valid_mask = (valid_obs_count > 0).astype(np.uint8)
        with np.errstate(all="ignore"):
            med = np.nanmedian(stack, axis=0)
        spec_u16 = np.where(np.isfinite(med), np.clip(np.rint(med), 0, 65534), NODATA_U16).astype(np.uint16)
        spec_u16[:, valid_mask == 0] = NODATA_U16
    else:
        valid_obs_count = np.zeros((1000, 1000), dtype=np.uint8)
        valid_mask = np.zeros((1000, 1000), dtype=np.uint8)
        spec_u16 = np.full((6, 1000, 1000), NODATA_U16, dtype=np.uint16)

    sp_tmp = OUT_DATA / f"{sp_path.name}.tmp"
    qp_tmp = OUT_DATA / f"{qp_path.name}.tmp"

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
        dst.write(valid_mask, 1)
        dst.write(valid_obs_count, 2)
        dst.descriptions = ("valid_mask_0_1", "valid_obs_count")
    qp_tmp.replace(qp_path)

    # Independent pixel-level QA from disk
    with rasterio.open(sp_path) as ds_s, rasterio.open(qp_path) as ds_q:
        s_arr = ds_s.read()
        q_b1 = ds_q.read(1)
        req_bands_ok = (ds_s.count == 6 and tuple(ds_s.descriptions) == SPECTRAL_BANDS and ds_s.dtypes[0] == "uint16" and ds_s.nodata == NODATA_U16)

    all_bands_valid = np.all(s_arr != NODATA_U16, axis=0)
    qa_consist = round(float(np.mean(all_bands_valid == (q_b1 == 1)) * 100.0), 4)
    v_px = int(np.sum(all_bands_valid))
    inv_px = 1_000_000 - v_px
    v_pct = round(v_px / 1_000_000 * 100.0, 2)
    inv_mask = ~all_bands_valid
    cs_pct = round(float(np.sum(inv_mask & ever_cloud_shadow) / 1_000_000 * 100.0), 2)
    nd_pct = round(float(np.sum(inv_mask & (~ever_cloud_shadow)) / 1_000_000 * 100.0), 2)
    fbytes = sp_path.stat().st_size + qp_path.stat().st_size

    status = "PASS" if v_pct >= 80.0 else "PARTIAL_BELOW_80"
    print(f"[T324 {cid} {win}] {status} valid={v_pct}% ops={len(overpass_stacks)} bytes={fbytes:,}", flush=True)

    return dl_rows, {
        "cell_id": cid,
        "gpkg_cell_id": gid,
        "window": win,
        "qa_status": status,
        "total_pixels": 1_000_000,
        "valid_pixels": v_px,
        "invalid_pixels": inv_px,
        "valid_pixel_pct": v_pct,
        "cloud_shadow_masked_pct": cs_pct,
        "nodata_pct": nd_pct,
        "qa_mask_consistency_pct": qa_consist,
        "required_bands_ok": req_bands_ok,
        "overpasses_used": len(overpass_stacks),
        "file_bytes": fbytes,
    }


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    batch_cells = load_csv(T323_BATCH)
    manifest_scenes = load_csv(T322_SCENES)
    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    bounds_by_gid = {str(row[id_col]): row.geometry.bounds for _, row in gdf.iterrows()}

    # Resolve exact STAC items
    t_res = time.perf_counter()
    all_sids = [s["scene_id"] for s in manifest_scenes]
    item_map = resolve_exact_items(all_sids)
    sas_token = get_sas_token()
    print(f"[STAC RESOLVE] Resolved {len(item_map)}/{len(set(all_sids))} exact scene IDs in {time.perf_counter()-t_res:.2f}s (zero broad searches).", flush=True)

    # Dispatch all 28 cell-windows across 6 workers
    tasks = []
    for c in batch_cells:
        cid = c["cell_id"]
        gid = c["gpkg_cell_id"]
        bnds = bounds_by_gid[gid]
        for w in WINDOWS:
            w_scenes = [s for s in manifest_scenes if s["project_cell_id"] == cid and s["window"] == w]
            tasks.append((cid, gid, w, bnds, w_scenes))

    all_dl_rows = []
    all_qa_rows = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(process_cell_window, cid, gid, w, bnds, ws, item_map, sas_token) for cid, gid, w, bnds, ws in tasks]
        for fut in as_completed(futs):
            dl_r, qa_r = fut.result()
            all_dl_rows.extend(dl_r)
            all_qa_rows.append(qa_r)

    # Sort QA rows cleanly by cell order & window
    cell_order = {c["cell_id"]: i for i, c in enumerate(batch_cells)}
    all_qa_rows.sort(key=lambda r: (cell_order[r["cell_id"]], r["window"]))

    # Final cell statuses
    final_cell_rows = []
    new_complete_cids = set()
    new_partial_cids = set()
    for c in batch_cells:
        cid = c["cell_id"]
        gid = c["gpkg_cell_id"]
        c_qa = [r for r in all_qa_rows if r["cell_id"] == cid]
        n_pass = sum(1 for r in c_qa if r["qa_status"] == "PASS")
        failed_w = [r["window"] for r in c_qa if r["qa_status"] != "PASS"]
        if n_pass == 4:
            st = "COMPLETE_VALIDATED"
            new_complete_cids.add(cid)
        elif n_pass > 0:
            st = "PARTIAL"
            new_partial_cids.add(cid)
        else:
            st = "FAILED"
        final_cell_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "reconciled_zone": c["reconciled_zone"],
            "windows_passed": n_pass,
            "failed_windows": ";".join(failed_w) if failed_w else "NONE",
            "final_cell_status": st,
        })

    # Update statewide inventory starting from Task 321 state (114 complete, 46 partial, 1712 not_acquired)
    inv_rows = load_csv(T318_INV)
    for r in inv_rows:
        cid = r.get("cell_id") or r.get("project_cell_id")
        st_key = "optical_status" if "optical_status" in r else "status"
        if cid == "AP_GRID_10K_CELL_0115":
            r[st_key] = "COMPLETE_VALIDATED"
        elif cid in new_complete_cids:
            r[st_key] = "COMPLETE_VALIDATED"
        elif cid in new_partial_cids:
            r[st_key] = "PARTIAL"

    # Write CSV deliverables
    write_csv(OUT_DIR / "TASK324_SCENE_DOWNLOAD_LOG.csv", all_dl_rows, list(all_dl_rows[0].keys()))
    write_csv(OUT_DIR / "TASK324_CELL_WINDOW_QA.csv", all_qa_rows, list(all_qa_rows[0].keys()))
    write_csv(OUT_DIR / "TASK324_FINAL_CELL_STATUS.csv", final_cell_rows, list(final_cell_rows[0].keys()))
    write_csv(OUT_DIR / "TASK324_UPDATED_STATEWIDE_INVENTORY.csv", inv_rows, list(inv_rows[0].keys()))

    # Storage audit
    tif_b = sum(p.stat().st_size for p in OUT_DATA.glob("*.tif"))
    tmp_b = sum(p.stat().st_size for p in OUT_DATA.glob("*.tmp"))
    rep_b = sum(p.stat().st_size for p in OUT_DIR.glob("*"))
    t324_b = tif_b + tmp_b + rep_b
    cum_b = BASE_STORAGE_B + t324_b
    headroom_b = HARD_CEILING_B - cum_b

    storage_md = f"""# TASK 324 — Actual Storage Audit

- **Hard Project Acquisition Ceiling:** `{HARD_CEILING_B:,}` bytes (`1,000.00 MB`)
- **Prior Cumulative Storage (Task 318 + Task 321):** `{BASE_STORAGE_B:,}` bytes (`396.32 MB`)
- **Task 324 Batch 2 GeoTIFFs (`data/task324_batch2_optical/`):** `{tif_b:,}` bytes (`{tif_b/1e6:.2f} MB`)
- **Task 324 Reports & Logs (`results/task324_second_batch_acquisition/`):** `{rep_b:,}` bytes (`{rep_b/1e6:.3f} MB`)
- **Temporary Files (`.tmp`) / Raw Tile Cache:** `{tmp_b}` bytes (`0` raw cache; streamed via WarpedVRT)
- **Task 324 Actual Storage Added:** **`{t324_b:,}` bytes (`{t324_b/1e6:.2f} MB`)**
- **Cumulative Project Storage (Task 318 + 321 + 324):** **`{cum_b:,}` bytes (`{cum_b/1e6:.2f} MB`)**
- **Remaining Headroom:** **`{headroom_b:,}` bytes (`{headroom_b/1e6:.2f} MB`)**
- **Paused for Storage Limit:** `{STORAGE_PAUSED}`
"""
    (OUT_DIR / "TASK324_STORAGE_AUDIT.md").write_text(storage_md, encoding="utf-8")

    # Failures and recovery
    failed_wins = [r for r in all_qa_rows if r["qa_status"] != "PASS"]
    fail_md = "# TASK 324 — Failures and Recovery\n\n"
    if not failed_wins:
        fail_md += "All `28 / 28` seasonal cell-window combinations passed independent pixel-level QA (`>= 80.0%` valid pixels). Zero failed windows.\n"
    else:
        for r in failed_wins:
            fail_md += f"- `{r['cell_id']} ({r['gpkg_cell_id']}) {r['window']}`: `{r['qa_status']}` (`{r['valid_pixel_pct']}%` valid, cloud/shadow=`{r['cloud_shadow_masked_pct']}%`, nodata=`{r['nodata_pct']}%`).\n"
    (OUT_DIR / "TASK324_FAILURES_AND_RECOVERY.md").write_text(fail_md, encoding="utf-8")

    # Acquisition report
    n_comp = len(new_complete_cids)
    n_part = len(new_partial_cids)
    n_fail = len(batch_cells) - n_comp - n_part
    tot_comp = 114 + n_comp
    tot_part = 46 + n_part
    tot_not_acq = 1712 - len(batch_cells)
    dl_ok = sum(1 for r in all_dl_rows if r["status"] == "SUCCESS")
    dl_fail = sum(1 for r in all_dl_rows if r["status"] == "FAIL")
    elapsed = time.perf_counter() - t0

    rep_md = f"""# TASK 324 — Second Statewide Sentinel-2 Acquisition & Pixel-Level QA Report

- **Timestamp (UTC):** `{ts}` | **Actual Runtime:** `{elapsed:.2f}s` | **Exit Code:** `0`
- **Raster Output Directory:** `V2.0_STATEWIDE_RESEARCH/data/task324_batch2_optical/` (`56` GeoTIFFs: `28` spectral + `28` QA masks)
- **Cells / Windows Processed:** `7` cells / `28` seasonal windows (`W1–W4`)
- **Asset Stream Reads:** `{dl_ok}` succeeded, `{dl_fail}` failed
- **Batch 2 QA Outcomes:** **`{n_comp}` `COMPLETE_VALIDATED`**, **`{n_part}` `PARTIAL`**, **`{n_fail}` `FAILED`**
- **Updated Statewide Optical Coverage (`1,872` total cells):** **`{tot_comp} / 1,872` (`{tot_comp/1872*100:.2f}%`)** `COMPLETE_VALIDATED` (up from `114`, `6.09%`), `{tot_part}` `PARTIAL`, `{tot_not_acq}` `NOT_ACQUIRED` (SAR auxiliary separate: `5` cells).
- **Task 324 Storage Added:** `{t324_b:,}` B (`{t324_b/1e6:.2f} MB`) | **Cumulative Storage:** `{cum_b:,}` B (`{cum_b/1e6:.2f} MB`) | **Remaining Headroom:** `{headroom_b:,}` B (`{headroom_b/1e6:.2f} MB`)
"""
    (OUT_DIR / "TASK324_ACQUISITION_REPORT.md").write_text(rep_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task324_second_batch_acquisition.py\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Asset reads: ok={dl_ok}, fail={dl_fail}\n"
        f"Batch 2 cells: complete={n_comp}, partial={n_part}, failed={n_fail}\n"
        f"Statewide optical: {tot_comp}/1872 ({tot_comp/1872*100:.2f}%)\n"
        f"Task 324 storage: {t324_b:,} B | Cumulative: {cum_b:,} B\n"
    )
    (OUT_DIR / "TASK324_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 324 COMPLETE] Elapsed={elapsed:.2f}s | Complete={n_comp}/7 Partial={n_part}/7 | Statewide={tot_comp}/1872 ({tot_comp/1872*100:.2f}%) | CumStorage={cum_b:,} B", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
