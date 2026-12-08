"""Validate extracted Lubbock 2024 10m CDL raster."""
import argparse
import json
from pathlib import Path
import numpy as np
import rasterio


def validate_10m(tif_path: Path) -> dict:
    with rasterio.open(tif_path) as src:
        rx, ry = abs(src.res[0]), abs(src.res[1])
        if rx > 15.0 or ry > 15.0:
            raise ValueError(f"REJECTED_RESOLUTION: {rx}m x {ry}m")
        arr = src.read(1)
        nodata = src.nodata
        valid = (arr != nodata) if nodata is not None else np.ones_like(arr, dtype=bool)
        c2 = int(((arr == 2) & valid).sum())
        return {
            "status": "DOWNLOAD_AND_EXTRACTION_VALIDATED",
            "crs": str(src.crs),
            "resolution_m": [rx, ry],
            "cotton_pixels_class_2": c2,
            "cotton_area_ha": round(c2 * (rx * ry) / 10000.0, 2),
        }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("tif_path", type=Path)
    args = p.parse_args()
    print(json.dumps(validate_10m(args.tif_path), indent=2))


if __name__ == "__main__":
    main()
