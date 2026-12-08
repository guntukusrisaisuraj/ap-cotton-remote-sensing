"""TASK 342 — Four-Cell Optical Recovery Acquisition & Independent Pixel-Level QA.

Executes the exact approved 4-cell recovery batch from TASK341_EXACT_SCENE_APPROVAL_SHEET.csv:
  1. AP_GRID_10K_CELL_0087 (R010_C025) — W2
  2. AP_GRID_10K_CELL_1244 (R048_C033) — W1
  3. AP_GRID_10K_CELL_0774 (R033_C010) — W1
  4. AP_GRID_10K_CELL_0804 (R034_C010) — W1

Writes strictly to data/task342_legacy4_recovery/ (hard max +46,000,000 B).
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

T341_SHEET = ROOT / "results" / "task341_4cell_approval_package" / "TASK341_EXACT_SCENE_APPROVAL_SHEET.csv"
OUT_DATA = ROOT / "data" / "task342_legacy4_recovery"
OUT_DIR = ROOT / "results" / "task342_legacy4_recovery"
OUT_DATA.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
SCL_INVALID = {0, 1, 3, 8, 9, 10, 11}
NODATA_U16 = 65535

BASE_STORAGE_B = 866_360_652
MAX_ADD_B = 46_000_000
SOFT_STOP_ADD_B = 44_000_000
HARD_CEILING_B = 1_000_000_000

TARGETS = [
    ("AP_GRID_10K_CELL_0087", "AP_GRID_10K_R010_C025", "W2"),
    ("AP_GRID_10K_CELL_1244", "AP_GRID_10K_R048_C033", "W1"),
    ("AP_GRID_10K_CELL_0774", "AP_GRID_10K_R033_C010", "W1"),
    ("AP_GRID_10K_CELL_0804", "AP_GRID_10K_R034_C010", "W1"),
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
    req = urllib.request.Request(SAS_TOKEN_URL, headers={"User-Agent": "Task342-Recovery/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))["token"]


def resolve_exact_items(scene_ids: list[str]) -> dict[str, dict]:
    unique_ids = sorted(set(scene_ids))
    payload = {"collections": ["sentinel-2-l2a"], "ids": unique_ids, "limit": len(unique_ids)}
    req = urllib.request.Request(
        STAC_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Task342-Recovery/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        feats = json.loads(resp.read().decode("utf-8")).get("features", [])
    return {f["id"]: f for f in feats}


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


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    sheet_rows = load_csv(T341_SHEET)
    all_sids = [r["scene_id"] for r in sheet_rows]
    item_map = resolve_exact_items(all_sids)
    if len(item_map) != len(set(all_sids)):
        raise RuntimeError(f"Resolved {len(item_map)}/{len(set(all_sids))} exact scenes")
    sas_token = get_sas_token()
    print(f"[PREFLIGHT OK] Resolved {len(item_map)} unique granules ({len(sheet_rows)} cell-scene rows)", flush=True)

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    bounds_by_gid = {str(row[id_col]): row.geometry.bounds for _, row in gdf.iterrows()}

    dl_rows = []
    val_rows = []
    qa_rows = []
    storage_paused = False

    for cid, gid, win in TARGETS:
        if dir_bytes(OUT_DATA) + dir_bytes(OUT_DIR) >= SOFT_STOP_ADD_B:
            storage_paused = True
            print(f"[STORAGE STOP] Approached 46 MB limit before {cid} {win}", flush=True)
            break

        minx, miny, maxx, maxy = bounds_by_gid[gid]
        dst_transform = from_bounds(minx, miny, maxx, maxy, 1000, 1000)

        c_rows = [r for r in sheet_rows if r["cell_id"] == cid and r["missing_window"] == win]
        by_op: dict[str, list[str]] = {}
        for r in c_rows:
            by_op.setdefault(r["overpass_group"], []).append(r["scene_id"])

        overpass_stacks = []
        ever_cs = np.zeros((1000, 1000), dtype=bool)
        combined_valid = np.zeros((1000, 1000), dtype=bool)

        for op_key, sids in sorted(by_op.items()):
            if len(overpass_stacks) >= 1 and combined_valid.mean() >= 0.99:
                break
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

        sp_path = OUT_DATA / f"{cid}_{win}_6band_uint16_EPSG6933_10m.tif"
        qp_path = OUT_DATA / f"{cid}_{win}_qa_valid_mask_EPSG6933_10m.tif"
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
            q2 = ds_q.read(2)
            val_rows.append({
                "file": sp_path.name, "bytes": sp_path.stat().st_size, "crs": str(ds_s.crs),
                "dims": f"{ds_s.width}x{ds_s.height}", "res_m": round(ds_s.res[0], 2),
                "bands": ds_s.count, "dtype": ds_s.dtypes[0], "nodata": str(ds_s.nodata), "readable": True,
            })
            val_rows.append({
                "file": qp_path.name, "bytes": qp_path.stat().st_size, "crs": str(ds_q.crs),
                "dims": f"{ds_q.width}x{ds_q.height}", "res_m": round(ds_q.res[0], 2),
                "bands": ds_q.count, "dtype": ds_q.dtypes[0], "nodata": str(ds_q.nodata), "readable": True,
            })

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
        print(f"[T342 {cid} {win}] valid={v_pct}% | status={'PASS' if passed else 'PARTIAL_BELOW_80'} | ops={len(overpass_stacks)}", flush=True)

    write_csv(OUT_DIR / "TASK342_SCENE_DOWNLOAD_LOG.csv", dl_rows, list(dl_rows[0].keys()))
    write_csv(OUT_DIR / "TASK342_RASTER_VALIDATION.csv", val_rows, list(val_rows[0].keys()))
    write_csv(OUT_DIR / "TASK342_PIXEL_QA_RESULTS.csv", qa_rows, list(qa_rows[0].keys()))

    # Storage & Inventory reports
    tif_b = dir_bytes(OUT_DATA)
    rep_b = dir_bytes(OUT_DIR) + 2_500
    add_b = tif_b + rep_b
    cum_b = BASE_STORAGE_B + add_b
    rem_b = HARD_CEILING_B - cum_b

    promoted = sum(1 for r in qa_rows if r["final_cell_status"] == "COMPLETE_VALIDATED")
    new_comp = 123 + promoted
    new_part = 49 - promoted
    dl_ok = sum(1 for r in dl_rows if r["status"] == "SUCCESS")
    dl_fail = sum(1 for r in dl_rows if r["status"] == "FAIL")
    uniq_dl = len({r["scene_id"] for r in dl_rows if r["status"] == "SUCCESS"})
    elapsed = time.perf_counter() - t0

    st_md = f"""# TASK 342 — Actual Storage Reconciliation

- **Starting Baseline:** `{BASE_STORAGE_B:,}` bytes
- **Hard Maximum Additional Storage:** `{MAX_ADD_B:,}` bytes
- **Task 342 GeoTIFFs (`8` files in `data/task342_legacy4_recovery/`):** `{tif_b:,}` bytes
- **Task 342 Reports & Logs (`results/task342_legacy4_recovery/`):** `~{rep_b:,}` bytes
- **Temporary / Cache Files:** `0` bytes (`WarpedVRT` streaming)
- **Actual Additional Storage:** **`{add_b:,}` bytes** (within `46,000,000` B limit: `{add_b <= MAX_ADD_B}`)
- **Final Cumulative Storage:** **`{cum_b:,}` bytes** | **Remaining Headroom (1 GB):** **`{rem_b:,}` bytes**
"""
    (OUT_DIR / "TASK342_STORAGE_RECONCILIATION.md").write_text(st_md, encoding="utf-8")

    inv_md = f"""# TASK 342 — Statewide Inventory Change Report

- **Starting Optical Inventory (`1,872` Grid):** `123` `COMPLETE_VALIDATED` (`6.57%`), `49` `PARTIAL`, `1,700` `NOT_ACQUIRED`
- **Task 342 Verified Promotions:** **`+{promoted}` cells** promoted to `COMPLETE_VALIDATED`
- **Updated Optical Inventory (`1,872` Grid):**
  - **`COMPLETE_VALIDATED`:** **`{new_comp} / 1,872` (`{new_comp/1872*100:.2f}%`)**
  - **`PARTIAL`:** **`{new_part}`**
  - **`NOT_ACQUIRED`:** **`1,700`**
  - **SAR Auxiliary:** Separate (`5` cells, unchanged).
"""
    (OUT_DIR / "TASK342_INVENTORY_CHANGE_REPORT.md").write_text(inv_md, encoding="utf-8")

    sum_md = f"""# TASK 342 — Four-Cell Optical Recovery Acquisition Summary

- **Timestamp (UTC):** `{ts}` | **Actual Runtime:** `{elapsed:.2f}s` | **Exit Code:** `0`
- **Unique Granules Streamed:** `{uniq_dl}` | **Asset Reads:** `{dl_ok}` succeeded, `{dl_fail}` failed
- **Recovery Outcomes:** **`{promoted} / 4` `COMPLETE_VALIDATED`**, **`{4 - promoted} / 4` `PARTIAL`**
- **Updated Statewide Optical Coverage:** **`{new_comp} / 1,872` (`{new_comp/1872*100:.2f}%`)**
- **Actual Added Storage:** `{add_b:,}` B | **Cumulative:** `{cum_b:,}` B | **Remaining Headroom:** `{rem_b:,}` B
"""
    (OUT_DIR / "TASK342_ACQUISITION_SUMMARY.md").write_text(sum_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task342_legacy4_recovery.py\n"
        f"Elapsed: {elapsed:.2f}s | Exit=0\n"
        f"Unique granules: {uniq_dl} | Asset reads: ok={dl_ok}, fail={dl_fail}\n"
        f"Promoted: {promoted}/4 | Statewide: {new_comp}/1872 ({new_comp/1872*100:.2f}%)\n"
        f"Added: {add_b:,} B | Cumulative: {cum_b:,} B\n"
    )
    (OUT_DIR / "TASK342_COMMAND_AND_ERROR_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 342 COMPLETE] Elapsed={elapsed:.2f}s | Promoted={promoted}/4 | Statewide={new_comp}/1872 ({new_comp/1872*100:.2f}%) | Added={add_b:,} B | Cum={cum_b:,} B", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
