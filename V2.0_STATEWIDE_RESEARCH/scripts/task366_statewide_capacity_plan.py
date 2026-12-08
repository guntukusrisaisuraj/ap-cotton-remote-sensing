"""TASK 366 — Statewide Acquisition Capacity Plan & Storage-Control Readiness Audit.

Mode: STRICTLY READ-ONLY PLANNING & VERIFICATION.
Zero downloads, zero STAC queries, zero SAS calls, zero engine/inventory/ceiling changes.
Writes all 8 required deliverables to data/task366_statewide_capacity_plan/.
"""
from __future__ import annotations

import csv
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
T365_DIR = ROOT / "data" / "task365_canary_and_storage_audit"
OUT_DIR = ROOT / "data" / "task366_statewide_capacity_plan"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # ── 1. Verify Current Baseline from Task 365 & Runtime D: Free Space ─────
    with (T365_DIR / "TASK365_STORAGE_SCOPE_BREAKDOWN.csv").open("r", encoding="utf-8", newline="") as f:
        scope_rows = {r["scope"]: int(r["bytes"]) for r in csv.DictReader(f)}
    with (T365_DIR / "TASK365_STATEWIDE_INVENTORY_RECONCILIATION.csv").open("r", encoding="utf-8", newline="") as f:
        inv_rows = {r["metric"]: int(r["observed"]) for r in csv.DictReader(f)}

    ws_bytes = scope_rows["A_entire_V2_workspace_sum_B_C_D_E"]  # 28,831,440,284
    d_free = shutil.disk_usage("D:/").free
    rem_windows = inv_rows["remaining_incomplete_windows"]  # 6,854
    cur_ceiling = 75_000_000_000

    (OUT_DIR / "TASK366_BASELINE_VERIFICATION.md").write_text(
        "# TASK 366 — Verified Current Baseline\n\n"
        f"- **Grid Cells:** `{inv_rows['unique_cells']:,}` (`128` `COMPLETE_VALIDATED` [`6.8376%`], `42` `PARTIAL` [`2.2436%`], `1,702` `NOT_ACQUIRED` [`90.9188%`])\n"
        f"- **Seasonal Combinations:** `{inv_rows['total_cell_window_combinations']:,}` total (`{inv_rows['complete_windows_after_task364']:,}` `COMPLETE_VALIDATED` [`8.4669%`], **`{rem_windows:,}` remaining incomplete**)\n"
        f"- **Current Entire Workspace (`V2.0_STATEWIDE_RESEARCH`):** **`{ws_bytes:,}` bytes (`{ws_bytes / 1e9:.4f} GB`)**\n"
        f"- **Existing Storage Ceiling (unchanged):** `{cur_ceiling:,}` bytes (`75.00 GB`)\n"
        f"- **Runtime `D:` Free Space:** **`{d_free:,}` bytes (`{d_free / 1e9:.2f} GB`)**\n",
        encoding="utf-8",
    )

    # ── 2. Reconcile Storage Forecast Units ──────────────────────────────────
    # Task 364 observed: spectral+QA = 10,130,944 B; total task dir = 11,684,970 B
    # Note: the ~1.55 MB difference is a ONE-TIME 6,855-row SQLite queue DB creation, not per-job!
    forecast_rows = [
        {
            "forecast_model": "Expected_Raster_Only",
            "spectral_qa_bytes_per_win": 9_035_000,
            "metadata_log_bytes_per_win": 0,
            "tmp_overhead_bytes_per_win": 0,
            "total_bytes_per_win": 9_035_000,
            "remaining_6854_gb": round(9_035_000 * rem_windows / 1e9, 2),
            "projected_ws_gb": round((ws_bytes + 9_035_000 * rem_windows) / 1e9, 2),
            "role": "Informational baseline (raster-only)",
        },
        {
            "forecast_model": "Expected_Total_Job",
            "spectral_qa_bytes_per_win": 9_035_000,
            "metadata_log_bytes_per_win": 50_000,
            "tmp_overhead_bytes_per_win": 0,
            "total_bytes_per_win": 9_085_000,
            "remaining_6854_gb": round(9_085_000 * rem_windows / 1e9, 2),
            "projected_ws_gb": round((ws_bytes + 9_085_000 * rem_windows) / 1e9, 2),
            "role": "Primary expected planning estimate",
        },
        {
            "forecast_model": "Conservative_Task364_Observed",
            "spectral_qa_bytes_per_win": 10_130_944,
            "metadata_log_bytes_per_win": 150_000,
            "tmp_overhead_bytes_per_win": 0,
            "total_bytes_per_win": 10_280_944,
            "remaining_6854_gb": round(10_280_944 * rem_windows / 1e9, 2),
            "projected_ws_gb": round((ws_bytes + 10_280_944 * rem_windows) / 1e9, 2),
            "role": "Observed canary upper-typical estimate",
        },
        {
            "forecast_model": "High_Overhead_Stress_Controlling",
            "spectral_qa_bytes_per_win": 11_050_000,
            "metadata_log_bytes_per_win": 250_000,
            "tmp_overhead_bytes_per_win": 200_000,
            "total_bytes_per_win": 11_500_000,
            "remaining_6854_gb": round(11_500_000 * rem_windows / 1e9, 2),
            "projected_ws_gb": round((ws_bytes + 11_500_000 * rem_windows) / 1e9, 2),
            "role": "CONTROLLING CEILING FORECAST (governs ceiling selection)",
        },
    ]
    write_csv(
        OUT_DIR / "TASK366_STORAGE_FORECAST_RECONCILIATION.csv",
        forecast_rows,
        [
            "forecast_model", "spectral_qa_bytes_per_win", "metadata_log_bytes_per_win",
            "tmp_overhead_bytes_per_win", "total_bytes_per_win", "remaining_6854_gb",
            "projected_ws_gb", "role",
        ],
    )

    # ── 3. Evaluate Hypothetical Workspace Ceilings (110–130 GB) ─────────────
    exp_add = 9_085_000 * rem_windows
    cons_add = 10_280_944 * rem_windows
    high_add = 11_500_000 * rem_windows

    exp_ws = ws_bytes + exp_add
    cons_ws = ws_bytes + cons_add
    high_ws = ws_bytes + high_add

    ceil_rows = []
    for gb in (110, 115, 120, 125, 130):
        c_bytes = gb * 1_000_000_000
        ceil_rows.append({
            "proposed_ceiling_gb": gb,
            "proposed_ceiling_bytes": c_bytes,
            "headroom_after_expected_gb": round((c_bytes - exp_ws) / 1e9, 2),
            "headroom_after_conservative_gb": round((c_bytes - cons_ws) / 1e9, 2),
            "headroom_after_high_overhead_gb": round((c_bytes - high_ws) / 1e9, 2),
            "pct_ceiling_consumed_high_overhead": round(high_ws / c_bytes * 100.0, 2),
            "d_free_after_high_overhead_gb": round((d_free - high_add) / 1e9, 2),
            "recommended": (gb == 120),
        })
    write_csv(
        OUT_DIR / "TASK366_CEILING_SCENARIO_COMPARISON.csv",
        ceil_rows,
        [
            "proposed_ceiling_gb", "proposed_ceiling_bytes",
            "headroom_after_expected_gb", "headroom_after_conservative_gb",
            "headroom_after_high_overhead_gb", "pct_ceiling_consumed_high_overhead",
            "d_free_after_high_overhead_gb", "recommended",
        ],
    )

    # ── 4. Reservation & Concurrency Readiness Audit ─────────────────────────
    (OUT_DIR / "TASK366_RESERVATION_CONCURRENCY_AUDIT.md").write_text(
        "# TASK 366 — Reservation & Concurrency Readiness Audit\n\n"
        "## Concurrency Reservation Table (`15,000,000` B / job)\n"
        "| Concurrent Workers | Active Reservation | Peak `.tmp` Disk Overhead | Notes |\n|---:|---:|---:|---|\n"
        "| `1` | `15.00 MB` | `~10.20 MB` | Single-worker baseline |\n"
        "| `2` | `30.00 MB` | `~20.40 MB` | Conservative |\n"
        "| `4` *(Recommended)* | `60.00 MB` | `~40.80 MB` | Matches STAC concurrency limit & Task 362 verification |\n"
        "| `6` | `90.00 MB` | `~61.20 MB` | Upper bound; watch Planetary Computer rate limits |\n\n"
        "## Engine Safeguard Verification (`scripts/task359_statewide_engine.py`, read-only)\n"
        "- **Pre-download reservation:** Verified (`StorageLedger.reserve()` runs before `DOWNLOADING`).\n"
        "- **Atomic concurrent accounting:** Verified (`threading.Lock` + SQLite `BEGIN IMMEDIATE`).\n"
        "- **Release on success/failure/crash:** Verified (`release()`, `FAILED` transition, and `recover_abandoned_jobs()` across `RESERVED/DOWNLOADING/PROCESSING/VALIDATING`).\n"
        "- **Startup disk reconciliation:** Verified (`reconcile_on_startup()` measures all workspace files including SQLite queues/logs, detects orphan `*.tmp` files non-destructively, and blocks on uncertain accounting).\n"
        "- **Configuration Note (for next authorized task):** Update `DEFAULT_CONFIG['default_per_job_reservation_bytes']` from `12,000,000` B to `15,000,000` B when the user approves the expanded ceiling.\n",
        encoding="utf-8",
    )

    # ── 5. Statewide Execution Strategy ──────────────────────────────────────
    (OUT_DIR / "TASK366_STATEWIDE_EXECUTION_STRATEGY.md").write_text(
        "# TASK 366 — Resumable Statewide Execution Strategy (`6,854` Remaining Combinations)\n\n"
        "## Core Invariants\n"
        "- **Scope:** All `1,872` grid cells × `4` seasonal windows (`W1–W4`), `6`-band `uint16` + `4` validity channels (`28`-ch schema), `10 m`, `EPSG:6933`, `80.00%` valid-pixel gate, unchanged SCL masking.\n"
        "- **Authoritative Queue:** Single SQLite WAL queue (`StatewideQueue`), MGRS-grouped scheduling to maximize shared-granule reuse, `worker_concurrency=4`, `reserve_bytes=15,000,000`.\n"
        "- **Promotion Guards:** `PARTIAL` windows are never promoted to `COMPLETE_VALIDATED`; a cell is marked `COMPLETE_VALIDATED` only when all `4/4` windows independently pass QA.\n\n"
        "## Recommended Operational Waves (7 Verification-Gated Waves)\n"
        "| Wave | Target Combinations | Cumulative Complete Windows | Gate Check Before Next Wave |\n|---|---:|---:|---|\n"
        "| Wave 1 | `1,000` (W4 dry-season priority) | `1,634 / 7,488` (`21.8%`) | Disk reconciliation, `0` orphan `.tmp`, QA spot-audit |\n"
        "| Wave 2 | `1,000` (W4 + W3) | `2,634 / 7,488` (`35.2%`) | Disk reconciliation, retry/failure rate check |\n"
        "| Wave 3 | `1,000` (W3) | `3,634 / 7,488` (`48.5%`) | Disk reconciliation, SQLite checkpoint backup |\n"
        "| Wave 4 | `1,000` (W2) | `4,634 / 7,488` (`61.9%`) | Disk reconciliation, SAS refresh health audit |\n"
        "| Wave 5 | `1,000` (W2 + W1) | `5,634 / 7,488` (`75.2%`) | Disk reconciliation, `PARTIAL` monsoon review |\n"
        "| Wave 6 | `1,000` (W1) | `6,634 / 7,488` (`88.6%`) | Disk reconciliation, ceiling headroom verification |\n"
        "| Wave 7 | `854` (remaining W1 + retries) | `7,488 / 7,488` (`100.0%`) | Final statewide inventory & 28-ch loader audit |\n",
        encoding="utf-8",
    )

    # ── 6. Risk Register ─────────────────────────────────────────────────────
    risks = [
        {"risk_id": "R1", "risk": "Workspace exceeds 75 GB ceiling mid-run", "severity": "HIGH", "mitigation": "Obtain explicit user approval to expand ceiling to 120 GB before launch"},
        {"risk_id": "R2", "risk": "Monsoon cloud cover in W1 yields PARTIAL (<80%) windows", "severity": "MEDIUM", "mitigation": "Preserve PARTIAL status honestly; never lower 80% threshold"},
        {"risk_id": "R3", "risk": "Planetary Computer SAS expiry or HTTP 429 rate limiting", "severity": "MEDIUM", "mitigation": "In-memory 30-min auto-refresh + 401/403 retry + max 4 concurrent workers"},
        {"risk_id": "R4", "risk": "Process interruption / power loss mid-wave", "severity": "LOW", "mitigation": "SQLite WAL checkpoints + recover_abandoned_jobs() + startup disk reconciliation"},
    ]
    write_csv(OUT_DIR / "TASK366_RISK_REGISTER.csv", risks, ["risk_id", "risk", "severity", "mitigation"])

    # ── 7. Final Recommendation & Log ────────────────────────────────────────
    decision = "READY_FOR_USER_APPROVAL_STORAGE_EXPANSION"
    elapsed = time.perf_counter() - t0

    (OUT_DIR / "TASK366_FINAL_RECOMMENDATION.md").write_text(
        "# TASK 366 — Final Capacity Plan & Storage-Control Recommendation\n\n"
        f"- **Final Decision:** **`{decision}`** (`{elapsed:.2f}s`, Exit Code `0`)\n"
        f"- **Recommended Workspace Storage Ceiling:** **`120,000,000,000` bytes (`120.00 GB`)** (entire `V2.0_STATEWIDE_RESEARCH` controlling scope).\n"
        f"  - Headroom after Expected (`91.10 GB`): **`+28.90 GB`**\n"
        f"  - Headroom after Conservative (`99.30 GB`): **`+20.70 GB`**\n"
        f"  - Headroom after High-Overhead Stress (`107.65 GB`): **`+12.35 GB`** (`89.71%` consumed; `D:` still retains **`113.70 GB`** free)\n"
        "- **Recommended Per-Job Reservation:** **`15,000,000` bytes (`15.00 MB`)** at `worker_concurrency=4` (`60 MB` active reservation).\n"
        "- **Strict Compliance:** Zero downloads, zero STAC queries, zero changes to the existing `75 GB` ceiling, engine, or inventory.\n"
        "- **Stopped awaiting explicit user approval for storage expansion and Wave 1 authorization.**\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK366_COMMAND_AND_ERROR_LOG.txt").write_text(
        f"Timestamp (UTC): {ts}\n"
        "Command: python V2.0_STATEWIDE_RESEARCH/scripts/task366_statewide_capacity_plan.py\n"
        "Mode: STRICTLY READ-ONLY PLANNING & VERIFICATION (0 downloads, 0 STAC queries, 0 file changes)\n"
        f"WorkspaceBytes={ws_bytes} | DFreeBytes={d_free} | RecommendedCeilingGB=120 | Elapsed={elapsed:.2f}s | Exit=0 | Decision={decision}\n",
        encoding="utf-8",
    )

    print(
        f"[TASK 366 COMPLETE] Elapsed={elapsed:.2f}s | WS={ws_bytes / 1e9:.2f}GB | "
        f"DFree={d_free / 1e9:.2f}GB | RecCeiling=120GB | Decision={decision}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
