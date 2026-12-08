"""Validate a locally downloaded/exported 2024 10m USDA CDL GeoTIFF."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import rasterio


def main():
    p = argparse.ArgumentParser()
    p.add_argument("raster_path", type=Path)
    args = p.parse_args()

    h = hashlib.sha256()
    with args.raster_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)

    with rasterio.open(args.raster_path) as src:
        arr = src.read(1)
        res = src.res
        info = {
            "file": str(args.raster_path),
            "crs": str(src.crs),
            "resolution": [abs(res[0]), abs(res[1])],
            "bounds": list(src.bounds),
            "dtype": str(src.dtypes[0]),
            "nodata": src.nodata,
            "cotton_pixels_class_2": int((arr == 2).sum()),
            "sha256": h.hexdigest(),
        }
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
