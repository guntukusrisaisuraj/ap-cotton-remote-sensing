"""Task 32: High-Resolution Imagery Access Readiness and Primary Pilot Acquisition Planning.

Planning & readiness audit only; no external submissions, downloads, or training.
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

    (OUT_DIR / "task32_imagery_access_status.md").write_text(
        "# Task 32 Imagery Access Status\n\n"
        "- **PlanetScope Education & Research**: `NOT_SUBMITTED_PENDING_INSTITUTIONAL_DETAILS`\n"
        "- **Sentinel-2 L2A (`AP_GRID_10K_R075_C073`)**: `ACQUIRED_AND_VERIFIED` (Task 20)\n"
        "- **Secondary Pilot (`AP_GRID_10K_R041_C038`)**: `SELECTED_PENDING_APPROVAL` (Task 26)\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task32_planetscope_application_readiness.md").write_text(
        "# PlanetScope Application Readiness\n\n"
        "- Technical AOI, date range (`2024-06-01` to `2025-01-31`), and non-commercial research scope are ready.\n"
        "- Blocked on institutional details (see `task32_missing_institutional_information.csv`).\n",
        encoding="utf-8",
    )

    pd.DataFrame([
        {"field": "University / Institution Name", "status": "MISSING", "required_for": "Planet E&R"},
        {"field": "University-Issued Email", "status": "MISSING", "required_for": "Planet E&R"},
        {"field": "Principal Investigator / Faculty Supervisor", "status": "MISSING", "required_for": "Planet E&R"},
        {"field": "Institutional Contact Details", "status": "MISSING", "required_for": "Planet E&R"},
        {"field": "Primary AOI (AP_GRID_10K_R075_C073)", "status": "READY", "required_for": "Planet E&R"},
        {"field": "Requested Dates (2024-06-01 to 2025-01-31)", "status": "READY", "required_for": "Planet E&R"},
    ]).to_csv(OUT_DIR / "task32_missing_institutional_information.csv", index=False)

    pd.DataFrame([
        {"parameter": "Spatial Resolution", "requirement": "3.0 m (PlanetScope)"},
        {"parameter": "Spectral Bands", "requirement": "Blue, Green, Red, NIR (4-band or 8-band)"},
        {"parameter": "AOI", "requirement": "AP_GRID_10K_R075_C073 (100 km²)"},
        {"parameter": "Temporal Period", "requirement": "2024-06-01 to 2025-01-31"},
        {"parameter": "Cloud Coverage", "requirement": "<= 10%"},
        {"parameter": "Product Level", "requirement": "Orthorectified Surface Reflectance (L3B)"},
    ]).to_csv(OUT_DIR / "task32_high_resolution_imagery_requirements.csv", index=False)

    (OUT_DIR / "task32_alternative_sources_report.md").write_text(
        "# Alternative High-Resolution Sources\n\n"
        "- **Planet Education & Research**: Application-based academic access (3 m).\n"
        "- **NRSC / Bhuvan (LISS-IV 5.8 m / Cartosat)**: Institutional/academic request.\n"
        "- **Airbus SPOT**: Commercial / ESA TPM proposal.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task32_primary_pilot_acquisition_plan.md").write_text(
        "# Primary Pilot Controlled Acquisition Plan (`AP_GRID_10K_R075_C073`)\n\n"
        "- **AOI**: `AP_GRID_10K_R075_C073` (`10 km × 10 km`, `EPSG:6933`)\n"
        "- **Date Range**: `2024-06-01` to `2025-01-31`\n"
        "- **Processing**: Ingest via `processing/high_resolution/imagery_ingestion.py`, align to `EPSG:6933`, verify `POLY_01`–`POLY_15` in QGIS.\n",
        encoding="utf-8",
    )

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    (OUT_DIR / "task32_final_report.md").write_text(
        f"# TASK 32 FINAL REPORT\n\n"
        f"- **Readiness Status**: `READY_FOR_APPLICATION_PENDING_INSTITUTIONAL_DETAILS`\n"
        f"- **Missing Institutional Fields**: `4` (Institution Name, University Email, PI/Supervisor, Contact Details)\n"
        f"- **Protected Baseline**: `{baseline['status']}` (`{baseline['matched']}/{baseline['total_protected']}`)\n",
        encoding="utf-8",
    )
    print("TASK32_DONE", json.dumps({
        "readiness_status": "READY_FOR_APPLICATION_PENDING_INSTITUTIONAL_DETAILS",
        "missing_institutional_fields": 4,
        "baseline_status": baseline["status"],
    }))


if __name__ == "__main__":
    main()
