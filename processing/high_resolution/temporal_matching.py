"""Temporal matching between high-resolution imagery and Sentinel-2 W1-W4 windows."""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, Optional

SENTINEL2_WINDOWS = {
    "W1_JUN_JUL": (date(2024, 6, 1), date(2024, 7, 31)),
    "W2_AUG_SEP": (date(2024, 8, 1), date(2024, 9, 30)),
    "W3_OCT_NOV": (date(2024, 10, 1), date(2024, 11, 30)),
    "W4_DEC_JAN": (date(2024, 12, 1), date(2025, 1, 31)),
}


def match_acquisition_to_s2_window(
    acq_date: date,
    max_gap_days: int = 30,
) -> Dict[str, Any]:
    """Match a high-resolution acquisition date to the nearest Sentinel-2 window."""
    best_win: Optional[str] = None
    min_gap = 10**9
    in_window = False

    for win_name, (start_d, end_d) in SENTINEL2_WINDOWS.items():
        if start_d <= acq_date <= end_d:
            best_win = win_name
            min_gap = 0
            in_window = True
            break
        gap = min(abs((acq_date - start_d).days), abs((acq_date - end_d).days))
        if gap < min_gap:
            min_gap = gap
            best_win = win_name

    return {
        "acquisition_date": acq_date.isoformat(),
        "matched_window": best_win,
        "within_window": in_window,
        "time_difference_days": min_gap,
        "seasonally_compatible": min_gap <= max_gap_days,
    }
