"""TASK 350 — Five New-Cell W1 Optical Recovery Acquisition & Independent Pixel-Level QA.

Executes W1 recovery for the 5 approved new cells using exclusively
TASK349_EXACT_SCENE_APPROVAL_SHEET.csv (16 unique granules, 72 cell-scene rows):
  1. AP_GRID_10K_CELL_0781 (R033_C017) — W1
  2. AP_GRID_10K_CELL_0782 (R033_C018) — W1
  3. AP_GRID_10K_CELL_0784 (R033_C020) — W1
  4. AP_GRID_10K_CELL_0808 (R034_C014) — W1
  5. AP_GRID_10K_CELL_0878 (R036_C020) — W1

Writes all 10 GeoTIFFs and 8 deliverables strictly to data/task350_five_new_cell_w1_recovery/.
Hard incremental ceiling: 57,500,000 B (starting baseline 922,641,995 B).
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

T349_SHEET = ROOT / "data" / "task349_five_new_cell_preflight" / "TASK349_EXACT_SCENE_APPROVAL_SHEET.csv"
OUT_DIR = ROOT / "data" / "task350_five_new_cell_w1_recovery"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
SCL_INVALID = {0, 1, 3, 8, 9, 10, 11}
NODATA_U16 = 65535

BASE_STORAGE_B = 922_641_995
MAX_ADD_B = 57_500_000
SOFT_STOP_ADD_B = 55_000_000
HARD_CEILING_B = 1_000_000_000

TARGETS = [
    ("AP_GRID_10K_CELL_0781", "AP_GRID_10K_R033_C017", "W1"),
    ("AP_GRID_10K_CELL_0782", "AP_GRID_10K_R033_C018", "W1"),
    ("AP_GRID_10K_CELL_0784", "AP_GRID_10K_R033_C020", "W1"),
    ("AP_GRID_10K_CELL_0808", "AP_GRID_10K_R034_C014", "W1"),
    ("AP_GRID_10K_CELL_0878", "AP_GRID_10K_R036_C020", "W1"),
]


def dir_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def get_sas_token() -> str:
    req = urllib.request.Request(SAS_TOKEN_URL, headers={"User-Agent": "Task350-5NewW1/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))["token"]


def resolve_exact_items(scene_ids: list[str]) -> dict[str, dict]:
    unique_ids = sorted(set(scene_ids))
    payload = {"collections": ["sentinel-2-l2a"], "ids": unique_ids, "limit": len(unique_ids)}
    req = urllib.request.Request(
        STAC_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Task350-5NewW1/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        feats = json.loads(resp.read().decode("utf-8")).get("features", [])
    return {f["id"]: f for f in feats}


def sign_href(href: str, sas_token: str) -> str:
    sep = "&" if "?" in href else "?"
    return f"{href}{sep}{sas_token}"


def stream_asset(href: str, dst_transform, resampling: Resampling) -> np.ndarray:
    last_err = None
    for attempt in range(2):
        try:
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
        except Exception as e:
            last_err = e
            if attempt == 0:
                time.sleep(2.0)
    raise last_err


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    sheet_rows = load_csv(T349_SHEET)
    all_sids = [r["scene_id"] for r in sheet_rows]
    item_map = resolve_exact_items(all_sids)
    if len(item_map) != len(set(all_sids)):
        raise RuntimeError(f"Resolved {len(item_map)}/{len(set(all_sids))} exact scenes")
    sas_token = get_sas_token()
    print(f"[PREFLIGHT OK] Resolved {len(item_map)} unique approved granules ({len(sheet_rows)} cell-scene rows)", flush=True)

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    bounds_by_gid = {str(row[id_col]): row.geometry.bounds for _, row in gdf.iterrows()}

    dl_rows, val_rows, qa_rows = [], [], []
    storage_paused = False

    for cid, gid, win in TARGETS:
        if dir_bytes(OUT_DIR) >= SOFT_STOP_ADD_B:
            storage_paused = True
            print(f"[STORAGE STOP] Approached 57.5 MB limit before {cid} {win}", flush=True)
            break

        minx, miny, maxx, maxy = bounds_by_gid[gid]
        dst_transform = from_bounds(minx, miny, maxx, maxy, 1000, 1000)

        c_rows = [r for r in sheet_rows if r["cell_id"] == cid and r["window"] == win]
        by_op: dict[str, list[dict[str, str]]] = {}
        for r in c_rows:
            by_op.setdefault(r["overpass_group"], []).append(r)

        ordered_ops = sorted(by_op.items(), key=lambda kv: min(float(x["eo_cloud_cover_pct"]) for x in kv[1]))

        overpass_stacks = []
        combined_valid = np.zeros((1000, 1000), dtype=bool)

        for op_key, r_list in ordered_ops:
            if len(overpass_stacks) >= 1 and combined_valid.mean() >= 0.99:
                break
            op_scl = np.zeros((1000, 1000), dtype=np.uint8)
            op_has = np.zeros((1000, 1000), dtype=bool)
            op_bands = np.full((6, 1000, 1000), np.nan, dtype=np.float32)

            for r in r_list:
                sid = r["scene_id"]
                cl_flag = r.get("cloud_above_40_flag", "False")
                assets = item_map[sid]["assets"]
                try:
                    scl_arr = stream_asset(sign_href(assets["SCL"]["href"], sas_token), dst_transform, Resampling.nearest)
                    dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "cloud_above_40": cl_flag, "asset": "SCL", "status": "SUCCESS", "error": ""})
                except Exception as e:
                    dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "cloud_above_40": cl_flag, "asset": "SCL", "status": "FAIL", "error": str(e)})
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
                        dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "cloud_above_40": cl_flag, "asset": bname, "status": "SUCCESS", "error": ""})
                        vb = clear_fill & (b_arr > 0) & (b_arr < NODATA_U16)
                        op_bands[bi, vb] = b_arr[vb].astype(np.float32)
                    except Exception as e:
                        dl_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "cloud_above_40": cl_flag, "asset": bname, "status": "FAIL", "error": str(e)})

            if np.any(op_has):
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

        sp_path = OUT_DIR / f"{cid}_{win}_6band_uint16_EPSG6933_10m.tif"
        qp_path = OUT_DIR / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif"
        sp_tmp = OUT_DIR / f"{sp_path.name}.tmp"
        qp_tmp = OUT_DIR / f"{qp_path.name}.tmp"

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
            q2 = ds_q.read(2)
            val_rows.append({"file": sp_path.name, "bytes": sp_path.stat().st_size, "crs": str(ds_s.crs), "dims": f"{ds_s.width}x{ds_s.height}", "res_m": round(ds_s.res[0], 2), "bands": ds_s.count, "dtype": ds_s.dtypes[0], "nodata": str(ds_s.nodata), "readable": True})
            val_rows.append({"file": qp_path.name, "bytes": qp_path.stat().st_size, "crs": str(ds_q.crs), "dims": f"{ds_q.width}x{ds_q.height}", "res_m": round(ds_q.res[0], 2), "bands": ds_q.count, "dtype": ds_q.dtypes[0], "nodata": str(ds_q.nodata), "readable": True})

        all_v = np.all(s_arr != NODATA_U16, axis=0)
        qa_cons = round(float(np.mean(all_v == (q1 == 1)) * 100.0), 4)
        v_px = int(np.sum(all_v))
        v_pct = round(v_px / 1_000_000 * 100.0, 2)
        passed = v_pct >= 80.0
        qa_rows.append({
            "cell_id": cid, "gpkg_cell_id": gid, "window": win,
            "valid_pixels": v_px, "valid_pixel_pct": v_pct,
            "qa_mask_consistency_pct": qa_cons, "overpasses_used": len(overpass_stacks),
            "max_obs_per_pixel": int(q2.max()), "qa_status": "PASS" if passed else "PARTIAL_BELOW_80",
            "final_cell_status": "COMPLETE_VALIDATED" if passed else "PARTIAL",
        })
        print(f"[T350 {cid} {win}] valid={v_pct}% | status={'PASS' if passed else 'PARTIAL_BELOW_80'} | ops={len(overpass_stacks)}", flush=True)

    write_csv(OUT_DIR / "TASK350_SCENE_DOWNLOAD_LOG.csv", dl_rows, list(dl_rows[0].keys()))
    write_csv(OUT_DIR / "TASK350_RASTER_VALIDATION.csv", val_rows, list(val_rows[0].keys()))
    write_csv(OUT_DIR / "TASK350_PIXEL_QA_RESULTS.csv", qa_rows, list(qa_rows[0].keys()))

    promoted = sum(1 for r in qa_rows if r["final_cell_status"] == "COMPLETE_VALIDATED")
    new_comp = 126 + promoted
    new_part = 46 - promoted
    dl_ok = sum(1 for r in dl_rows if r["status"] == "SUCCESS")
    dl_fail = sum(1 for r in dl_rows if r["status"] == "FAIL")
    uniq_dl = len({r["scene_id"] for r in dl_rows if r["status"] == "SUCCESS"})
    tif_b = sum(p.stat().st_size for p in OUT_DIR.glob("*.tif"))
    elapsed = time.perf_counter() - t0

    (OUT_DIR / "TASK350_INVENTORY_CHANGE_REPORT.md").write_text(
        f"# TASK 350 — Statewide Inventory Change Report\n\n"
        f"- **Starting Optical Inventory (`1,872` Grid):** `126` `COMPLETE_VALIDATED` (`6.73%`), `46` `PARTIAL`, `1,700` `NOT_ACQUIRED`\n"
        f"- **Task 350 Verified Promotions:** **`+{promoted}` cells**\n"
        f"- **Updated Optical Inventory:** **`{new_comp} / 1,872` (`{new_comp/1872*100:.2f}%`)** `COMPLETE_VALIDATED`, **`{new_part}`** `PARTIAL`, **`1,700`** `NOT_ACQUIRED` (SAR separate: `5` cells).\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK350_ACQUISITION_SUMMARY.md").write_text(
        f"# TASK 350 — Five New-Cell W1 Acquisition Summary\n\n"
        f"- **Runtime:** `{elapsed:.2f}s` | **Exit Code:** `0` | **Unique Granules Streamed:** `{uniq_dl}` | **Asset Reads:** `{dl_ok}` ok, `{dl_fail}` fail\n"
        f"- **Promoted to `COMPLETE_VALIDATED`:** **`{promoted} / 5`** | **Retained `PARTIAL`:** `{5 - promoted} / 5`\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK350_COMMAND_AND_ERROR_LOG.txt").write_text(
        f"Timestamp (UTC): {ts}\nCommand: python V2.0_STATEWIDE_RESEARCH/scripts/task350_five_new_cell_w1_recovery.py\n"
        f"Elapsed: {elapsed:.2f}s | Exit=0 | Reads: ok={dl_ok}, fail={dl_fail} | Promoted: {promoted}/5\n",
        encoding="utf-8",
    )

    add_b = dir_bytes(OUT_DIR) + 1_000
    cum_b = BASE_STORAGE_B + add_b
    rem_b = HARD_CEILING_B - cum_b
    decision = "PASS" if (dl_fail == 0 and not storage_paused and add_b <= MAX_ADD_B) else "PASS_WITH_CAVEATS"

    (OUT_DIR / "TASK350_STORAGE_RECONCILIATION.md").write_text(
        f"# TASK 350 — Storage Reconciliation\n\n"
        f"- **Starting Baseline:** `{BASE_STORAGE_B:,}` B | **Hard Incremental Ceiling:** `{MAX_ADD_B:,}` B\n"
        f"- **10 GeoTIFFs:** `{tif_b:,}` B | **Total Task 350 Added:** **`{add_b:,}` B** (`{add_b <= MAX_ADD_B}`)\n"
        f"- **Final Cumulative Storage:** **`{cum_b:,}` B** | **Remaining Headroom (1 GB):** **`{rem_b:,}` B**\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK350_FINAL_REPORT.md").write_text(
        f"# TASK 350 — Final Report\n\n"
        f"- **Final Decision:** **`{decision}`**\n"
        f"- **Promoted:** **`{promoted} / 5`** → Updated Statewide Optical Coverage: **`{new_comp} / 1,872` (`{new_comp/1872*100:.2f}%`)**, `{new_part}` `PARTIAL`, `1,700` `NOT_ACQUIRED`.\n"
        f"- **Storage:** Added `{add_b:,}` B | Cumulative `{cum_b:,}` B | Headroom `{rem_b:,}` B.\n",
        encoding="utf-8",
    )

    print(f"[TASK 350 COMPLETE] Elapsed={elapsed:.2f}s | Promoted={promoted}/5 | Statewide={new_comp}/1872 ({new_comp/1872*100:.2f}%) | Added={add_b:,} B | Cum={cum_b:,} B | Decision={decision}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
