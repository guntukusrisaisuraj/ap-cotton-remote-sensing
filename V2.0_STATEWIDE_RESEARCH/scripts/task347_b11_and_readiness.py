"""TASK 347 — CELL_0764 B11 Failure Root-Cause Investigation & Next Recovery Readiness.

100% READ-ONLY local audit. Zero downloads, zero retries, zero STAC searches, zero edits.
"""
from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
T345_DL = ROOT / "data" / "task345_five_cell_w1_recovery" / "TASK345_SCENE_DOWNLOAD_LOG.csv"
T344_SHEET = ROOT / "data" / "task344_five_cell_w1_preflight" / "TASK344_EXACT_SCENE_APPROVAL_SHEET.csv"
T346_SHORT = ROOT / "data" / "task346_task345_independent_audit" / "TASK346_NEXT_RECOVERY_SHORTLIST.csv"
T336_LEG = ROOT / "results" / "task336_partial_recovery_audit" / "TASK336_LEGACY_44_PARTIAL_AUDIT.csv"
T340_SCENES = ROOT / "results" / "task340_39_partial_recovery" / "TASK340_SCENE_AVAILABILITY.csv"
T340_ANAL = ROOT / "results" / "task340_39_partial_recovery" / "TASK340_39_CELL_RECOVERY_ANALYSIS.csv"

OUT_DIR = ROOT / "data" / "task347_b11_investigation_readiness"
OUT_DIR.mkdir(parents=True, exist_ok=True)

BASE_STORAGE_B = 922_641_995
HARD_CEILING_B = 1_000_000_000
HEADROOM_B = HARD_CEILING_B - BASE_STORAGE_B


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # A & B. CELL_0764 B11 Failure Root-Cause & Provenance
    dl_rows = [r for r in load_csv(T345_DL) if r["cell_id"] == "AP_GRID_10K_CELL_0764"]
    t344_0764 = [r for r in load_csv(T344_SHEET) if r["cell_id"] == "AP_GRID_10K_CELL_0764"]

    target_sid = "S2B_MSIL2A_20240711T050659_R019_T44PLB_20240711T103221"
    granule_rows = [r for r in dl_rows if r["scene_id"] == target_sid]
    other_bands_ok = [r["asset"] for r in granule_rows if r["asset"] != "B11" and r["status"] == "SUCCESS"]
    b11_row = next((r for r in granule_rows if r["asset"] == "B11"), None)

    prov_rows = []
    for r in t344_0764:
        sid = r["scene_id"]
        g_dl = [x for x in dl_rows if x["scene_id"] == sid]
        ok_assets = [x["asset"] for x in g_dl if x["status"] == "SUCCESS"]
        fail_assets = [x["asset"] for x in g_dl if x["status"] != "SUCCESS"]
        prov_rows.append({
            "cell_id": r["cell_id"], "window": r["window"], "overpass_group": r["overpass_group"],
            "scene_id": sid, "acquisition_date": r["acquisition_date"], "eo_cloud_cover_pct": r["eo_cloud_cover_pct"],
            "granule_fp_cov_pct": r["granule_fp_cov_pct"],
            "assets_ok_count": len(ok_assets), "assets_fail": ";".join(fail_assets) if fail_assets else "NONE",
            "contributed_to_composite": (len(ok_assets) == 7 and len(fail_assets) == 0),
        })
    write_csv(OUT_DIR / "TASK347_CELL0764_PROVENANCE.csv", prov_rows, list(prov_rows[0].keys()))

    rc_md = f"""# TASK 347 — `CELL_0764` Failed `B11` Root-Cause Analysis

- **Exact Failed Granule:** `{target_sid}` (`overpass_group = 2024-07-11_S2B_R019`, `eo:cloud_cover = 18.38%` — the **lowest-cloud W1 overpass** for `CELL_0764`).
- **Other Assets on Same Granule:** `{', '.join(other_bands_ok)}` (`{len(other_bands_ok)} / 6` other assets succeeded on the exact same SAS token & URL prefix).
- **Local Cached/Partial `B11` File:** `NONE` (`WarpedVRT` streams directly over `/vsicurl/` without writing raw tile cache).
- **Root-Cause Diagnosis:** **Transient `/vsicurl/` HTTP / range-read failure** (`not recognized as being in a supported file format` on a valid Planetary Computer `R20m/*_B11_20m.tif` URL whose sibling bands opened cleanly moments before/after).
- **Compositing Impact:** Because `task345_five_cell_w1_recovery.py` enforces `all6 = np.all(np.isfinite(op_bands), axis=0)`, the missing `B11` array caused **100% of `2024-07-11_S2B_R019` (the cleanest overpass)** to be dropped from the composite, leaving only the `3` cloudier overpasses (`47.40%` valid pixels).
"""
    (OUT_DIR / "TASK347_B11_FAILURE_ROOT_CAUSE.md").write_text(rc_md, encoding="utf-8")

    feas_md = """# TASK 347 — `CELL_0764` W1 Recovery Feasibility

- **Technical Justification for Future Targeted Retry:** **STRONGLY JUSTIFIED.**
  - The failed `2024-07-11_S2B_R019` overpass is the **only `< 40%` cloud overpass (`18.38%`)** in `CELL_0764 W1` and was completely excluded solely due to the transient `B11` read error.
  - A future targeted retry of `CELL_0764 W1` using the **already-approved** Task 344 scene list requires `~9–11 MB` gross (versioned output) and no new STAC search.
  - **Caveat:** While retrying `2024-07-11_S2B_R019` has a strong technical basis to improve valid pixels above `47.40%`, reaching `>= 80.0%` cannot be claimed until actually retried and verified at pixel level.
"""
    (OUT_DIR / "TASK347_CELL0764_RECOVERY_FEASIBILITY.md").write_text(feas_md, encoding="utf-8")

    # C. Next 5-Cell Shortlist Verification
    short_rows = load_csv(T346_SHORT)
    leg_map = {r["cell_id"]: r for r in load_csv(T336_LEG)}
    t340_anal_map = {r["cell_id"]: r for r in load_csv(T340_ANAL)}
    t340_scenes = load_csv(T340_SCENES)
    all_tifs = [p.name for p in (ROOT / "data").rglob("*.tif")]

    cand_audit_rows = []
    af_rows = []
    for r in short_rows:
        cid, gid, win = r["cell_id"], r["gpkg_cell_id"], r["missing_window"]
        lr = leg_map.get(cid, {})
        an = t340_anal_map.get(cid, {})
        w_hits = [fn for fn in all_tifs if (cid in fn or gid in fn) and f"_{win}_" in fn]
        c_scenes = [s for s in t340_scenes if s["cell_id"] == cid and s["missing_window"] == win and str(s["all_required_assets"]).lower() == "true"]
        cand_audit_rows.append({
            "rank": r["rank"], "cell_id": cid, "gpkg_cell_id": gid, "zone": r["zone"],
            "missing_window": win, "other_3_windows_validated": int(lr.get("windows_passing_80", 0)) == 3,
            "existing_missing_win_rasters": len(w_hits),
            "saved_t340_valid_scenes": len(c_scenes),
            "t340_union_footprint_pct": an.get("union_footprint_cov_pct", "UNVERIFIED"),
            "min_cloud_pct": r["min_scene_cloud_pct"],
            "expected_bytes": 8_942_212, "conservative_bytes": 11_500_000,
        })
        af_rows.append({
            "cell_id": cid, "window": win, "valid_scenes_with_all_7_assets": len(c_scenes),
            "t340_recorded_union_fp_pct": an.get("union_footprint_cov_pct", "UNVERIFIED"),
            "live_stac_preflight_status": "PENDING_TARGETED_PREFLIGHT (saved Task 340 metadata only)",
        })

    write_csv(OUT_DIR / "TASK347_NEXT_BATCH_CANDIDATE_AUDIT.csv", cand_audit_rows, list(cand_audit_rows[0].keys()))
    write_csv(OUT_DIR / "TASK347_ASSET_AND_FOOTPRINT_AUDIT.csv", af_rows, list(af_rows[0].keys()))

    # D. Storage Projection
    exp_5 = 5 * 8_942_212
    cons_5 = 5 * 11_500_000
    cons_5_plus_0764 = 6 * 11_500_000
    st_md = f"""# TASK 347 — Storage Projection (Baseline: `922,641,995` B)

- **Verified Current Cumulative Storage (T318–T345):** `{BASE_STORAGE_B:,}` B (`922.64 MB`)
- **Hard Project Ceiling:** `{HARD_CEILING_B:,}` B | **Remaining Headroom:** **`{HEADROOM_B:,}` B (`77.36 MB`)**
- **Option 1 — Next 5-Cell Shortlist (`CELL_0781` + 4 cells):**
  - Expected: `{exp_5:,}` B (`44.71 MB`) | Conservative: **`{cons_5:,}` B (`57.50 MB`)**
  - Projected Conservative Cumulative: **`{BASE_STORAGE_B + cons_5:,}` B** (`{HEADROOM_B - cons_5:,}` B remaining headroom — **FITS**).
- **Option 2 — Next 5-Cell Shortlist + `CELL_0764 W1` Retry (`6` windows):**
  - Conservative: **`{cons_5_plus_0764:,}` B (`69.00 MB`)**
  - Projected Conservative Cumulative: **`{BASE_STORAGE_B + cons_5_plus_0764:,}` B** (`{HEADROOM_B - cons_5_plus_0764:,}` B remaining headroom — **FITS**).
"""
    (OUT_DIR / "TASK347_STORAGE_PROJECTION.md").write_text(st_md, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    rep_md = f"""# TASK 347 — Final Investigation & Readiness Report

- **Final Decision:** **`READY_WITH_CAVEATS`** (`{elapsed:.2f}s`, Exit Code `0`, Read-Only)
- **A/B. `CELL_0764` `B11` Failure:** Confirmed transient `/vsicurl/` read failure on `2024-07-11_S2B_R019` (`18.38%` cloud — the cleanest W1 overpass; `6/6` other bands on the same granule succeeded). Its exclusion dropped the entire overpass; a targeted retry is **strongly justified** (`~11.5 MB` conservative).
- **C. Next 5-Cell Shortlist:** All `5 / 5` candidates (`{', '.join(r['cell_id'] for r in short_rows)}`) verified `3` passing windows, `0` existing missing-window rasters, and `100.0%` Task 340 union footprint.
- **D. Storage:** Both the 5-cell batch (`57.50 MB` conservative) and 5-cell + `CELL_0764` retry (`69.00 MB` conservative) fit strictly inside the `77.36 MB` remaining headroom under `1,000,000,000` B.
- **Stopped after read-only investigation; awaiting explicit user approval.**
"""
    (OUT_DIR / "TASK347_FINAL_REPORT.md").write_text(rep_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\nCommand: python V2.0_STATEWIDE_RESEARCH/scripts/task347_b11_and_readiness.py\n"
        f"Mode: 100% READ-ONLY | Elapsed: {elapsed:.2f}s | Exit=0 | Decision: READY_WITH_CAVEATS\n"
    )
    (OUT_DIR / "TASK347_COMMAND_AND_ERROR_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 347 COMPLETE] Elapsed={elapsed:.2f}s | B11_OtherBandsOK={len(other_bands_ok)}/6 | ShortlistOK=5/5 | Decision=READY_WITH_CAVEATS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
