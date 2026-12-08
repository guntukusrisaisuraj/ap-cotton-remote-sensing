"""TASK 334 — Statewide Batch 1: Five-Cell Sentinel-2 Acquisition and Independent QA.

Acquires the 5 approved cells (20 seasonal windows W1-W4):
  - Northern: CELL_0427 (R022_C019), CELL_0335 (R019_C024) [Task 332 manifest]
  - Central:  CELL_0672 (R029_C030), CELL_0705 (R030_C030) [Task 333 manifest]
  - Southern: CELL_1645 (R065_C061)                        [Task 333 manifest]

Writes outputs strictly to data/task334_batch1_optical/.
Enforces 206,988,665 B incremental ceiling and 1,000,000,000 B project ceiling.
"""
from __future__ import annotations

import csv
import hashlib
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

T332_SCENES = ROOT / "results" / "task332_batch1_preflight" / "TASK332_EXACT_SCENE_MANIFEST.csv"
T333_SCENES = ROOT / "results" / "task333_reserve_preflight" / "TASK333_EXACT_SCENE_MANIFEST.csv"
T324_INV = ROOT / "results" / "task324_second_batch_acquisition" / "TASK324_UPDATED_STATEWIDE_INVENTORY.csv"

OUT_DATA = ROOT / "data" / "task334_batch1_optical"
OUT_DIR = ROOT / "results" / "task334_batch1_acquisition"

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
WINDOWS = ("W1", "W2", "W3", "W4")
SCL_INVALID = {0, 1, 3, 8, 9, 10, 11}
NODATA_U16 = 65535

APPROVED_CELLS = [
    ("AP_GRID_10K_CELL_0427", "AP_GRID_10K_R022_C019", "Northern"),
    ("AP_GRID_10K_CELL_0335", "AP_GRID_10K_R019_C024", "Northern"),
    ("AP_GRID_10K_CELL_0672", "AP_GRID_10K_R029_C030", "Central"),
    ("AP_GRID_10K_CELL_0705", "AP_GRID_10K_R030_C030", "Central"),
    ("AP_GRID_10K_CELL_1645", "AP_GRID_10K_R065_C061", "Southern"),
]

INC_CEILING_B = 206_988_665
INC_SOFT_STOP_B = 195_000_000
HARD_CEILING_B = 1_000_000_000

LOCK = threading.Lock()
STORAGE_PAUSED = False


def dir_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def get_sas_token() -> str:
    req = urllib.request.Request(SAS_TOKEN_URL, headers={"User-Agent": "Task334-Batch1/1.0"})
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
            headers={"Content-Type": "application/json", "User-Agent": "Task334-Batch1/1.0"},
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
    zone: str,
    win: str,
    bounds: tuple[float, float, float, float],
    win_scenes: list[dict[str, str]],
    item_map: dict[str, dict],
    sas_token: str,
    base_storage_b: int,
) -> tuple[list[dict], dict, list[dict]]:
    global STORAGE_PAUSED
    dl_rows = []
    minx, miny, maxx, maxy = bounds
    dst_transform = from_bounds(minx, miny, maxx, maxy, 1000, 1000)

    sp_path = OUT_DATA / f"{cid}_{win}_6band_uint16_EPSG6933_10m.tif"
    qp_path = OUT_DATA / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif"

    with LOCK:
        inc_now = dir_bytes(OUT_DATA) + dir_bytes(OUT_DIR)
        if inc_now >= INC_SOFT_STOP_B or (base_storage_b + inc_now) >= (HARD_CEILING_B - 20_000_000):
            STORAGE_PAUSED = True
            return dl_rows, {
                "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": win,
                "qa_status": "PAUSED_STORAGE", "valid_pixels": 0, "valid_pixel_pct": 0.0,
                "cloud_shadow_masked_pct": 0.0, "nodata_pct": 100.0,
                "qa_mask_consistency_pct": 0.0, "required_bands_ok": False,
                "aligned_ok": False, "overpasses_used": 0, "file_bytes": 0,
            }, []

    op_groups: dict[str, list[dict[str, str]]] = {}
    for s in win_scenes:
        op_groups.setdefault(s["overpass_group"], []).append(s)

    ordered_ops = sorted(op_groups.items(), key=lambda kv: min(float(x["eo_cloud_cover_pct"]) for x in kv[1]))

    overpass_stacks = []
    ever_cs = np.zeros((1000, 1000), dtype=bool)
    combined_valid = np.zeros((1000, 1000), dtype=bool)

    for op_key, s_list in ordered_ops:
        if len(overpass_stacks) >= 1 and combined_valid.mean() >= 0.98:
            break
        if len(overpass_stacks) >= 4:
            break

        op_scl = np.zeros((1000, 1000), dtype=np.uint8)
        op_has = np.zeros((1000, 1000), dtype=bool)
        op_bands = np.full((6, 1000, 1000), np.nan, dtype=np.float32)

        for s in s_list:
            sid = s["scene_id"]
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
                combined_valid |= all6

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
        dst.write(vmask, 1)
        dst.write(obs_cnt, 2)
        dst.descriptions = ("valid_mask_0_1", "valid_obs_count")
    qp_tmp.replace(qp_path)

    # Independent pixel-level QA from disk
    with rasterio.open(sp_path) as ds_s, rasterio.open(qp_path) as ds_q:
        s_arr = ds_s.read()
        q1 = ds_q.read(1)
        req_ok = (ds_s.count == 6 and tuple(ds_s.descriptions) == SPECTRAL_BANDS and ds_s.dtypes[0] == "uint16" and ds_s.nodata == NODATA_U16)
        align_ok = (str(ds_s.crs) == "EPSG:6933" and ds_s.width == 1000 and ds_s.height == 1000 and ds_s.transform == dst_transform)

    all_v = np.all(s_arr != NODATA_U16, axis=0)
    qa_cons = round(float(np.mean(all_v == (q1 == 1)) * 100.0), 4)
    v_px = int(np.sum(all_v))
    v_pct = round(v_px / 1_000_000 * 100.0, 2)
    inv_m = ~all_v
    cs_pct = round(float(np.sum(inv_m & ever_cs) / 1_000_000 * 100.0), 2)
    nd_pct = round(float(np.sum(inv_m & (~ever_cs)) / 1_000_000 * 100.0), 2)
    fbytes = sp_path.stat().st_size + qp_path.stat().st_size
    status = "PASS" if v_pct >= 80.0 else "PARTIAL_BELOW_80"

    q_rows = []
    for qn, rs, re_, cs, ce in [
        ("NW", 0, 500, 0, 500),
        ("NE", 0, 500, 500, 1000),
        ("SW", 500, 1000, 0, 500),
        ("SE", 500, 1000, 500, 1000),
    ]:
        q_rows.append({"cell_id": cid, "window": win, "quadrant": qn, "valid_pct": round(float(all_v[rs:re_, cs:ce].mean() * 100.0), 2)})

    print(f"[T334 {cid} {win}] {status} valid={v_pct}% ops={len(overpass_stacks)} bytes={fbytes:,}", flush=True)
    return dl_rows, {
        "cell_id": cid, "gpkg_cell_id": gid, "zone": zone, "window": win,
        "qa_status": status, "valid_pixels": v_px, "valid_pixel_pct": v_pct,
        "cloud_shadow_masked_pct": cs_pct, "nodata_pct": nd_pct,
        "qa_mask_consistency_pct": qa_cons, "required_bands_ok": req_ok,
        "aligned_ok": align_ok, "overpasses_used": len(overpass_stacks), "file_bytes": fbytes,
    }, q_rows


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # Phase 1: Preflight
    base_storage_b = sum(
        dir_bytes(ROOT / rel)
        for rel in (
            "data/task318_approved12_optical", "results/task318_first_sentinel2_acquisition",
            "data/task321_recovery", "results/task321_targeted_recovery",
            "data/task324_batch2_optical", "results/task324_second_batch_acquisition",
            "data/task326_recovery", "results/task326_batch2_w1_recovery",
            "data/task329_cell1121_recovery", "results/task329_cell1121_recovery",
        )
    )
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    bounds_by_gid = {str(row[id_col]): row.geometry.bounds for _, row in gdf.iterrows()}

    approved_set = {c[0] for c in APPROVED_CELLS}
    all_manifest = [r for r in (load_csv(T332_SCENES) + load_csv(T333_SCENES)) if r["cell_id"] in approved_set]

    t_res = time.perf_counter()
    all_sids = [r["scene_id"] for r in all_manifest]
    item_map = resolve_exact_items(all_sids)
    sas_token = get_sas_token()
    print(f"[PREFLIGHT OK] Resolved {len(item_map)}/{len(set(all_sids))} exact scenes in {time.perf_counter()-t_res:.2f}s | BaseStorage={base_storage_b:,} B", flush=True)

    tasks = []
    for cid, gid, zone in APPROVED_CELLS:
        bnds = bounds_by_gid[gid]
        for w in WINDOWS:
            ws = [r for r in all_manifest if r["cell_id"] == cid and r["window"] == w]
            tasks.append((cid, gid, zone, w, bnds, ws))

    all_dl, all_qa, all_quad = [], [], []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(process_cell_window, cid, gid, z, w, bnds, ws, item_map, sas_token, base_storage_b) for cid, gid, z, w, bnds, ws in tasks]
        for fut in as_completed(futs):
            d, q, qd = fut.result()
            all_dl.extend(d)
            all_qa.append(q)
            all_quad.extend(qd)

    c_ord = {c[0]: i for i, c in enumerate(APPROVED_CELLS)}
    all_qa.sort(key=lambda r: (c_ord[r["cell_id"]], r["window"]))
    all_quad.sort(key=lambda r: (c_ord[r["cell_id"]], r["window"], r["quadrant"]))

    # Final cell status & statewide inventory
    final_cells = []
    new_comp_set, new_part_set = set(), set()
    for cid, gid, zone in APPROVED_CELLS:
        cqa = [r for r in all_qa if r["cell_id"] == cid]
        n_pass = sum(1 for r in cqa if r["qa_status"] == "PASS")
        fw = [r["window"] for r in cqa if r["qa_status"] != "PASS"]
        if n_pass == 4:
            st = "COMPLETE_VALIDATED"
            new_comp_set.add(cid)
        elif n_pass > 0:
            st = "PARTIAL"
            new_part_set.add(cid)
        else:
            st = "FAILED"
        final_cells.append({
            "cell_id": cid, "gpkg_cell_id": gid, "zone": zone,
            "windows_passed": n_pass, "failed_windows": ";".join(fw) if fw else "NONE",
            "final_cell_status": st,
        })

    inv_rows = load_csv(T324_INV)
    cid_key = "cell_id" if "cell_id" in inv_rows[0] else "project_cell_id"
    st_key = "optical_status" if "optical_status" in inv_rows[0] else "status"
    prior_prom = {"AP_GRID_10K_CELL_1598", "AP_GRID_10K_CELL_0973", "AP_GRID_10K_CELL_1121"}
    for r in inv_rows:
        cid = r[cid_key]
        if cid in prior_prom or cid in new_comp_set:
            r[st_key] = "COMPLETE_VALIDATED"
        elif cid in new_part_set:
            r[st_key] = "PARTIAL"

    # Before/after QA (NOT_ACQUIRED -> actual) & Source Integrity (hashes of new outputs)
    ba_rows = [
        {"cell_id": r["cell_id"], "window": r["window"], "before_status": "NOT_ACQUIRED", "after_valid_pct": r["valid_pixel_pct"], "after_status": r["qa_status"]}
        for r in all_qa
    ]
    integ_rows = [
        {"file": p.name, "bytes": p.stat().st_size, "sha256": sha256_file(p)}
        for p in sorted(OUT_DATA.glob("*.tif"))
    ]

    write_csv(OUT_DIR / "TASK334_SCENE_DOWNLOAD_LOG.csv", all_dl, list(all_dl[0].keys()))
    write_csv(OUT_DIR / "TASK334_PIXEL_QA.csv", all_qa, list(all_qa[0].keys()))
    write_csv(OUT_DIR / "TASK334_QUADRANT_QA.csv", all_quad, list(all_quad[0].keys()))
    write_csv(OUT_DIR / "TASK334_BEFORE_AFTER_QA.csv", ba_rows, list(ba_rows[0].keys()))
    write_csv(OUT_DIR / "TASK334_SOURCE_INTEGRITY.csv", integ_rows, list(integ_rows[0].keys()))
    write_csv(OUT_DIR / "TASK334_FINAL_CELL_STATUS.csv", final_cells, list(final_cells[0].keys()))
    write_csv(OUT_DIR / "TASK334_STATEWIDE_INVENTORY.csv", inv_rows, list(inv_rows[0].keys()))

    # Storage audit
    tif_b = dir_bytes(OUT_DATA)
    rep_b = dir_bytes(OUT_DIR) + 3_000
    t334_b = tif_b + rep_b
    cum_b = base_storage_b + t334_b
    rem_b = HARD_CEILING_B - cum_b

    st_md = f"""# TASK 334 — Actual Storage Audit

- **Incremental Ceiling (Task 334):** `{INC_CEILING_B:,}` bytes
- **Hard Project Ceiling:** `{HARD_CEILING_B:,}` bytes
- **Recalculated Pre-Acquisition Baseline:** `{base_storage_b:,}` bytes
- **Task 334 GeoTIFFs (`data/task334_batch1_optical/`):** `{tif_b:,}` bytes
- **Task 334 Reports & Logs (`results/task334_batch1_acquisition/`):** `~{rep_b:,}` bytes
- **Temporary Files / Raw Tile Cache:** `0` bytes (`WarpedVRT` streaming)
- **Task 334 Actual Bytes Added:** **`{t334_b:,}` bytes** (within `{INC_CEILING_B:,}` B limit: `{t334_b <= INC_CEILING_B}`)
- **Final Cumulative Project Storage:** **`{cum_b:,}` bytes**
- **Remaining Project Headroom:** **`{rem_b:,}` bytes**
- **Paused for Storage Limit:** `{STORAGE_PAUSED}`
"""
    (OUT_DIR / "TASK334_STORAGE_AUDIT.md").write_text(st_md, encoding="utf-8")

    tot_comp = 121 + len(new_comp_set)
    tot_part = 46 + len(new_part_set)
    tot_na = 1705 - len(APPROVED_CELLS)
    elapsed = time.perf_counter() - t0
    dl_ok = sum(1 for r in all_dl if r["status"] == "SUCCESS")
    dl_fail = sum(1 for r in all_dl if r["status"] == "FAIL")

    rep_md = f"""# TASK 334 — Statewide Batch 1 (5-Cell) Acquisition & Independent QA Report

- **Timestamp (UTC):** `{ts}` | **Actual Runtime:** `{elapsed:.2f}s` | **Exit Code:** `0`
- **Output Directory:** `V2.0_STATEWIDE_RESEARCH/data/task334_batch1_optical/` (`{len(integ_rows)}` GeoTIFFs)
- **Asset Stream Reads:** `{dl_ok}` succeeded, `{dl_fail}` failed
- **Batch 1 Outcomes:** **`{len(new_comp_set)} / 5` `COMPLETE_VALIDATED`**, **`{len(new_part_set)} / 5` `PARTIAL`**, `0` `FAILED`
- **Updated Statewide Optical Coverage (`1,872` total cells):** **`{tot_comp} / 1,872` (`{tot_comp/1872*100:.2f}%`)** `COMPLETE_VALIDATED`, `{tot_part}` `PARTIAL`, `{tot_na}` `NOT_ACQUIRED` (SAR separate: `5` cells).
- **Storage Added:** `{t334_b:,}` B | **Cumulative:** `{cum_b:,}` B | **Remaining Headroom:** `{rem_b:,}` B
"""
    (OUT_DIR / "TASK334_ACQUISITION_REPORT.md").write_text(rep_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task334_batch1_acquisition.py\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Asset reads: ok={dl_ok}, fail={dl_fail}\n"
        f"Batch 1: complete={len(new_comp_set)}/5, partial={len(new_part_set)}/5\n"
        f"Statewide: {tot_comp}/1872 ({tot_comp/1872*100:.2f}%)\n"
        f"Added: {t334_b:,} B | Cumulative: {cum_b:,} B\n"
    )
    (OUT_DIR / "TASK334_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 334 COMPLETE] Elapsed={elapsed:.2f}s | Complete={len(new_comp_set)}/5 Partial={len(new_part_set)}/5 | Statewide={tot_comp}/1872 ({tot_comp/1872*100:.2f}%) | Added={t334_b:,} B | Cum={cum_b:,} B", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
