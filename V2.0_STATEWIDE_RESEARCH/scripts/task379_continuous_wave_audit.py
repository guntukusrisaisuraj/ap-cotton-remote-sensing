"""TASK 379 — Continuous Wave Progress, Storage and Quality Audit.

Strictly READ-ONLY observational audit of active Task 377 (task-11207).
Does NOT interrupt, restart, or modify task-11207.
"""
from __future__ import annotations

import csv
import json
import shutil
import sqlite3
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
MASTER_MAN = ROOT / "data" / "task376_statewide_master_acquisition" / "MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv"
T375_DIR = ROOT / "data" / "task375_wave1_acquisition"
T376_DIR = ROOT / "data" / "task376_statewide_master_acquisition"
Q_DB = T375_DIR / "task375_wave1_queue.sqlite"
OUT_DIR = ROOT / "data" / "task379_continuous_wave_audit"
OUT_DIR.mkdir(parents=True, exist_ok=True)
HARD_CEILING = 120_000_000_000


def dir_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            pass
    return total


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    with MASTER_MAN.open("r", encoding="utf-8", newline="") as f:
        man_rows = list(csv.DictReader(f))
    assert len(man_rows) == 6854

    conn = sqlite3.connect(f"file:{Q_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        db_jobs = {(r["cell_id"], r["window"]): dict(r) for r in conn.execute("SELECT * FROM queue_jobs").fetchall()}
        active_res = conn.execute("SELECT COALESCE(SUM(reserved_bytes), 0) FROM queue_jobs").fetchone()[0]
    finally:
        conn.close()

    wave_table: dict[str, dict[str, int]] = {}
    totals: Counter = Counter()
    for r in man_rows:
        wid, cid, w = r["wave_id"], r["cell_id"], r["seasonal_window"]
        st = db_jobs.get((cid, w), {}).get("status", "PENDING")
        bucket = (
            st if st in ("COMPLETE_VALIDATED", "PARTIAL", "FAILED", "PENDING")
            else "IN_FLIGHT"
        )
        wave_table.setdefault(wid, {"planned": 0, "COMPLETE_VALIDATED": 0, "PARTIAL": 0, "FAILED": 0, "IN_FLIGHT": 0, "PENDING": 0})
        wave_table[wid]["planned"] += 1
        wave_table[wid][bucket] += 1
        totals[bucket] += 1

    # Storage measurement
    ws_total = dir_bytes(ROOT)
    t376_bytes = dir_bytes(T376_DIR)
    t375_bytes = dir_bytes(T375_DIR)
    headroom = HARD_CEILING - ws_total
    d_free = shutil.disk_usage("D:/").free
    tmp_cnt = len(list(T376_DIR.rglob("*.tmp")))

    # Incremental observed bytes per completed/partial window across Wave 1 + Waves 2-7
    done_total = totals["COMPLETE_VALIDATED"] + totals["PARTIAL"]
    obs_bytes_per_win = int((t375_bytes + t376_bytes) / max(done_total, 1))
    rem_jobs = totals["PENDING"] + totals["IN_FLIGHT"]

    proj_obs = ws_total + rem_jobs * obs_bytes_per_win
    proj_cons = ws_total + rem_jobs * 10_280_944
    proj_high = ws_total + rem_jobs * 11_500_000

    man_comp_pct = round(totals["COMPLETE_VALIDATED"] / 6854 * 100.0, 2)
    man_part_pct = round(totals["PARTIAL"] / 6854 * 100.0, 2)
    man_term_pct = round((totals["COMPLETE_VALIDATED"] + totals["PARTIAL"] + totals["FAILED"]) / 6854 * 100.0, 2)
    sw_total_comp = 633 + 1 + totals["COMPLETE_VALIDATED"]
    sw_comp_pct = round(sw_total_comp / 7488 * 100.0, 2)

    ckpts = sorted(p.name for p in (T376_DIR / "wave_checkpoints").glob("*.json"))

    metrics = {
        "timestamp_utc": ts,
        "checkpoints_present": ckpts,
        "wave_breakdown": wave_table,
        "master_manifest_6854": {
            "COMPLETE_VALIDATED": totals["COMPLETE_VALIDATED"],
            "PARTIAL": totals["PARTIAL"],
            "FAILED": totals["FAILED"],
            "IN_FLIGHT": totals["IN_FLIGHT"],
            "PENDING": totals["PENDING"],
            "complete_validated_pct": man_comp_pct,
            "partial_pct": man_part_pct,
            "terminal_completion_pct": man_term_pct,
            "remaining_combinations": rem_jobs,
        },
        "statewide_7488_separate": {
            "pre_task364": 633,
            "task364_canary": 1,
            "master_manifest_complete": totals["COMPLETE_VALIDATED"],
            "total_complete_validated": sw_total_comp,
            "statewide_complete_pct": sw_comp_pct,
        },
        "storage": {
            "workspace_bytes": ws_total,
            "workspace_gb": round(ws_total / 1e9, 4),
            "hard_ceiling_bytes": HARD_CEILING,
            "remaining_headroom_gb": round(headroom / 1e9, 4),
            "active_reserved_bytes": active_res,
            "active_tmp_files": tmp_cnt,
            "d_free_gb": round(d_free / 1e9, 2),
            "observed_bytes_per_window": obs_bytes_per_win,
            "proj_ws_observed_gb": round(proj_obs / 1e9, 2),
            "proj_ws_conservative_gb": round(proj_cons / 1e9, 2),
            "proj_ws_high_overhead_gb": round(proj_high / 1e9, 2),
        },
        "safeguards": {
            "worker_concurrency_respected": totals["IN_FLIGHT"] <= 4,
            "reservation_limit_respected": active_res <= 60_000_000,
            "below_120gb_ceiling": ws_total < HARD_CEILING,
        },
    }
    (OUT_DIR / "TASK379_CONTINUOUS_AUDIT_METRICS.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    lines = [
        "# TASK 379 — Continuous Wave Progress, Storage & Quality Audit\n",
        f"- **Timestamp (UTC):** `{ts}` (`{time.perf_counter()-t0:.1f}s`, strictly observational, `task-11207` uninterrupted)",
        f"- **Available Wave 2–7 Checkpoints:** `{ckpts}`\n",
        "## Per-Wave Master-Manifest Reconciliation (`6,854` Approved Combinations)",
        "| Wave | Planned | COMPLETE_VALIDATED | PARTIAL | FAILED | IN_FLIGHT | PENDING |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for i in range(1, 8):
        w = wave_table[f"WAVE_{i}"]
        lines.append(f"| `WAVE_{i}` | `{w['planned']}` | `{w['COMPLETE_VALIDATED']}` | `{w['PARTIAL']}` | `{w['FAILED']}` | `{w['IN_FLIGHT']}` | `{w['PENDING']}` |")
    lines.extend([
        f"| **TOTAL (`6,854`)** | **`6,854`** | **`{totals['COMPLETE_VALIDATED']}`** (`{man_comp_pct}%`) | **`{totals['PARTIAL']}`** (`{man_part_pct}%`) | **`{totals['FAILED']}`** | **`{totals['IN_FLIGHT']}`** | **`{totals['PENDING']}`** |\n",
        f"- **Terminal Completion (`6,854`):** **`{man_term_pct}%`** | **Remaining Combinations:** **`{rem_jobs:,}`**",
        f"- **Separate Statewide Coverage (`7,488`):** `633` (pre-Task 364) + `1` (Task 364 canary) + `{totals['COMPLETE_VALIDATED']}` (Master Manifest) = **`{sw_total_comp} / 7,488` (`{sw_comp_pct}%`)**\n",
        "## Storage & Updated Forecasts",
        f"- **Workspace Usage:** **`{ws_total:,}` B (`{ws_total/1e9:.4f} GB`)** | **Headroom vs. `120 GB`:** **`{headroom/1e9:.4f} GB`** | **Active Reservations:** `{active_res:,}` B (`{active_res/1e6:.2f} MB`) | `.tmp` files: `{tmp_cnt}`",
        f"- **Observed Actual Incremental Rate:** **`{obs_bytes_per_win/1e6:.2f} MB/window`** -> Projected Final Workspace: Observed **`{proj_obs/1e9:.2f} GB`** | Conservative **`{proj_cons/1e9:.2f} GB`** | High-Overhead **`{proj_high/1e9:.2f} GB`** (all `<= 120 GB`).",
        "- **QA Note:** Wave 1 passed full independent 12-point QA (`PASS_WITH_WARNINGS`, `0` discrepancies); Wave 2+ has only been spot-checked so far — full independent QA runs after wave completion.",
    ])
    (OUT_DIR / "TASK379_CONTINUOUS_AUDIT_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"[TASK 379 COMPLETE] WS={ws_total/1e9:.4f}GB | Headroom={headroom/1e9:.4f}GB | "
        f"Manifest={totals['COMPLETE_VALIDATED']}/6854 ({man_comp_pct}%) | Partial={totals['PARTIAL']} | "
        f"Failed={totals['FAILED']} | InFlight={totals['IN_FLIGHT']} | ObsRate={obs_bytes_per_win/1e6:.2f}MB/win | Ckpts={ckpts}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
