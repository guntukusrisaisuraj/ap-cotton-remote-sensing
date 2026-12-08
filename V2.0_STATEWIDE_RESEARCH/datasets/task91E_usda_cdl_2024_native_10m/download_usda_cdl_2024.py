"""Task 91E: Streaming resumable downloader for 2024_10m_cdls.zip (~9.0 GB)."""
import argparse
import hashlib
import json
import time
from pathlib import Path
import requests

URL = "https://www.nass.usda.gov/Research_and_Science/Cropland/Release/datasets/2024_10m_cdls.zip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent / "raw")
    args = p.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    dest = args.out_dir / "2024_10m_cdls.zip"
    part = args.out_dir / "2024_10m_cdls.zip.part"

    if dest.exists():
        print(json.dumps({"status": "ALREADY_EXISTS", "file": str(dest), "size_bytes": dest.stat().st_size}))
        return

    existing = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={existing}-"} if existing > 0 else {}
    for attempt in range(1, 4):
        try:
            with requests.get(URL, headers=headers, stream=True, timeout=(15, 120)) as r:
                r.raise_for_status()
                mode = "ab" if r.status_code == 206 else "wb"
                with part.open(mode) as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            part.replace(dest)
            print(json.dumps({"status": "DOWNLOADED", "file": str(dest), "sha256": sha256_file(dest)}))
            return
        except Exception as e:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


if __name__ == "__main__":
    main()
