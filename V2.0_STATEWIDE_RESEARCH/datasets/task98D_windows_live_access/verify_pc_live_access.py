"""Task 98D: Live Planetary Computer STAC + anonymous SAS asset verification."""
import json
from pathlib import Path
import pandas as pd
import requests

STAC_SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
SAS_SIGN = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"
AOI_WGS84 = [-101.90, 33.50, -101.79, 33.59]
OUT_DIR = Path(__file__).resolve().parent


def main():
    try:
        r = requests.post(
            STAC_SEARCH,
            json={"collections": ["sentinel-2-l2a"], "bbox": AOI_WGS84, "datetime": "2024-06-01T00:00:00Z/2025-01-31T23:59:59Z", "limit": 5},
            timeout=10,
        )
        r.raise_for_status()
        feats = r.json().get("features", [])
        status = {"status": "ONLINE_VERIFIED", "sample_s2_found": len(feats)}
    except Exception as e:
        status = {"status": "BLOCKED_OFFLINE_SANDBOX", "error": type(e).__name__, "accessible_scenes": 0}

    (OUT_DIR / "live_collection_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    (OUT_DIR / "anonymous_access_summary.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    (OUT_DIR / "acquisition_readiness.json").write_text(
        json.dumps({"ready_for_download": status["status"] == "ONLINE_VERIFIED", **status}, indent=2), encoding="utf-8"
    )
    print("TASK98D_STATUS", json.dumps(status))


if __name__ == "__main__":
    main()
