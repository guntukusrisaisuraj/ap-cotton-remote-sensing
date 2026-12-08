"""Windowed extraction of Lubbock 10km AOI directly from 2024_10m_cdls.zip via /vsizip/."""
import argparse
from pathlib import Path
import zipfile
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_bounds
from shapely.geometry import box

AOI_WGS84 = [-101.90, 33.50, -101.79, 33.59]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("zip_path", type=Path)
    p.add_argument("--out-tif", type=Path, default=Path(__file__).resolve().parent / "USDA_CDL_2024_Lubbock_10m.tif")
    args = p.parse_args()

    with zipfile.ZipFile(args.zip_path, "r") as zf:
        tif_name = [n for n in zf.namelist() if n.lower().endswith(".tif")][0]

    vsizip_path = f"/vsizip/{args.zip_path.resolve()}/{tif_name}"
    with rasterio.open(vsizip_path) as src:
        b = transform_bounds("EPSG:4326", src.crs, *AOI_WGS84)
        out_img, out_tr = mask(src, [box(*b)], crop=True, filled=True)
        prof = src.profile.copy()
        prof.update(height=out_img.shape[1], width=out_img.shape[2], transform=out_tr, compress="lzw")
        with rasterio.open(args.out_tif, "w", **prof) as dst:
            dst.write(out_img)
    print("EXTRACTED:", args.out_tif)


if __name__ == "__main__":
    main()
