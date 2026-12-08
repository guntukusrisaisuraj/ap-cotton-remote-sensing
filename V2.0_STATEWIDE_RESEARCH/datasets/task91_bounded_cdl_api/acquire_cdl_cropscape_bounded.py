"""Bounded USDA CropScape GetCDLFile acquisition for Lubbock TX (2024, 10m)."""
import argparse
import hashlib
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import rasterio
from rasterio.warp import transform_bounds
import requests

CROPSCAPE_URL = "https://nassgeodata.gmu.edu/axis2/services/CDLService/GetCDLFile"
DEFAULT_AOI_WGS84 = [-101.90, 33.50, -101.79, 33.59]
CROPSCAPE_CRS = "EPSG:5070"


def transform_aoi_to_5070(aoi_wgs84: list[float]) -> tuple[float, float, float, float]:
    return transform_bounds("EPSG:4326", CROPSCAPE_CRS, *aoi_wgs84)


def parse_return_url(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    for elem in root.iter():
        if elem.tag.endswith("returnURL") and elem.text and elem.text.strip():
            return elem.text.strip()
    raise ValueError("Missing <returnURL> in CropScape XML response.")


def validate_raster_10m(tif_path: Path) -> dict:
    with rasterio.open(tif_path) as src:
        res_x, res_y = abs(src.res[0]), abs(src.res[1])
        if res_x > 15.0 or res_y > 15.0:
            raise ValueError(f"Expected 10m CDL, got {res_x}m x {res_y}m (30m rejected).")
        arr = src.read(1)
        return {
            "crs": str(src.crs),
            "resolution_m": [res_x, res_y],
            "shape": [src.height, src.width],
            "cotton_pixels_class_2": int((arr == 2).sum()),
        }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description="Bounded CropScape GetCDLFile acquisition")
    p.add_argument("--year", type=int, default=2024)
    p.add_argument("--aoi", type=float, nargs=4, default=DEFAULT_AOI_WGS84)
    p.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent / "output")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--check-service", action="store_true")
    args = p.parse_args()

    bbox_5070 = transform_aoi_to_5070(args.aoi)
    bbox_str = ",".join(f"{v:.2f}" for v in bbox_5070)
    req_url = f"{CROPSCAPE_URL}?year={args.year}&bbox={bbox_str}"

    if args.dry_run:
        print(json.dumps({"mode": "DRY_RUN", "crs": CROPSCAPE_CRS, "bbox_5070": bbox_str, "request_url": req_url}, indent=2))
        return

    r = requests.get(req_url, timeout=30)
    r.raise_for_status()
    tif_url = parse_return_url(r.text)
    if args.check_service:
        print(json.dumps({"mode": "CHECK_SERVICE", "return_url": tif_url}, indent=2))
        return

    out_tif = args.output_dir / f"USDA_CDL_{args.year}_Lubbock_AOI.tif"
    out_tif.parent.mkdir(parents=True, exist_ok=True)
    tmp_tif = out_tif.with_suffix(".tif.part")
    try:
        with requests.get(tif_url, stream=True, timeout=60) as dr:
            dr.raise_for_status()
            with tmp_tif.open("wb") as f:
                for chunk in dr.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
        tmp_tif.replace(out_tif)
    except Exception:
        if tmp_tif.exists():
            tmp_tif.unlink()
        raise

    meta = validate_raster_10m(out_tif)
    meta["sha256"] = sha256_file(out_tif)
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
