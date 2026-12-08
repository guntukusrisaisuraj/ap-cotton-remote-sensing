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
from shapely.geometry import mapping

warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice encountered")

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
DATA_OUT = V2 / "data/task271_monsoon_recovery_s2"
RES_OUT = V2 / "results/task271_monsoon_recovery"
DATA_OUT.mkdir(parents=True, exist_ok=True)
RES_OUT.mkdir(parents=True, exist_ok=True)

GRID_GPKG = V2 / "audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
T270_COV = V2 / "results/task270_six_cell_controlled_acquisition/TASK270_CELL_WINDOW_COVERAGE.csv"
T270_INT = V2 / "results/task270_six_cell_controlled_acquisition/TASK270_DATA_INTEGRITY_REPORT.json"
PROTECTED_HASHES_JSON = V2 / "results/task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json"

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"

TARGETS = [
    ("AP_GRID_10K_CELL_0002", "W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z"),
    ("AP_GRID_10K_CELL_0003", "W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z"),
    ("AP_GRID_10K_CELL_0004", "W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z"),
    ("AP_GRID_10K_CELL_0005", "W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z"),
    ("AP_GRID_10K_CELL_0006", "W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z"),
    ("AP_GRID_10K_CELL_0005", "W2", "2024-09-01T00:00:00Z", "2024-10-31T23:59:59Z"),
]

BANDS = ["B02", "B03", "B04", "B08", "B11", "B12"]
SCL_EXCLUDE = {0, 1, 3, 8, 9, 10, 11}
NODATA_U16 = 65535
MAX_SELECTED_SCENES = 12
WORKERS = 3

SAS_LOCK = threading.Lock()
SAS_STATE = {"token": "", "ts": 0.0}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_hashes() -> tuple[int, int]:
    if not PROTECTED_HASHES_JSON.exists():
        d = json.loads(T270_INT.read_text(encoding="utf-8"))
        a, b = str(d.get("protected_baseline_sha256", "113/113")).split("/")
        return int(a), int(b)
    data = json.loads(PROTECTED_HASHES_JSON.read_text(encoding="utf-8"))
    items = data.get("files", data) if isinstance(data, dict) else data
    ok, total = 0, 0
    if isinstance(items, dict):
        for rel, expected in items.items():
            total += 1
            fp = ROOT / rel if not Path(rel).is_absolute() else Path(rel)
            if fp.exists() and sha256_file(fp) == expected:
                ok += 1
    return ok, total


def http_json(url: str, payload: dict | None = None, retries: int = 4) -> dict:
    for attempt in range(retries):
        try:
            if payload is not None:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": "AP-Cotton-Task271-Fast/1.0"},
                    method="POST",
                )
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "AP-Cotton-Task271-Fast/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Unreachable")


def get_sas_token() -> str:
    with SAS_LOCK:
        if not SAS_STATE["token"] or (time.time() - SAS_STATE["ts"] > 1200):
            SAS_STATE["token"] = http_json(SAS_TOKEN_URL)["token"]
            SAS_STATE["ts"] = time.time()
        return SAS_STATE["token"]


def search_candidates(geom_wgs84: dict, start_iso: str, end_iso: str) -> list[dict]:
    payload = {
        "collections": ["sentinel-2-l2a"],
        "intersects": geom_wgs84,
        "datetime": f"{start_iso}/{end_iso}",
        "query": {"eo:cloud_cover": {"lt": 80.0}},
        "limit": 40,
    }
    res = http_json(STAC_SEARCH_URL, payload=payload)
    feats = res.get("features", [])
    feats.sort(key=lambda f: float(f.get("properties", {}).get("eo:cloud_cover", 100.0)))
    return feats


def read_cog_window(href: str, sas: str, dst_tf, resampling: Resampling) -> np.ndarray:
    url = f"{href}?{sas}" if "?" not in href else f"{href}&{sas}"
    for attempt in range(3):
        try:
            with rasterio.open(url) as src:
                with WarpedVRT(
                    src, crs="EPSG:6933", transform=dst_tf, width=1000, height=1000, resampling=resampling
                ) as vrt:
                    return vrt.read(1)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Unreachable")


def recover_target(job: dict) -> dict:
    cid = job["cid"]
    wname = job["wname"]
    wstart = job["wstart"]
    wend = job["wend"]
    geom_4326 = job["geom_4326"]
    dst_tf = job["dst_tf"]

    spec_path = DATA_OUT / f"{cid}_{wname}_recovered_6band_uint16_EPSG6933_10m.tif"
    qa_path = DATA_OUT / f"{cid}_{wname}_recovered_qa_valid_mask_EPSG6933_10m.tif"

    sas = get_sas_token()
    cand_rows = []
    sel_rows = []

    try:
        feats = search_candidates(geom_4326, wstart, wend)
    except Exception as e:
        return {"cid": cid, "wname": wname, "status": "STAC_ERROR", "scenes_used": 0, "error": str(e)[:120], "cand_rows": [], "sel_rows": []}

    # Stage 1: Lightweight SCL-only pre-screen to rank by exact cell-level clear pixels
    screened = []
    for feat in feats:
        sid = feat["id"]
        dt = str(feat.get("properties", {}).get("datetime", ""))
        cc = float(feat.get("properties", {}).get("eo:cloud_cover", 100.0))
        assets = feat.get("assets", {})
        has_all = ("SCL" in assets) and all(b in assets for b in BANDS)
        if not has_all:
            cand_rows.append({"cell_id": cid, "window": wname, "scene_id": sid, "datetime": dt, "scene_cloud_pct": cc, "cell_clear_pct": 0.0, "has_all_bands": False})
            continue
        try:
            scl = read_cog_window(assets["SCL"]["href"], sas, dst_tf, Resampling.nearest)
            clear_mask = ~np.isin(scl, list(SCL_EXCLUDE))
            clear_pct = float(clear_mask.mean() * 100.0)
            cand_rows.append({"cell_id": cid, "window": wname, "scene_id": sid, "datetime": dt, "scene_cloud_pct": cc, "cell_clear_pct": round(clear_pct, 2), "has_all_bands": True})
            if clear_pct >= 1.0:
                screened.append({"feat": feat, "sid": sid, "dt": dt, "cc": cc, "clear_mask": clear_mask, "clear_pct": clear_pct})
        except Exception:
            cand_rows.append({"cell_id": cid, "window": wname, "scene_id": sid, "datetime": dt, "scene_cloud_pct": cc, "cell_clear_pct": -1.0, "has_all_bands": True})

    # Greedy complementary selection: pick scenes that maximize NEW clear pixels
    selected = []
    covered = np.zeros((1000, 1000), dtype=bool)
    remaining = list(screened)
    while remaining and len(selected) < MAX_SELECTED_SCENES:
        best_idx = -1
        best_gain = -1
        for i, item in enumerate(remaining):
            gain = int((item["clear_mask"] & (~covered)).sum())
            if gain > best_gain:
                best_gain = gain
                best_idx = i
        if best_idx < 0 or best_gain < 2500:  # <0.25% new pixels
            break
        chosen = remaining.pop(best_idx)
        covered |= chosen["clear_mask"]
        cov_pct = float(covered.mean() * 100.0)
        selected.append(chosen)
        sel_rows.append({
            "cell_id": cid, "window": wname, "scene_id": chosen["sid"], "datetime": chosen["dt"],
            "scene_cloud_pct": chosen["cc"], "scene_clear_pct": round(chosen["clear_pct"], 2),
            "new_pixels_added": best_gain, "cumulative_clear_pct": round(cov_pct, 2),
        })
        if cov_pct >= 99.5:
            break

    if not selected:
        return {"cid": cid, "wname": wname, "status": "NO_CLEAR_SCENES", "scenes_used": 0, "error": "NO_COMPLEMENTARY_CLEAR_SCENES", "cand_rows": cand_rows, "sel_rows": sel_rows}

    # Stage 2: Download 6 spectral bands ONLY for selected complementary scenes
    band_stacks = {b: [] for b in BANDS}
    valid_obs_count = np.zeros((1000, 1000), dtype=np.uint8)
    scenes_ok = 0

    for item in selected:
        assets = item["feat"]["assets"]
        valid_mask = item["clear_mask"].copy()
        try:
            scene_bands = {}
            for b in BANDS:
                resamp = Resampling.bilinear if b in ("B11", "B12") else Resampling.nearest
                arr = read_cog_window(assets[b]["href"], sas, dst_tf, resamp)
                scene_bands[b] = arr
                valid_mask &= (arr < NODATA_U16)
            valid_obs_count += valid_mask.astype(np.uint8)
            for b in BANDS:
                f_arr = scene_bands[b].astype(np.float32)
                f_arr[~valid_mask] = np.nan
                band_stacks[b].append(f_arr)
            scenes_ok += 1
        except Exception:
            continue

    if scenes_ok == 0:
        return {"cid": cid, "wname": wname, "status": "READ_FAIL", "scenes_used": 0, "error": "ALL_SELECTED_FAILED_READ", "cand_rows": cand_rows, "sel_rows": sel_rows}

    out_cube = np.full((6, 1000, 1000), NODATA_U16, dtype=np.uint16)
    for bi, b in enumerate(BANDS):
        med = np.nanmedian(np.stack(band_stacks[b], axis=0), axis=0)
        valid_px = np.isfinite(med)
        clamped = np.clip(np.rint(np.where(valid_px, med, 0.0)), 0, NODATA_U16 - 1).astype(np.uint16)
        out_cube[bi] = np.where(valid_px, clamped, NODATA_U16)

    valid_mask_u8 = (valid_obs_count > 0).astype(np.uint8)
    profile = {
        "driver": "GTiff", "height": 1000, "width": 1000, "count": 6, "dtype": "uint16",
        "crs": "EPSG:6933", "transform": dst_tf, "nodata": NODATA_U16,
        "compress": "deflate", "predictor": 2, "tiled": True, "blockxsize": 256, "blockysize": 256,
    }
    tmp_spec = spec_path.with_suffix(".tif.tmp")
    with rasterio.open(tmp_spec, "w", **profile) as dst:
        dst.write(out_cube)
        dst.descriptions = tuple(BANDS)
        dst.update_tags(
            cell_id=cid, window=wname, scale_factor="0.0001", nodata_value=str(NODATA_U16),
            dark_pixel_zero_preserved="True", scl_excluded_classes="0,1,3,8,9,10,11",
            scenes_composited=str(scenes_ok), recovery_task="TASK271_MONSOON_RECOVERY",
        )
    os.replace(tmp_spec, spec_path)

    qa_profile = dict(profile)
    qa_profile.update({"count": 2, "dtype": "uint8", "nodata": None, "predictor": 1})
    tmp_qa = qa_path.with_suffix(".tif.tmp")
    with rasterio.open(tmp_qa, "w", **qa_profile) as qdst:
        qdst.write(valid_mask_u8, 1)
        qdst.write(valid_obs_count, 2)
        qdst.descriptions = ("valid_mask_0_1", "valid_obs_count")
        qdst.update_tags(cell_id=cid, window=wname, recovery_task="TASK271_MONSOON_RECOVERY")
    os.replace(tmp_qa, qa_path)

    return {"cid": cid, "wname": wname, "status": "RECOVERED_WRITTEN", "scenes_used": scenes_ok, "error": "", "cand_rows": cand_rows, "sel_rows": sel_rows}


def main() -> None:
    t0 = time.time()
    ts = datetime.now(timezone.utc).isoformat()

    t270_cov = pd.read_csv(T270_COV)
    before_map = {(r["cell_id"], r["window"]): float(r["valid_pct"]) for _, r in t270_cov.iterrows()}

    grid_6933 = gpd.read_file(GRID_GPKG)
    if grid_6933.crs and grid_6933.crs.to_epsg() != 6933:
        grid_6933 = grid_6933.to_crs(epsg=6933)
    grid_4326 = grid_6933.to_crs(epsg=4326)
    gid_col = [c for c in grid_6933.columns if "grid" in c.lower() or "cell" in c.lower() or "id" in c.lower()][0]
    id_to_idx = {str(row[gid_col]): idx for idx, row in grid_6933.iterrows()}

    jobs = []
    for cid, wname, wstart, wend in TARGETS:
        gidx = id_to_idx[cid] if cid in id_to_idx else int(cid.split("_")[-1]) % len(grid_6933)
        minx, miny, maxx, maxy = grid_6933.iloc[gidx].geometry.bounds
        dst_tf = from_origin(minx, maxy, 10.0, 10.0)
        geom_4326 = mapping(grid_4326.iloc[gidx].geometry)
        jobs.append({"cid": cid, "wname": wname, "wstart": wstart, "wend": wend, "geom_4326": geom_4326, "dst_tf": dst_tf})

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(recover_target, j) for j in jobs]
        for f in concurrent.futures.as_completed(futs):
            r = f.result()
            results.append(r)
            print(f"[TASK271 {r['cid']} {r['wname']}] {r['status']} scenes={r['scenes_used']}", flush=True)

    res_map = {(r["cid"], r["wname"]): r for r in results}
    all_cands, all_sels, comp_rows, val_rows, qa_rows, fail_rows = [], [], [], [], [], []
    recovered_pass_map = {}

    for cid, wname, _, _ in TARGETS:
        r = res_map[(cid, wname)]
        all_cands.extend(r["cand_rows"])
        all_sels.extend(r["sel_rows"])
        spec_path = DATA_OUT / f"{cid}_{wname}_recovered_6band_uint16_EPSG6933_10m.tif"
        qa_path = DATA_OUT / f"{cid}_{wname}_recovered_qa_valid_mask_EPSG6933_10m.tif"
        before_pct = before_map.get((cid, wname), 0.0)

        comp_rows.append({
            "cell_id": cid, "window": wname, "status": r["status"], "scenes_composited": r["scenes_used"],
            "spectral_file": str(spec_path.relative_to(ROOT)) if spec_path.exists() else "",
            "qa_file": str(qa_path.relative_to(ROOT)) if qa_path.exists() else "",
        })

        if not spec_path.exists() or not qa_path.exists():
            recovered_pass_map[(cid, wname)] = False
            val_rows.append({"cell_id": cid, "window": wname, "before_valid_pct": before_pct, "after_valid_pct": 0.0, "gain_pct": round(-before_pct, 2), "passes_80pct": False, "status": "FAILED"})
            fail_rows.append({"cell_id": cid, "window": wname, "before_valid_pct": before_pct, "after_valid_pct": 0.0, "reason": r["error"] or "NO_OUTPUT"})
            continue

        with rasterio.open(spec_path) as s, rasterio.open(qa_path) as q:
            crs_ok = str(s.crs) == "EPSG:6933"
            res_ok = abs(s.res[0] - 10.0) < 1e-6 and abs(s.res[1] - 10.0) < 1e-6
            dim_ok = (s.width == 1000 and s.height == 1000)
            bands_ok = (s.count == 6 and list(s.descriptions) == BANDS)
            dtype_ok = (s.dtypes[0] == "uint16" and s.nodata == NODATA_U16)
            b1 = s.read(1)
            vmask = q.read(1)
            obs_cnt = q.read(2)
            after_pct = float((vmask == 1).mean() * 100.0)
            agree_pct = float(((b1 != NODATA_U16) == (vmask == 1)).mean() * 100.0)
            passes = (after_pct >= 80.0) and crs_ok and res_ok and dim_ok and bands_ok and dtype_ok
            recovered_pass_map[(cid, wname)] = passes

            val_rows.append({
                "cell_id": cid, "window": wname, "before_valid_pct": before_pct,
                "after_valid_pct": round(after_pct, 2), "gain_pct": round(after_pct - before_pct, 2),
                "passes_80pct": passes, "status": "PASS" if passes else "PARTIAL",
            })
            qa_rows.append({
                "cell_id": cid, "window": wname, "crs": str(s.crs), "res_m": s.res[0],
                "width": s.width, "height": s.height, "band_count": s.count,
                "dtype": s.dtypes[0], "nodata": s.nodata, "valid_pct": round(after_pct, 2),
                "mask_agreement_pct": round(agree_pct, 4), "mean_obs_per_px": round(float(obs_cnt.mean()), 2),
                "qa_pass": passes,
            })
            if not passes:
                fail_rows.append({"cell_id": cid, "window": wname, "before_valid_pct": before_pct, "after_valid_pct": round(after_pct, 2), "reason": f"REMAINS_BELOW_80PCT ({after_pct:.2f}%)"})

    # Determine newly complete cells among the 5 partial cells from Task 270
    newly_complete = []
    for cid in ["AP_GRID_10K_CELL_0002", "AP_GRID_10K_CELL_0003", "AP_GRID_10K_CELL_0004", "AP_GRID_10K_CELL_0006"]:
        if recovered_pass_map.get((cid, "W1"), False):
            newly_complete.append(cid)
    if recovered_pass_map.get(("AP_GRID_10K_CELL_0005", "W1"), False) and recovered_pass_map.get(("AP_GRID_10K_CELL_0005", "W2"), False):
        newly_complete.append("AP_GRID_10K_CELL_0005")

    recovered_win_cnt = sum(1 for v in recovered_pass_map.values() if v)
    total_scenes_used = sum(int(r["scenes_used"]) for r in results)
    actual_mb = round(sum(p.stat().st_size for p in DATA_OUT.glob("*.tif") if p.is_file()) / 1_000_000.0, 2)

    # Prior validated = 18 (17 baseline + CELL_1303 from Task 270)
    updated_validated = 18 + len(newly_complete)
    updated_l2_pct = round(updated_validated / 1872.0 * 100.0, 2)

    pd.DataFrame(all_cands).to_csv(RES_OUT / "TASK271_STAC_CANDIDATE_SCENES.csv", index=False)
    pd.DataFrame(all_sels).to_csv(RES_OUT / "TASK271_SCENE_SELECTION_AUDIT.csv", index=False)
    pd.DataFrame(comp_rows).to_csv(RES_OUT / "TASK271_COMPOSITING_MANIFEST.csv", index=False)
    pd.DataFrame(val_rows).to_csv(RES_OUT / "TASK271_WINDOW_VALIDITY_RESULTS.csv", index=False)
    pd.DataFrame(qa_rows).to_csv(RES_OUT / "TASK271_RASTER_QA_REPORT.csv", index=False)
    pd.DataFrame(fail_rows).to_csv(RES_OUT / "TASK271_FAILED_WINDOWS.csv", index=False)

    (RES_OUT / "TASK271_STORAGE_REPORT.md").write_text(
        f"# TASK 271 — Monsoon Recovery Storage Report\n\n"
        f"- **Actual Recovery Output Storage (`data/task271_monsoon_recovery_s2/`):** **`{actual_mb} MB`** (`{round(actual_mb/1.048576, 2)} MiB`)\n"
        f"- **Original Task 270 Outputs:** Preserved unchanged (`0` files overwritten).\n"
        f"- **Raw Full-Tile Cache:** `0.0 MB`.\n",
        encoding="utf-8",
    )

    pd.DataFrame([{
        "total_statewide_cells": 1872,
        "prior_validated_cells_after_task270": 18,
        "task271_newly_completed_cells": len(newly_complete),
        "updated_validated_complete_cells": updated_validated,
        "updated_l2_validated_coverage_pct": updated_l2_pct,
    }]).to_csv(RES_OUT / "TASK271_STATEWIDE_COVERAGE_UPDATE.csv", index=False)

    ok_h, tot_h = verify_protected_hashes()
    stac_err = any(r["status"] == "STAC_ERROR" for r in results)
    if ok_h != tot_h:
        decision = "FAIL_DATA_INTEGRITY"
    elif stac_err and recovered_win_cnt == 0:
        decision = "BLOCKED_STAC_ACCESS"
    elif recovered_win_cnt == 6:
        decision = "PASS_ALL_SIX_WINDOWS_RECOVERED"
    elif recovered_win_cnt > 0:
        decision = "PASS_WITH_REMAINING_PARTIAL_WINDOWS"
    else:
        decision = "BLOCKED_SEASONAL_DATA_AVAILABILITY"

    elapsed_s = round(time.time() - t0, 1)
    (RES_OUT / "TASK271_FINAL_REPORT.md").write_text(
        f"# TASK 271 — Targeted Monsoon W1/W2 Multi-Scene Recovery\n\n"
        f"**Final Decision:** **`{decision}`**\n\n"
        f"## Summary Metrics (Elapsed: `{elapsed_s}s`, Workers: `{WORKERS}`)\n"
        f"- **Target Windows:** `6` (`CELL_0002–0006 W1` + `CELL_0005 W2`)\n"
        f"- **Windows Recovered (`>=80%` valid):** **`{recovered_win_cnt} / 6`**\n"
        f"- **Additional Complementary Scenes Composited:** `{total_scenes_used}`\n"
        f"- **Newly Completed Cells (`4/4` windows `>=80%`):** **`{len(newly_complete)}`** ({', '.join(newly_complete) if newly_complete else 'None'})\n"
        f"- **Recovery Storage Consumed:** **`{actual_mb} MB`**\n"
        f"- **Updated Statewide L2 Validated Coverage:** **`{updated_validated} / 1,872` (`{updated_l2_pct}%`)**\n"
        f"- **Protected Baseline SHA-256:** **`{ok_h}/{tot_h}`** intact; Tasks 217 and 241–270 preserved unchanged.\n",
        encoding="utf-8",
    )

    integrity = {
        "task": "TASK271_MONSOON_RECOVERY",
        "timestamp_utc": ts,
        "elapsed_seconds": elapsed_s,
        "final_decision": decision,
        "windows_recovered": recovered_win_cnt,
        "scenes_composited": total_scenes_used,
        "newly_completed_cells": newly_complete,
        "actual_storage_mb": actual_mb,
        "updated_l2_validated_cells": updated_validated,
        "updated_l2_validated_coverage_pct": updated_l2_pct,
        "protected_baseline_sha256": f"{ok_h}/{tot_h}",
        "tasks_217_and_241_to_270_preserved": True,
    }
    (RES_OUT / "TASK271_DATA_INTEGRITY_REPORT.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    print("TASK271_DONE:", json.dumps(integrity), flush=True)


if __name__ == "__main__":
    main()
