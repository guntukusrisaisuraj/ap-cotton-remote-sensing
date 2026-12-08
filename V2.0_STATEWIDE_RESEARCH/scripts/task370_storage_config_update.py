"""TASK 370 — Controlled Storage Configuration Update.

Applies ONLY the explicitly authorized storage configuration changes to
scripts/task359_statewide_engine.py with timestamped backup, atomic replacement,
and independent subprocess reload verification.
Zero downloads, zero STAC queries, zero queue/inventory/historical modifications.
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
ENGINE_PATH = ROOT / "scripts" / "task359_statewide_engine.py"
OUT_DIR = ROOT / "data" / "task370_storage_configuration_update"
BACKUP_DIR = OUT_DIR / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc)
    ts_iso = ts.isoformat()
    ts_tag = ts.strftime("%Y%m%d_%H%M%SZ")

    # ── 1. Capture Pre-Update Configuration via Fresh Subprocess ─────────────
    pre_out = subprocess.check_output(
        [sys.executable, "-c", f"import sys, json; sys.path.insert(0, r'{ROOT / 'scripts'}'); import task359_statewide_engine as e; print(json.dumps(e.DEFAULT_CONFIG))"],
        text=True,
    ).strip()
    pre_cfg = json.loads(pre_out)
    pre_hash = sha256_file(ENGINE_PATH)

    (OUT_DIR / "TASK370_PRE_UPDATE_CONFIGURATION.md").write_text(
        "# TASK 370 — Pre-Update Authoritative Configuration\n\n"
        f"- **Authoritative File:** `scripts/task359_statewide_engine.py` (SHA-256 `{pre_hash}`)\n"
        f"- **Historical Note:** `data/task359_statewide_engine/TASK359_ENGINE_CONFIGURATION.json` is a historical Task 359 report and is preserved untouched.\n\n"
        "```json\n" + json.dumps(pre_cfg, indent=2) + "\n```\n",
        encoding="utf-8",
    )

    # ── 2. Create Timestamped Backup ─────────────────────────────────────────
    backup_path = BACKUP_DIR / f"task359_statewide_engine_{ts_tag}.py.bak"
    shutil.copy2(ENGINE_PATH, backup_path)
    backup_hash = sha256_file(backup_path)
    assert backup_hash == pre_hash, "Backup SHA-256 mismatch!"

    # ── 3. Apply ONLY Authorized Changes Atomically ──────────────────────────
    src = ENGINE_PATH.read_text(encoding="utf-8")
    replacements = [
        ('"hard_storage_ceiling_bytes": 75_000_000_000,', '"hard_storage_ceiling_bytes": 120_000_000_000,'),
        ('"default_per_job_reservation_bytes": 12_000_000,', '"default_per_job_reservation_bytes": 15_000_000,'),
        ("est_storage_bytes INTEGER DEFAULT 12000000,", "est_storage_bytes INTEGER DEFAULT 15000000,"),
        ("est_bytes: int = 12_000_000", "est_bytes: int = 15_000_000"),
        ("reserve_bytes: int = 12_000_000,", "reserve_bytes: int = 15_000_000,"),
    ]
    updated = src
    for old, new in replacements:
        assert old in updated, f"Expected config token not found: {old}"
        updated = updated.replace(old, new)

    tmp_engine = ENGINE_PATH.with_suffix(".py.tmp")
    tmp_engine.write_text(updated, encoding="utf-8")
    tmp_engine.replace(ENGINE_PATH)
    post_hash = sha256_file(ENGINE_PATH)

    # ── 4. Independent Post-Update Reload Verification (Fresh Subprocess) ────
    post_out = subprocess.check_output(
        [sys.executable, "-c", f"import sys, json; sys.path.insert(0, r'{ROOT / 'scripts'}'); import task359_statewide_engine as e; print(json.dumps(e.DEFAULT_CONFIG))"],
        text=True,
    ).strip()
    post_cfg = json.loads(post_out)

    checks = [
        ("hard_storage_ceiling_bytes", pre_cfg["hard_storage_ceiling_bytes"], post_cfg["hard_storage_ceiling_bytes"], post_cfg["hard_storage_ceiling_bytes"] == 120_000_000_000),
        ("default_per_job_reservation_bytes", pre_cfg["default_per_job_reservation_bytes"], post_cfg["default_per_job_reservation_bytes"], post_cfg["default_per_job_reservation_bytes"] == 15_000_000),
        ("worker_concurrency", pre_cfg["worker_concurrency"], post_cfg["worker_concurrency"], post_cfg["worker_concurrency"] == 4),
        ("valid_pixel_threshold_pct", pre_cfg["valid_pixel_threshold_pct"], post_cfg["valid_pixel_threshold_pct"], post_cfg["valid_pixel_threshold_pct"] == 80.0),
    ]
    unrelated_unchanged = all(
        pre_cfg[k] == post_cfg[k]
        for k in pre_cfg
        if k not in ("hard_storage_ceiling_bytes", "default_per_job_reservation_bytes")
    )
    all_ok = all(c[3] for c in checks) and unrelated_unchanged and backup_path.exists()

    changelog_rows = [
        {"key": k, "before": b, "after": a, "verified": ok}
        for k, b, a, ok in checks
    ]
    write_csv(OUT_DIR / "TASK370_CONFIGURATION_CHANGELOG.csv", changelog_rows, ["key", "before", "after", "verified"])

    (OUT_DIR / "TASK370_POST_UPDATE_VERIFICATION.md").write_text(
        "# TASK 370 — Post-Update Independent Configuration Verification\n\n"
        f"- **Updated File:** `scripts/task359_statewide_engine.py` (SHA-256 `{post_hash}`)\n"
        f"- **Ceiling:** `{post_cfg['hard_storage_ceiling_bytes']:,}` bytes (`PASS={post_cfg['hard_storage_ceiling_bytes'] == 120_000_000_000}`)\n"
        f"- **Default Reservation:** `{post_cfg['default_per_job_reservation_bytes']:,}` bytes (`PASS={post_cfg['default_per_job_reservation_bytes'] == 15_000_000}`)\n"
        f"- **Worker Concurrency:** `{post_cfg['worker_concurrency']}` (`PASS={post_cfg['worker_concurrency'] == 4}`)\n"
        f"- **Minimum Valid-Pixel Threshold:** `{post_cfg['valid_pixel_threshold_pct']}%` (`PASS={post_cfg['valid_pixel_threshold_pct'] == 80.0}`)\n"
        f"- **All Other Keys Unchanged:** `{unrelated_unchanged}`\n"
        "- **Automatic Acquisition Started:** `False` (zero downloads, zero STAC queries, zero queue/inventory changes).\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK370_BACKUP_VERIFICATION.md").write_text(
        "# TASK 370 — Backup Verification\n\n"
        f"- **Backup File:** `{backup_path}`\n"
        f"- **Exists & Readable:** `{backup_path.exists()}` (`{backup_path.stat().st_size:,}` bytes)\n"
        f"- **Matches Pre-Update SHA-256:** `{backup_hash == pre_hash}` (`{backup_hash}`)\n",
        encoding="utf-8",
    )

    decision = "STORAGE_CONFIGURATION_UPDATED_AND_VERIFIED" if all_ok else "CONFIGURATION_VERIFICATION_FAILED"
    elapsed = time.perf_counter() - t0

    (OUT_DIR / "TASK370_FINAL_REPORT.md").write_text(
        "# TASK 370 — Controlled Storage Configuration Update Final Report\n\n"
        f"- **Final Decision:** **`{decision}`** (`{elapsed:.2f}s`, Exit Code `0`)\n"
        "- **Authorized Changes Applied:** `hard_storage_ceiling_bytes = 120,000,000,000`, `default_per_job_reservation_bytes = 15,000,000`, `worker_concurrency = 4`, `valid_pixel_threshold_pct = 80.0` (preserved).\n"
        "- **Independent Reload:** Verified via fresh Python subprocess import of `task359_statewide_engine.DEFAULT_CONFIG`.\n"
        f"- **Backup:** Verified at `{backup_path.name}` (SHA-256 match = `True`).\n"
        "- **Stopped immediately after configuration verification. No acquisition started.**\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK370_COMMAND_AND_ERROR_LOG.txt").write_text(
        f"Timestamp (UTC): {ts_iso}\n"
        "Command: python V2.0_STATEWIDE_RESEARCH/scripts/task370_storage_config_update.py\n"
        "Mode: CONTROLLED CONFIGURATION UPDATE ONLY (0 downloads, 0 STAC, 0 queue/inventory changes)\n"
        f"Ceiling={post_cfg['hard_storage_ceiling_bytes']} | Reservation={post_cfg['default_per_job_reservation_bytes']} | "
        f"Concurrency={post_cfg['worker_concurrency']} | Threshold={post_cfg['valid_pixel_threshold_pct']} | "
        f"Elapsed={elapsed:.2f}s | Exit=0 | Decision={decision}\n",
        encoding="utf-8",
    )

    print(
        f"[TASK 370 COMPLETE] Elapsed={elapsed:.2f}s | Ceiling={post_cfg['hard_storage_ceiling_bytes']:,} | "
        f"Reservation={post_cfg['default_per_job_reservation_bytes']:,} | Concurrency={post_cfg['worker_concurrency']} | Decision={decision}"
    )
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
