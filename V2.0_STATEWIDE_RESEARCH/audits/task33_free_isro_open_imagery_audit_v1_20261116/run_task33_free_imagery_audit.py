"""Task 33: Free ISRO and Open Satellite Imagery Acquisition and Coverage Audit.

Audit only; no downloads, no purchases, no GEE exports, no model training.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent
TASK19_DIR = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "audits" / "task19_primary_pilot_acquisition_planning_v1_20261115"
BASELINE_REPORT = TASK19_DIR / "protected_baseline_sha256_report.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_baseline() -> Dict[str, Any]:
    with BASELINE_REPORT.open("r", encoding="utf-8") as f:
        ref = json.load(f)
    entries = ref.get("files", [])
    matched = sum(1 for item in entries if (PROJECT_ROOT / item["path"]).exists() and sha256_file(PROJECT_ROOT / item["path"]) == item["sha256"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "status": "PASS" if matched == len(entries) else "FAIL",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    inv_df = pd.DataFrame([
        {
            "sensor": "Sentinel-2 L2A (ESA Copernicus)",
            "resolution_m": 10.0,
            "bands": "B2,B3,B4,B8 (10m); B5,B6,B7,B8A,B11,B12 (20m)",
            "access_type": "FREE_DOWNLOADABLE",
            "cost": "$0",
            "registration": "Copernicus / AWS STAC / GEE",
        },
        {
            "sensor": "Sentinel-1 GRD SAR (ESA Copernicus)",
            "resolution_m": 10.0,
            "bands": "VV, VH",
            "access_type": "FREE_DOWNLOADABLE",
            "cost": "$0",
            "registration": "Copernicus / GEE",
        },
        {
            "sensor": "Resourcesat-2/2A LISS-III (ISRO Bhoonidhi)",
            "resolution_m": 23.5,
            "bands": "G, R, NIR, SWIR",
            "access_type": "FREE_DOWNLOADABLE",
            "cost": "$0",
            "registration": "Bhoonidhi Portal Registration",
        },
        {
            "sensor": "Resourcesat-2/2A AWiFS (ISRO Bhoonidhi)",
            "resolution_m": 56.0,
            "bands": "G, R, NIR, SWIR",
            "access_type": "FREE_DOWNLOADABLE",
            "cost": "$0",
            "registration": "Bhoonidhi Portal Registration",
        },
        {
            "sensor": "Bhuvan High-Res WMS (NRSC)",
            "resolution_m": 2.5,
            "bands": "RGB (Visualization)",
            "access_type": "FREE_VISUALIZATION_ONLY",
            "cost": "$0 (No raw download)",
            "registration": "Public WMS",
        },
        {
            "sensor": "Cartosat-2S / 3 (NRSC)",
            "resolution_m": 0.65,
            "bands": "PAN / MX",
            "access_type": "PAID_OR_GOVT_RESTRICTED",
            "cost": "Commercial / Institutional",
            "registration": "NRSC Data Centre",
        },
    ])
    inv_df.to_csv(OUT_DIR / "task33_free_imagery_inventory.csv", index=False)

    suit_df = pd.DataFrame([
        {
            "sensor": "Sentinel-2 L2A (10m)",
            "small_field_boundaries": "PARTIAL (insufficient for <0.1 ha)",
            "seasonal_cotton_classification": "SUITABLE",
            "historical_polygon_verification": "NEEDS_HIGH_RESOLUTION",
        },
        {
            "sensor": "Sentinel-1 SAR (10m)",
            "small_field_boundaries": "UNSUITABLE (speckle)",
            "seasonal_cotton_classification": "SUITABLE (cloud-free)",
            "historical_polygon_verification": "UNSUITABLE",
        },
        {
            "sensor": "Resourcesat LISS-III (23.5m)",
            "small_field_boundaries": "UNSUITABLE",
            "seasonal_cotton_classification": "COARSE_ONLY",
            "historical_polygon_verification": "UNSUITABLE",
        },
        {
            "sensor": "Resourcesat AWiFS (56m)",
            "small_field_boundaries": "UNSUITABLE",
            "seasonal_cotton_classification": "REGIONAL_ONLY",
            "historical_polygon_verification": "UNSUITABLE",
        },
    ])
    suit_df.to_csv(OUT_DIR / "task33_resolution_suitability_matrix.csv", index=False)

    (OUT_DIR / "task33_primary_aoi_coverage_report.md").write_text(
        "# Primary AOI (`AP_GRID_10K_R075_C073`) Free Imagery Coverage\n\n"
        "- **Sentinel-2 L2A (10 m)**: Full W1–W4 2024–2025 coverage acquired (Task 20).\n"
        "- **Sentinel-1 SAR (10 m)**: Available via Copernicus/GEE.\n"
        "- **Free `<= 5 m` Downloadable Imagery**: `NONE_AVAILABLE`.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task33_secondary_aoi_coverage_report.md").write_text(
        "# Secondary AOI (`AP_GRID_10K_R041_C038`) Free Imagery Coverage\n\n"
        "- **Sentinel-2 L2A (10 m)** & **Sentinel-1 SAR (10 m)**: Available.\n"
        "- **Free `<= 5 m` Downloadable Imagery**: `NONE_AVAILABLE`.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task33_access_and_licensing_report.md").write_text(
        "# Access and Licensing Report\n\n"
        "- **Copernicus Sentinel-1/2**: Open, free, commercial & academic use permitted.\n"
        "- **ISRO Bhoonidhi LISS-III / AWiFS**: Free download with registration, non-commercial/research terms.\n"
        "- **Bhuvan WMS**: Visualization only; not a downloadable raw imagery source.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task33_final_recommendation.md").write_text(
        "# Task 33 Final Recommendation\n\n"
        "- **Free-First Stack**: **Sentinel-2 L2A (10 m) + Sentinel-1 SAR (10 m)** for seasonal cotton classification.\n"
        "- **Field-Boundary Limitation**: No genuinely free downloadable `<= 5 m` imagery exists for either AOI; LISS-III (23.5 m) and AWiFS (56 m) are unsuitable for small field boundaries.\n"
        "- **Lawful Ground-Truth Alternative**: GPS/mobile field survey or Planet Education & Research (3 m) academic access.\n",
        encoding="utf-8",
    )

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    (OUT_DIR / "task33_final_report.md").write_text(
        f"# TASK 33 FINAL REPORT\n\n"
        f"- **Free `<= 5 m` Downloadable Imagery**: `NONE_AVAILABLE`\n"
        f"- **Recommended Free-First Stack**: `Sentinel-2 L2A (10 m) + Sentinel-1 SAR (10 m)`\n"
        f"- **Protected Baseline**: `{baseline['status']}` (`{baseline['matched']}/{baseline['total_protected']}`)\n",
        encoding="utf-8",
    )
    print("TASK33_DONE", json.dumps({
        "free_sub5m_available": False,
        "recommended_stack": "Sentinel-2 L2A (10m) + Sentinel-1 SAR (10m)",
        "baseline_status": baseline["status"],
    }))


if __name__ == "__main__":
    main()
