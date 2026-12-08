"""One-shot, metadata-only Earth Search STAC connectivity diagnostic.

Run with the project's explicit Python 3.12 virtual-environment interpreter.
This utility is separate from phase4_acquisition.py and never opens asset URLs.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter


EXPECTED_PYTHON = Path(
    r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe"
)
ENDPOINT = "https://earth-search.aws.element84.com/v1/search"
EXPECTED_COLLECTION = "sentinel-2-l2a"
TIMEOUT = (10, 30)  # connect, read seconds
MAX_ERROR_BODY_CHARS = 2000
REQUEST_JSON = {
    "collections": [EXPECTED_COLLECTION],
    "bbox": [76.7, 12.6, 84.8, 19.2],
    "datetime": "2026-06-01T00:00:00Z/2026-11-04T23:59:59Z",
    "query": {"eo:cloud_cover": {"lt": 30}},
    "limit": 100,
}
REQUEST_HEADERS = {
    "Accept": "application/geo+json",
    "Content-Type": "application/json",
}


def _safe_exception_text(exc: BaseException) -> str:
    """Keep diagnostics useful without exposing URL user-info or token values."""
    message = str(exc)
    message = re.sub(r"(https?://)[^/@\s]+:[^/@\s]+@", r"\1<redacted>@", message)
    message = re.sub(r"(?i)(token|password|signature)=([^&\s]+)", r"\1=<redacted>", message)
    return message


def _expected_interpreter() -> bool:
    return os.path.normcase(os.path.abspath(sys.executable)) == os.path.normcase(
        os.path.abspath(str(EXPECTED_PYTHON))
    )


def run_once() -> tuple[dict, int]:
    """Issue at most one STAC metadata POST and return a JSON-safe summary."""
    result = {
        "requests_attempted": 0,
        "method": "POST",
        "endpoint": ENDPOINT,
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "requests_version": requests.__version__,
        "timeout_connect_seconds": TIMEOUT[0],
        "timeout_read_seconds": TIMEOUT[1],
        "tls_verification": True,
        "automatic_retries": 0,
        "redirects_followed": False,
        "network_stage_diagnostics": (
            "DNS/TCP/TLS phase timings are not instrumented; only the HTTP result "
            "or Requests exception is reported."
        ),
        "http_status": None,
        "elapsed_seconds": None,
        "content_type": None,
        "stac_structure_valid": None,
        "collection_validation": "not_checked",
        "feature_count": None,
    }
    if not _expected_interpreter():
        result["exception_type"] = "InterpreterMismatch"
        result["exception"] = (
            "Run this diagnostic with the project's explicit venv interpreter: "
            + str(EXPECTED_PYTHON)
        )
        return result, 2

    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=0))
    response = None
    started = time.perf_counter()
    try:
        # This is the script's sole HTTP call. Redirects and adapter retries are disabled.
        result["requests_attempted"] = 1
        response = session.post(
            ENDPOINT,
            json=REQUEST_JSON,
            headers=REQUEST_HEADERS,
            timeout=TIMEOUT,
            verify=True,
            allow_redirects=False,
        )
        result["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        result["http_status"] = response.status_code
        result["content_type"] = response.headers.get("Content-Type")
        if response.status_code != 200:
            result["exception_type"] = "HTTPStatusError"
            result["exception"] = f"STAC endpoint returned HTTP {response.status_code}"
            result["http_error_body"] = _safe_exception_text(
                response.text[:MAX_ERROR_BODY_CHARS]
            )
            result["http_error_body_truncated"] = len(response.text) > MAX_ERROR_BODY_CHARS
            return result, 1

        try:
            body = response.json()
        except (ValueError, requests.exceptions.JSONDecodeError) as exc:
            result["exception_type"] = type(exc).__name__
            result["exception"] = _safe_exception_text(exc)
            return result, 1

        features = body.get("features") if isinstance(body, dict) else None
        valid_structure = (
            isinstance(body, dict)
            and body.get("type") == "FeatureCollection"
            and isinstance(features, list)
            and all(isinstance(item, dict) and item.get("type") == "Feature" for item in features)
        )
        result["stac_structure_valid"] = valid_structure
        if isinstance(features, list):
            result["feature_count"] = len(features)
            collection_values = [item.get("collection") for item in features if isinstance(item, dict)]
            if not features:
                result["collection_validation"] = "not_verifiable_empty_result"
            elif all(value == EXPECTED_COLLECTION for value in collection_values) and len(collection_values) == len(features):
                result["collection_validation"] = "all_items_match_sentinel-2-l2a"
            else:
                result["collection_validation"] = "item_collection_mismatch_or_missing"

        result["stac_response_valid"] = (
            valid_structure
            and result["collection_validation"] in (
                "all_items_match_sentinel-2-l2a",
                "not_verifiable_empty_result",
            )
        )
        result["collection_available"] = (
            True if result["collection_validation"] == "all_items_match_sentinel-2-l2a"
            else None if result["collection_validation"] == "not_verifiable_empty_result"
            else False
        )
        return result, 0 if result["stac_response_valid"] else 1
    except requests.RequestException as exc:
        result["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        result["exception_type"] = type(exc).__name__
        result["exception"] = _safe_exception_text(exc)
        return result, 1
    finally:
        if response is not None:
            response.close()
        session.close()


def main() -> int:
    summary, exit_code = run_once()
    print(json.dumps(summary, ensure_ascii=True, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
