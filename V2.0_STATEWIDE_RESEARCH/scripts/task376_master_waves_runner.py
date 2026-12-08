"""TASK 376 — Autonomous Master Statewide Acquisition Orchestrator (Waves 2 through 7).

Executes all remaining 5,854 approved cell-window combinations across WAVE_2..WAVE_7
from MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv through task359_statewide_engine.py
under the mandatory Task 370 controls:
  - hard_storage_ceiling_bytes = 120,000,000,000
  - default_per_job_reservation_bytes = 15,000,000
  - worker_concurrency = 4
  - valid_pixel_threshold_pct = 80.0

Resumable via SQLite WAL checkpoints in data/task376_statewide_master_acquisition/.
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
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

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
COLLECTION_ID = "sentinel-2-l2a"

T357_CW = ROOT / "data" / "task357_statewide_optical_completion" / "TASK357_CELL_WINDOW_STATUS.csv"
T375_DIR = ROOT / "data" / "task375_wave1_acquisition"
T375_DB = T375_DIR / "task375_wave1_queue.sqlite"
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

OUT_DIR = ROOT / "data" / "task376_statewide_master_acquisition"
MASTER_MAN = OUT_DIR / "MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv"
RASTER_DIR = OUT_DIR / "rasters"
CKPT_DIR = OUT_DIR / "wave_checkpoints"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RASTER_DIR.mkdir(parents=True, exist_ok=True)
CKPT_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(p: Path) -> list[dict]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def dir_bytes(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def discover_window_granules(bbox_4326: list[float], window: str) -> list[dict]:
    """Paginated live STAC discovery for one seasonal window over AP bbox."""
    sess = requests.Session()
    next_url: str | None = STAC_SEARCH_URL
    next_body: dict | None = {
        "collections": [COLLECTION_ID],
        "bbox": bbox_4326,
        "datetime": eng.WINDOWS_DATE_RANGES[window],
        "limit": 100,
    }
    seen: set[str] = set()
    items: list[dict] = []
    pages = 0
    while next_url and pages < 30:
        r = sess.post(next_url, json=next_body, timeout=45) if next_body is not None else sess.get(next_url, timeout=45)
        r.raise_for_status()
        data = r.json()
        pages += 1
        for feat in data.get("features", []):
            fid = feat["id"]
            if fid in seen:
                continue
            assets = feat.get("assets", {})
            if not all(b in assets for b in eng.REQUIRED_ASSETS):
                continue
            seen.add(fid)
            items.append({
                "id": fid,
                "cloud": float(feat.get("properties", {}).get("eo:cloud_cover", 100.0)),
                "geom": shape(feat["geometry"]),
                "feat": feat,
            })
        nxt = next((l for l in data.get("links", []) if l.get("rel") == "next"), None)
        if nxt:
            next_url = nxt.get("href")
            next_body = nxt.get("body", next_body) if nxt.get("method", "GET").upper() == "POST" else None
        else:
            next_url = None
    return items


def main() -> int:
    t0 = time.perf_counter()
    cfg = eng.DEFAULT_CONFIG
    assert cfg["hard_storage_ceiling_bytes"] == 120_000_000_000
    assert cfg["default_per_job_reservation_bytes"] == 15_000_000
    assert cfg["worker_concurrency"] == 4
    assert cfg["valid_pixel_threshold_pct"] == 80.0

    # Protected file pre-hashes
    prot_files = [GPKG_PATH, T357_CW, ROOT / "scripts" / "task359_statewide_engine.py"]
    pre_hashes = {str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p) for p in prot_files if p.exists()}

    master_rows = read_csv(MASTER_MAN)
    assert len(master_rows) == 6854

    # Use Task 375 SQLite DB as the unified resumable statewide queue
    queue = eng.StatewideQueue(T375_DB)
    queue.recover_abandoned_jobs()
    ws_now = dir_bytes(ROOT)
    ledger = eng.StorageLedger(queue, hard_ceiling_bytes=120_000_000_000, initial_used_bytes=ws_now, project_root=ROOT)

    # Load official grid geometries in EPSG:6933 and EPSG:4326
    gdf6933 = gpd.read_file(GPKG_PATH)
    gdf4326 = gdf6933.to_crs("EPSG:4326")
    id_col = "cell_id" if "cell_id" in gdf6933.columns else gdf6933.columns[0]
    bounds_6933 = {row[id_col]: tuple(float(x) for x in row.geometry.bounds) for _, row in gdf6933.iterrows()}
    geom_4326 = dict(zip(gdf4326[id_col], gdf4326.geometry))
    ap_bbox = [round(x, 4) for x in unary_union(list(geom_4326.values())).bounds]

    # Shared in-memory auto-refreshing SAS token provider
    def fetch_sas() -> tuple[str, float]:
        r = requests.get(SAS_TOKEN_URL, timeout=30)
        r.raise_for_status()
        js = r.json()
        exp_ts = datetime.fromisoformat(js["msft:expiry"].replace("Z", "+00:00")).timestamp()
        return (js["token"], exp_ts)

    cred_provider = eng.CredentialProvider(fetch_sas, refresh_interval_s=1800.0, expiry_buffer_s=300.0)

    # Cache STAC discoveries per seasonal window (W4, W3, W2, W1)
    stac_cache: dict[str, tuple[list[dict], STRtree]] = {}
    stac_lock = threading.Lock()

    def get_top4_features(gpkg_id: str, cell_id: str, window: str) -> list[dict]:
        with stac_lock:
            if window not in stac_cache:
                print(f"[TASK 376] Discovering live STAC metadata for {window}...", flush=True)
                items = discover_window_granules(ap_bbox, window)
                tree = STRtree([it["geom"] for it in items])
                stac_cache[window] = (items, tree)
                print(f"[TASK 376] Discovered {len(items)} usable 7-asset granules for {window}.", flush=True)
        items, tree = stac_cache[window]
        cgeom = geom_4326.get(gpkg_id) or geom_4326.get(cell_id)
        matched = []
        for idx in tree.query(cgeom):
            it = items[int(idx)]
            if cgeom.intersects(it["geom"]):
                matched.append(it)
        matched.sort(key=lambda x: x["cloud"])
        return [m["feat"] for m in matched[:4]]

    stats_lock = threading.Lock()
    wave_summary_rows: list[dict] = []

    def process_candidate(r: dict, wave_out_dir: Path) -> dict:
        cid, w = r["cell_id"], r["seasonal_window"]
        job = queue.get_job(cid, w)
        if job and job["status"] in ("COMPLETE_VALIDATED", "PARTIAL"):
            return {"cell_id": cid, "window": w, "status": job["status"], "valid_pct": job["valid_pixel_pct"], "bytes": 0}

        feats = get_top4_features(r["gpkg_cell_id"], cid, w)
        if not feats:
            return {"cell_id": cid, "window": w, "status": "BLOCKED", "valid_pct": -1.0, "bytes": 0}

        b6933 = bounds_6933.get(r["gpkg_cell_id"]) or bounds_6933.get(cid)
        dst_tf = from_bounds(*b6933, 1000, 1000)

        def fetch_pages_fn(_c: str, _w: str, _tok: str | None) -> dict:
            return {"features": feats, "next_token": None}

        def stream_fn(signed_assets: dict[str, str], _b: tuple[float, float, float, float]) -> dict[str, np.ndarray]:
            arrs: dict[str, np.ndarray] = {}
            with rasterio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                GDAL_HTTP_MAX_RETRY="3",
                GDAL_HTTP_RETRY_DELAY="2",
            ):
                for band in eng.REQUIRED_ASSETS:
                    href = signed_assets[band]
                    resamp = Resampling.nearest if band == "SCL" else Resampling.bilinear
                    try:
                        with rasterio.open(href) as src:
                            with WarpedVRT(src, crs="EPSG:6933", transform=dst_tf, width=1000, height=1000, resampling=resamp) as vrt:
                                arrs[band] = vrt.read(1)
                    except Exception as exc:
                        msg = eng.redact_secrets(str(exc))
                        if "401" in msg:
                            raise eng.AuthFailureError(401, msg) from exc
                        if "403" in msg:
                            raise eng.AuthFailureError(403, msg) from exc
                        raise
            return arrs

        worker = eng.LiveAcquisitionWorker(
            queue=queue,
            ledger=ledger,
            credential_provider=cred_provider,
            stac_fetch_page_fn=fetch_pages_fn,
            sign_asset_fn=lambda u, t: f"{u}?{t}",
            vrt_stream_fn=stream_fn,
            max_retries_per_window=3,
            reserve_bytes=15_000_000,
        )
        res = worker.process_job(cid, w, b6933, wave_out_dir)
        return {"cell_id": cid, "window": w, "status": res.get("status", "FAILED"), "valid_pct": res.get("valid_pct", -1.0), "bytes": int(res.get("bytes", 0))}

    # Execute Waves 2 through 7 autonomously
    for w_num in range(2, 8):
        wid = f"WAVE_{w_num}"
        w_cands = [r for r in master_rows if r["wave_id"] == wid]
        ws_pre = dir_bytes(ROOT)
        if ws_pre + 1_500_000_000 > 120_000_000_000:
            print(f"[TASK 376] SAFE STOP before {wid}: workspace {ws_pre/1e9:.2f} GB near 120 GB ceiling.", flush=True)
            break
        w_dir = RASTER_DIR / wid
        w_dir.mkdir(parents=True, exist_ok=True)
        w_t0 = time.perf_counter()
        print(f"[TASK 376] Starting {wid} ({len(w_cands)} candidates, ws={ws_pre/1e9:.2f}GB)...", flush=True)

        w_res = []
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(process_candidate, r, w_dir) for r in w_cands]
            for idx_d, fut in enumerate(as_completed(futs), start=1):
                w_res.append(fut.result())
                if idx_d % 50 == 0 or idx_d == len(w_cands):
                    print(f"  [{wid}] {idx_d}/{len(w_cands)} done ({time.perf_counter()-w_t0:.0f}s)", flush=True)

        ws_post = dir_bytes(ROOT)
        c_cnt = Counter(x["status"] for x in w_res)
        w_row = {
            "wave_id": wid,
            "planned": len(w_cands),
            "COMPLETE_VALIDATED": c_cnt["COMPLETE_VALIDATED"],
            "PARTIAL": c_cnt["PARTIAL"],
            "FAILED": c_cnt["FAILED"],
            "BLOCKED": c_cnt["BLOCKED"] + c_cnt["BLOCKED_STORAGE"],
            "workspace_gb": round(ws_post / 1e9, 3),
            "elapsed_s": round(time.perf_counter() - w_t0, 1),
        }
        wave_summary_rows.append(w_row)
        (CKPT_DIR / f"{wid}_checkpoint.json").write_text(json.dumps(w_row, indent=2), encoding="utf-8")
        write_csv(OUT_DIR / "MASTER_WAVE_COMPLETION_REPORT.csv", wave_summary_rows, list(w_row.keys()))
        print(f"[TASK 376] {wid} COMPLETE: {w_row}", flush=True)

    # Protected baseline post-hash audit
    post_hashes = {str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p) for p in prot_files if p.exists()}
    (OUT_DIR / "MASTER_BASELINE_INTEGRITY_REPORT.json").write_text(
        json.dumps({k: {"unchanged": pre_hashes[k] == post_hashes[k], "sha256": post_hashes[k]} for k in pre_hashes}, indent=2),
        encoding="utf-8",
    )
    print(f"[TASK 376 MASTER RUNNER COMPLETE] Elapsed={time.perf_counter()-t0:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
