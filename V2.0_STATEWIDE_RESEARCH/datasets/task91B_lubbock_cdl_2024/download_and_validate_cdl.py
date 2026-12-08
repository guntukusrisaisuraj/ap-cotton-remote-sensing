"""Task 91B: Download and validate returned Lubbock 2024 CDL GeoTIFF."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
import requests

TARGET_URL = "https://nassgeodata.gmu.edu/webservice/nass_data_cache/CDL_2024_clip_20261117010505_1349984184.tif"
AOI_WGS84 = [-101.90, 33.50, -101.79, 33.59]
OUT_DIR = Path(__file__).resolve().parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_cdl_tif(tif_path: Path, aoi_wgs84: list[float] = AOI_WGS84) -> dict:
    with rasterio.open(tif_path) as src:
        rx, ry = abs(src.res[0]), abs(src.res[1])
        crs_str = str(src.crs)
        bounds = list(src.bounds)
        req_bounds = transform_bounds("EPSG:4326", src.crs, *aoi_wgs84)
        covers_aoi = (bounds[0] <= req_bounds[0] + 50) and (bounds[1] <= req_bounds[1] + 50) and (bounds[2] >= req_bounds[2] - 50) and (bounds[3] >= req_bounds[3] - 50)
        arr = src.read(1)
        nodata = src.nodata
        h, w, count, dtype = src.height, src.width, src.count, str(src.dtypes[0])

    if rx > 15.0 or ry > 15.0:
        return {"status": "REJECTED_RESOLUTION", "resolution_m": [rx, ry], "crs": crs_str}

    valid = (arr != nodata) if nodata is not None else np.ones_like(arr, dtype=bool)
    c2_px = int(((arr == 2) & valid).sum())
    c2_ha = round(c2_px * (rx * ry) / 10000.0, 2)
    return {
        "status": "VALID_10M_CDL" if covers_aoi else "INVALID_AOI_COVERAGE",
        "crs": crs_str,
        "resolution_m": [rx, ry],
        "shape": [h, w, count],
        "dtype": dtype,
        "nodata": nodata,
        "covers_aoi": covers_aoi,
        "cotton_pixels_class_2": c2_px,
        "cotton_area_ha": c2_ha,
        "sha256": sha256_file(tif_path),
    }


def main():
    dest = OUT_DIR / "CDL_2024_clip_Lubbock_raw.tif"
    if dest.exists():
        raise FileExistsError(f"Refusing to overwrite {dest}")
    tmp = dest.with_suffix(".tif.part")
    try:
        with requests.get(TARGET_URL, stream=True, timeout=(10, 90)) as r:
            r.raise_for_status()
            with tmp.open("wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
        tmp.replace(dest)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise

    res = validate_cdl_tif(dest)
    res["source_url"] = TARGET_URL
    res["retrieved_utc"] = datetime.now(timezone.utc).isoformat()
    (OUT_DIR / "validation_report.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
