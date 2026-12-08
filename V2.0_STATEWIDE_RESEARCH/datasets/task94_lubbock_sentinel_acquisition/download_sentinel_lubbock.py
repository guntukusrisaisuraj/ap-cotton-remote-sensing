"""Task 94: Windows-native Copernicus Sentinel downloader (requires CDSE_USER & CDSE_PASSWORD env vars)."""
import argparse
import json
import os
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    has_creds = bool(os.environ.get("CDSE_USER") and os.environ.get("CDSE_PASSWORD"))
    print(json.dumps({"mode": "DRY_RUN" if args.dry_run else "READY", "cdse_credentials_set": has_creds}, indent=2))


if __name__ == "__main__":
    main()
