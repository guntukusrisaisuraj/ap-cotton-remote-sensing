"""TASK 376 Phase 0 — Discover Complete Statewide Acquisition Programme & Generate MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv.

Reconciles Task 357 authoritative inventory (7,488 combinations; 634 complete incl. Task 364 canary;
6,854 remaining), Task 366 7-wave execution strategy, and Task 372 Wave 1 manifest (1,000 W4 candidates).
"""
from __future__ import annotations

import csv
import sqlite3
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
T357_CW = ROOT / "data" / "task357_statewide_optical_completion" / "TASK357_CELL_WINDOW_STATUS.csv"
T372_MAN = ROOT / "data" / "task372_wave1_preparation" / "TASK372_WAVE1_CANDIDATE_MANIFEST.csv"
T375_DB = ROOT / "data" / "task375_wave1_acquisition" / "task375_wave1_queue.sqlite"

OUT_DIR = ROOT / "data" / "task376_statewide_master_acquisition"
OUT_DIR.mkdir(parents=True, exist_ok=True)

WINDOWS_DATE_RANGES = {
    "W1": "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z",
    "W2": "2024-09-01T00:00:00Z/2024-10-31T23:59:59Z",
    "W3": "2024-11-01T00:00:00Z/2024-12-31T23:59:59Z",
    "W4": "2025-01-01T00:00:00Z/2025-02-28T23:59:59Z",
}
WIN_PRIORITY = {"W4": 1, "W3": 2, "W2": 3, "W1": 4}


def read_csv(p: Path) -> list[dict]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main() -> int:
    t0 = time.perf_counter()
    cw_rows = read_csv(T357_CW)
    w1_rows = read_csv(T372_MAN)
    w1_keys = {(r["cell_id"], r["window"]) for r in w1_rows}

    # Read live Task 375 SQLite status (read-only)
    live_status: dict[tuple[str, str], str] = {}
    if T375_DB.exists():
        conn = sqlite3.connect(f"file:{T375_DB}?mode=ro", uri=True)
        try:
            for cid, w, st in conn.execute("SELECT cell_id, window, status FROM queue_jobs").fetchall():
                live_status[(cid, w)] = st
        finally:
            conn.close()

    # Wave 1: exact 1,000 from Task 372
    master_rows: list[dict] = []
    for r in w1_rows:
        cid, w = r["cell_id"], r["window"]
        master_rows.append({
            "wave_id": "WAVE_1",
            "batch_id": r["batch_id"],
            "candidate_id": f"{cid}_{w}",
            "cell_id": cid,
            "gpkg_cell_id": r["gpkg_cell_id"],
            "product": "COPERNICUS/S2_L2A",
            "required_bands": "B02;B03;B04;B08;B11;B12;SCL",
            "date_range": WINDOWS_DATE_RANGES[w],
            "seasonal_window": w,
            "crs": "EPSG:6933",
            "resolution_m": 10,
            "output_format": "GTiff_uint16_6band_plus_uint8_QA",
            "valid_pixel_threshold_pct": 80.0,
            "storage_reservation_bytes": 15_000_000,
            "current_status": live_status.get((cid, w), "PENDING"),
        })

    # Remaining 5,854 incomplete combinations (excluding 633 Task357 complete, CELL_0966 W4 canary, and 1,000 Wave 1)
    rem_rows = [
        r for r in cw_rows
        if r["needs_acquisition"] == "True"
        and not (r["cell_id"] == "AP_GRID_10K_CELL_0966" and r["window"] == "W4")
        and (r["cell_id"], r["window"]) not in w1_keys
    ]
    rem_rows.sort(key=lambda r: (WIN_PRIORITY[r["window"]], r["gpkg_cell_id"], r["cell_id"]))
    assert len(rem_rows) == 5854, f"Expected 5854 remaining after Wave 1, got {len(rem_rows)}"

    # Partition remaining 5,854 into Waves 2..7 (1,000 each for W2..W6, 854 for W7)
    for idx, r in enumerate(rem_rows):
        wave_num = 2 + (idx // 1000)  # 2..7
        in_wave_idx = idx % 1000
        batch_num = 1 + (in_wave_idx // 100)
        cid, w = r["cell_id"], r["window"]
        master_rows.append({
            "wave_id": f"WAVE_{wave_num}",
            "batch_id": f"W{wave_num}_B{batch_num:02d}",
            "candidate_id": f"{cid}_{w}",
            "cell_id": cid,
            "gpkg_cell_id": r["gpkg_cell_id"],
            "product": "COPERNICUS/S2_L2A",
            "required_bands": "B02;B03;B04;B08;B11;B12;SCL",
            "date_range": WINDOWS_DATE_RANGES[w],
            "seasonal_window": w,
            "crs": "EPSG:6933",
            "resolution_m": 10,
            "output_format": "GTiff_uint16_6band_plus_uint8_QA",
            "valid_pixel_threshold_pct": 80.0,
            "storage_reservation_bytes": 15_000_000,
            "current_status": live_status.get((cid, w), "PENDING"),
        })

    assert len(master_rows) == 6854
    out_csv = OUT_DIR / "MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv"
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w_csv = csv.DictWriter(f, fieldnames=list(master_rows[0].keys()))
        w_csv.writeheader()
        w_csv.writerows(master_rows)

    wave_counts = Counter(r["wave_id"] for r in master_rows)
    st_counts = Counter(r["current_status"] for r in master_rows)
    print(
        f"[TASK 376 PHASE 0 COMPLETE] Elapsed={time.perf_counter()-t0:.2f}s | "
        f"TotalApprovedRemaining=6854 | Waves={dict(sorted(wave_counts.items()))} | "
        f"LiveStatus={dict(st_counts)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
