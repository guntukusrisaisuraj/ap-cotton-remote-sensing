"""TASK 377 — Single Bounded Post-Run Retry Pass for Retry-Eligible FAILED Combinations.

MUST ONLY BE RUN AFTER task-11207 HAS FULLY STOPPED.
Retries ONLY manifest combinations marked FAILED with retry-eligible transient errors
(never retries PARTIAL or COMPLETE_VALIDATED). Uses task359_statewide_engine.py under
the mandatory 120 GB / 15 MB / 4-worker / 80% safeguards.
"""
from __future__ import annotations

import csv
import json
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely.strtree import STRtree

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(ROOT / "scripts"))

import task359_statewide_engine as eng
from task376_master_waves_runner import discover_window_granules, dir_bytes

SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
T375_DB = ROOT / "data" / "task375_wave1_acquisition" / "task375_wave1_queue.sqlite"
T376_DIR = ROOT / "data" / "task376_statewide_master_acquisition"
MASTER_MAN = T376_DIR / "MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv"
RASTER_DIR = T376_DIR / "rasters"
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

OUT_DIR = ROOT / "results" / "task377_waves_2_to_7_completion"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    t0 = time.perf_counter()
    queue = eng.StatewideQueue(T375_DB)
    queue.recover_abandoned_jobs()

    with MASTER_MAN.open("r", encoding="utf-8", newline="") as f:
        man_by_key = {(r["cell_id"], r["seasonal_window"]): r for r in csv.DictReader(f)}

    with queue._open_conn() as c:
        failed_jobs = [dict(r) for r in c.execute("SELECT * FROM queue_jobs WHERE status='FAILED'").fetchall()]

    eligible = []
    for fj in failed_jobs:
        err = (fj.get("last_error") or "").lower()
        if any(k in err for k in ("no complete", "no scene", "404", "storage", "ceiling")):
            continue
        k = (fj["cell_id"], fj["window"])
        if k in man_by_key:
            eligible.append(man_by_key[k])

    print(f"[TASK 377 BOUNDED RETRY] Found {len(failed_jobs)} FAILED jobs; {len(eligible)} retry-eligible.", flush=True)
    if not eligible:
        return 0

    # Reset ONLY retry-eligible FAILED jobs to RETRY_PENDING with attempt_count=0 (max_retries=2 for bounded pass)
    with queue._open_conn() as c:
        c.execute("BEGIN IMMEDIATE")
        for r in eligible:
            c.execute(
                "UPDATE queue_jobs SET status='RETRY_PENDING', attempt_count=0, reserved_bytes=0 WHERE cell_id=? AND window=? AND status='FAILED'",
                (r["cell_id"], r["seasonal_window"]),
            )
        c.execute("COMMIT")

    ws_now = dir_bytes(ROOT)
    ledger = eng.StorageLedger(queue, hard_ceiling_bytes=120_000_000_000, initial_used_bytes=ws_now, project_root=ROOT)

    gdf6933 = gpd.read_file(GPKG_PATH)
    gdf4326 = gdf6933.to_crs("EPSG:4326")
    id_col = "cell_id" if "cell_id" in gdf6933.columns else gdf6933.columns[0]
    bounds_6933 = {row[id_col]: tuple(float(x) for x in row.geometry.bounds) for _, row in gdf6933.iterrows()}
    geom_4326 = dict(zip(gdf4326[id_col], gdf4326.geometry))
    ap_bbox = [round(x, 4) for x in unary_union(list(geom_4326.values())).bounds]

    def fetch_sas() -> tuple[str, float]:
        r = requests.get(SAS_TOKEN_URL, timeout=30)
        r.raise_for_status()
        js = r.json()
        exp_ts = datetime.fromisoformat(js["msft:expiry"].replace("Z", "+00:00")).timestamp()
        return (js["token"], exp_ts)

    cred_provider = eng.CredentialProvider(fetch_sas, refresh_interval_s=1800.0, expiry_buffer_s=300.0)
    stac_cache: dict[str, tuple[list[dict], STRtree]] = {}
    stac_lock = threading.Lock()

    def retry_one(r: dict) -> dict:
        cid, w, wid = r["cell_id"], r["seasonal_window"], r["wave_id"]
        with stac_lock:
            if w not in stac_cache:
                items = discover_window_granules(ap_bbox, w)
                stac_cache[w] = (items, STRtree([it["geom"] for it in items]))
        items, tree = stac_cache[w]
        cgeom = geom_4326.get(r["gpkg_cell_id"]) or geom_4326.get(cid)
        matched = [items[int(i)] for i in tree.query(cgeom) if cgeom.intersects(items[int(i)]["geom"])]
        matched.sort(key=lambda x: x["cloud"])
        feats = [m["feat"] for m in matched[:4]]
        if not feats:
            return {"cell_id": cid, "window": w, "status": "FAILED"}

        b6933 = bounds_6933.get(r["gpkg_cell_id"]) or bounds_6933.get(cid)
        dst_tf = from_bounds(*b6933, 1000, 1000)

        def stream_fn(signed_assets: dict[str, str], _b: tuple[float, float, float, float]) -> dict[str, np.ndarray]:
            arrs: dict[str, np.ndarray] = {}
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2"):
                for band in eng.REQUIRED_ASSETS:
                    resamp = Resampling.nearest if band == "SCL" else Resampling.bilinear
                    with rasterio.open(signed_assets[band]) as src:
                        with WarpedVRT(src, crs="EPSG:6933", transform=dst_tf, width=1000, height=1000, resampling=resamp) as vrt:
                            arrs[band] = vrt.read(1)
            return arrs

        w_dir = RASTER_DIR / wid
        w_dir.mkdir(parents=True, exist_ok=True)
        worker = eng.LiveAcquisitionWorker(
            queue=queue, ledger=ledger, credential_provider=cred_provider,
            stac_fetch_page_fn=lambda _c, _w, _t: {"features": feats, "next_token": None},
            sign_asset_fn=lambda u, t: f"{u}?{t}", vrt_stream_fn=stream_fn,
            max_retries_per_window=2, reserve_bytes=15_000_000,
        )
        res = worker.process_job(cid, w, b6933, w_dir)
        return {"cell_id": cid, "window": w, "wave_id": wid, "status": res.get("status", "FAILED"), "valid_pct": res.get("valid_pct", -1.0)}

    results = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        for fut in as_completed([ex.submit(retry_one, r) for r in eligible]):
            results.append(fut.result())

    cnt = Counter(x["status"] for x in results)
    (OUT_DIR / "TASK377_BOUNDED_RETRY_SUMMARY.json").write_text(
        json.dumps({"retried": len(eligible), "outcomes": dict(cnt), "elapsed_s": round(time.perf_counter() - t0, 1)}, indent=2),
        encoding="utf-8",
    )
    print(f"[TASK 377 BOUNDED RETRY COMPLETE] Retried={len(eligible)} | Outcomes={dict(cnt)} | Elapsed={time.perf_counter()-t0:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
