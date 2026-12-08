"""Task 91F: Corrected USDA 2024 10m CDL downloader with --check-url verification."""
import argparse
import hashlib
import json
import time
from pathlib import Path
import requests

OFFICIAL_URL = "https://www.nass.usda.gov/sites/default/files/Research_and_Science/Cropland/Release/datasets/2024_10m_cdls.zip"


def check_url(url: str = OFFICIAL_URL) -> dict:
    r = requests.head(url, allow_redirects=True, timeout=20)
    if r.status_code in (405, 501):
        r = requests.get(url, headers={"Range": "bytes=0-1023"}, allow_redirects=True, timeout=20)
    ct = r.headers.get("Content-Type", "")
    is_html = "text/html" in ct.lower()
    ok = r.status_code in (200, 206) and not is_html
    return {
        "status": "URL_VERIFIED_DOWNLOAD_READY" if ok else ("URL_NOT_FOUND" if r.status_code == 404 else "URL_CHECK_FAILED"),
        "http_status": r.status_code,
        "content_type": ct,
        "content_length": r.headers.get("Content-Length"),
        "content_range": r.headers.get("Content-Range"),
    }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check-url", action="store_true")
    p.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent / "raw")
    args = p.parse_args()

    if args.check_url:
        res = check_url(OFFICIAL_URL)
        print(json.dumps(res, indent=2))
        if res["status"] != "URL_VERIFIED_DOWNLOAD_READY":
            raise SystemExit(1)
        return

    args.out_dir.mkdir(parents=True, exist_ok=True)
    dest = args.out_dir / "2024_10m_cdls.zip"
    part = args.out_dir / "2024_10m_cdls.zip.part"
    if dest.exists():
        print(json.dumps({"status": "ALREADY_EXISTS", "file": str(dest)}))
        return

    existing = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={existing}-"} if existing > 0 else {}
    for attempt in range(1, 4):
        try:
            with requests.get(OFFICIAL_URL, headers=headers, stream=True, timeout=(15, 120)) as r:
                r.raise_for_status()
                mode = "ab" if r.status_code == 206 else "wb"
                with part.open(mode) as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            part.replace(dest)
            print(json.dumps({"status": "DOWNLOADED", "file": str(dest), "sha256": sha256_file(dest)}))
            return
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


if __name__ == "__main__":
    main()
