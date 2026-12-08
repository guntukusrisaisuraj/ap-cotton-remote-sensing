"""Task 103: Safe, resumable Sentinel-1 RTC COG windowed downloader (dry-run by default)."""
import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds
import requests

ROOT = Path(__file__).resolve().parents[3]
T102_CSV = ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets" / "task102_sentinel1_rtc_audit" / "validated_rtc_candidates.csv"
T93_LBL = ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets" / "task93_usda_cdl_temporal_dataset" / "cotton_binary_labels.tif"
AOI_WGS84 = [-101.90, 33.50, -101.79, 33.59]
STAC_SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
_SAS_TOKEN = None


def get_rtc_token() -> str:
    global _SAS_TOKEN
    if _SAS_TOKEN is None:
        for attempt in range(1, 5):
            r = requests.get("https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc", timeout=15)
            if r.status_code == 429:
                time.sleep(5 * attempt)
                continue
            r.raise_for_status()
            _SAS_TOKEN = r.json()["token"]
            break
    return _SAS_TOKEN


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--execute", action="store_true", help="Actually download clipped VV/VH COGs")
    args = p.parse_args()

    df = pd.read_csv(T102_CSV)
    free_gb = round(shutil.disk_usage(Path(__file__).resolve().parent).free / (1024 ** 3), 2)
    if not args.execute:
        print(json.dumps({"mode": "DRY_RUN", "approved_scenes": len(df), "free_disk_gb": free_gb}, indent=2))
        return

    if free_gb < 2.0:
        raise RuntimeError(f"Insufficient disk space: {free_gb} GB")

    out_dir = Path(__file__).resolve().parent / "rtc_downloads"
    out_dir.mkdir(parents=True, exist_ok=True)
    tok = get_rtc_token()

    with rasterio.open(T93_LBL) as ref:
        ref_crs, ref_tr, ref_h, ref_w = ref.crs, ref.transform, ref.height, ref.width

    for _, row in df.iterrows():
        sid, wk = row["scene_id"], row["window"]
        r = requests.post(STAC_SEARCH, json={"collections": ["sentinel-1-rtc"], "ids": [sid]}, timeout=15)
        r.raise_for_status()
        feat = r.json()["features"][0]
        for pol in ["vv", "vh"]:
            href = feat["assets"][pol]["href"]
            sep = "&" if "?" in href else "?"
            signed = f"{href}{sep}{tok}"
            out_tif = out_dir / f"{wk}_{sid}_{pol}.tif"
            if out_tif.exists():
                continue
            with rasterio.open(signed) as src:
                b_utm = transform_bounds("EPSG:4326", src.crs, *AOI_WGS84)
                win = from_bounds(*b_utm, src.transform)
                arr = src.read(1, window=win, boundless=True, fill_value=np.nan).astype(np.float32)
                src_tr = src.window_transform(win)
                dst_arr = np.full((ref_h, ref_w), np.nan, dtype=np.float32)
                reproject(source=arr, destination=dst_arr, src_transform=src_tr, src_crs=src.crs, dst_transform=ref_tr, dst_crs=ref_crs, resampling=Resampling.bilinear)
                with rasterio.open(out_tif, "w", driver="GTiff", height=ref_h, width=ref_w, count=1, dtype="float32", crs=ref_crs, transform=ref_tr, compress="lzw") as dst:
                    dst.write(dst_arr, 1)
    print(json.dumps({"status": "DOWNLOAD_COMPLETE", "scenes": len(df)}))


if __name__ == "__main__":
    main()
