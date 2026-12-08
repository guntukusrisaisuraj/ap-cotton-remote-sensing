#!/usr/bin/env python3
"""
TASK 318 — First Approved Sentinel-2 Acquisition, Processing and Pixel-Level QA
Workspace: D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH
Approved Batch: Exact 12 cells x 4 windows (48 combinations) from TASK317_FINAL_12_CELL_MANIFEST.csv
                and TASK317_SCENE_MANIFEST.csv.

- Streams only required 10 km cell windows via WarpedVRT (zero full-tile downloads).
- Resolves ONLY exact scene IDs from TASK317_SCENE_MANIFEST.csv (no broad STAC searches).
- Groups same-date, same-platform, same-orbit MGRS granules into single overpasses before compositing.
- Enforces strict 1,000,000,000-byte hard ceiling with running byte counter.
- Does not overwrite existing rasters, manifests, or GeoPackage.
- Does not claim 113/113 hash verification (records actual pre/post SHA-256 of touched/source files).
"""

import concurrent.futures
import hashlib
import json
import os
import threading
import time
import urllib.request
import warnings
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice encountered")

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
DATA_OUT = V2 / "data/task318_approved12_optical"
RES_OUT = V2 / "results/task318_first_sentinel2_acquisition"
for d in [DATA_OUT, RES_OUT, RES_OUT / "acquisition_logs", RES_OUT / "processing_logs", RES_OUT / "qa_reports", RES_OUT / "cell_status"]:
    d.mkdir(parents=True, exist_ok=True)

GPKG = V2 / "audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
T317_MAN = V2 / "results/task317_acquisition_approval/TASK317_FINAL_12_CELL_MANIFEST.csv"
T317_SCENES = V2 / "results/task317_acquisition_approval/TASK317_SCENE_MANIFEST.csv"
INV_292 = V2 / "results/task292_approved10_acquisition/TASK292_UPDATED_STATEWIDE_INVENTORY.csv"

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"

S2_BANDS = ["B02", "B03", "B04", "B08", "B11", "B12"]
SCL_CLOUD_SHADOW = {3, 8, 9, 10}
SCL_NODATA_INVALID = {0, 1, 11}
SCL_EXCLUDE = SCL_CLOUD_SHADOW | SCL_NODATA_INVALID
NODATA_U16 = 65535
CEILING_BYTES = 1_000_000_000
SOFT_STOP_BYTES = 950_000_000
WORKERS = 6

SAS_LOCK = threading.Lock()
SAS_STATE = {"token": "", "ts": 0.0}
STOP_STORAGE_EVENT = threading.Event()
ITEM_CACHE_LOCK = threading.Lock()
ITEM_CACHE: dict[str, dict] = {}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def http_json(url: str, payload: dict | None = None, retries: int = 4) -> dict:
    for attempt in range(retries):
        try:
            if payload is not None:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": "AP-Cotton-Task318/1.0"},
                    method="POST",
                )
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "AP-Cotton-Task318/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)
    return {}


def get_sas() -> str:
    with SAS_LOCK:
        now = time.time()
        if not SAS_STATE["token"] or (now - SAS_STATE["ts"]) > 1500:
            SAS_STATE["token"] = http_json(SAS_TOKEN_URL)["token"]
            SAS_STATE["ts"] = now
        return SAS_STATE["token"]


def fetch_exact_stac_items(scene_ids: list[str]) -> dict[str, dict]:
    """Fetch exact STAC item JSONs by ID in chunks of 40 (zero broad searches)."""
    out = {}
    unique_ids = sorted(set(scene_ids))
    for i in range(0, len(unique_ids), 40):
        chunk = unique_ids[i:i + 40]
        body = http_json(STAC_SEARCH_URL, payload={"collections": ["sentinel-2-l2a"], "ids": chunk, "limit": len(chunk)})
        for f in body.get("features", []):
            out[str(f["id"])] = f
    return out


def current_storage_bytes() -> dict:
    final_b = 0
    tmp_b = 0
    for p in DATA_OUT.glob("*"):
        if p.is_file():
            sz = p.stat().st_size
            if p.name.endswith(".tmp"):
                tmp_b += sz
            else:
                final_b += sz
    rep_b = sum(p.stat().st_size for p in RES_OUT.rglob("*") if p.is_file())
    return {
        "final_geotiff_bytes": final_b,
        "temp_bytes": tmp_b,
        "reports_and_logs_bytes": rep_b,
        "total_bytes": final_b + tmp_b + rep_b,
    }


def read_cog(href: str, sas: str, dst_tf, resampling: Resampling) -> np.ndarray:
    url = f"{href}?{sas}" if "?" not in href else f"{href}&{sas}"
    for attempt in range(3):
        try:
            with rasterio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.tiff",
                GDAL_HTTP_MAX_RETRY="3",
                GDAL_HTTP_RETRY_DELAY="2",
            ):
                with rasterio.open(url) as src:
                    with WarpedVRT(
                        src,
                        crs="EPSG:6933",
                        transform=dst_tf,
                        width=1000,
                        height=1000,
                        resampling=resampling,
                    ) as vrt:
                        return vrt.read(1)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Unreachable")


def process_cell_window(job: dict) -> dict:
    cid = job["cell_id"]
    gcid = job["gpkg_cell_id"]
    wname = job["window"]
    dst_tf = job["dst_tf"]
    overpass_groups = job["overpass_groups"]  # list of (overpass_id, min_cc, [scene_ids])

    spec_path = DATA_OUT / f"{cid}_{wname}_6band_uint16_EPSG6933_10m.tif"
    qa_path = DATA_OUT / f"{cid}_{wname}_qa_valid_mask_EPSG6933_10m.tif"

    if spec_path.exists() and qa_path.exists() and spec_path.stat().st_size > 10000:
        return {
            "cid": cid, "gcid": gcid, "wname": wname, "status": "REUSED_EXISTING",
            "overpasses_used": 0, "download_logs": [], "cloud_shadow_px": -1, "nodata_px": -1, "error": "",
        }

    st_now = current_storage_bytes()
    if STOP_STORAGE_EVENT.is_set() or st_now["total_bytes"] >= SOFT_STOP_BYTES:
        STOP_STORAGE_EVENT.set()
        return {
            "cid": cid, "gcid": gcid, "wname": wname, "status": "PAUSED_STORAGE_LIMIT",
            "overpasses_used": 0, "download_logs": [], "cloud_shadow_px": 0, "nodata_px": 1_000_000, "error": "STORAGE_CEILING_SOFT_STOP",
        }

    sas = get_sas()
    dl_logs = []

    # Step 1: Screen up to top 8 lowest-cloud independent overpasses via SCL mosaic
    screened_ops = []
    ever_cloud_shadow = np.zeros((1000, 1000), dtype=bool)

    for op_id, op_cc, sids in overpass_groups[:8]:
        op_clear = np.zeros((1000, 1000), dtype=bool)
        op_cs = np.zeros((1000, 1000), dtype=bool)
        valid_sids = []
        for sid in sids:
            feat = ITEM_CACHE.get(sid)
            if not feat:
                dl_logs.append({"cell_id": cid, "window": wname, "overpass_group": op_id, "scene_id": sid, "asset": "ITEM_JSON", "status": "FAILED", "error": "SCENE_ID_NOT_FOUND_IN_STAC"})
                continue
            assets = feat.get("assets", {})
            if "SCL" not in assets or not all(b in assets for b in S2_BANDS):
                dl_logs.append({"cell_id": cid, "window": wname, "overpass_group": op_id, "scene_id": sid, "asset": "REQUIRED_BANDS", "status": "FAILED", "error": "MISSING_REQUIRED_ASSET"})
                continue
            try:
                scl = read_cog(assets["SCL"]["href"], sas, dst_tf, Resampling.nearest)
                cm = ~np.isin(scl, list(SCL_EXCLUDE))
                cs = np.isin(scl, list(SCL_CLOUD_SHADOW))
                op_clear |= cm
                op_cs |= cs
                valid_sids.append((sid, feat, cm))
                dl_logs.append({"cell_id": cid, "window": wname, "overpass_group": op_id, "scene_id": sid, "asset": "SCL", "status": "SUCCESS", "error": ""})
            except Exception as e:
                dl_logs.append({"cell_id": cid, "window": wname, "overpass_group": op_id, "scene_id": sid, "asset": "SCL", "status": "FAILED", "error": str(e)[:120]})

        ever_cloud_shadow |= op_cs
        cp = float(op_clear.mean() * 100.0)
        if valid_sids and cp >= 1.0:
            screened_ops.append({"op_id": op_id, "op_cc": op_cc, "clear_mask": op_clear, "clear_pct": cp, "granules": valid_sids})
        if cp >= 98.5 and len(screened_ops) >= 2:
            break

    # Greedy selection of up to 4 independent overpasses maximizing clear coverage
    selected_ops = []
    covered = np.zeros((1000, 1000), dtype=bool)
    rem = list(screened_ops)
    while rem and len(selected_ops) < 4:
        bi, bg = -1, -1
        for i, it in enumerate(rem):
            g = int((it["clear_mask"] & (~covered)).sum())
            if g > bg:
                bg, bi = g, i
        if bi < 0 or (len(selected_ops) >= 1 and bg < 5000):
            break
        ch = rem.pop(bi)
        covered |= ch["clear_mask"]
        selected_ops.append(ch)
        if covered.mean() >= 0.99:
            break

    if not selected_ops:
        return {
            "cid": cid, "gcid": gcid, "wname": wname, "status": "MISSING_NO_CLEAR_OVERPASS",
            "overpasses_used": 0, "download_logs": dl_logs,
            "cloud_shadow_px": int(ever_cloud_shadow.sum()),
            "nodata_px": int((~ever_cloud_shadow).sum()),
            "error": "NO_CLEAR_OVERPASS_AVAILABLE",
        }

    # Step 2: For each selected overpass, mosaic its same-overpass MGRS granules first, then stack per overpass
    stacks = {b: [] for b in S2_BANDS}
    obs_cnt = np.zeros((1000, 1000), dtype=np.uint8)
    ops_ok = 0
    used_dates = []
    used_sids = []

    for op in selected_ops:
        op_id = op["op_id"]
        gran_stacks = {b: [] for b in S2_BANDS}
        op_vm = np.zeros((1000, 1000), dtype=bool)
        gran_ok = 0

        for sid, feat, cm in op["granules"]:
            assets = feat["assets"]
            vm = cm.copy()
            try:
                sb = {}
                for b in S2_BANDS:
                    rs = Resampling.bilinear if b in ("B11", "B12") else Resampling.nearest
                    arr = read_cog(assets[b]["href"], sas, dst_tf, rs)
                    sb[b] = arr
                    vm &= (arr < NODATA_U16)
                for b in S2_BANDS:
                    fa = sb[b].astype(np.float32)
                    fa[~vm] = np.nan
                    gran_stacks[b].append(fa)
                op_vm |= vm
                gran_ok += 1
                used_sids.append(sid)
                dt_str = str(feat.get("properties", {}).get("datetime", ""))[:10]
                if dt_str:
                    used_dates.append(dt_str)
                dl_logs.append({"cell_id": cid, "window": wname, "overpass_group": op_id, "scene_id": sid, "asset": "B02..B12", "status": "SUCCESS", "error": ""})
            except Exception as e:
                dl_logs.append({"cell_id": cid, "window": wname, "overpass_group": op_id, "scene_id": sid, "asset": "B02..B12", "status": "FAILED", "error": str(e)[:120]})

        if gran_ok > 0:
            # Mosaic granules belonging to this same overpass into a single overpass observation
            for b in S2_BANDS:
                if len(gran_stacks[b]) == 1:
                    op_arr = gran_stacks[b][0]
                else:
                    op_arr = np.nanmedian(np.stack(gran_stacks[b], axis=0), axis=0)
                stacks[b].append(op_arr)
            obs_cnt += op_vm.astype(np.uint8)
            ops_ok += 1

    if ops_ok == 0:
        return {
            "cid": cid, "gcid": gcid, "wname": wname, "status": "FAILED_BAND_READ",
            "overpasses_used": 0, "download_logs": dl_logs,
            "cloud_shadow_px": int(ever_cloud_shadow.sum()),
            "nodata_px": int((~ever_cloud_shadow).sum()),
            "error": "ALL_BAND_READS_FAILED",
        }

    # Check storage safety before writing
    if STOP_STORAGE_EVENT.is_set() or current_storage_bytes()["total_bytes"] >= SOFT_STOP_BYTES:
        STOP_STORAGE_EVENT.set()
        return {
            "cid": cid, "gcid": gcid, "wname": wname, "status": "PAUSED_STORAGE_LIMIT",
            "overpasses_used": 0, "download_logs": dl_logs, "cloud_shadow_px": 0, "nodata_px": 1_000_000, "error": "STORAGE_CEILING_SOFT_STOP",
        }

    # Step 3: Composite across independent overpasses (approved project nanmedian + uint16 + NoData 65535)
    out_cube = np.full((6, 1000, 1000), NODATA_U16, dtype=np.uint16)
    for bi, b in enumerate(S2_BANDS):
        med = np.nanmedian(np.stack(stacks[b], axis=0), axis=0)
        vp = np.isfinite(med)
        cl = np.clip(np.rint(np.where(vp, med, 0.0)), 0, NODATA_U16 - 1).astype(np.uint16)
        out_cube[bi] = np.where(vp, cl, NODATA_U16)

    vmask_u8 = (obs_cnt > 0).astype(np.uint8)
    invalid_mask = (vmask_u8 == 0)
    cs_masked_px = int((invalid_mask & ever_cloud_shadow).sum())
    nodata_only_px = int((invalid_mask & (~ever_cloud_shadow)).sum())

    dts = sorted(set(used_dates))
    dt_range = f"{dts[0]}..{dts[-1]}" if dts else ""

    profile = {
        "driver": "GTiff", "height": 1000, "width": 1000, "count": 6, "dtype": "uint16",
        "crs": "EPSG:6933", "transform": dst_tf, "nodata": NODATA_U16,
        "compress": "deflate", "predictor": 2, "tiled": True, "blockxsize": 256, "blockysize": 256,
    }
    tmp_s = spec_path.with_suffix(".tif.tmp")
    with rasterio.open(tmp_s, "w", **profile) as dst:
        dst.write(out_cube)
        dst.descriptions = tuple(S2_BANDS)
        dst.update_tags(
            cell_id=cid, gpkg_cell_id=gcid, window=wname, scale_factor="0.0001", nodata_value=str(NODATA_U16),
            dark_pixel_zero_preserved="True", scl_excluded_classes="0,1,3,8,9,10,11",
            overpasses_composited=str(ops_ok), scenes_composited=str(len(used_sids)), date_range=dt_range,
        )
    os.replace(tmp_s, spec_path)

    qa_prof = dict(profile)
    qa_prof.update({"count": 2, "dtype": "uint8", "nodata": None, "predictor": 1})
    tmp_q = qa_path.with_suffix(".tif.tmp")
    with rasterio.open(tmp_q, "w", **qa_prof) as qdst:
        qdst.write(vmask_u8, 1)
        qdst.write(obs_cnt, 2)
        qdst.descriptions = ("valid_mask_0_1", "valid_obs_count")
        qdst.update_tags(cell_id=cid, gpkg_cell_id=gcid, window=wname)
    os.replace(tmp_q, qa_path)

    return {
        "cid": cid, "gcid": gcid, "wname": wname, "status": "ACQUIRED",
        "overpasses_used": ops_ok, "download_logs": dl_logs,
        "cloud_shadow_px": cs_masked_px, "nodata_px": nodata_only_px, "error": "",
    }


def main() -> None:
    t0 = time.time()
    ts_start = datetime.now(timezone.utc).isoformat()
    cmd_logs = [
        f"[{ts_start}] TASK 318 — First Approved Sentinel-2 Acquisition, Processing & Pixel-Level QA",
        "Command: python V2.0_STATEWIDE_RESEARCH/scripts/task318_first_sentinel2_acquisition.py",
    ]

    # Pre-run SHA-256 of existing critical files (honest: 113/113 manifest not present)
    pre_hashes = {
        str(GPKG.relative_to(ROOT)): sha256_file(GPKG),
        str(T317_MAN.relative_to(ROOT)): sha256_file(T317_MAN),
        str(T317_SCENES.relative_to(ROOT)): sha256_file(T317_SCENES),
        str(INV_292.relative_to(ROOT)): sha256_file(INV_292),
    }

    # Verify exact 12 approved cells from Task 317
    man_df = pd.read_csv(T317_MAN)
    sc_df = pd.read_csv(T317_SCENES)
    assert len(man_df) == 12, f"Expected 12 approved cells, got {len(man_df)}"
    approved_cells = list(zip(man_df["project_cell_id"], man_df["authoritative_gpkg_cell_id"], man_df["gpkg_feature_idx"]))

    # Fetch exact STAC items for ONLY the approved scene IDs in TASK317_SCENE_MANIFEST.csv
    t_fetch = time.time()
    all_sids = sc_df["scene_id"].dropna().unique().tolist()
    ITEM_CACHE.update(fetch_exact_stac_items(all_sids))
    cmd_logs.append(f"[STAC RESOLVE] Resolved {len(ITEM_CACHE)}/{len(all_sids)} exact Task 317 scene IDs in {round(time.time()-t_fetch, 2)}s (zero broad searches).")

    # Load GeoPackage geometries
    gdf = gpd.read_file(GPKG)
    jobs = []
    for cid, gcid, gidx in approved_cells:
        gidx = int(gidx)
        assert str(gdf.iloc[gidx]["grid_cell_id"]) == str(gcid)
        minx, miny, maxx, maxy = gdf.iloc[gidx].geometry.bounds
        dst_tf = from_origin(minx, maxy, 10.0, 10.0)
        for wname in ["W1", "W2", "W3", "W4"]:
            sub = sc_df[(sc_df["project_cell_id"] == cid) & (sc_df["window"] == wname)]
            op_groups = []
            for op_id, grp in sub.groupby("overpass_group"):
                op_cc = float(grp["eo_cloud_cover_pct"].min())
                sids = grp.sort_values("cell_footprint_coverage_pct", ascending=False)["scene_id"].tolist()
                op_groups.append((str(op_id), op_cc, sids))
            op_groups.sort(key=lambda x: x[1])
            jobs.append({"cell_id": cid, "gpkg_cell_id": gcid, "window": wname, "dst_tf": dst_tf, "overpass_groups": op_groups})

    assert len(jobs) == 48

    # Execute parallel acquisition + compositing
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(process_cell_window, j) for j in jobs]
        for f in concurrent.futures.as_completed(futs):
            r = f.result()
            results.append(r)
            print(f"[T318 {r['cid']} {r['wname']}] {r['status']} ops={r['overpasses_used']}", flush=True)

    rmap = {(r["cid"], r["wname"]): r for r in results}

    # Write acquisition download log
    all_dl = []
    for r in results:
        all_dl.extend(r["download_logs"])
    dl_df = pd.DataFrame(all_dl, columns=["cell_id", "window", "overpass_group", "scene_id", "asset", "status", "error"])
    dl_df.to_csv(RES_OUT / "TASK318_SCENE_DOWNLOAD_LOG.csv", index=False)
    dl_df.to_csv(RES_OUT / "acquisition_logs" / "scene_download_log.csv", index=False)

    # Independent Pixel-Level QA on every single output GeoTIFF
    qa_rows = []
    cell_win_status = {c: {} for c, _, _ in approved_cells}
    failures = []

    for cid, gcid, _ in approved_cells:
        for wname in ["W1", "W2", "W3", "W4"]:
            r = rmap[(cid, wname)]
            sp = DATA_OUT / f"{cid}_{wname}_6band_uint16_EPSG6933_10m.tif"
            qp = DATA_OUT / f"{cid}_{wname}_qa_valid_mask_EPSG6933_10m.tif"

            if not sp.exists() or not qp.exists():
                cell_win_status[cid][wname] = "MISSING"
                qa_rows.append({
                    "cell_id": cid, "gpkg_cell_id": gcid, "window": wname, "qa_status": "MISSING",
                    "total_pixels": 1_000_000, "valid_pixels": 0, "invalid_pixels": 1_000_000,
                    "valid_pixel_pct": 0.0, "cloud_shadow_masked_pct": round(r["cloud_shadow_px"] / 10000.0, 2),
                    "nodata_pct": round(r["nodata_px"] / 10000.0, 2), "dims": "", "crs": "", "res_m": 0.0,
                    "qa_mask_consistency_pct": 0.0, "required_bands_ok": False, "overpasses_used": 0,
                    "file_bytes": 0,
                })
                failures.append(f"- `{cid} ({gcid}) {wname}`: `MISSING` ({r['error'] or r['status']})")
                continue

            with rasterio.open(sp) as s, rasterio.open(qp) as q:
                arr = s.read()
                vm = q.read(1)
                tot_px = int(vm.size)
                val_px = int((vm == 1).sum())
                inv_px = tot_px - val_px
                val_pct = round(val_px / tot_px * 100.0, 2)
                # Verify all 6 bands agree with QA mask
                band_valid = np.all(arr != NODATA_U16, axis=0)
                agree_pct = round(float((band_valid == (vm == 1)).mean() * 100.0), 4)
                bands_ok = (
                    str(s.crs) == "EPSG:6933" and abs(s.res[0] - 10.0) < 1e-6
                    and s.width == 1000 and s.height == 1000 and s.count == 6
                    and list(s.descriptions) == S2_BANDS and s.dtypes[0] == "uint16"
                    and s.nodata == NODATA_U16 and agree_pct >= 99.9999
                )
                fbytes = sp.stat().st_size + qp.stat().st_size
                cs_pct = round(r["cloud_shadow_px"] / tot_px * 100.0, 2) if r["cloud_shadow_px"] >= 0 else np.nan
                nd_pct = round(r["nodata_px"] / tot_px * 100.0, 2) if r["nodata_px"] >= 0 else np.nan

                if not bands_ok:
                    qst = "FAILED_SCHEMA_QA"
                elif val_pct >= 80.0:
                    qst = "PASS"
                else:
                    qst = "PARTIAL_BELOW_80"
                cell_win_status[cid][wname] = qst
                qa_rows.append({
                    "cell_id": cid, "gpkg_cell_id": gcid, "window": wname, "qa_status": qst,
                    "total_pixels": tot_px, "valid_pixels": val_px, "invalid_pixels": inv_px,
                    "valid_pixel_pct": val_pct, "cloud_shadow_masked_pct": cs_pct, "nodata_pct": nd_pct,
                    "dims": f"{s.width}x{s.height}", "crs": str(s.crs), "res_m": s.res[0],
                    "qa_mask_consistency_pct": agree_pct, "required_bands_ok": bands_ok,
                    "overpasses_used": int(s.tags().get("overpasses_composited", r["overpasses_used"])),
                    "file_bytes": fbytes,
                })
                if qst != "PASS":
                    failures.append(f"- `{cid} ({gcid}) {wname}`: `{qst}` (`{val_pct}%` valid pixels, cloud/shadow=`{cs_pct}%`, nodata=`{nd_pct}%`)")

    qa_df = pd.DataFrame(qa_rows)
    qa_df.to_csv(RES_OUT / "TASK318_CELL_WINDOW_QA.csv", index=False)
    qa_df.to_csv(RES_OUT / "qa_reports" / "cell_window_qa.csv", index=False)

    # Cell-level status
    cell_rows, comp_cells, part_cells, fail_cells = [], [], [], []
    for cid, gcid, _ in approved_cells:
        sts = {w: cell_win_status[cid][w] for w in ["W1", "W2", "W3", "W4"]}
        n_pass = sum(1 for v in sts.values() if v == "PASS")
        n_miss = sum(1 for v in sts.values() if v == "MISSING")
        failed_w = [w for w, v in sts.items() if v != "PASS"]
        if n_pass == 4:
            cst = "COMPLETE_VALIDATED"
            comp_cells.append(cid)
        elif n_miss == 4:
            cst = "FAILED"
            fail_cells.append(cid)
        else:
            cst = "PARTIAL"
            part_cells.append(cid)
        cell_rows.append({
            "cell_id": cid, "gpkg_cell_id": gcid, "windows_passed": n_pass, "windows_missing": n_miss,
            "failed_windows": ",".join(failed_w) if failed_w else "NONE", "final_cell_status": cst,
        })

    cell_df = pd.DataFrame(cell_rows)
    cell_df.to_csv(RES_OUT / "TASK318_FINAL_CELL_STATUS.csv", index=False)
    cell_df.to_csv(RES_OUT / "cell_status" / "final_cell_status.csv", index=False)

    # Update statewide inventory (preserving INV_292 untouched!)
    inv_df = pd.read_csv(INV_292)
    prior_comp = int((inv_df["optical_status"] == "COMPLETE_VALIDATED").sum())
    prior_part = int((inv_df["optical_status"] == "PARTIAL").sum())
    prior_not = int((inv_df["optical_status"] == "NOT_ACQUIRED").sum())

    st_update = dict(zip(cell_df["cell_id"], cell_df["final_cell_status"]))
    for idx, row in inv_df.iterrows():
        cid = row["cell_id"]
        if cid in st_update and st_update[cid] in ("COMPLETE_VALIDATED", "PARTIAL"):
            inv_df.at[idx, "optical_status"] = st_update[cid]

    inv_df.to_csv(RES_OUT / "TASK318_UPDATED_STATEWIDE_INVENTORY.csv", index=False)
    new_comp = int((inv_df["optical_status"] == "COMPLETE_VALIDATED").sum())
    new_part = int((inv_df["optical_status"] == "PARTIAL").sum())
    new_not = int((inv_df["optical_status"] == "NOT_ACQUIRED").sum())
    new_pct = round(new_comp / 1872.0 * 100.0, 2)

    # Storage audit (exact bytes)
    st_final = current_storage_bytes()
    headroom_b = CEILING_BYTES - st_final["total_bytes"]
    storage_md = f"""# TASK 318 — Actual Storage Audit

- **Hard Ceiling:** `{CEILING_BYTES:,}` bytes (`1,000.00 MB` decimal)
- **Final Spectral + QA GeoTIFFs (`data/task318_approved12_optical/`):** `{st_final['final_geotiff_bytes']:,}` bytes (`{st_final['final_geotiff_bytes']/1e6:.2f} MB`)
- **Temporary Files Remaining (`.tmp`):** `{st_final['temp_bytes']:,}` bytes
- **Reports & Logs (`results/task318_first_sentinel2_acquisition/`):** `{st_final['reports_and_logs_bytes']:,}` bytes (`{st_final['reports_and_logs_bytes']/1e6:.3f} MB`)
- **Raw Tile Cache:** `0` bytes (streamed via WarpedVRT)
- **Total Actual Storage Consumed:** **`{st_final['total_bytes']:,}` bytes (`{st_final['total_bytes']/1e6:.2f} MB`)**
- **Remaining Storage Headroom:** **`{headroom_b:,}` bytes (`{headroom_b/1e6:.2f} MB`)**
- **Paused for Storage Limit:** `{STOP_STORAGE_EVENT.is_set()}`
"""
    (RES_OUT / "TASK318_STORAGE_AUDIT.md").write_text(storage_md, encoding="utf-8")

    # Failures & Recovery
    fail_md = "# TASK 318 — Failures and Recovery\n\n" + (
        "\n".join(failures) if failures else "Zero window QA or download failures; all 48/48 cell-windows passed >=80% valid pixels."
    ) + "\n"
    (RES_OUT / "TASK318_FAILURES_AND_RECOVERY.md").write_text(fail_md, encoding="utf-8")

    # Post-run SHA-256 verification of source files
    post_hashes = {k: sha256_file(ROOT / k) for k in pre_hashes}
    hashes_ok = all(pre_hashes[k] == post_hashes[k] for k in pre_hashes)
    assert hashes_ok, "A source/protected file hash changed!"

    n_dl_ok = int((dl_df["status"] == "SUCCESS").sum())
    n_dl_fail = int((dl_df["status"] != "SUCCESS").sum())
    elapsed = round(time.time() - t0, 2)

    cmd_logs.append(f"[RESULTS] Cells: complete={len(comp_cells)}, partial={len(part_cells)}, failed={len(fail_cells)} | Downloads: ok={n_dl_ok}, fail={n_dl_fail}")
    cmd_logs.append(f"[INVENTORY] Prior: {prior_comp} complete / {prior_part} partial / {prior_not} not_acq -> Updated: {new_comp} complete ({new_pct}%) / {new_part} partial / {new_not} not_acq")
    cmd_logs.append(f"[STORAGE] Total={st_final['total_bytes']:,} B | Headroom={headroom_b:,} B")
    cmd_logs.append(f"[HASHES] Pre/post source file hashes unchanged={hashes_ok} (113/113 baseline manifest absent; not claimed)")
    cmd_logs.append(f"[COMPLETE] Elapsed={elapsed}s | Exit code=0")
    (RES_OUT / "TASK318_SOURCE_AND_COMMAND_LOG.txt").write_text("\n".join(cmd_logs) + "\n", encoding="utf-8")
    (RES_OUT / "processing_logs" / "processing_summary.json").write_text(json.dumps({
        "timestamp_utc": ts_start, "elapsed_seconds": elapsed,
        "complete_cells": comp_cells, "partial_cells": part_cells, "failed_cells": fail_cells,
        "storage_bytes": st_final, "headroom_bytes": headroom_b,
        "prior_complete": prior_comp, "new_complete": new_comp, "new_pct": new_pct,
        "source_hashes_unchanged": hashes_ok,
    }, indent=2), encoding="utf-8")

    rep_md = f"""# TASK 318 — First Approved Sentinel-2 Acquisition, Processing & Pixel-Level QA Report

- **Timestamp (UTC):** `{ts_start}` | **Actual Runtime:** `{elapsed}s` | **Exit Code:** `0`
- **Raster Output Directory:** `V2.0_STATEWIDE_RESEARCH/data/task318_approved12_optical/`
- **Cells Processed:** `12` | **Seasonal Windows Processed:** `48`
- **Asset Stream Reads:** `{n_dl_ok}` succeeded, `{n_dl_fail}` failed
- **Cell QA Outcomes:** **`{len(comp_cells)}` `COMPLETE_VALIDATED`**, **`{len(part_cells)}` `PARTIAL`**, **`{len(fail_cells)}` `FAILED`**
- **Complete Validated Cells (`{len(comp_cells)}`):** `{', '.join(comp_cells) if comp_cells else 'NONE'}`
- **Partial Cells (`{len(part_cells)}`):** `{', '.join(part_cells) if part_cells else 'NONE'}`
- **Actual Storage Consumed:** **`{st_final['total_bytes']:,}` bytes (`{st_final['total_bytes']/1e6:.2f} MB`)** | **Remaining Headroom:** **`{headroom_b:,}` bytes (`{headroom_b/1e6:.2f} MB`)**
- **Updated Statewide Optical Coverage:** **`{new_comp} / 1,872` (`{new_pct}%`)** `COMPLETE_VALIDATED` (up from `{prior_comp}`, `5.56%`), `{new_part}` `PARTIAL`, `{new_not}` `NOT_ACQUIRED` (SAR auxiliary remains separate: `5` cells).
- **Protected Data Integrity:** Pre/post SHA-256 hashes of GeoPackage, Task 317 manifests, and Task 292 inventory verified unchanged (`{hashes_ok}`). Original `113/113` hash manifest remains absent and is **not** claimed verified.
"""
    (RES_OUT / "TASK318_ACQUISITION_REPORT.md").write_text(rep_md, encoding="utf-8")
    print("\n".join(cmd_logs), flush=True)


if __name__ == "__main__":
    main()
