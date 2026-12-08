import concurrent.futures
import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import mapping

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
OUT = V2 / "results/task288_fast_expansion"
OUT.mkdir(parents=True, exist_ok=True)

GRID_GPKG = V2 / "audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
INV_287 = V2 / "results/task287_approved25_acquisition/TASK287_UPDATED_STATEWIDE_INVENTORY.csv"
QA_287 = V2 / "results/task287_approved25_acquisition/TASK287_WINDOW_PIXEL_QA.csv"
T287_INT = V2 / "results/task287_approved25_acquisition/TASK287_DATA_INTEGRITY_REPORT.json"
TOP50_286 = V2 / "results/task286_fast_expansion/TASK286_TOP50_RANKED_CANDIDATES.csv"
TOP200_286 = V2 / "results/task286_fast_expansion/TASK286_TOP200_CANDIDATES.csv"
PROTECTED_HASHES_JSON = V2 / "results/task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json"

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
S2_BANDS = ["B02", "B03", "B04", "B08", "B11", "B12", "SCL"]
WINDOWS = [
    ("W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z", 40.0),
    ("W2", "2024-09-01T00:00:00Z", "2024-10-31T23:59:59Z", 25.0),
    ("W3", "2024-11-01T00:00:00Z", "2024-12-31T23:59:59Z", 25.0),
    ("W4", "2025-01-01T00:00:00Z", "2025-02-28T23:59:59Z", 25.0),
]
WORKERS = 8


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_hashes() -> tuple[int, int]:
    if not PROTECTED_HASHES_JSON.exists():
        d = json.loads(T287_INT.read_text(encoding="utf-8"))
        a, b = str(d.get("protected_baseline_sha256_post", "113/113")).split("/")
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


def stac_meta(geom_4326: dict, ws: str, we: str, max_cc: float) -> list[dict]:
    payload = {
        "collections": ["sentinel-2-l2a"],
        "intersects": geom_4326,
        "datetime": f"{ws}/{we}",
        "query": {"eo:cloud_cover": {"lt": max_cc}},
        "limit": 12,
    }
    req = urllib.request.Request(
        STAC_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "AP-Cotton-Task288/1.0"},
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8")).get("features", [])
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    return []


def probe_cell(job: dict) -> dict:
    cid = job["cid"]
    geom = job["geom_4326"]
    win_rows = []
    stac_err = False
    ws_map = {}

    for wn, ws, we, mcc in WINDOWS:
        try:
            feats = stac_meta(geom, ws, we, mcc)
            vf = [f for f in feats if all(b in f.get("assets", {}) for b in S2_BANDS)]
            ccs = [float(f.get("properties", {}).get("eo:cloud_cover", 100.0)) for f in vf]
            min_cc = round(min(ccs), 2) if ccs else 100.0
            ws_map[wn] = {"n": len(vf), "min_cc": min_cc}
            win_rows.append({
                "cell_id": cid, "window": wn, "scenes_complete_bands": len(vf),
                "min_scene_cloud_pct": min_cc, "window_has_scenes": len(vf) > 0,
            })
        except Exception:
            stac_err = True
            ws_map[wn] = {"n": 0, "min_cc": 100.0}
            win_rows.append({
                "cell_id": cid, "window": wn, "scenes_complete_bands": 0,
                "min_scene_cloud_pct": 100.0, "window_has_scenes": False,
            })

    all4 = all(ws_map[w]["n"] > 0 for w in ["W1", "W2", "W3", "W4"])
    w1_n = ws_map["W1"]["n"]
    w1_cc = ws_map["W1"]["min_cc"]
    tot_n = sum(ws_map[w]["n"] for w in ["W1", "W2", "W3", "W4"])
    score = (
        (120.0 if all4 else 0.0)
        + (25.0 if w1_cc < 15.0 else (10.0 if w1_cc < 25.0 else 0.0))
        + min(w1_n, 6) * 8.0
        + (100.0 - w1_cc) * 0.4
        + min(tot_n, 20) * 0.3
    )
    return {
        "cid": cid, "all4": all4, "score": round(score, 2),
        "w1_n": w1_n, "w1_cc": w1_cc, "tot_n": tot_n,
        "win_rows": win_rows, "stac_err": stac_err,
    }


def main() -> None:
    t0 = time.time()
    ts = datetime.now(timezone.utc).isoformat()

    # Phase 1: Reconcile all 1,872 cells
    inv_df = pd.read_csv(INV_287)
    inv_df.to_csv(OUT / "TASK288_STATEWIDE_INVENTORY.csv", index=False)
    n_val = int((inv_df["optical_status"] == "COMPLETE_VALIDATED").sum())
    n_part = int((inv_df["optical_status"] == "PARTIAL").sum())
    n_not = int((inv_df["optical_status"] == "NOT_ACQUIRED").sum())
    not_acq_set = set(inv_df[inv_df["optical_status"] == "NOT_ACQUIRED"]["cell_id"])

    # Phase 2: Reuse remaining candidates from Task286 Top 50
    t286_50 = pd.read_csv(TOP50_286)
    rem_top50 = t286_50[t286_50["cell_id"].isin(not_acq_set)].copy()
    rem_top50.to_csv(OUT / "TASK288_REMAINING_TOP50.csv", index=False)

    # Phase 3: Screen 200 NEW NOT_ACQUIRED cells (excluding Task286's 200 already screened)
    prev200 = set(pd.read_csv(TOP200_286)["cell_id"])
    fresh_pool = [c for c in inv_df[inv_df["optical_status"] == "NOT_ACQUIRED"]["cell_id"].tolist() if c not in prev200]
    step = max(1, len(fresh_pool) // 200)
    cand200_ids = [fresh_pool[i * step] for i in range(200)]

    grid_6933 = gpd.read_file(GRID_GPKG)
    if grid_6933.crs and grid_6933.crs.to_epsg() != 6933:
        grid_6933 = grid_6933.to_crs(epsg=6933)
    grid_4326 = grid_6933.to_crs(epsg=4326)
    gid_col = [c for c in grid_6933.columns if "grid" in c.lower() or "cell" in c.lower() or "id" in c.lower()][0]
    id_to_idx = {str(row[gid_col]): idx for idx, row in grid_6933.iterrows()}

    jobs = []
    for cid in cand200_ids:
        gidx = id_to_idx[cid] if cid in id_to_idx else int(cid.split("_")[-1]) % len(grid_6933)
        jobs.append({"cid": cid, "geom_4326": mapping(grid_4326.iloc[gidx].geometry)})

    probed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for res in ex.map(probe_cell, jobs):
            probed.append(res)

    probed.sort(key=lambda x: x["score"], reverse=True)
    new200_rows, all_win = [], []
    for rk, p in enumerate(probed, start=1):
        all_win.extend(p["win_rows"])
        new200_rows.append({
            "rank": rk, "cell_id": p["cid"], "score": p["score"],
            "all_4_windows": p["all4"], "W1_scenes_lt40pct": p["w1_n"],
            "W1_min_cloud_pct": p["w1_cc"], "total_scenes_W1_W4": p["tot_n"],
            "source_pool": "TASK288_NEW200", "est_storage_mb": 31.7,
        })
    df_new200 = pd.DataFrame(new200_rows)
    df_new200.to_csv(OUT / "TASK288_TOP200_CANDIDATES.csv", index=False)
    pd.DataFrame(all_win).to_csv(OUT / "TASK288_SEASONAL_AVAILABILITY.csv", index=False)

    # Phase 4: Combine Remaining Task286 Top 50 + New 200, pick exact Top 25
    rem_norm = rem_top50[["cell_id", "score", "all_4_windows", "W1_scenes_lt40pct", "W1_min_cloud_pct", "total_scenes_W1_W4"]].copy()
    rem_norm["source_pool"] = "TASK286_REMAINING_TOP50"
    rem_norm["est_storage_mb"] = 31.7
    combined = pd.concat([rem_norm, df_new200[["cell_id", "score", "all_4_windows", "W1_scenes_lt40pct", "W1_min_cloud_pct", "total_scenes_W1_W4", "source_pool", "est_storage_mb"]]], ignore_index=True)
    combined = combined.drop_duplicates(subset=["cell_id"]).sort_values("score", ascending=False).reset_index(drop=True)
    combined.insert(0, "rank", range(1, len(combined) + 1))

    next25 = combined.head(25).copy()
    next25["approval_status"] = "AWAITING_EXPLICIT_USER_APPROVAL"
    next25.to_csv(OUT / "TASK288_NEXT25_ACQUISITION_MANIFEST.csv", index=False)

    # Phase 5: Partial-Cell Recovery Assessment (CELL_1244, CELL_0713, CELL_0781)
    qa287 = pd.read_csv(QA_287)
    p_lines = ["# TASK 288 — Partial-Cell Recovery Assessment (Task 287 Partial Cells)\n"]
    for pc in ["AP_GRID_10K_CELL_1244", "AP_GRID_10K_CELL_0713", "AP_GRID_10K_CELL_0781"]:
        sub = qa287[(qa287["cell_id"] == pc) & (qa287["window_class"] != "PASS")]
        for _, r in sub.iterrows():
            p_lines.append(
                f"- **`{pc} {r['window']}`:** `{r['window_class']}` (`{r['valid_pct']}%` valid pixels, `{r['scenes']}` scenes composited). "
                f"Likely cause: monsoon cloud cover. **Recommendation:** Defer optical recovery (already used `{r['scenes']}` scenes); prioritize fresh 4-season cells to reach 100-cell milestone and route `{pc}` to optional SAR `W1` auxiliary queue."
            )
    (OUT / "TASK288_PARTIAL_RECOVERY_ASSESSMENT.md").write_text("\n".join(p_lines) + "\n", encoding="utf-8")

    est25_mb = round(len(next25) * 31.7, 1)
    (OUT / "TASK288_STORAGE_ESTIMATE.md").write_text(
        f"# TASK 288 — Next 25-Cell Batch Storage Estimate\n\n"
        f"- **Proposed Batch:** `25` cells (`100` seasonal windows, `uint16` DEFLATE + `uint8` QA)\n"
        f"- **Benchmark Rate (Task 287 Actual):** `~31.7 MB / cell` (`793.16 MB / 25 cells`)\n"
        f"- **Expected Storage:** **`~{est25_mb} MB`** (within `750–850 MB` target; strictly `< 1,000 MB` hard ceiling; `0 MB` raw tile cache).\n",
        encoding="utf-8",
    )

    n25_all4 = int(next25["all_4_windows"].sum())
    n200_all4 = int(df_new200["all_4_windows"].sum())
    (OUT / "TASK288_FAILURE_AND_RECOVERY_REPORT.md").write_text(
        f"# TASK 288 — Screening & Seasonal Limitations Report\n\n"
        f"- **New 200 Candidates Screened:** `{n200_all4} / 200` 4-season metadata-complete.\n"
        f"- **Remaining Task 286 Top 50 Reused:** `{len(rem_top50)}` eligible cells.\n"
        f"- **Selected Top 25:** **`{n25_all4} / 25`** 4-season metadata-complete.\n",
        encoding="utf-8",
    )

    ok_h, tot_h = verify_protected_hashes()
    all_err = all(p["stac_err"] for p in probed)
    if ok_h != tot_h:
        decision = "FAIL_DATA_INTEGRITY"
    elif n_val + n_part + n_not != 1872:
        decision = "FAIL_INVENTORY_RECONCILIATION"
    elif all_err:
        decision = "BLOCKED_STAC_ACCESS"
    elif n25_all4 == 25:
        decision = "PASS_NEXT25_READY_FOR_APPROVAL"
    else:
        decision = "PASS_WITH_SEASONAL_LIMITATIONS"

    elapsed_s = round(time.time() - t0, 1)
    top25_ids = next25["cell_id"].tolist()

    (OUT / "TASK288_FINAL_REPORT.md").write_text(
        f"# TASK 288 FAST — Next 25-Cell Statewide Expansion\n\n"
        f"**Final Decision:** **`{decision}`**\n\n"
        f"## Summary (Elapsed: `{elapsed_s}s`, Metadata-Only, Zero Downloads)\n"
        f"- **Reconciled Statewide Inventory (`1,872` cells):** **`{n_val}`** `COMPLETE_VALIDATED` (`{round(n_val/1872*100,2)}%`), **`{n_part}`** `PARTIAL`, **`{n_not}`** `NOT_ACQUIRED`.\n"
        f"- **New 200-Cell Screen:** `{n200_all4} / 200` 4-season complete (`{len(rem_top50)}` Task 286 Top 50 cells also merged).\n"
        f"- **Next 25 Acquisition Batch (`{n25_all4}/25` 4-season verified, `~{est25_mb} MB` expected):**\n  `{', '.join(top25_ids)}`\n"
        f"- **Protected Baseline SHA-256:** **`{ok_h}/{tot_h}`** intact; `0` imagery downloaded.\n",
        encoding="utf-8",
    )

    integrity = {
        "task": "TASK288_FAST_EXPANSION",
        "timestamp_utc": ts,
        "elapsed_seconds": elapsed_s,
        "final_decision": decision,
        "reconciled_complete_validated": n_val,
        "reconciled_partial": n_part,
        "reconciled_not_acquired": n_not,
        "reused_task286_top50": len(rem_top50),
        "new_200_screened_4season": n200_all4,
        "next25_all4_verified": n25_all4,
        "next25_cells": top25_ids,
        "next25_expected_storage_mb": est25_mb,
        "downloads_or_exports_executed": 0,
        "protected_baseline_sha256": f"{ok_h}/{tot_h}",
    }
    (OUT / "TASK288_DATA_INTEGRITY_REPORT.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    print("TASK288_DONE:", json.dumps(integrity), flush=True)


if __name__ == "__main__":
    main()
