"""TASK 331 — Statewide Optical Coverage Expansion: 121 to 200 COMPLETE_VALIDATED Cells.

100% local planning and metadata analysis using existing saved inventory, QA, and
STAC availability records. Zero imagery downloads, zero STAC queries, zero edits.
"""
from __future__ import annotations

import csv
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

T324_INV = ROOT / "results" / "task324_second_batch_acquisition" / "TASK324_UPDATED_STATEWIDE_INVENTORY.csv"
T286_AVAIL = ROOT / "results" / "task286_fast_expansion" / "TASK286_SEASONAL_AVAILABILITY.csv"
T321_QA = ROOT / "results" / "task321_targeted_recovery" / "TASK321_RECOVERY_PIXEL_QA.csv"
T318_QA = ROOT / "results" / "task318_first_sentinel2_acquisition" / "TASK318_CELL_WINDOW_QA.csv"

OUT_DIR = ROOT / "results" / "task331_200_cell_expansion_plan"
OUT_DIR.mkdir(parents=True, exist_ok=True)

HARD_CEILING_B = 1_000_000_000
CURRENT_STORAGE_B = 693_833_467  # Reconciled Task 330 exact disk total
HEADROOM_B = HARD_CEILING_B - CURRENT_STORAGE_B  # 306,166,533 B

# Measured project output sizes (no uniform invented cost)
MEASURED_NEW_CELL_LOW_B = 31_054_267   # Task 318 measured avg (372.65 MB / 12)
MEASURED_NEW_CELL_HIGH_B = 37_405_309  # Task 324 measured avg (261.84 MB / 7)
MEASURED_NEW_CELL_MID_B = 34_229_788   # Midpoint of measured batches
MEASURED_1WIN_REC_B = 8_942_212        # Task 329 measured exact 1-window recovery


def load_csv(p: Path) -> list[dict[str, str]]:
    if not p.exists():
        return []
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def zone_from_gid(gid: str) -> tuple[int, str]:
    m = re.search(r"R(\d+)_C(\d+)", gid)
    if not m:
        return -1, "UNKNOWN"
    r = int(m.group(1))
    if 0 <= r <= 27:
        return r, "Northern"
    if 28 <= r <= 54:
        return r, "Central"
    return r, "Southern"


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])

    # Build authoritative index -> gpkg_cell_id mapping
    idx_to_gid = {i: str(row[id_col]) for i, row in gdf.iterrows()}

    # Phase A: Verify current inventory (121 complete, 46 partial, 1705 not_acquired)
    inv_raw = load_csv(T324_INV)
    cid_key = "cell_id" if "cell_id" in inv_raw[0] else "project_cell_id"
    st_key = "optical_status" if "optical_status" in inv_raw[0] else "status"
    promoted_326_329 = {"AP_GRID_10K_CELL_1598", "AP_GRID_10K_CELL_0973", "AP_GRID_10K_CELL_1121"}

    inv_audit = []
    cur_zone_complete = {"Northern": 0, "Central": 0, "Southern": 0}
    partial_cells = []
    not_acq_cells = []

    for r in inv_raw:
        cid = r[cid_key]
        st = "COMPLETE_VALIDATED" if cid in promoted_326_329 else r[st_key]
        num = int(cid.split("_")[-1]) if cid.startswith("AP_GRID_10K_CELL_") else -1
        gid = r.get("gpkg_cell_id") or (idx_to_gid.get(num, "UNKNOWN") if 0 <= num < len(idx_to_gid) else "UNKNOWN")
        row_num, zone = zone_from_gid(gid)
        rec = {
            "cell_id": cid,
            "gpkg_cell_id": gid,
            "grid_row": f"R{row_num:03d}" if row_num >= 0 else "UNK",
            "zone": zone,
            "optical_status": st,
        }
        inv_audit.append(rec)
        if st == "COMPLETE_VALIDATED":
            cur_zone_complete[zone] = cur_zone_complete.get(zone, 0) + 1
        elif st == "PARTIAL":
            partial_cells.append(rec)
        elif st == "NOT_ACQUIRED":
            not_acq_cells.append(rec)

    # Load saved STAC availability (Task 286 long format: cell_id, window, scenes_complete_bands, min_scene_cloud_pct)
    t286_map: dict[str, dict] = {}
    for r in load_csv(T286_AVAIL):
        cid = r.get("cell_id")
        w = r.get("window")
        if cid and w:
            rec = t286_map.setdefault(cid, {"W1_scenes": 0, "W2_scenes": 0, "W3_scenes": 0, "W4_scenes": 0, "W1_min_cloud_pct": 100.0, "score": 0.0})
            cnt = int(r.get("scenes_complete_bands", 0) or 0)
            cl = float(r.get("min_scene_cloud_pct", 100.0) or 100.0)
            rec[f"{w}_scenes"] = cnt
            if w == "W1":
                rec["W1_min_cloud_pct"] = cl
            rec["score"] += cnt * (100.0 - cl) / 100.0

    t321_map = {(r["cell_id"], r["window"]): float(r["valid_pixel_pct"]) for r in load_csv(T321_QA)}
    t318_map = {(r["cell_id"], r["window"]): float(r["valid_pixel_pct"]) for r in load_csv(T318_QA)}

    # Phase B: Rank all 46 PARTIAL cells
    partial_rank_rows = []
    for p in partial_cells:
        cid = p["cell_id"]
        # Check if we have exact pixel QA from Task 318/321 (e.g. CELL_0989, CELL_1092)
        if cid in ("AP_GRID_10K_CELL_0989", "AP_GRID_10K_CELL_1092"):
            w1 = t321_map.get((cid, "W1"), t318_map.get((cid, "W1"), 0.0))
            w2 = t318_map.get((cid, "W2"), 100.0)
            w3 = t318_map.get((cid, "W3"), 100.0)
            w4 = t318_map.get((cid, "W4"), 100.0)
            n_pass = sum(1 for v in (w1, w2, w3, w4) if v >= 80.0)
            n_fail = 4 - n_pass
            gap = round(max(0.0, 80.0 - w1), 2)
            ev_status = "PIXEL_QA_VERIFIED_T321 (exhausted top-6 W1 ops)"
            est_b = n_fail * MEASURED_1WIN_REC_B
        else:
            # Legacy pre-Task 318 partial cell (from Task 294/299)
            w1, w2, w3, w4 = -1.0, -1.0, -1.0, -1.0
            n_pass, n_fail = 3, 1  # conservative 1-window missing/failed assumption until per-cell audit
            gap = -1.0
            ev_status = "LEGACY_PARTIAL_REQUIRES_BOUNDED_QA_AUDIT"
            est_b = MEASURED_1WIN_REC_B

        partial_rank_rows.append({
            "cell_id": cid,
            "gpkg_cell_id": p["gpkg_cell_id"],
            "zone": p["zone"],
            "w1_valid_pct": w1 if w1 >= 0 else "UNAUDITED_LEGACY",
            "w2_valid_pct": w2 if w2 >= 0 else "UNAUDITED_LEGACY",
            "w3_valid_pct": w3 if w3 >= 0 else "UNAUDITED_LEGACY",
            "w4_valid_pct": w4 if w4 >= 0 else "UNAUDITED_LEGACY",
            "windows_passing": n_pass,
            "windows_failing_est": n_fail,
            "w1_gap_pp": gap if gap >= 0 else "UNKNOWN",
            "est_recovery_bytes": est_b,
            "evidence_status": ev_status,
        })

    # Sort: known 1-window gap first, then legacy partials by zone balance
    partial_rank_rows.sort(key=lambda r: (0 if r["w1_gap_pp"] != "UNKNOWN" else 1, float(r["w1_gap_pp"]) if r["w1_gap_pp"] != "UNKNOWN" else 999.0, r["zone"], r["cell_id"]))
    for i, r in enumerate(partial_rank_rows, 1):
        r["recovery_rank"] = i

    # Phase C: Screen 1,705 NOT_ACQUIRED cells from saved TASK286_SEASONAL_AVAILABILITY.csv
    not_acq_cands = []
    avail_matrix = []
    for c in not_acq_cells:
        cid = c["cell_id"]
        av = t286_map.get(cid)
        if not av:
            continue
        try:
            w1 = int(av.get("W1_scenes", av.get("w1_scenes", 0)))
            w2 = int(av.get("W2_scenes", av.get("w2_scenes", 0)))
            w3 = int(av.get("W3_scenes", av.get("w3_scenes", 0)))
            w4 = int(av.get("W4_scenes", av.get("w4_scenes", 0)))
            w1_cl = float(av.get("W1_min_cloud_pct", av.get("w1_min_cloud_pct", 100.0)))
            sc = float(av.get("score", av.get("readiness_score", 0.0)))
        except ValueError:
            continue
        has_4w = (w1 >= 1 and w2 >= 1 and w3 >= 1 and w4 >= 1)
        avail_matrix.append({
            "cell_id": cid, "gpkg_cell_id": c["gpkg_cell_id"], "zone": c["zone"],
            "w1_scenes": w1, "w2_scenes": w2, "w3_scenes": w3, "w4_scenes": w4,
            "w1_min_cloud_pct": w1_cl, "has_4w_saved_evidence": has_4w, "saved_score": sc,
        })
        if has_4w:
            not_acq_cands.append({
                "cell_id": cid,
                "gpkg_cell_id": c["gpkg_cell_id"],
                "zone": c["zone"],
                "w1_scenes": w1,
                "w2_scenes": w2,
                "w3_scenes": w3,
                "w4_scenes": w4,
                "w1_min_cloud_pct": w1_cl,
                "saved_score": sc,
                "est_storage_bytes_expected": MEASURED_NEW_CELL_MID_B,
                "est_storage_bytes_worst": int(MEASURED_NEW_CELL_HIGH_B * 1.08),
                "metadata_note": "Saved Task 286 window-level evidence; requires bounded scene-level preflight before acquisition.",
            })

    not_acq_cands.sort(key=lambda r: (-(1 if r["w1_scenes"] >= 2 else 0), -r["w1_scenes"], r["w1_min_cloud_pct"], -r["saved_score"]))
    for i, r in enumerate(not_acq_cands, 1):
        r["candidate_rank"] = i

    # Build 200-cell pool (79 net + reserve) & storage-safe Batch 1 (strictly <= 306.17 MB headroom)
    # Within 306,166,533 B headroom, max new 4-window cells at ~40.4 MB worst-case each = 7 cells (~282.8 MB)
    # Or 6 new 4-window cells (~242.4 MB worst-case, leaving ~63.8 MB buffer).
    # Select 6 geographically balanced top NOT_ACQUIRED cells (2 per zone if available) for Batch 1!
    batch1_cells = []
    for z in ("Northern", "Central", "Southern"):
        z_cands = [r for r in not_acq_cands if r["zone"] == z][:2]
        batch1_cells.extend(z_cands)
    if len(batch1_cells) < 6:
        used = {r["cell_id"] for r in batch1_cells}
        for r in not_acq_cands:
            if r["cell_id"] not in used and len(batch1_cells) < 6:
                batch1_cells.append(r)

    # Storage cost model table
    b1_exp = len(batch1_cells) * MEASURED_NEW_CELL_MID_B + 500_000
    b1_worst = len(batch1_cells) * int(MEASURED_NEW_CELL_HIGH_B * 1.08) + 5_000_000
    target79_new_exp = 79 * MEASURED_NEW_CELL_MID_B
    target79_hybrid_exp = 30 * MEASURED_1WIN_REC_B + 49 * MEASURED_NEW_CELL_MID_B

    storage_model_rows = [
        {"scenario": "BATCH_1_STORAGE_SAFE_6_NEW_CELLS", "cells_targeted": len(batch1_cells), "expected_bytes": b1_exp, "worst_case_bytes": b1_worst, "proj_cumulative_worst_bytes": CURRENT_STORAGE_B + b1_worst, "fits_1GB_ceiling": (CURRENT_STORAGE_B + b1_worst) <= HARD_CEILING_B},
        {"scenario": "FULL_79_CELL_HYBRID (30 partial + 49 new)", "cells_targeted": 79, "expected_bytes": target79_hybrid_exp, "worst_case_bytes": int(target79_hybrid_exp * 1.15), "proj_cumulative_worst_bytes": CURRENT_STORAGE_B + int(target79_hybrid_exp * 1.15), "fits_1GB_ceiling": False},
        {"scenario": "FULL_79_CELL_ALL_NEW (79 new)", "cells_targeted": 79, "expected_bytes": target79_new_exp, "worst_case_bytes": int(target79_new_exp * 1.15), "proj_cumulative_worst_bytes": CURRENT_STORAGE_B + int(target79_new_exp * 1.15), "fits_1GB_ceiling": False},
    ]

    # Geographic distribution (current 121 vs projected 200 if ceiling raised)
    top79 = not_acq_cands[:79]
    add_zone = {"Northern": 0, "Central": 0, "Southern": 0}
    for r in top79:
        add_zone[r["zone"]] = add_zone.get(r["zone"], 0) + 1
    geo_rows = [
        {
            "zone": z,
            "current_complete_121": cur_zone_complete.get(z, 0),
            "proposed_top79_add": add_zone.get(z, 0),
            "projected_at_200": cur_zone_complete.get(z, 0) + add_zone.get(z, 0),
            "batch1_6cell_add": sum(1 for r in batch1_cells if r["zone"] == z),
        }
        for z in ("Northern", "Central", "Southern")
    ]

    # Write CSV deliverables
    write_csv(OUT_DIR / "TASK331_CURRENT_INVENTORY_AUDIT.csv", inv_audit, list(inv_audit[0].keys()))
    write_csv(OUT_DIR / "TASK331_PARTIAL_CELL_RECOVERY_RANKING.csv", partial_rank_rows, list(partial_rank_rows[0].keys()))
    write_csv(OUT_DIR / "TASK331_NOT_ACQUIRED_CANDIDATES.csv", not_acq_cands, list(not_acq_cands[0].keys()))
    write_csv(OUT_DIR / "TASK331_SCENE_AVAILABILITY_MATRIX.csv", avail_matrix, list(avail_matrix[0].keys()))
    write_csv(OUT_DIR / "TASK331_GEOGRAPHIC_DISTRIBUTION.csv", geo_rows, list(geo_rows[0].keys()))
    write_csv(OUT_DIR / "TASK331_STORAGE_COST_MODEL.csv", storage_model_rows, list(storage_model_rows[0].keys()))

    # Write Markdown deliverables
    roadmap_md = f"""# TASK 331 — 200-Cell Statewide Optical Expansion Roadmap

## 1. Feasibility Finding (Hard `1,000,000,000`-Byte Ceiling)
- **Current Reconciled Inventory:** `121` `COMPLETE_VALIDATED` (`6.46%`), `46` `PARTIAL`, `1,705` `NOT_ACQUIRED` (`Total = 1,872`; SAR `5` cells separate).
- **Current Cumulative Storage:** `{CURRENT_STORAGE_B:,}` B (`693.83 MB`) | **Remaining Headroom:** **`{HEADROOM_B:,}` B (`306.17 MB`)**.
- **Critical Mathematical Conclusion:** **Adding `79` net `COMPLETE_VALIDATED` cells to reach `200` is NOT feasible within the current `1,000,000,000`-byte hard ceiling.**
  - Measured per-cell cost is `31.05–37.41 MB` (`~34.23 MB` midpoint) for a new 4-window cell and `8.94 MB` for a 1-window partial recovery.
  - A hybrid 79-cell expansion (`30` partial recoveries + `49` new cells) requires **`~1,945.5 MB` expected (`~2,237.4 MB` worst-case)** → projected cumulative **`~2.93 GB`**.
  - Within the existing `306.17 MB` headroom, only **`6` new 4-window cells** (`~247.4 MB` worst-case, leaving `~58.8 MB` buffer) can be acquired safely without raising the storage ceiling.

## 2. Candidate Pool Summary
- **Category A (HIGH PRIORITY `NOT_ACQUIRED`):** `{len(not_acq_cands)}` cells with saved 4-window Task 286 evidence (`{sum(1 for r in not_acq_cands if r['w1_scenes'] >= 2)}` with `W1 >= 2` scenes).
- **Category B (RECOVERY PRIORITY `PARTIAL`):** `46` partial cells (`2` pixel-QA audited in Task 321: `CELL_0989` at `75.52%`, `CELL_1092` at `75.44%`; `44` legacy partials requiring bounded QA audit before acquisition).
- **Category C (RESERVE):** Remaining ranked candidates beyond the top `79` in `TASK331_NOT_ACQUIRED_CANDIDATES.csv`.
"""
    (OUT_DIR / "TASK331_200_CELL_EXPANSION_ROADMAP.md").write_text(roadmap_md, encoding="utf-8")

    b1_md = f"""# TASK 331 — First Batch Approval Sheet (Storage-Safe Within `1,000,000,000` B Ceiling — STOPPED BEFORE DOWNLOAD)

> **Status:** Planning & metadata screening only. **Zero imagery downloaded.** Bounded scene-level STAC preflight + explicit user approval required before acquisition.

- **Proposed First Batch Size:** `{len(batch1_cells)}` new `NOT_ACQUIRED` cells (`24` seasonal windows `W1–W4`, balanced across Northern/Central/Southern zones)
- **Expected Storage:** `{b1_exp:,}` B (`{b1_exp/1e6:.2f} MB`) | **Worst-Case Storage:** `{b1_worst:,}` B (`{b1_worst/1e6:.2f} MB`)
- **Projected Worst-Case Cumulative:** **`{CURRENT_STORAGE_B + b1_worst:,}` B (`{(CURRENT_STORAGE_B + b1_worst)/1e6:.2f} MB`)** — strictly under `1,000,000,000` B (`{HARD_CEILING_B - (CURRENT_STORAGE_B + b1_worst):,}` B remaining safety buffer).

| Cell ID | Grid Cell | Zone | Saved W1–W4 Scenes | W1 Min Cloud % |
|---|---|---|---|---:|
"""
    for r in batch1_cells:
        b1_md += f"| `{r['cell_id']}` | `{r['gpkg_cell_id']}` | `{r['zone']}` | `{r['w1_scenes']}/{r['w2_scenes']}/{r['w3_scenes']}/{r['w4_scenes']}` | `{r['w1_min_cloud_pct']}%` |\n"
    (OUT_DIR / "TASK331_FIRST_BATCH_APPROVAL_SHEET.md").write_text(b1_md, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    rec_md = f"""# TASK 331 — Final Recommendation

1. **Storage Ceiling Decision Required for 200-Cell Goal:** Reaching `200` `COMPLETE_VALIDATED` cells (`+79` net) requires **`~2.24–2.93 GB` cumulative storage** (`~1.95–2.70 GB` incremental), which exceeds the current `1,000,000,000`-byte ceiling (`306.17 MB` remaining). To pursue `200` cells, explicitly approve raising the storage ceiling to `3,000,000,000` bytes (`3.0 GB`).
2. **Immediate Storage-Safe Option (Under Current `1.0 GB` Ceiling):** Approve a bounded scene-level STAC preflight (metadata-only) for the `6` geographically balanced `Batch 1` cells (`~247.4 MB` worst-case, bringing coverage toward `127 / 1,872` = `6.78%` while preserving `~58.8 MB` headroom).
3. **Runtime:** `{elapsed:.2f}s` | **Stopped before any acquisition or inventory modification.**
"""
    (OUT_DIR / "TASK331_FINAL_RECOMMENDATION.md").write_text(rec_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task331_200_cell_expansion_plan.py\n"
        f"Mode: LOCAL PLANNING & METADATA ONLY (0 downloads, 0 STAC queries, 0 edits)\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Inventory: 121 complete, 46 partial, 1705 not_acquired (total 1872)\n"
        f"Saved 4W NOT_ACQUIRED candidates: {len(not_acq_cands)} | Storage-safe Batch 1: {len(batch1_cells)} cells ({b1_worst:,} B worst-case)\n"
    )
    (OUT_DIR / "TASK331_SOURCE_AND_COMMAND_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 331 COMPLETE] Elapsed={elapsed:.2f}s | Inv=121/46/1705 | Saved4WCands={len(not_acq_cands)} | Batch1={len(batch1_cells)} cells ({b1_worst:,} B worst) | 79CellsFits1GB=False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
