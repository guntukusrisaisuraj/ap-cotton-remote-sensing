"""Resilient CropScape GetCDLFile diagnostic & bounded acquisition (Task 91A)."""
import argparse
import json
import random
import socket
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from rasterio.warp import transform_bounds
import requests

CROPSCAPE_HOST = "nassgeodata.gmu.edu"
CROPSCAPE_URL = f"https://{CROPSCAPE_HOST}/axis2/services/CDLService/GetCDLFile"
DEFAULT_AOI_WGS84 = [-101.90, 33.50, -101.79, 33.59]


def check_tcp(host: str = CROPSCAPE_HOST, port: int = 443, timeout: float = 5.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def parse_return_url(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    for elem in root.iter():
        if elem.tag.endswith("returnURL") and elem.text and elem.text.strip():
            return elem.text.strip()
    raise ValueError("Missing <returnURL>")


def query_cropscape_resilient(req_url: str, connect_timeout: float = 10.0, read_timeout: float = 90.0, max_retries: int = 3) -> dict:
    last_err = None
    for attempt in range(1, min(max_retries, 3) + 1):
        try:
            r = requests.get(req_url, timeout=(connect_timeout, read_timeout))
            r.raise_for_status()
            ret_url = parse_return_url(r.text)
            return {"status": "SERVICE_RESPONSIVE", "attempt": attempt, "return_url": ret_url}
        except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectTimeout) as e:
            last_err = f"TIMEOUT: {type(e).__name__}"
        except (requests.exceptions.ConnectionError, requests.exceptions.HTTPError) as e:
            last_err = f"UNAVAILABLE: {type(e).__name__}"
        except (ET.ParseError, ValueError) as e:
            return {"status": "INVALID_SERVICE_RESPONSE", "attempt": attempt, "error": str(e)}

        if attempt < min(max_retries, 3):
            time.sleep((2 ** (attempt - 1)) + random.uniform(0.1, 0.5))

    status = "SERVICE_TIMEOUT" if last_err and "TIMEOUT" in last_err else "SERVICE_UNAVAILABLE"
    return {"status": status, "attempts": min(max_retries, 3), "error": last_err}


def main():
    p = argparse.ArgumentParser(description="Task 91A Resilient CropScape Diagnostic")
    p.add_argument("--year", type=int, default=2024)
    p.add_argument("--connect-timeout", type=float, default=10.0)
    p.add_argument("--read-timeout", type=float, default=90.0)
    p.add_argument("--max-retries", type=int, default=3)
    p.add_argument("--check-service", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    bbox = transform_bounds("EPSG:4326", "EPSG:5070", *DEFAULT_AOI_WGS84)
    req_url = f"{CROPSCAPE_URL}?year={args.year}&bbox={','.join(f'{v:.2f}' for v in bbox)}"

    if args.dry_run:
        print(json.dumps({"mode": "DRY_RUN", "request_url": req_url, "timeouts": [args.connect_timeout, args.read_timeout]}, indent=2))
        return

    tcp_ok = check_tcp()
    if not tcp_ok:
        print(json.dumps({"tcp_443": False, "status": "SERVICE_UNAVAILABLE"}, indent=2))
        return

    res = query_cropscape_resilient(req_url, args.connect_timeout, args.read_timeout, args.max_retries)
    res["tcp_443"] = True
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
