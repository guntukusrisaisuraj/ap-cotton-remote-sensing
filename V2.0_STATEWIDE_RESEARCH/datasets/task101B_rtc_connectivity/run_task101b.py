import json
import time
from pathlib import Path
import pandas as pd
import requests

OUT_DIR = Path(__file__).resolve().parent
STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
AOI = [-101.90, 33.50, -101.79, 33.59]
WINS = {
    "W1_JUN_JUL": "2024-06-01T00:00:00Z/2024-07-31T23:59:59Z",
    "W2_AUG_SEP": "2024-08-01T00:00:00Z/2024-09-30T23:59:59Z",
    "W3_OCT_NOV": "2024-10-01T00:00:00Z/2024-11-30T23:59:59Z",
    "W4_DEC_JAN": "2024-12-01T00:00:00Z/2025-01-31T23:59:59Z",
}


def post_bounded(payload: dict):
    for attempt in range(1, 3):
        t0 = time.time()
        try:
            r = requests.post(STAC_URL, json=payload, timeout=(5.0, 15.0))
            elapsed = round(time.time() - t0, 2)
            if r.status_code in (429, 500, 502, 503, 504) and attempt == 1:
                time.sleep(2)
                continue
            return r, elapsed, None
        except Exception as e:
            return None, round(time.time() - t0, 2), type(e).__name__
    return None, 0.0, "MAX_RETRIES"


def main():
    rows, ep_tests = [], []
    outcome = "A_RTC_DISCOVERY_REACHABLE_AND_CANDIDATES_FOUND"
    for wk, dt in WINS.items():
        r, el, err = post_bounded({"collections": ["sentinel-1-rtc"], "bbox": AOI, "datetime": dt, "limit": 2})
        if err is not None or r is None or r.status_code != 200:
            ep_tests.append({"window": wk, "status": getattr(r, "status_code", None), "elapsed_s": el, "error": err})
            outcome = "C_ENDPOINT_UNREACHABLE_OR_TIMED_OUT"
            break
        feats = r.json().get("features", [])[:2]
        ep_tests.append({"window": wk, "status": r.status_code, "elapsed_s": el, "found": len(feats)})
        for f in feats:
            p, a = f.get("properties", {}), f.get("assets", {})
            rows.append({
                "window": wk,
                "scene_id": f["id"],
                "datetime_utc": p.get("datetime"),
                "orbit_state": p.get("sat:orbit_state"),
                "has_vv": "vv" in a,
                "has_vh": "vh" in a,
            })

    if outcome == "A_RTC_DISCOVERY_REACHABLE_AND_CANDIDATES_FOUND" and len(rows) == 0:
        outcome = "B_ENDPOINT_REACHABLE_NO_CANDIDATES"

    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "rtc_candidates.csv", index=False)
    (df[["window", "scene_id", "has_vv", "has_vh"]] if len(df) > 0 else pd.DataFrame(columns=["window", "scene_id", "has_vv", "has_vh"])).to_csv(
        OUT_DIR / "asset_key_check.csv", index=False
    )
    (OUT_DIR / "endpoint_test.json").write_text(json.dumps({"outcome": outcome, "tests": ep_tests}, indent=2), encoding="utf-8")
    (OUT_DIR / "recommended_next_action.json").write_text(
        json.dumps({"outcome": outcome, "candidates_found": len(df)}, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "TASK101B_CONNECTIVITY_REPORT.md").write_text(
        f"# TASK 101B — Bounded Sentinel-1 RTC Connectivity & Discovery\n\n"
        f"- **Outcome:** `{outcome}`\n"
        f"- **Candidates Found:** `{len(df)}`\n",
        encoding="utf-8",
    )
    print("TASK101B_DONE", json.dumps({"outcome": outcome, "candidates": len(df)}))


if __name__ == "__main__":
    main()
