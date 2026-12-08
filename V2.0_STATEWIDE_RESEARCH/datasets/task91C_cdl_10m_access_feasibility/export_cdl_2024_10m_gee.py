"""Task 91C: Bounded GEE export script for USDA/NASS/CDL/2024 (10m, EPSG:5070)."""
import argparse
import json

AOI = [-101.90, 33.50, -101.79, 33.59]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--execute", action="store_true")
    args = p.parse_args()

    plan = {
        "asset_id": "USDA/NASS/CDL/2024",
        "band": "cropland",
        "cotton_code": 2,
        "aoi_wgs84": AOI,
        "target_crs": "EPSG:5070",
        "target_scale_m": 10,
        "estimated_dimensions_px": [1074, 1066],
        "estimated_uncompressed_mb": 1.15,
    }
    if args.dry_run or not args.execute:
        print(json.dumps({"mode": "DRY_RUN", **plan}, indent=2))
        return
    raise SystemExit("GEE execution requires authenticated Earth Engine session on Windows.")


if __name__ == "__main__":
    main()
