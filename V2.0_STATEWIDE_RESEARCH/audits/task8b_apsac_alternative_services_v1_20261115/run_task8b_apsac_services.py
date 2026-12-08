#!/usr/bin/env python3
"""
Task 8B — APSAC Alternative WMS/WFS Endpoint Discovery
======================================================
Tests APSSDI WMS and WFS endpoints:
  - Andhra-DistrictBnd (wms, wfs)
  - Andhra-MandalBnd (wms, wfs)
  - Andhra-VillageBnd (wms, wfs)
"""

from __future__ import annotations

import json
import os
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
TASK8B_DIR = V2_ROOT / "audits" / "task8b_apsac_alternative_services_v1_20261115"
TASK8B_DIR.mkdir(parents=True, exist_ok=True)

WORKSPACES = ["Andhra-DistrictBnd", "Andhra-MandalBnd", "Andhra-VillageBnd"]

sys.path.insert(0, str(V2_ROOT / "geospatial" / "scripts"))
import verify_protected


def fetch_url(url: str, timeout: int = 20) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "QGIS/3.44.15"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return {"http_status": resp.status, "bytes": len(raw), "raw": raw, "error": None}
    except urllib.error.HTTPError as exc:
        return {"http_status": exc.code, "bytes": 0, "raw": b"", "error": str(exc)}
    except Exception as exc:
        return {"http_status": None, "bytes": 0, "raw": b"", "error": str(exc)}


def main() -> None:
    print("=" * 80)
    print("TASK 8B: APSAC ALTERNATIVE WMS/WFS ENDPOINT DISCOVERY")
    print("=" * 80)

    results: List[Dict[str, Any]] = []
    layers_found: List[Dict[str, Any]] = []

    for ws in WORKSPACES:
        for svc, ver in (("wms", "1.3.0"), ("wfs", "2.0.0")):
            base = f"https://apsac.ap.gov.in/geoserver/{ws}/{svc}"
            cap_url = f"{base}?service={svc.upper()}&version={ver}&request=GetCapabilities"
            res = fetch_url(cap_url)
            valid_xml = False
            if res["http_status"] == 200 and res["raw"]:
                xml_path = TASK8B_DIR / f"{ws}_{svc}_getcapabilities.xml"
                xml_path.write_bytes(res["raw"])
                try:
                    root = ET.fromstring(res["raw"])
                    valid_xml = True
                    for elem in root.iter():
                        if elem.tag.endswith("Layer") or elem.tag.endswith("FeatureType"):
                            name = ""
                            title = ""
                            for ch in elem:
                                if ch.tag.endswith("Name") and ch.text:
                                    name = ch.text.strip()
                                elif ch.tag.endswith("Title") and ch.text:
                                    title = ch.text.strip()
                            if name:
                                layers_found.append({
                                    "workspace": ws,
                                    "service": svc.upper(),
                                    "layer_name": name,
                                    "title": title,
                                })
                except Exception:
                    pass

            print(f"  {ws}/{svc}: status={res['http_status']} bytes={res['bytes']} valid_xml={valid_xml} err={res['error']}")
            results.append({
                "workspace": ws,
                "service": svc.upper(),
                "endpoint": base,
                "http_status": res["http_status"],
                "bytes": res["bytes"],
                "valid_xml": valid_xml,
                "error": res["error"],
            })

    pd.DataFrame(results).to_csv(TASK8B_DIR / "endpoint_diagnostics.csv", index=False)
    pd.DataFrame(layers_found).to_csv(TASK8B_DIR / "layer_inventory.csv", index=False)

    exit_code, rep = verify_protected.verify_protected_manifest()
    (TASK8B_DIR / "protected_baseline_sha256_report.json").write_text(
        json.dumps(rep, indent=2), encoding="utf-8"
    )
    print(f"[QA] Protected baseline SHA-256: {rep['matched_files']}/{rep['total_entries']} matched, {rep['mismatched_files']} mismatches.")
    print("=" * 80)


if __name__ == "__main__":
    main()
