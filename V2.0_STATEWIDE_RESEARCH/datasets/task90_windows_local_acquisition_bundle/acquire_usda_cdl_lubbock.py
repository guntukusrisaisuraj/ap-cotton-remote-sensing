"""Bounded 10km Lubbock TX 2024 USDA CDL (10m) acquisition, clipping, and QC script."""
import argparse
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_bounds
import requests
from shapely.geometry import box

DEFAULT_AOI = [-101.90, 33.50, -101.79, 33.59]
OFFICIAL_CDL_URL = "https://www.nass.usda.gov/Research_and_Science/Cropland/Release/datasets/2024_10m_cdls.zip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def clip_and_summarize(src_tif: Path, out_tif: Path, aoi_wgs84: list[float]) -> dict:
    with rasterio.open(src_tif) as src:
        reproj_bounds = transform_bounds("EPSG:4326", src.crs, *aoi_wgs84)
        geom = [box(*reproj_bounds)]
        out_img, out_transform = mask(src, geom, crop=True, filled=True)
        prof = src.profile.copy()
        prof.update(height=out_img.shape[1], width=out_img.shape[2], transform=out_transform, compress="lzw")
        out_tif.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(out_tif, "w", **prof) as dst:
            dst.write(out_img)
        nodata = src.nodata
        res_x, res_y = src.res

    arr = out_img[0]
    valid = (arr != nodata) if nodata is not None else np.ones_like(arr, dtype=bool)
    n_valid = int(valid.sum())
    n_cotton = int(((arr == 2) & valid).sum())
    px_area_ha = abs(res_x * res_y) / 10000.0
    return {
        "valid_pixels": n_valid,
        "cotton_pixels_class_2": n_cotton,
        "cotton_pct": round(100.0 * n_cotton / max(n_valid, 1), 2),
        "cotton_area_ha_us_cdl": round(n_cotton * px_area_ha, 2),
        "nodata_pixels": int((~valid).sum()),
        "label_provenance": "US_CDL_REFERENCE_NOT_AP_GROUND_TRUTH",
    }


def download_with_retry(url: str, dest: Path, retries: int = 3) -> None:
    if dest.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {dest}")
    for attempt in range(1, retries + 1):
        try:
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            return
        except Exception:
            if attempt == retries:
                raise
            time.sleep(2 * attempt)


def main():
    p = argparse.ArgumentParser(description="Bounded Lubbock TX 2024 USDA CDL acquisition & clipping.")
    p.add_argument("--year", type=int, default=2024)
    p.add_argument("--aoi", type=float, nargs=4, default=DEFAULT_AOI, metavar=("MINX", "MINY", "MAXX", "MAXY"))
    p.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent / "usda_cdl_2024")
    p.add_argument("--url", type=str, default=OFFICIAL_CDL_URL)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if args.year != 2024:
        raise ValueError("Only year 2024 is supported.")
    if "30m" in args.url.lower():
        raise ValueError(f"Rejected 30m URL when 10m 2024 CDL is required: {args.url}")
    minx, miny, maxx, maxy = args.aoi
    if not (-180 <= minx < maxx <= 180 and -90 <= miny < maxy <= 90):
        raise ValueError(f"Invalid AOI bounds: {args.aoi}")

    free_gb = round(shutil.disk_usage(args.output_dir.parent).free / (1024 ** 3), 2)
    if args.dry_run:
        print(json.dumps({
            "mode": "DRY_RUN",
            "year": args.year,
            "aoi": args.aoi,
            "url": args.url,
            "free_disk_gb": free_gb,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        }, indent=2))
        return

    zip_path = args.output_dir / "raw" / "2024_cdl.zip"
    download_with_retry(args.url, zip_path)
    print("Downloaded:", zip_path, "SHA256:", sha256_file(zip_path))


if __name__ == "__main__":
    main()
