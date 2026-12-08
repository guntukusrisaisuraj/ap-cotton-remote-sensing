import json
from pathlib import Path
import pandas as pd

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task119_ap_reference_discovery"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    sources = [
        {
            "source_name": "AP Digital Crop Survey (e-Panta / e-Crop)",
            "institution": "Dept. of Agriculture, Govt. of Andhra Pradesh & NIC",
            "url": "https://karshak.ap.gov.in/",
            "coverage": "Andhra Pradesh (All Districts)",
            "crops": "Cotton, Paddy, Maize, Groundnut, Chilli, Red Gram, Black Gram",
            "year_season": "2024 Kharif & Rabi",
            "resolution": "Parcel / Field-level",
            "format": "Geo-tagged parcel polygon + survey record",
            "crop_identity": "Recorded (field survey + e-KYC)",
            "access": "Restricted (institutional / MoU required for bulk)",
            "suitability": "HIGH (Best AP-native cotton & non-cotton reference)",
        },
        {
            "source_name": "MNCFC FASAL / NRSC Krishi-DSS & KrishiMapper",
            "institution": "MNCFC (MoA&FW) & NRSC (ISRO)",
            "url": "https://ncfc.gov.in/",
            "coverage": "India-wide including Andhra Pradesh",
            "crops": "Cotton, Rice, Wheat, Sugarcane, Pulses",
            "year_season": "Multi-year Kharif/Rabi",
            "resolution": "Field points / 10-30m satellite products",
            "format": "Geo-tagged ground-truth points & crop masks",
            "crop_identity": "Recorded (ground truth) / Satellite-derived",
            "access": "Restricted (Government / Research collaboration)",
            "suitability": "HIGH (Authoritative national framework)",
        },
        {
            "source_name": "DES AgData Portal & UPAg",
            "institution": "Directorate of Economics and Statistics, MoA&FW",
            "url": "https://data.desagri.gov.in/",
            "coverage": "Andhra Pradesh (District-level)",
            "crops": "Cotton(lint), Rice, Maize, Groundnut, Chilli, Pulses",
            "year_season": "Multi-year",
            "resolution": "District aggregate",
            "format": "Tabular CSV/XLS",
            "crop_identity": "Administrative statistics",
            "access": "Public Open",
            "suitability": "LOW for pixel training (useful for district-level sanity checks only)",
        },
        {
            "source_name": "AgriFieldNet India Competition Dataset",
            "institution": "Radiant Earth Foundation / IDinsight",
            "url": "https://source.coop/radiantearth/agrifieldnet-india",
            "coverage": "UP, Rajasthan, Odisha, Bihar (NOT AP)",
            "crops": "13 classes (Rice, Wheat, Maize, Gram, Mustard, etc. - NO Cotton)",
            "year_season": "2021-2022",
            "resolution": "10m Sentinel-2 + Field Boundaries",
            "format": "GeoTIFF + GeoJSON",
            "crop_identity": "Recorded (field survey)",
            "access": "Public Open (CC BY 4.0)",
            "suitability": "LOW for AP cotton (no cotton class, outside AP)",
        },
    ]
    pd.DataFrame(sources).to_csv(OUT_DIR / "ap_crop_reference_source_inventory.csv", index=False)

    cotton_rank = [
        {"rank": 1, "source": "AP Digital Crop Survey (e-Panta / e-Crop)", "score": 9.5, "reason": "Direct AP parcel-level Kharif/Rabi cotton identity"},
        {"rank": 2, "source": "MNCFC FASAL / NRSC KrishiMapper", "score": 8.5, "reason": "Authoritative geo-tagged cotton ground-truth points"},
        {"rank": 3, "source": "DES AgData District Statistics", "score": 3.0, "reason": "Public district totals only; not pixel-level"},
    ]
    pd.DataFrame(cotton_rank).to_csv(OUT_DIR / "cotton_reference_source_ranking.csv", index=False)

    noncotton_rank = [
        {"rank": 1, "source": "AP Digital Crop Survey (e-Panta / e-Crop)", "score": 9.5, "reason": "Verified Paddy, Maize, Groundnut, Chilli, Pulses in AP"},
        {"rank": 2, "source": "MNCFC FASAL / NRSC KrishiMapper", "score": 8.5, "reason": "Multi-crop ground-truth points"},
        {"rank": 3, "source": "AgriFieldNet India", "score": 4.0, "reason": "Open field-level non-cotton crops, but outside AP"},
    ]
    pd.DataFrame(noncotton_rank).to_csv(OUT_DIR / "noncotton_reference_source_ranking.csv", index=False)

    existing_audit = [
        {"dataset": "Task 117 AP Ground Truth Inventory", "classification": "AP-native unverified candidate", "verified_cotton": 0, "verified_noncotton": 0},
        {"dataset": "Task 118 Exploratory Clusters", "classification": "Unsuitable for supervised labels", "verified_cotton": 0, "verified_noncotton": 0},
        {"dataset": "USDA CDL Lubbock 2024 (Tasks 93-116)", "classification": "External-region reference", "verified_cotton": 0, "verified_noncotton": 0},
        {"dataset": "Xinjiang Cotton Samples", "classification": "External-region reference", "verified_cotton": 0, "verified_noncotton": 0},
    ]
    pd.DataFrame(existing_audit).to_csv(OUT_DIR / "existing_project_label_audit.csv", index=False)

    pd.DataFrame([
        {"source": s["source_name"], "access": s["access"], "format": s["format"]} for s in sources
    ]).to_csv(OUT_DIR / "source_accessibility_matrix.csv", index=False)

    (OUT_DIR / "recommended_acquisition_plan.md").write_text("""# Recommended AP Reference Acquisition Plan (Task 119)

1. **Primary Path (AP e-Panta / e-Crop):** Request anonymized parcel-level Kharif 2024 crop-type polygons (Cotton, Paddy, Maize, Groundnut, Chilli, Pulses) for AP pilot 10 km grids via institutional/research MoU with Dept. of Agriculture, Govt. of AP.
2. **Secondary Path (MNCFC / NRSC KrishiMapper):** Request geo-tagged FASAL cotton & non-cotton ground-truth points for AP districts.
3. **Validation Cross-Check (DES AgData):** Use public district-level cotton area statistics (`data.desagri.gov.in`) strictly for aggregate sanity checks, never as pixel labels.
""", encoding="utf-8")

    decision = "PARTIAL_AP_REFERENCE_ACCESS_REQUIRED"
    gap = {
        "decision": decision,
        "verified_ap_cotton_labels": 0,
        "verified_ap_noncotton_labels": 0,
        "unverified_candidate_records": "Pending human-review packs (excluded from supervised training)",
        "external_region_reference_records": "Lubbock 2024 CDL (905,081 cotton px in 20km AOI) & Xinjiang",
    }
    (OUT_DIR / "ap_ground_truth_gap_assessment.json").write_text(json.dumps(gap, indent=2), encoding="utf-8")

    (OUT_DIR / "TASK119_AP_REFERENCE_DISCOVERY_REPORT.md").write_text(f"""# TASK 119 — ANDHRA PRADESH CROP REFERENCE DISCOVERY REPORT

## Final Decision: `{decision}`

- **Verified AP Cotton Labels:** `0`
- **Verified AP Non-Cotton Labels:** `0`
- **Top Authoritative AP Sources Identified:**
  1. **AP Digital Crop Survey (e-Panta / e-Crop)** — Parcel-level Kharif/Rabi crop identity (restricted bulk access).
  2. **MNCFC FASAL / NRSC KrishiMapper** — Geo-tagged national crop ground-truth points (institutional access).
  3. **DES AgData (`data.desagri.gov.in`)** — Public district-level statistics (aggregate sanity checks only).
""", encoding="utf-8")
    print("TASK119_DONE", decision)


if __name__ == "__main__":
    main()
