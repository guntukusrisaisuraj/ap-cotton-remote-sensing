"""Verify 2024_10m_cdls.zip integrity via ZipFile.testzip()."""
import argparse
import json
import zipfile
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("zip_path", type=Path)
    args = p.parse_args()
    with zipfile.ZipFile(args.zip_path, "r") as zf:
        bad = zf.testzip()
        tifs = [n for n in zf.namelist() if n.lower().endswith(".tif")]
    print(json.dumps({"zip_ok": bad is None, "bad_member": bad, "tif_members": tifs}, indent=2))
    if bad is not None:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
