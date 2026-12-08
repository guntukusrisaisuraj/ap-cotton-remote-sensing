"""Windows-native USDA CDL 2024 (10m) acquisition script (national download disabled by default)."""
import argparse
import json
import shutil
from pathlib import Path
import requests

URL_10M = "https://www.nass.usda.gov/Research_and_Science/Cropland/Release/datasets/2024_10m_cdls.zip"
AOI = [-101.90, 33.50, -101.79, 33.59]


def main():
    p = argparse.ArgumentParser(description="Windows-native 2024 10m USDA CDL acquisition")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--allow-national-download", action="store_true", help="Required to download ~9.0 GB national archive")
    p.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent.parent / "usda_cdl_2024")
    args = p.parse_args()

    if "30m" in URL_10M:
        raise ValueError("30m CDL product is strictly prohibited.")

    free_gb = round(shutil.disk_usage(args.output_dir.parent).free / (1024 ** 3), 2)
    if args.dry_run or not args.allow_national_download:
        print(json.dumps({
            "mode": "DRY_RUN" if args.dry_run else "NATIONAL_DOWNLOAD_DISABLED_BY_DEFAULT",
            "url": URL_10M,
            "expected_size_gb": 9.0,
            "free_disk_gb": free_gb,
            "aoi": AOI,
        }, indent=2))
        return

    confirm = input("Download ~9.0 GB 2024_10m_cdls.zip? Type YES to proceed: ").strip()
    if confirm != "YES":
        print("Aborted by user.")
        return

    dest = args.output_dir / "raw" / "2024_10m_cdls.zip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(URL_10M, stream=True, timeout=60) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    print("Downloaded:", dest)


if __name__ == "__main__":
    main()
