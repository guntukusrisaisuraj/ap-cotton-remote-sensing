"""Task 96: Windows-native downloader for approved Task 95 priority scenes."""
import argparse
import json
from pathlib import Path
import pandas as pd


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--manifest", type=Path, default=Path(__file__).resolve().parent / "selected_scene_manifest.csv")
    args = p.parse_args()
    df = pd.read_csv(args.manifest)
    print(json.dumps({"mode": "DRY_RUN" if args.dry_run else "EXECUTE", "approved_scenes": len(df)}, indent=2))


if __name__ == "__main__":
    main()
