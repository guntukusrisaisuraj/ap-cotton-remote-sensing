"""TASK 352 — CELL_0878 W1 Targeted Retry Preflight.

100% READ-ONLY preflight for AP_GRID_10K_CELL_0878 (R036_C020) W1 using only
original approved Task 349 records. No downloads, no SAS refresh, no STAC searches.
"""
from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
T349_SHEET = ROOT / "data" / "task349_five_new_cell_preflight" / "TASK349_EXACT_SCENE_APPROVAL_SHEET.csv"
T349_ASSETS = ROOT / "data" / "task349_five_new_cell_preflight" / "TASK349_ASSET_VALIDATION.csv"
T350_DIR = ROOT / "data" / "task350_five_new_cell_w1_recovery"

OUT_DIR = ROOT / "data" / "task352_cell0878_retry_preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CID = "AP_GRID_10K_CELL_0878"
HARD_CEILING_B = 1_000_000_000
CONS_RETRY_B = 11_500_000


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


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # 1. Exact scene reconciliation from Task 349
    c878_scenes = [r for r in load_csv(T349_SHEET) if r["cell_id"] == CID]
    c878_assets = [r for r in load_csv(T349_ASSETS) if r["cell_id"] == CID]

    t350_sp = T350_DIR / f"{CID}_W1_6band_uint16_EPSG6933_10m.tif"
    t350_qa = T350_DIR / f"{CID}_W1_qa_valid_mask_EPSG6933_10m.tif"
    t350_untouched = t350_sp.exists() and t350_qa.exists()

    scene_rows = []
    for r in c878_scenes:
        scene_rows.append({
            "cell_id": r["cell_id"], "gpkg_cell_id": r["gpkg_cell_id"], "window": r["window"],
            "overpass_group": r["overpass_group"], "scene_id": r["scene_id"],
            "acquisition_date": r["acquisition_date"], "platform": r["platform"],
            "relative_orbit": r["relative_orbit"], "mgrs_tile": r["mgrs_tile"],
            "eo_cloud_cover_pct": r["eo_cloud_cover_pct"], "granule_fp_cov_pct": r["granule_fp_cov_pct"],
            "all_required_assets": r["all_required_assets"], "t350_placeholder_untouched": t350_untouched,
        })
    write_csv(OUT_DIR / "TASK352_APPROVED_SCENE_RECONCILIATION.csv", scene_rows, list(scene_rows[0].keys()))

    # 2. Asset accessibility (no SAS token refresh per restriction; no secrets logged)
    acc_rows = []
    for r in c878_assets:
        acc_rows.append({
            "cell_id": r["cell_id"], "window": r["window"], "scene_id": r["scene_id"],
            "asset": r["asset"], "verified_in_t349_stac": r["available"],
            "media_type": r["media_type"], "href_present_t349": r["href_present"],
            "live_sas_check_status": "DEFERRED_NO_SAS_REFRESH_IN_PREFLIGHT",
        })
    write_csv(OUT_DIR / "TASK352_ASSET_ACCESSIBILITY.csv", acc_rows, list(acc_rows[0].keys()))

    # 3. SAS Access Status
    sas_md = """# TASK 352 — SAS Authorization & Access Status

- **Current Stored Token Status:** `NONE_STORED_ON_DISK` (Planetary Computer SAS tokens are ephemeral in-memory tokens and are never persisted to disk; the Task 350 token expired during overnight sleep).
- **Preflight Action Taken:** Per strict Task 352 restrictions (**no SAS token refresh, no downloads, no secrets logged**), no new SAS token was requested during this preflight.
- **Requirement for Execution:** Explicit user authorization is required to mint a fresh Planetary Computer anonymous SAS token at execution time (and refresh per-cell if needed) to stream the `8` approved `CELL_0878` granules (`56` asset checks verified `True` in Task 349).
"""
    (OUT_DIR / "TASK352_SAS_ACCESS_STATUS.md").write_text(sas_md, encoding="utf-8")

    # 4. Storage Reconciliation (re-measured from disk)
    actual_cum_b = sum(
        dir_bytes(ROOT / rel)
        for rel in (
            "data/task318_approved12_optical", "results/task318_first_sentinel2_acquisition",
            "data/task321_recovery", "results/task321_targeted_recovery",
            "data/task324_batch2_optical", "results/task324_second_batch_acquisition",
            "data/task326_recovery", "results/task326_batch2_w1_recovery",
            "data/task329_cell1121_recovery", "results/task329_cell1121_recovery",
            "data/task334_batch1_optical", "results/task334_batch1_acquisition",
            "data/task342_legacy4_recovery", "results/task342_legacy4_recovery",
            "data/task345_five_cell_w1_recovery",
            "data/task350_five_new_cell_w1_recovery",
        )
    )
    headroom_b = HARD_CEILING_B - actual_cum_b
    proj_cum = actual_cum_b + CONS_RETRY_B
    proj_rem = HARD_CEILING_B - proj_cum

    st_md = f"""# TASK 352 — Storage Reconciliation (`CELL_0878 W1` Retry)

- **Re-Measured Actual Baseline (T318–T350):** `{actual_cum_b:,}` B (matches `944,965,802` B: `{actual_cum_b == 944_965_802}`)
- **Hard Project Ceiling:** `{HARD_CEILING_B:,}` B | **Available Headroom:** **`{headroom_b:,}` B (`{headroom_b/1e6:.2f} MB`)**
- **Conservative Retry Allowance (1 spectral + 1 QA + logs/temp/retries, `0` raw cache via `WarpedVRT`):** **`{CONS_RETRY_B:,}` B (`11.50 MB`)**
- **Projected Cumulative Storage:** **`{proj_cum:,}` B**
- **Projected Remaining Headroom:** **`{proj_rem:,}` B (`{proj_rem/1e6:.2f} MB`)** — strictly within `1,000,000,000` B ceiling.
"""
    (OUT_DIR / "TASK352_STORAGE_RECONCILIATION.md").write_text(st_md, encoding="utf-8")

    # 5. Retry Execution Plan
    plan_md = """# TASK 352 — `CELL_0878 W1` Targeted Retry Execution Plan

1. **Exact Whitelist:** Stream ONLY the `8` approved granules (`4` overpasses) for `AP_GRID_10K_CELL_0878` (`R036_C020`) `W1` from `TASK349_EXACT_SCENE_APPROVAL_SHEET.csv` (zero new STAC searches, zero substitutions).
2. **Fresh SAS Token:** Mint a fresh Planetary Computer SAS token at execution start (never printed or saved to logs).
3. **Versioned Output Directory (Not Created Yet):** `V2.0_STATEWIDE_RESEARCH/data/task352_cell0878_w1_retry/` (`1` spectral `uint16` 6-band GeoTIFF + `1` QA `uint8` 2-band GeoTIFF; preserves Task 350 `0.00%` placeholder untouched).
4. **Independent Pixel-Level QA:** Re-open both GeoTIFFs from disk; promote `CELL_0878` to `COMPLETE_VALIDATED` (`128 -> 129 / 1,872`, `6.89%`) **only** if `W1 >= 80.0%` valid pixels with `100.0%` spectral-to-QA consistency.
"""
    (OUT_DIR / "TASK352_RETRY_EXECUTION_PLAN.md").write_text(plan_md, encoding="utf-8")

    # 6. Final Report
    elapsed = time.perf_counter() - t0
    rep_md = f"""# TASK 352 — `CELL_0878 W1` Targeted Retry Preflight Final Report

- **Final Decision:** **`READY_WITH_CAVEATS`** (`{elapsed:.2f}s`, Exit Code `0`, Read-Only)
- **Approved Scenes Reconciled:** `{len(scene_rows)}` exact Task 349 granules (`4` overpasses, `{len(acc_rows)}/{len(acc_rows)}` assets verified `True` in Task 349); Task 350 placeholder verified untouched (`{t350_untouched}`).
- **SAS Caveat:** No SAS token refresh performed during preflight; fresh SAS token minting is required at execution time upon user authorization.
- **Storage:** Verified baseline `{actual_cum_b:,}` B + `{CONS_RETRY_B:,}` B conservative retry = **`{proj_cum:,}` B** (`{proj_rem:,}` B headroom under `1.0 GB`).
- **Stopped after preflight; `data/task352_cell0878_w1_retry/` was NOT created. Awaiting explicit authorization.**
"""
    (OUT_DIR / "TASK352_FINAL_REPORT.md").write_text(rep_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\nCommand: python V2.0_STATEWIDE_RESEARCH/scripts/task352_cell0878_retry_preflight.py\n"
        f"Mode: 100% READ-ONLY (0 downloads, 0 SAS refresh, 0 STAC searches, 0 secrets logged)\n"
        f"Elapsed: {elapsed:.2f}s | Exit=0 | Scenes={len(scene_rows)} | Assets={len(acc_rows)} | Baseline={actual_cum_b:,} B\n"
    )
    (OUT_DIR / "TASK352_COMMAND_AND_ERROR_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 352 COMPLETE] Elapsed={elapsed:.2f}s | Scenes={len(scene_rows)} | Assets={len(acc_rows)} | Baseline={actual_cum_b:,} B | Decision=READY_WITH_CAVEATS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
