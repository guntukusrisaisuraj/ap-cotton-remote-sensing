"""Task 94: Copernicus Data Space STAC discovery & connectivity check for Lubbock 2024."""
import json
from pathlib import Path
import pandas as pd
import requests

STAC_URL = "https://stac.dataspace.copernicus.eu/v1/search"
AOI_WGS84 = [-101.90, 33.50, -101.79, 33.59]
WINDOWS = {
    "W1_JUN_JUL": "2024-06-01T00:00:00Z/2024-07-31T23:59:59Z",
    "W2_AUG_SEP": "2024-08-01T00:00:00Z/2024-09-30T23:59:59Z",
    "W3_OCT_NOV": "2024-10-01T00:00:00Z/2024-11-30T23:59:59Z",
    "W4_DEC_JAN": "2024-12-01T00:00:00Z/2025-01-31T23:59:59Z",
}


def main():
    out_dir = Path(__file__).resolve().parent
    s1_rows, s2_rows, avail = [], [], []
    for wk, dt in WINDOWS.items():
        for col, target_list in [("sentinel-1-grd", s1_rows), ("sentinel-2-l2a", s2_rows)]:
            r = requests.post(STAC_URL, json={"collections": [col], "bbox": AOI_WGS84, "datetime": dt, "limit": 50}, timeout=30)
            r.raise_for_status()
            feats = r.json().get("features", [])
            avail.append({"window": wk, "collection": col, "scenes_found": len(feats)})
            for f in feats:
                props = f.get("properties", {})
                target_list.append({
                    "id": f.get("id"),
                    "datetime_utc": props.get("datetime"),
                    "cloud_cover": props.get("eo:cloud_cover"),
                    "orbit_state": props.get("sat:orbit_state"),
                    "window": wk,
                })
    pd.DataFrame(s1_rows).to_csv(out_dir / "sentinel1_scene_manifest.csv", index=False)
    pd.DataFrame(s2_rows).to_csv(out_dir / "sentinel2_scene_manifest.csv", index=False)
    pd.DataFrame(avail).to_csv(out_dir / "seasonal_availability_report.csv", index=False)
    print(json.dumps({"status": "DISCOVERY_COMPLETE", "s1_scenes": len(s1_rows), "s2_scenes": len(s2_rows)}, indent=2))


if __name__ == "__main__":
    main()
