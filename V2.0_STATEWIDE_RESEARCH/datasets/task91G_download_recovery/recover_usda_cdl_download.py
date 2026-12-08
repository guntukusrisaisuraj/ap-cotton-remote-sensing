"""Task 91G: Safe HTTP Range recovery for 2024_10m_cdls.zip.part."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path
import requests

OFFICIAL_URL = "https://www.nass.usda.gov/sites/default/files/Research_and_Science/Cropland/Release/datasets/2024_10m_cdls.zip"
DEFAULT_PART = Path(__file__).resolve().parents[1] / "task91E_usda_cdl_2024_native_10m" / "raw" / "2024_10m_cdls.zip.part"
EXPECTED_TOTAL = 8987241784


def validate_206_headers(status_code: int, content_range: str | None, expected_offset: int) -> None:
    if status_code == 200:
        raise RuntimeError("Server returned HTTP 200 instead of 206; stopping without modifying .part file.")
    if status_code != 206:
        raise RuntimeError(f"Expected HTTP 206, got {status_code}.")
    if not content_range or not content_range.startswith(f"bytes {expected_offset}-"):
        raise RuntimeError(f"Invalid Content-Range '{content_range}' for offset {expected_offset}.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def recover_download(part_path: Path, expected_total: int = EXPECTED_TOTAL, dry_run: bool = False) -> dict:
    if not part_path.exists():
        raise FileNotFoundError(f"Partial file not found: {part_path}")
    dest_path = part_path.with_suffix("")  # removes .part -> .zip
    if dest_path.exists():
        raise FileExistsError(f"Complete archive already exists: {dest_path}")

    existing = part_path.stat().st_size
    if dry_run:
        return {"mode": "DRY_RUN", "part_file": str(part_path), "existing_bytes": existing, "remaining_bytes": expected_total - existing}

    with requests.get(OFFICIAL_URL, headers={"Range": f"bytes={existing}-"}, stream=True, timeout=(15, 120)) as r:
        validate_206_headers(r.status_code, r.headers.get("Content-Range"), existing)
        with part_path.open("ab") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

    if part_path.stat().st_size != expected_total:
        raise RuntimeError(f"Incomplete size: {part_path.stat().st_size} != {expected_total}")

    part_path.replace(dest_path)
    with zipfile.ZipFile(dest_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"ZIP integrity failed on member: {bad}")

    return {"status": "RECOVERED_AND_VERIFIED", "file": str(dest_path), "size_bytes": dest_path.stat().st_size, "sha256": sha256_file(dest_path)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--part-file", type=Path, default=DEFAULT_PART)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    print(json.dumps(recover_download(args.part_file, dry_run=args.dry_run), indent=2))


if __name__ == "__main__":
    main()
