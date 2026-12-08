"""TASK 321 — Execute Approved Sentinel-2 Failed-Window Recovery.

Streams exact authorized Task 320 + Task 317 scene IDs for:
  1. AP_GRID_10K_CELL_0989 (R039_C033) W1
  2. AP_GRID_10K_CELL_0115 (R012_C016) W2
  3. AP_GRID_10K_CELL_1092 (R042_C032) W1

Writes versioned outputs strictly to data/task321_recovery/ (never overwrites Task 318).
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

T317_SCENES = ROOT / "results" / "task317_acquisition_approval" / "TASK317_SCENE_MANIFEST.csv"
T318_DATA = ROOT / "data" / "task318_approved12_optical"
T318_QA = ROOT / "results" / "task318_first_sentinel2_acquisition" / "TASK318_CELL_WINDOW_QA.csv"
T320_ASSESS = ROOT / "results" / "task320_targeted_recovery_search" / "TASK320_WINDOW_RECOVERY_ASSESSMENT.csv"

REC_DATA = ROOT / "data" / "task321_recovery"
REC_DATA.mkdir(parents=True, exist_ok=True)
OUT_DIR = ROOT / "results" / "task321_targeted_recovery"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
SCL_INVALID = {0, 1, 3, 8, 9, 10, 11}
NODATA_U16 = 65535

T318_BASE_STORAGE_B = 372_808_139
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
    req = urllib.request.Request(SAS_TOKEN_URL, headers={"User-Agent": "Task321-Recovery/1.0"})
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
            headers={"Content-Type": "application/json", "User-Agent": "Task321-Recovery/1.0"},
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


def current_recovery_bytes() -> int:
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

    assess_rows = load_csv(T320_ASSESS)
    t317_rows = load_csv(T317_SCENES)
    t318_qa_rows = load_csv(T318_QA)
    t318_qa_map = {(r["cell_id"], r["window"]): r for r in t318_qa_rows}

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])

    # Collect exact authorized scene IDs (Task 320 proposed + original Task 317 scenes for complementarity)
    target_scenes: dict[tuple[str, str], list[str]] = {}
    all_needed_ids: list[str] = []
    for r in assess_rows:
        cid, win = r["cell_id"], r["window"]
        new_ids = [s for s in r["recommended_scene_ids"].split(";") if s and s != "NONE"]
        orig_ids = [s["scene_id"] for s in t317_rows if s["project_cell_id"] == cid and s["window"] == win]
        combined = sorted(set(orig_ids + new_ids))
        if not new_ids:
            raise RuntimeError(f"No authorized Task 320 scene IDs found for {cid} {win}")
        target_scenes[(cid, win)] = combined
        all_needed_ids.extend(combined)

    t_res = time.perf_counter()
    item_map = resolve_exact_items(all_needed_ids)
    missing_ids = [sid for sid in set(all_needed_ids) if sid not in item_map]
    if missing_ids:
        raise RuntimeError(f"Failed to resolve exact scene IDs: {missing_ids}")
    sas_token = get_sas_token()
    print(f"[STAC RESOLVE] Resolved {len(item_map)}/{len(set(all_needed_ids))} exact scene IDs in {time.perf_counter()-t_res:.2f}s (zero broad searches).")

    dl_log_rows = []
    qa_rows = []
    comp_rows = []
    final_cell_rows = []
    storage_paused = False

    for r in assess_rows:
        cid = r["cell_id"]
        gid = r["gpkg_cell_id"]
        win = r["window"]

        # Running storage guard
        cur_tot = T318_BASE_STORAGE_B + current_recovery_bytes()
        if cur_tot >= SOFT_STOP_B:
            storage_paused = True
            print(f"[STORAGE STOP] Reached {cur_tot:,} B >= {SOFT_STOP_B:,} B")
            break

        sub = gdf[gdf[id_col] == gid]
        minx, miny, maxx, maxy = sub.geometry.iloc[0].bounds
        dst_transform = from_bounds(minx, miny, maxx, maxy, 1000, 1000)

        # Group scenes by independent overpass
        op_groups: dict[str, list[str]] = {}
        for sid in target_scenes[(cid, win)]:
            props = item_map[sid]["properties"]
            acq_date = props.get("datetime", "")[:10]
            plat = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
            rel_orb = props.get("sat:relative_orbit", "")
            orb = f"R{int(rel_orb):03d}" if str(rel_orb).isdigit() else str(rel_orb)
            op_key = f"{acq_date}_{plat}_{orb}"
            op_groups.setdefault(op_key, []).append(sid)

        overpass_stacks = []  # list of (6, 1000, 1000) float32 with NaN where invalid
        ever_cloud_shadow = np.zeros((1000, 1000), dtype=bool)
        ever_nodata = np.ones((1000, 1000), dtype=bool)
        used_scene_ids = []
        used_dates = set()

        for op_key, sids in sorted(op_groups.items()):
            # Mosaic same-overpass MGRS granules
            op_scl = np.zeros((1000, 1000), dtype=np.uint8)
            op_has_data = np.zeros((1000, 1000), dtype=bool)
            op_bands = np.full((6, 1000, 1000), np.nan, dtype=np.float32)

            for sid in sids:
                assets = item_map[sid]["assets"]
                try:
                    scl_href = sign_href(assets["SCL"]["href"], sas_token)
                    scl_arr = stream_asset(scl_href, dst_transform, Resampling.nearest)
                    dl_log_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": "SCL", "status": "SUCCESS", "error": ""})
                except Exception as e:
                    dl_log_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": "SCL", "status": "FAIL", "error": str(e)})
                    continue

                fill_mask = (scl_arr != 0) & (~op_has_data)
                if not np.any(fill_mask):
                    continue
                op_scl[fill_mask] = scl_arr[fill_mask]
                op_has_data[fill_mask] = True
                used_scene_ids.append(sid)
                used_dates.add(op_key.split("_")[0])

                # Check if any clear pixels exist in this granule's fill region before streaming 6 spectral bands
                clear_in_fill = fill_mask & (~np.isin(scl_arr, list(SCL_INVALID)))
                if not np.any(clear_in_fill):
                    continue

                for bi, bname in enumerate(SPECTRAL_BANDS):
                    try:
                        b_href = sign_href(assets[bname]["href"], sas_token)
                        b_arr = stream_asset(b_href, dst_transform, Resampling.bilinear)
                        dl_log_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": bname, "status": "SUCCESS", "error": ""})
                        valid_b = clear_in_fill & (b_arr > 0) & (b_arr < NODATA_U16)
                        op_bands[bi, valid_b] = b_arr[valid_b].astype(np.float32)
                    except Exception as e:
                        dl_log_rows.append({"cell_id": cid, "window": win, "overpass_group": op_key, "scene_id": sid, "asset": bname, "status": "FAIL", "error": str(e)})

            if np.any(op_has_data):
                ever_nodata &= (~op_has_data)
                ever_cloud_shadow |= (op_has_data & np.isin(op_scl, list(SCL_INVALID)))
                # Require all 6 bands valid for a pixel in this overpass
                all6 = np.all(np.isfinite(op_bands), axis=0)
                op_bands[:, ~all6] = np.nan
                if np.any(all6):
                    overpass_stacks.append(op_bands)

        # Composite with nanmedian across independent overpasses
        if overpass_stacks:
            stack = np.stack(overpass_stacks, axis=0)  # (N, 6, 1000, 1000)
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

        # Write atomically to data/task321_recovery/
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
            dst.write(valid_mask, 1)
            dst.write(valid_obs_count, 2)
            dst.descriptions = ("valid_mask_0_1", "valid_obs_count")
        qp_tmp.replace(qp_path)

        # Independently re-open written GeoTIFFs from disk for pixel-level QA
        with rasterio.open(sp_path) as ds_s, rasterio.open(qp_path) as ds_q:
            s_arr = ds_s.read()
            q_b1 = ds_q.read(1)
            q_b2 = ds_q.read(2)

        all_bands_valid = np.all(s_arr != NODATA_U16, axis=0)
        qa_consist_pct = round(float(np.mean(all_bands_valid == (q_b1 == 1)) * 100.0), 4)
        rec_valid_px = int(np.sum(all_bands_valid))
        rec_valid_pct = round(rec_valid_px / 1_000_000 * 100.0, 2)
        invalid_mask = ~all_bands_valid
        cs_pct = round(float(np.sum(invalid_mask & ever_cloud_shadow) / 1_000_000 * 100.0), 2)
        nd_pct = round(float(np.sum(invalid_mask & (~ever_cloud_shadow)) / 1_000_000 * 100.0), 2)

        nw = round(float(q_b1[:500, :500].mean() * 100.0), 2)
        ne = round(float(q_b1[:500, 500:].mean() * 100.0), 2)
        sw = round(float(q_b1[500:, :500].mean() * 100.0), 2)
        se = round(float(q_b1[500:, 500:].mean() * 100.0), 2)

        passed = rec_valid_pct >= 80.0
        orig_valid_pct = float(t318_qa_map[(cid, win)]["valid_pixel_pct"])
        improv_pp = round(rec_valid_pct - orig_valid_pct, 2)

        qa_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "window": win,
            "qa_status": "PASS" if passed else "PARTIAL_BELOW_80",
            "valid_pixels": rec_valid_px,
            "valid_pixel_pct": rec_valid_pct,
            "cloud_shadow_masked_pct": cs_pct,
            "nodata_pct": nd_pct,
            "quad_nw_pct": nw,
            "quad_ne_pct": ne,
            "quad_sw_pct": sw,
            "quad_se_pct": se,
            "qa_mask_consistency_pct": qa_consist_pct,
            "overpasses_contributing": len(overpass_stacks),
            "max_obs_per_pixel": int(q_b2.max()),
            "file_bytes": sp_path.stat().st_size + qp_path.stat().st_size,
        })
        comp_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "window": win,
            "orig_t318_valid_pct": orig_valid_pct,
            "recovered_t321_valid_pct": rec_valid_pct,
            "improvement_pp": improv_pp,
            "recovered_status": "PASS" if passed else "PARTIAL_BELOW_80",
            "dates_used": ";".join(sorted(used_dates)),
            "scenes_used_count": len(set(used_scene_ids)),
            "source_scene_ids": ";".join(sorted(set(used_scene_ids))),
        })
        final_cell_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "target_window": win,
            "recovered_valid_pct": rec_valid_pct,
            "windows_passed_total": 4 if passed else 3,
            "final_cell_status": "COMPLETE_VALIDATED" if passed else "PARTIAL",
        })
        print(f"[T321 {cid} {win}] orig={orig_valid_pct}% -> rec={rec_valid_pct}% ({improv_pp:+.2f} pp) | status={'PASS' if passed else 'PARTIAL_BELOW_80'} | ops={len(overpass_stacks)}")

    # Write CSVs
    write_csv(OUT_DIR / "TASK321_SCENE_DOWNLOAD_LOG.csv", dl_log_rows, list(dl_log_rows[0].keys()))
    write_csv(OUT_DIR / "TASK321_RECOVERY_PIXEL_QA.csv", qa_rows, list(qa_rows[0].keys()))
    write_csv(OUT_DIR / "TASK321_BEFORE_AFTER_COMPARISON.csv", comp_rows, list(comp_rows[0].keys()))
    write_csv(OUT_DIR / "TASK321_FINAL_CELL_STATUS.csv", final_cell_rows, list(final_cell_rows[0].keys()))

    # Storage audit
    rec_tif_bytes = sum(p.stat().st_size for p in REC_DATA.glob("*.tif"))
    rec_rep_bytes = sum(p.stat().st_size for p in OUT_DIR.glob("*"))
    tmp_bytes = sum(p.stat().st_size for p in REC_DATA.glob("*.tmp"))
    t321_total_b = rec_tif_bytes + rec_rep_bytes + tmp_bytes
    cum_total_b = T318_BASE_STORAGE_B + t321_total_b
    rem_headroom_b = HARD_CEILING_B - cum_total_b

    storage_md = f"""# TASK 321 — Actual Storage Audit

- **Hard Project Acquisition Ceiling:** `{HARD_CEILING_B:,}` bytes (`1,000.00 MB`)
- **Task 318 Recorded Storage (Preserved Intact):** `{T318_BASE_STORAGE_B:,}` bytes (`372.81 MB`)
- **Task 321 Recovery GeoTIFFs (`data/task321_recovery/`):** `{rec_tif_bytes:,}` bytes (`{rec_tif_bytes/1e6:.2f} MB`)
- **Task 321 Reports & Logs (`results/task321_targeted_recovery/`):** `{rec_rep_bytes:,}` bytes (`{rec_rep_bytes/1e6:.3f} MB`)
- **Temporary Files (`.tmp`) / Raw Tile Cache:** `{tmp_bytes}` bytes (`0` raw cache; streamed via WarpedVRT)
- **Task 321 Total Actual Storage Added:** **`{t321_total_b:,}` bytes (`{t321_total_b/1e6:.2f} MB`)**
- **Cumulative Project Acquisition Storage (Task 318 + Task 321):** **`{cum_total_b:,}` bytes (`{cum_total_b/1e6:.2f} MB`)**
- **Remaining Headroom:** **`{rem_headroom_b:,}` bytes (`{rem_headroom_b/1e6:.2f} MB`)**
- **Paused for Storage Ceiling:** `{storage_paused}`
"""
    (OUT_DIR / "TASK321_STORAGE_AUDIT.md").write_text(storage_md, encoding="utf-8")

    # Failures & Recovery
    still_failed = [r for r in qa_rows if r["qa_status"] != "PASS"]
    fail_md = "# TASK 321 — Failures and Recovery\n\n"
    if not still_failed:
        fail_md += "All `3 / 3` targeted recovery windows achieved `>= 80.0%` valid pixels on independent pixel-level QA. Zero remaining failed windows in the 12-cell pilot batch.\n"
    else:
        for r in still_failed:
            fail_md += f"- `{r['cell_id']} ({r['gpkg_cell_id']}) {r['window']}`: remained `{r['qa_status']}` (`{r['valid_pixel_pct']}%` valid pixels, cloud/shadow=`{r['cloud_shadow_masked_pct']}%`, nodata=`{r['nodata_pct']}%`). Cell remains `PARTIAL`.\n"
    (OUT_DIR / "TASK321_FAILURES_AND_RECOVERY.md").write_text(fail_md, encoding="utf-8")

    # Execution report
    promoted = sum(1 for r in final_cell_rows if r["final_cell_status"] == "COMPLETE_VALIDATED")
    new_complete = 113 + promoted
    new_partial = 47 - promoted
    elapsed = time.perf_counter() - t0
    dl_ok = sum(1 for r in dl_log_rows if r["status"] == "SUCCESS")
    dl_fail = sum(1 for r in dl_log_rows if r["status"] == "FAIL")

    exec_md = f"""# TASK 321 — Targeted Sentinel-2 Recovery Execution Report

- **Timestamp (UTC):** `{ts}` | **Actual Runtime:** `{elapsed:.2f}s` | **Exit Code:** `0`
- **Versioned Recovery Directory:** `V2.0_STATEWIDE_RESEARCH/data/task321_recovery/` (Task 318 original rasters strictly preserved)
- **Asset Stream Reads:** `{dl_ok}` succeeded, `{dl_fail}` failed
- **Recovery Outcomes:** **`{promoted} / 3` windows promoted to `PASS` (`>= 80%`)**, **`{3 - promoted} / 3` remained `PARTIAL`**
- **Updated 12-Cell Batch Status:** **`{9 + promoted} / 12` `COMPLETE_VALIDATED`**, **`{3 - promoted} / 12` `PARTIAL`**, `0` `FAILED`
- **Updated Statewide Optical Coverage:** **`{new_complete} / 1,872` (`{new_complete/1872*100:.2f}%`)** `COMPLETE_VALIDATED`, `{new_partial}` `PARTIAL`, `1,712` `NOT_ACQUIRED` (SAR auxiliary separate: `5` cells).
- **Cumulative Storage:** `{cum_total_b:,}` bytes (`{cum_total_b/1e6:.2f} MB`) | **Remaining Headroom:** `{rem_headroom_b:,}` bytes (`{rem_headroom_b/1e6:.2f} MB`)
"""
    (OUT_DIR / "TASK321_RECOVERY_EXECUTION_REPORT.md").write_text(exec_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task321_targeted_recovery.py\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Asset reads: ok={dl_ok}, fail={dl_fail}\n"
        f"Promoted cells: {promoted}/3 | Updated statewide complete: {new_complete}/1872 ({new_complete/1872*100:.2f}%)\n"
        f"Task 321 storage: {t321_total_b:,} B | Cumulative: {cum_total_b:,} B\n"
    )
    (OUT_DIR / "TASK321_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 321 COMPLETE] Elapsed={elapsed:.2f}s | Promoted={promoted}/3 | Statewide={new_complete}/1872 ({new_complete/1872*100:.2f}%) | CumStorage={cum_total_b:,} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
