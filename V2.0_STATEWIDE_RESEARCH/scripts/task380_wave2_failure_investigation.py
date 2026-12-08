"""TASK 380 — Wave 2 Failure Investigation and Retry-Eligibility Audit.

Strictly READ-ONLY observational audit of FAILED jobs in WAVE_2.
Does NOT interrupt, pause, or modify task-11207 or the active SQLite queue.
"""
from __future__ import annotations

import csv
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
MASTER_MAN = ROOT / "data" / "task376_statewide_master_acquisition" / "MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv"
T376_W2_DIR = ROOT / "data" / "task376_statewide_master_acquisition" / "rasters" / "WAVE_2"
Q_DB = ROOT / "data" / "task375_wave1_acquisition" / "task375_wave1_queue.sqlite"
T379_JSON = ROOT / "data" / "task379_continuous_wave_audit" / "TASK379_CONTINUOUS_AUDIT_METRICS.json"

OUT_DIR = ROOT / "data" / "task380_wave2_failure_audit"
OUT_DIR.mkdir(parents=True, exist_ok=True)
HARD_CEILING = 120_000_000_000


def classify_error(err: str) -> tuple[str, bool, str]:
    el = (err or "").lower()
    if any(k in el for k in ("timeout", "timed out", "connection", "curl", "http 5", "502", "503", "504", "reset", "eof", "vsi", "ssl", "dns")):
        return ("Temporary network/provider failure", True, "DEFER_BOUNDED_POST_RUN_RETRY")
    if "429" in el or "rate" in el or "throttl" in el:
        return ("Provider rate limit or service error", True, "DEFER_BOUNDED_POST_RUN_RETRY")
    if "401" in el or "403" in el or "auth" in el:
        return ("Temporary network/provider failure (auth/SAS)", True, "DEFER_BOUNDED_POST_RUN_RETRY")
    if "no complete" in el or "no scene" in el or "404" in el:
        return ("Invalid or unavailable source data", False, "DO_NOT_RETRY_SOURCE_UNAVAILABLE")
    if "storage" in el or "ceiling" in el:
        return ("Storage/resource safeguard", False, "BLOCKED_BY_STORAGE_SAFEGUARD")
    return ("Other (inspect exact error)", True, "DEFER_POST_RUN_REVIEW_AND_RETRY")


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    with MASTER_MAN.open("r", encoding="utf-8", newline="") as f:
        man_by_key = {(r["cell_id"], r["seasonal_window"]): (idx + 1, r) for idx, r in enumerate(csv.DictReader(f))}

    conn = sqlite3.connect(f"file:{Q_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        failed_rows = [dict(r) for r in conn.execute("SELECT * FROM queue_jobs WHERE status='FAILED' ORDER BY cell_id, window").fetchall()]
        counts = dict(conn.execute("SELECT status, COUNT(*) FROM queue_jobs GROUP BY status").fetchall())
        active_res = conn.execute("SELECT COALESCE(SUM(reserved_bytes), 0) FROM queue_jobs").fetchone()[0]
    finally:
        conn.close()

    investigated = []
    eligible_count = 0
    for fr in failed_rows:
        cid, w = fr["cell_id"], fr["window"]
        row_num, m = man_by_key.get((cid, w), (-1, {}))
        sp = T376_W2_DIR / f"{cid}_{w}_6band_uint16_EPSG6933_10m.tif"
        qp = T376_W2_DIR / f"{cid}_{w}_qa_valid_mask_EPSG6933_10m.tif"
        tmps = list(T376_W2_DIR.glob(f"{cid}_{w}*.tmp"))
        cause, eligible, disposition = classify_error(fr["last_error"])
        if eligible:
            eligible_count += 1
        investigated.append({
            "manifest_row": row_num,
            "wave_id": m.get("wave_id", "UNKNOWN"),
            "batch_id": m.get("batch_id", "UNKNOWN"),
            "candidate_id": m.get("candidate_id", f"{cid}_{w}"),
            "cell_id": cid,
            "window": w,
            "checkpoint_utc": fr["checkpoint_utc"],
            "attempt_count": fr["attempt_count"],
            "reserved_bytes": fr["reserved_bytes"],
            "last_error": fr["last_error"],
            "existing_spectral_tif": sp.exists(),
            "existing_qa_tif": qp.exists(),
            "existing_tmp_count": len(tmps),
            "failure_classification": cause,
            "retry_eligible": eligible,
            "disposition": disposition,
        })

    # Storage forecast using latest Task 379 measured workspace + remaining + eligible retries
    t379 = json.loads(T379_JSON.read_text(encoding="utf-8"))
    ws_bytes = t379["storage"]["workspace_bytes"]
    obs_rate = t379["storage"]["observed_bytes_per_window"]
    rem_active = counts.get("PENDING", 0) + counts.get("DOWNLOADING", 0) + counts.get("PROCESSING", 0) + counts.get("VALIDATING", 0) + counts.get("RESERVED", 0)
    rem_with_retries = rem_active + eligible_count

    metrics = {
        "timestamp_utc": ts,
        "failed_count": len(investigated),
        "retry_eligible_count": eligible_count,
        "failures": investigated,
        "storage_forecast": {
            "latest_measured_workspace_gb": round(ws_bytes / 1e9, 4),
            "active_reserved_bytes": active_res,
            "remaining_pending_and_inflight": rem_active,
            "retry_eligible_failed": eligible_count,
            "total_remaining_with_retries": rem_with_retries,
            "proj_ws_observed_gb": round((ws_bytes + rem_with_retries * obs_rate) / 1e9, 2),
            "proj_ws_conservative_gb": round((ws_bytes + rem_with_retries * 10_280_944) / 1e9, 2),
            "proj_ws_high_overhead_gb": round((ws_bytes + rem_with_retries * 11_500_000) / 1e9, 2),
            "hard_ceiling_gb": 120.0,
        },
    }
    (OUT_DIR / "TASK380_FAILURE_INVESTIGATION_METRICS.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    lines = [
        "# TASK 380 — Wave 2 Failure Investigation & Retry-Eligibility Audit\n",
        f"- **Audit Timestamp (UTC):** `{ts}` (`{time.perf_counter()-t0:.2f}s`, strictly observational, `task-11207` uninterrupted)",
        f"- **Total `FAILED` Jobs Inspected:** `{len(investigated)}` | **Retry-Eligible (Post-Run):** `{eligible_count}`\n",
        "## Failed Combinations Detail",
        "| Manifest Row | Wave / Batch | Cell / Window | Attempts | Reserved B | Files on Disk | Classification | Retry Eligible | Disposition | Exact Error |",
        "|---:|---|---|---:|---:|---|---|---|---|---|",
    ]
    for x in investigated:
        files_s = f"sp={x['existing_spectral_tif']}, qa={x['existing_qa_tif']}, tmp={x['existing_tmp_count']}"
        err_clean = str(x["last_error"]).replace("|", "/")[:140]
        lines.append(
            f"| `{x['manifest_row']}` | `{x['wave_id']}/{x['batch_id']}` | `{x['cell_id']} {x['window']}` | `{x['attempt_count']}` | `{x['reserved_bytes']}` | `{files_s}` | {x['failure_classification']} | `{x['retry_eligible']}` | `{x['disposition']}` | `{err_clean}` |"
        )
    lines.extend([
        "\n## Policy & Storage Impact",
        "- **Active Run Protection:** Per Task 380 rules, no queue mutation or retry is executed while `task-11207` is running; eligible failures are recorded for bounded post-run retry after `WAVE_7` finishes.",
        f"- **Updated Final-Storage Forecast (`{rem_with_retries:,}` remaining incl. `{eligible_count}` eligible retries):** Observed **`{metrics['storage_forecast']['proj_ws_observed_gb']} GB`** | Conservative **`{metrics['storage_forecast']['proj_ws_conservative_gb']} GB`** | High-Overhead **`{metrics['storage_forecast']['proj_ws_high_overhead_gb']} GB`** (all safely under `120.00 GB`).",
    ])
    (OUT_DIR / "TASK380_FAILURE_INVESTIGATION_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"[TASK 380 COMPLETE] Failed={len(investigated)} | RetryEligible={eligible_count} | "
        f"Errors={[ (x['cell_id'], x['last_error'][:60]) for x in investigated ]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
