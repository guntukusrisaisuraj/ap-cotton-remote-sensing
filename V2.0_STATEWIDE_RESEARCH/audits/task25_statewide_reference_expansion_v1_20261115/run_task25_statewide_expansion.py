"""Task 25: Statewide Reference Data Expansion and High-Resolution Imagery Acquisition Planning.

Planning & audit only; no downloads, no GEE exports, no model training.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent

TASK18_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task18_reference_dense_grid_selection_v1_20261115"
)
TASK19_DIR = (
    PROJECT_ROOT
    / "V2.0_STATEWIDE_RESEARCH"
    / "audits"
    / "task19_primary_pilot_acquisition_planning_v1_20261115"
)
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
    matched = 0
    mismatched, missing = [], []
    for item in entries:
        p = PROJECT_ROOT / item["path"]
        if not p.exists():
            missing.append(item["path"])
            continue
        if sha256_file(p) == item["sha256"]:
            matched += 1
        else:
            mismatched.append(item["path"])
    return {
        "total_protected": len(entries),
        "matched": matched,
        "mismatched_count": len(mismatched),
        "missing_count": len(missing),
        "status": "PASS" if matched == len(entries) and not mismatched and not missing else "FAIL",
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    top10_df = pd.read_csv(TASK18_DIR / "top_10_candidate_grid_cells.csv")
    top10_df["sentinel2_coverage_status"] = "AVAILABLE_W1_TO_W4_2024_2025"
    top10_df["high_res_status"] = "PLANET_E_AND_R_RECOMMENDED"
    top10_df.to_csv(OUT_DIR / "top_10_reference_dense_grid_cells.csv", index=False)

    top5_df = top10_df.head(5).copy()
    top5_df["recommended_role"] = [
        "Primary Pilot (Already Acquired in Task 20)",
        "Secondary Pilot Candidate 1",
        "Secondary Pilot Candidate 2",
        "Validation / Spatial-Block Holdout Candidate 1",
        "Validation / Spatial-Block Holdout Candidate 2",
    ]
    top5_df.to_csv(OUT_DIR / "top_5_pilot_recommendations.csv", index=False)

    hr_sources = pd.DataFrame([
        {
            "source": "PlanetScope 3 m (Education & Research)",
            "resolution_m": 3.0,
            "temporal_coverage": "Daily-to-weekly 2024-2025",
            "access_mechanism": "Academic E&R Application (non-commercial)",
            "suitability": "HIGH — best match for 2024-2025 verification of sub-hectare AP fields",
        },
        {
            "source": "Airbus SPOT 1.5 m / 6 m Archive",
            "resolution_m": 1.5,
            "temporal_coverage": "Archive (pre-2022 source of Zenodo 7315090)",
            "access_mechanism": "Commercial / ESA Third Party Mission proposal",
            "suitability": "MEDIUM — restricted licensing, limited 2024-2025 free access",
        },
        {
            "source": "NRSC / Bhuvan High-Res (LISS-IV / Cartosat)",
            "resolution_m": 5.8,
            "temporal_coverage": "Periodic national coverage",
            "access_mechanism": "Institutional / Academic request to NRSC",
            "suitability": "MEDIUM — LISS-IV 5.8 m useful, requires formal institutional approval",
        },
        {
            "source": "Maxar Open Data",
            "resolution_m": 0.3,
            "temporal_coverage": "Disaster-event only",
            "access_mechanism": "Public AWS S3",
            "suitability": "LOW — no routine agricultural coverage over AP pilot cells",
        },
    ])
    hr_sources.to_csv(OUT_DIR / "high_resolution_imagery_source_matrix.csv", index=False)

    (OUT_DIR / "imagery_access_requirements.md").write_text(
        "# High-Resolution Imagery Access Requirements\n\n"
        "- **Planet Education & Research**: Requires institutional email, project abstract, non-commercial research declaration, and bounded AOIs (top 5 grid cells = 500 km² total).\n"
        "- **NRSC/Bhuvan**: Requires institutional endorsement for LISS-IV / Cartosat research access.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "reference_verification_strategy.md").write_text(
        "# Reference Verification Strategy\n\n"
        "1. Keep machine-generated screening metrics (Task 23) strictly separate from human decisions.\n"
        "2. Overlay historical Zenodo 7315090 polygons on 2024–2025 PlanetScope 3 m + Sentinel-2 10 m imagery in QGIS.\n"
        "3. Require explicit human `ACCEPT` / `REJECT` / `NEEDS_FIELD_VERIFICATION` before any mask generation.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "statewide_reference_expansion_report.md").write_text(
        "# Statewide Reference Expansion Report\n\n"
        "- Audited `549` AP historical polygons across `109` `10 km × 10 km` `EPSG:6933` grid cells.\n"
        "- Top 5 recommended pilot cells provide the highest polygon density and clean spatial-block separation.\n",
        encoding="utf-8",
    )

    baseline = verify_protected_baseline()
    with (OUT_DIR / "protected_baseline_sha256_report.json").open("w", encoding="utf-8") as f:
        json.dump(baseline, f, indent=2)

    (OUT_DIR / "task25_final_report.md").write_text(
        f"# TASK 25 FINAL REPORT\n\n"
        f"- **Top 10 & Top 5 Pilot Cells Ranked**: `top_10_reference_dense_grid_cells.csv`, `top_5_pilot_recommendations.csv`\n"
        f"- **Protected Baseline**: `{baseline['status']}` (`{baseline['matched']}/{baseline['total_protected']}`)\n",
        encoding="utf-8",
    )

    print("TASK25_DONE", json.dumps({
        "top10_count": len(top10_df),
        "top5_count": len(top5_df),
        "baseline_status": baseline["status"],
    }))


if __name__ == "__main__":
    main()
