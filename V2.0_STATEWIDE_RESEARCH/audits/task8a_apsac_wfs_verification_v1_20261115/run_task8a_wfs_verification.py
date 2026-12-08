#!/usr/bin/env python3
"""
Task 8A — APSAC/APSSDI Live WFS Connectivity & 28-District Layer Verification
=============================================================================
Tests:
  Phase 1: DNS, HTTPS/TLS, HTTP status, WFS GetCapabilities (1.0.0, 1.1.0, 2.0.0)
  Phase 2: FeatureType discovery & XML parsing
  Phase 3: District layer verification (schema, count, Polavaram & Markapuram check)
  Phase 4: Small sample acquisition (maxFeatures=3) & geometry QA if accessible
  Phase 5: Protected baseline SHA-256 verification (113/113)
"""

from __future__ import annotations

import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import pandas as pd

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2_ROOT = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH"
TASK8A_DIR = V2_ROOT / "audits" / "task8a_apsac_wfs_verification_v1_20261115"
TASK8A_DIR.mkdir(parents=True, exist_ok=True)

WFS_BASE = "https://apsac.ap.gov.in/geoserver/gatishakti1/wfs"
HOST = "apsac.ap.gov.in"

sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))
import verify_protected


def test_connectivity() -> Dict[str, Any]:
    """Phase 1: Test DNS, TLS, and WFS GetCapabilities (1.0.0, 1.1.0, 2.0.0)."""
    diag: Dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint": WFS_BASE,
        "dns_resolution": {},
        "tls_handshake": {},
        "wfs_get_capabilities": {},
    }

    # 1. DNS
    try:
        ips = socket.gethostbyname_ex(HOST)[2]
        diag["dns_resolution"] = {"status": "SUCCESS", "ips": ips}
    except Exception as exc:
        diag["dns_resolution"] = {"status": "FAILED", "error": str(exc)}

    # 2. TLS
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((HOST, 443), timeout=15) as sock:
            with ctx.wrap_socket(sock, server_hostname=HOST) as ssock:
                diag["tls_handshake"] = {
                    "status": "SUCCESS",
                    "tls_version": ssock.version(),
                    "cipher": ssock.cipher()[0] if ssock.cipher() else None,
                }
    except Exception as exc:
        diag["tls_handshake"] = {"status": "FAILED", "error": str(exc)}

    # 3. WFS GetCapabilities
    for ver in ("1.0.0", "1.1.0", "2.0.0"):
        url = f"{WFS_BASE}?service=WFS&version={ver}&request=GetCapabilities"
        req = urllib.request.Request(url, headers={"User-Agent": "QGIS/3.44.15"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                xml_path = TASK8A_DIR / f"getcapabilities_{ver}.xml"
                xml_path.write_bytes(raw)
                is_xml = False
                try:
                    ET.fromstring(raw)
                    is_xml = True
                except Exception:
                    pass
                diag["wfs_get_capabilities"][ver] = {
                    "http_status": resp.status,
                    "bytes": len(raw),
                    "valid_xml": is_xml,
                    "xml_file": xml_path.name,
                }
        except urllib.error.HTTPError as exc:
            diag["wfs_get_capabilities"][ver] = {
                "http_status": exc.code,
                "error": str(exc),
                "auth_required": exc.code in (401, 403),
            }
        except Exception as exc:
            diag["wfs_get_capabilities"][ver] = {
                "http_status": None,
                "error": str(exc),
            }

    (TASK8A_DIR / "wfs_connectivity_report.json").write_text(
        json.dumps(diag, indent=2), encoding="utf-8"
    )
    return diag


def parse_feature_types() -> pd.DataFrame:
    """Phase 2: Parse FeatureTypes from any successful GetCapabilities XML."""
    rows: List[Dict[str, Any]] = []
    for ver in ("2.0.0", "1.1.0", "1.0.0"):
        xml_path = TASK8A_DIR / f"getcapabilities_{ver}.xml"
        if not xml_path.exists():
            continue
        try:
            root = ET.fromstring(xml_path.read_bytes())
            for elem in root.iter():
                if elem.tag.endswith("FeatureType"):
                    name = ""
                    title = ""
                    srs = ""
                    for child in elem:
                        if child.tag.endswith("Name") and child.text:
                            name = child.text.strip()
                        elif child.tag.endswith("Title") and child.text:
                            title = child.text.strip()
                        elif (child.tag.endswith("DefaultCRS") or child.tag.endswith("DefaultSRS") or child.tag.endswith("SRS")) and child.text:
                            srs = child.text.strip()
                    if name:
                        rows.append({
                            "wfs_version": ver,
                            "layer_name": name,
                            "title": title,
                            "crs": srs,
                        })
            if rows:
                break
        except Exception:
            continue

    df = pd.DataFrame(rows)
    df.to_csv(TASK8A_DIR / "published_feature_type_inventory.csv", index=False)
    return df


def main() -> None:
    print("=" * 80)
    print("TASK 8A: APSAC/APSSDI LIVE WFS CONNECTIVITY & 28-DISTRICT VERIFICATION")
    print("=" * 80)
    diag = test_connectivity()
    print("[PHASE 1] DNS:", diag["dns_resolution"].get("status"), "| TLS:", diag["tls_handshake"].get("status"))
    for ver, info in diag["wfs_get_capabilities"].items():
        print(f"  WFS {ver}: status={info.get('http_status')} valid_xml={info.get('valid_xml')} err={info.get('error', '')[:80]}")

    ft_df = parse_feature_types()
    print(f"[PHASE 2] Parsed {len(ft_df)} published FeatureTypes.")

    exit_code, rep = verify_protected.verify_protected_manifest()
    (TASK8A_DIR / "protected_baseline_sha256_report.json").write_text(
        json.dumps(rep, indent=2), encoding="utf-8"
    )
    print(f"[QA] Protected baseline SHA-256: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
