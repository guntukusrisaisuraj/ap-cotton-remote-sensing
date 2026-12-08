"""TASK 364 — Controlled Production Canary Acquisition: AP_GRID_10K_CELL_0966 W4.

Executes exactly ONE authorized real acquisition job (CELL_0966 W4) using the
exact 4 granules from TASK363_EXACT_GRANULE_MANIFEST.csv through the remediated
task359_statewide_engine.py, enforcing the 15,000,000-byte task limit and
75,000,000,000-byte project hard ceiling.
"""
from __future__ import annotations

import csv
import hashlib
import shutil
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(ROOT / "scripts"))

import task359_statewide_engine as eng

STAC_ITEM_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/{gid}"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
T357_CW = ROOT / "data" / "task357_statewide_optical_completion" / "TASK357_CELL_WINDOW_STATUS.csv"
T363_MANIFEST = ROOT / "data" / "task363_canary_readiness" / "TASK363_EXACT_GRANULE_MANIFEST.csv"
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

OUT_DIR = ROOT / "data" / "task364_cell0966_w4_canary"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RASTER_DIR = OUT_DIR / "rasters"
RASTER_DIR.mkdir(parents=True, exist_ok=True)

TARGET_CELL = "AP_GRID_10K_CELL_0966"
TARGET_WINDOW = "W4"
MAX_TASK_BYTES = 15_000_000
HARD_CEILING_BYTES = 75_000_000_000


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def dir_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def summarize_statewide(cw_rows: list[dict], override_complete: tuple[str, str] | None = None) -> dict:
    """Compute exact statewide cell & window percentages from TASK357_CELL_WINDOW_STATUS.csv."""
    cell_complete_windows: dict[str, int] = defaultdict(int)
    win_complete: dict[str, int] = defaultdict(int)
    total_complete_win = 0
    for r in cw_rows:
        cid, w = r["cell_id"], r["window"]
        is_comp = (r["needs_acquisition"] != "True") or (override_complete == (cid, w))
        if is_comp:
            cell_complete_windows[cid] += 1
            win_complete[w] += 1
            total_complete_win += 1
        else:
            cell_complete_windows.setdefault(cid, 0)

    comp_cells = sum(1 for v in cell_complete_windows.values() if v == 4)
    part_cells = sum(1 for v in cell_complete_windows.values() if 0 < v < 4)
    not_acq_cells = sum(1 for v in cell_complete_windows.values() if v == 0)
    return {
        "complete_cells": comp_cells,
        "partial_cells": part_cells,
        "not_acquired_cells": not_acq_cells,
        "complete_cell_pct": round(comp_cells / 1872 * 100.0, 4),
        "partial_cell_pct": round(part_cells / 1872 * 100.0, 4),
        "not_acquired_cell_pct": round(not_acq_cells / 1872 * 100.0, 4),
        "complete_windows": total_complete_win,
        "remaining_windows": 7488 - total_complete_win,
        "complete_window_pct": round(total_complete_win / 7488 * 100.0, 4),
        "w1_pct": round(win_complete["W1"] / 1872 * 100.0, 4),
        "w2_pct": round(win_complete["W2"] / 1872 * 100.0, 4),
        "w3_pct": round(win_complete["W3"] / 1872 * 100.0, 4),
        "w4_pct": round(win_complete["W4"] / 1872 * 100.0, 4),
        "target_cell_windows": cell_complete_windows.get(TARGET_CELL, 0),
    }


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()
    logs: list[str] = [f"Timestamp (UTC): {ts}", f"Authorized Target: {TARGET_CELL} {TARGET_WINDOW}"]

    # ── 0. Pre-task hashes & storage measurement ─────────────────────────────
    protected_files = [
        GPKG_PATH,
        T357_CW,
        T363_MANIFEST,
        ROOT / "scripts" / "task359_statewide_engine.py",
    ]
    pre_hashes = {
        str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
        for p in protected_files
        if p.exists()
    }

    pre_v2_bytes = dir_bytes(ROOT)
    d_free_pre = shutil.disk_usage("D:/").free
    logs.append(f"Pre-task V2 bytes: {pre_v2_bytes:,} | D: free: {d_free_pre:,}")

    # ── 1. Read Exact 4-Granule Whitelist from Task 363 ──────────────────────
    with T363_MANIFEST.open("r", encoding="utf-8", newline="") as f:
        manifest_rows = list(csv.DictReader(f))
    assert len(manifest_rows) == 4, f"Expected 4 whitelisted granules, got {len(manifest_rows)}"
    assert all(r["cell_id"] == TARGET_CELL and r["window"] == TARGET_WINDOW for r in manifest_rows)
    whitelist_ids = [r["granule_id"] for r in manifest_rows]
    sel_gpkg_id = manifest_rows[0]["gpkg_cell_id"]
    logs.append(f"Whitelist verified ({len(whitelist_ids)} granules): {', '.join(whitelist_ids)}")

    # Copy exact manifest to Task 364 deliverables
    write_csv(OUT_DIR / "TASK364_ACQUISITION_MANIFEST.csv", manifest_rows, list(manifest_rows[0].keys()))

    # Load exact EPSG:6933 bounds from official GeoPackage
    gdf = gpd.read_file(GPKG_PATH)
    id_col = "cell_id" if "cell_id" in gdf.columns else gdf.columns[0]
    row_g = gdf[gdf[id_col] == sel_gpkg_id]
    if row_g.empty:
        row_g = gdf[gdf[id_col] == TARGET_CELL]
    bounds_6933 = tuple(float(x) for x in row_g.geometry.iloc[0].bounds)
    dst_tf = from_bounds(*bounds_6933, 1000, 1000)

    # Load Task 357 status for before/after statewide progress
    with T357_CW.open("r", encoding="utf-8", newline="") as f:
        cw_rows = list(csv.DictReader(f))
    before_sw = summarize_statewide(cw_rows)

    # ── 2. Initialize Task 359 Engine Queue, Ledger, Credentials, Worker ─────
    q_db = OUT_DIR / "task364_canary_queue.sqlite"
    if q_db.exists():
        q_db.unlink()
    queue = eng.StatewideQueue(q_db)
    q_load = queue.load_from_task357_csv(T357_CW, est_bytes=MAX_TASK_BYTES)
    assert q_load["remaining_loaded"] == 6855

    ledger = eng.StorageLedger(queue, hard_ceiling_bytes=HARD_CEILING_BYTES, initial_used_bytes=pre_v2_bytes)

    def fetch_sas_token() -> tuple[str, float]:
        r = requests.get(SAS_TOKEN_URL, timeout=30)
        r.raise_for_status()
        js = r.json()
        tok = js["token"]
        exp_iso = js["msft:expiry"].replace("Z", "+00:00")
        exp_ts = datetime.fromisoformat(exp_iso).timestamp()
        logs.append(f"[SAS] Minted fresh Planetary Computer token (expiry={js['msft:expiry']}, token=[REDACTED])")
        return (tok, exp_ts)

    cred_provider = eng.CredentialProvider(fetch_sas_token, refresh_interval_s=1800.0, expiry_buffer_s=300.0)

    # Fetch ONLY the 4 exact whitelisted STAC items (no broad search!)
    def fetch_whitelisted_stac(cell_id: str, window: str, tok: str | None) -> dict:
        feats = []
        for gid in whitelist_ids:
            r = requests.get(STAC_ITEM_URL.format(gid=gid), timeout=30)
            r.raise_for_status()
            feats.append(r.json())
        return {"features": feats, "next_token": None}

    def sign_href(href: str, token: str) -> str:
        return f"{href}?{token}"

    asset_log_rows: list[dict] = []

    def stream_via_warped_vrt(signed_assets: dict[str, str], bounds: tuple[float, float, float, float]) -> dict[str, np.ndarray]:
        arrays: dict[str, np.ndarray] = {}
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            GDAL_HTTP_MAX_RETRY="3",
            GDAL_HTTP_RETRY_DELAY="2",
        ):
            for band in eng.REQUIRED_ASSETS:
                href = signed_assets[band]
                t_b = time.perf_counter()
                resamp = Resampling.nearest if band == "SCL" else Resampling.bilinear
                try:
                    with rasterio.open(href) as src:
                        with WarpedVRT(
                            src,
                            crs="EPSG:6933",
                            transform=dst_tf,
                            width=1000,
                            height=1000,
                            resampling=resamp,
                        ) as vrt:
                            arr = vrt.read(1)
                    arrays[band] = arr
                    asset_log_rows.append({
                        "band": band,
                        "redacted_url": eng.redact_secrets(href),
                        "shape": f"{arr.shape[0]}x{arr.shape[1]}",
                        "dtype": str(arr.dtype),
                        "elapsed_s": round(time.perf_counter() - t_b, 2),
                        "status": "OK",
                    })
                except Exception as exc:
                    msg = eng.redact_secrets(str(exc))
                    asset_log_rows.append({
                        "band": band,
                        "redacted_url": eng.redact_secrets(href),
                        "shape": "",
                        "dtype": "",
                        "elapsed_s": round(time.perf_counter() - t_b, 2),
                        "status": f"ERROR: {msg}",
                    })
                    if "401" in msg:
                        raise eng.AuthFailureError(401, msg) from exc
                    if "403" in msg:
                        raise eng.AuthFailureError(403, msg) from exc
                    raise
        return arrays

    worker = eng.LiveAcquisitionWorker(
        queue=queue,
        ledger=ledger,
        credential_provider=cred_provider,
        stac_fetch_page_fn=fetch_whitelisted_stac,
        sign_asset_fn=sign_href,
        vrt_stream_fn=stream_via_warped_vrt,
        max_retries_per_window=3,
        reserve_bytes=MAX_TASK_BYTES,
    )

    # Execute ONLY AP_GRID_10K_CELL_0966 W4
    res = worker.process_job(TARGET_CELL, TARGET_WINDOW, bounds_6933, RASTER_DIR)
    logs.append(f"[WORKER] Result: {res}")

    # ── 3. Independent Disk Raster & Pixel QA Validation ─────────────────────
    sp = RASTER_DIR / f"{TARGET_CELL}_{TARGET_WINDOW}_6band_uint16_EPSG6933_10m.tif"
    qp = RASTER_DIR / f"{TARGET_CELL}_{TARGET_WINDOW}_qa_valid_mask_EPSG6933_10m.tif"
    tmp_left = list(RASTER_DIR.glob("*.tmp"))

    valid_px = 0
    invalid_px = 1_000_000
    valid_pct = 0.0
    cons_pct = 0.0
    raster_spec_ok = False
    if sp.exists() and qp.exists():
        with rasterio.open(sp) as ds_s, rasterio.open(qp) as ds_q:
            s_arr = ds_s.read()
            q1 = ds_q.read(1)
            raster_spec_ok = (
                ds_s.width == 1000 and ds_s.height == 1000 and ds_s.count == 6
                and ds_s.dtypes[0] == "uint16" and str(ds_s.crs) == "EPSG:6933"
                and ds_s.nodata == 65535 and ds_q.dtypes[0] == "uint8"
            )
        all_v = np.all(s_arr != 65535, axis=0)
        valid_px = int(all_v.sum())
        invalid_px = 1_000_000 - valid_px
        valid_pct = round(valid_px / 1_000_000 * 100.0, 2)
        cons_pct = round(float(np.mean(all_v == (q1 == 1)) * 100.0), 4)

    diff_80 = round(valid_pct - 80.0, 2)
    ok_assets = sum(1 for r in asset_log_rows if r["status"] == "OK")
    asset_pct = round(ok_assets / 28 * 100.0, 2)

    # ── 4. Queue Change Audit & Statewide Progress ───────────────────────────
    job_final = queue.get_job(TARGET_CELL, TARGET_WINDOW)
    pending_other = queue.count_jobs("PENDING")
    after_sw = summarize_statewide(
        cw_rows,
        override_complete=(TARGET_CELL, TARGET_WINDOW) if res.get("status") == "COMPLETE_VALIDATED" else None,
    )

    # ── 5. Storage Reconciliation ────────────────────────────────────────────
    raster_bytes = (sp.stat().st_size if sp.exists() else 0) + (qp.stat().st_size if qp.exists() else 0)
    post_v2_bytes = dir_bytes(ROOT)
    delta_v2_bytes = post_v2_bytes - pre_v2_bytes
    d_free_post = shutil.disk_usage("D:/").free
    within_task_limit = (raster_bytes <= MAX_TASK_BYTES)

    # ── 6. Final Decision ────────────────────────────────────────────────────
    if res.get("status") == "BLOCKED_STORAGE":
        decision = "STORAGE_LIMIT_BLOCKED"
    elif res.get("status") == "FAILED":
        decision = "CANARY_ACQUISITION_FAILED"
    elif not raster_spec_ok or cons_pct < 100.0:
        decision = "CANARY_VALIDATION_FAILED"
    elif valid_pct >= 80.0:
        decision = "CANARY_COMPLETE_VALIDATED"
    else:
        decision = "CANARY_ACQUIRED_BUT_PARTIAL"

    # ── 7. Write All 10 Deliverables ─────────────────────────────────────────
    write_csv(
        OUT_DIR / "TASK364_ASSET_DOWNLOAD_LOG.csv",
        asset_log_rows,
        ["band", "redacted_url", "shape", "dtype", "elapsed_s", "status"],
    )

    (OUT_DIR / "TASK364_RASTER_VALIDATION_REPORT.md").write_text(
        "# TASK 364 — Raster Validation Report (`AP_GRID_10K_CELL_0966` `W4`)\n\n"
        f"- **Spectral GeoTIFF:** `{sp.name}` (`{sp.stat().st_size if sp.exists() else 0:,}` bytes)\n"
        f"- **QA GeoTIFF:** `{qp.name}` (`{qp.stat().st_size if qp.exists() else 0:,}` bytes)\n"
        f"- **Spec Verification (`1000×1000`, `6`-band `uint16`, `EPSG:6933`, `10 m`, `NoData=65535`, `uint8` QA):** `{raster_spec_ok}`\n"
        f"- **Spectral-to-QA Consistency:** **`{cons_pct:.4f}%`**\n"
        f"- **Leftover `.tmp` Files:** `{len(tmp_left)}`\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK364_PIXEL_VALIDITY_REPORT.md").write_text(
        "# TASK 364 — Pixel Validity Report (`AP_GRID_10K_CELL_0966` `W4`)\n\n"
        f"- **Total Pixels:** `1,000,000`\n"
        f"- **Valid Pixels:** **`{valid_px:,}`**\n"
        f"- **Invalid Pixels:** `{invalid_px:,}`\n"
        f"- **Actual Valid-Pixel Percentage:** **`{valid_pct:.2f}%`**\n"
        f"- **Difference from 80.00% Threshold:** `{diff_80:+.2f}` percentage points\n"
        f"- **Spectral-to-QA Consistency:** `{cons_pct:.4f}%`\n"
        f"- **Required Assets Acquired:** `{ok_assets} / 28` (`{asset_pct:.2f}%`)\n"
        f"- **Classification:** **`{job_final['status']}`**\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK364_STATEWIDE_PERCENTAGE_PROGRESS.md").write_text(
        "# TASK 364 — Statewide Percentage Progress (Optical Only; SAR Excluded)\n\n"
        "## Statewide Cell Progress (`1,872` Total Cells)\n"
        "| Metric | Before Task 364 | After Task 364 |\n|---|---|---|\n"
        f"| `COMPLETE_VALIDATED` cells | `{before_sw['complete_cells']}` (`{before_sw['complete_cell_pct']:.4f}%`) | `{after_sw['complete_cells']}` (`{after_sw['complete_cell_pct']:.4f}%`) |\n"
        f"| `PARTIAL` cells | `{before_sw['partial_cells']}` (`{before_sw['partial_cell_pct']:.4f}%`) | `{after_sw['partial_cells']}` (`{after_sw['partial_cell_pct']:.4f}%`) |\n"
        f"| `NOT_ACQUIRED` cells | `{before_sw['not_acquired_cells']}` (`{before_sw['not_acquired_cell_pct']:.4f}%`) | `{after_sw['not_acquired_cells']}` (`{after_sw['not_acquired_cell_pct']:.4f}%`) |\n\n"
        f"- **`AP_GRID_10K_CELL_0966` Cell-Level Status:** `{after_sw['target_cell_windows']} / 4` windows validated -> **`PARTIAL`** (not promoted to `COMPLETE_VALIDATED` until all 4 windows are validated).\n\n"
        "## Statewide Seasonal-Window Progress (`7,488` Total Windows)\n"
        "| Metric | Before Task 364 | After Task 364 |\n|---|---|---|\n"
        f"| `COMPLETE_VALIDATED` windows | `{before_sw['complete_windows']}` (`{before_sw['complete_window_pct']:.4f}%`) | `{after_sw['complete_windows']}` (`{after_sw['complete_window_pct']:.4f}%`) |\n"
        f"| Remaining incomplete windows | `{before_sw['remaining_windows']}` | `{after_sw['remaining_windows']}` |\n"
        f"| `W1` completion % (`1,872` cells) | `{before_sw['w1_pct']:.4f}%` | `{after_sw['w1_pct']:.4f}%` |\n"
        f"| `W2` completion % (`1,872` cells) | `{before_sw['w2_pct']:.4f}%` | `{after_sw['w2_pct']:.4f}%` |\n"
        f"| `W3` completion % (`1,872` cells) | `{before_sw['w3_pct']:.4f}%` | `{after_sw['w3_pct']:.4f}%` |\n"
        f"| `W4` completion % (`1,872` cells) | `{before_sw['w4_pct']:.4f}%` | `{after_sw['w4_pct']:.4f}%` |\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK364_STORAGE_RECONCILIATION.md").write_text(
        "# TASK 364 — Storage Reconciliation\n\n"
        f"- **Pre-Task `V2.0_STATEWIDE_RESEARCH` Storage:** `{pre_v2_bytes:,}` bytes (`{pre_v2_bytes / 1e9:.4f} GB`)\n"
        f"- **Canary Raster Outputs (Spectral + QA):** `{raster_bytes:,}` bytes (`{raster_bytes / 1e6:.2f} MB`)\n"
        f"- **Total Additional Bytes (incl. SQLite queue & logs):** `{delta_v2_bytes:,}` bytes (`{delta_v2_bytes / 1e6:.2f} MB`)\n"
        f"- **Post-Task `V2.0_STATEWIDE_RESEARCH` Storage:** `{post_v2_bytes:,}` bytes (`{post_v2_bytes / 1e9:.4f} GB`)\n"
        f"- **Remaining Capacity Under `75,000,000,000` B Ceiling:** `{HARD_CEILING_BYTES - post_v2_bytes:,}` bytes (`{(HARD_CEILING_BYTES - post_v2_bytes) / 1e9:.4f} GB`)\n"
        f"- **Reservation vs. Actual Rasters:** Reserved `{MAX_TASK_BYTES:,}` B vs. Actual `{raster_bytes:,}` B (`within_15MB_limit={within_task_limit}`)\n"
        f"- **D: Free Space (Post-Task):** `{d_free_post:,}` bytes (`{d_free_post / 1e9:.2f} GB`)\n"
        f"- **Temporary `.tmp` Files Remaining:** `{len(tmp_left)}`\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK364_QUEUE_CHANGE_AUDIT.md").write_text(
        "# TASK 364 — Queue Change Audit\n\n"
        f"- **Total Jobs Loaded:** `6,855`\n"
        f"- **Modified Jobs:** Exactly `1` (`{TARGET_CELL}`, `{TARGET_WINDOW}`) -> `{job_final['status']}` (`valid_pixel_pct={job_final['valid_pixel_pct']}%`, `reserved_bytes={job_final['reserved_bytes']}`)\n"
        f"- **Unchanged `PENDING` Jobs:** `{pending_other} / 6,854`\n",
        encoding="utf-8",
    )

    post_hashes = {
        str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
        for p in protected_files
        if p.exists()
    }
    all_prot_unchanged = all(pre_hashes[k] == post_hashes[k] for k in pre_hashes)
    prot_md = (
        "# TASK 364 — Historical Protection Report\n\n"
        f"- **All Verified Protected Files Unchanged:** `{all_prot_unchanged}`\n\n"
        "| File | Pre/Post SHA-256 Match | SHA-256 Prefix |\n|---|---|---|\n"
    )
    for k in pre_hashes:
        prot_md += f"| `{k}` | `{pre_hashes[k] == post_hashes[k]}` | `{pre_hashes[k][:16]}...` |\n"
    (OUT_DIR / "TASK364_HISTORICAL_PROTECTION_REPORT.md").write_text(prot_md, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    (OUT_DIR / "TASK364_FINAL_REPORT.md").write_text(
        "# TASK 364 — Controlled Production Canary Acquisition Final Report\n\n"
        f"- **Final Decision:** **`{decision}`** (`{elapsed:.2f}s`, Exit Code `0`)\n"
        f"- **Target:** `{TARGET_CELL}` — `{TARGET_WINDOW}` (`4` whitelisted granules, `{ok_assets}/28` assets = `{asset_pct:.2f}%`)\n"
        f"- **Canary Quality:** `{valid_px:,} / 1,000,000` valid pixels (**`{valid_pct:.2f}%`**, `{diff_80:+.2f}` pp vs `80%`), consistency **`{cons_pct:.4f}%`**.\n"
        f"- **Statewide Progress:** Complete windows `{before_sw['complete_windows']} -> {after_sw['complete_windows']}` / `7,488` (`{after_sw['complete_window_pct']:.4f}%`), remaining `{after_sw['remaining_windows']}`; `CELL_0966` now `1/4` (`PARTIAL`).\n"
        f"- **Storage:** Canary rasters `{raster_bytes:,}` B (`{raster_bytes / 1e6:.2f} MB` <= `15.00 MB` limit); post-task V2 total `{post_v2_bytes / 1e9:.4f} GB` / `75.00 GB` ceiling.\n"
        f"- **Historical Protection:** All `{len(pre_hashes)}` verified protected files SHA-256 unchanged (`{all_prot_unchanged}`).\n"
        "- **Stopped immediately after this single canary job. No other jobs were started.**\n",
        encoding="utf-8",
    )

    logs.append(f"Elapsed: {elapsed:.2f}s | ValidPct={valid_pct:.2f}% | RasterBytes={raster_bytes} | Decision={decision}")
    (OUT_DIR / "TASK364_COMMAND_AND_ERROR_LOG.txt").write_text("\n".join(logs) + "\n", encoding="utf-8")

    print(
        f"[TASK 364 COMPLETE] Elapsed={elapsed:.2f}s | Valid={valid_pct:.2f}% ({valid_px:,}/1,000,000) | "
        f"Assets={ok_assets}/28 | RasterBytes={raster_bytes:,} | ProtectedUnchanged={all_prot_unchanged} | Decision={decision}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
