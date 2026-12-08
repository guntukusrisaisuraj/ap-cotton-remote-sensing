import json
from pathlib import Path
import pandas as pd

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task120_public_reference_alternatives"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    datasets = [
        {
            "dataset": "ESA WorldCereal 2021 (10m)",
            "covers_ap": True,
            "neighbouring_states": True,
            "includes_cotton": False,
            "includes_noncotton": True,
            "year": "2021",
            "resolution": "10m",
            "label_type": "Satellite-derived",
            "license": "CC BY 4.0",
            "access": "Public (Zenodo / GEE / Viewer)",
        },
        {
            "dataset": "SICKLE (Cauvery Delta, Tamil Nadu)",
            "covers_ap": False,
            "neighbouring_states": True,
            "includes_cotton": False,
            "includes_noncotton": True,
            "year": "2018-2021",
            "resolution": "10m S2 + S1 + L8",
            "label_type": "Field-survey verified",
            "license": "Open Research",
            "access": "Public (GitHub: Depanshu-Sani/SICKLE)",
        },
        {
            "dataset": "AgriFieldNet India",
            "covers_ap": False,
            "neighbouring_states": False,
            "includes_cotton": False,
            "includes_noncotton": True,
            "year": "2021-2022",
            "resolution": "10m S2",
            "label_type": "Field-survey verified",
            "license": "CC BY 4.0",
            "access": "Public (Source Cooperative / MLHub)",
        },
        {
            "dataset": "MNCFC FASAL / NRSC Bhuvan",
            "covers_ap": True,
            "neighbouring_states": True,
            "includes_cotton": True,
            "includes_noncotton": True,
            "year": "Multi-year",
            "resolution": "Field points / 10-30m",
            "label_type": "Field points + Satellite-derived",
            "license": "Government / Restricted",
            "access": "Institutional approval required",
        },
    ]
    df = pd.DataFrame(datasets)
    df.to_csv(OUT_DIR / "public_crop_dataset_inventory.csv", index=False)
    df[["dataset", "covers_ap", "neighbouring_states"]].to_csv(OUT_DIR / "ap_geographic_coverage_matrix.csv", index=False)
    df[["dataset", "includes_cotton", "includes_noncotton", "label_type"]].to_csv(OUT_DIR / "cotton_label_availability.csv", index=False)
    df[["dataset", "license", "access"]].to_csv(OUT_DIR / "dataset_accessibility_matrix.csv", index=False)
    df[["dataset", "covers_ap", "includes_cotton", "resolution", "year"]].to_csv(OUT_DIR / "dataset_compatibility_assessment.csv", index=False)

    (OUT_DIR / "ap_satellite_only_strategy.md").write_text("""# AP Satellite-Only & Reference Strategy (Task 120)

- **A. AP-Native Reference Strategy:** No public open-access dataset provides verified AP pixel-level cotton labels. Institutional access to AP e-Panta / MNCFC FASAL is required for supervised cotton training.
- **B. Satellite-Only Fallback:** Use **ESA WorldCereal 2021** (`CC BY 4.0`, `10 m`) to mask active cropland vs. non-cropland and cereals/maize in AP, combined with Task 118's `45-band` AP-native phenology clusters (`UNVERIFIED_EXPLORATORY`) for targeted field verification.
- **C. External Transfer Research:** Use **SICKLE** (Tamil Nadu) and **AgriFieldNet** (North/East India) strictly for smallholder phenology/segmentation benchmarking—never as AP cotton ground truth.
""", encoding="utf-8")

    decision = "PARTIAL_PUBLIC_REFERENCE_ACCESS_REQUIRED"
    (OUT_DIR / "recommended_next_acquisition.json").write_text(json.dumps({
        "decision": decision,
        "verified_ap_cotton_labels": 0,
        "verified_ap_noncotton_labels": 0,
        "public_ap_cropland_mask": "ESA WorldCereal 2021 (CC BY 4.0, no cotton class)",
        "external_indian_benchmarks": ["SICKLE (Tamil Nadu)", "AgriFieldNet (UP/RJ/OD/BR)"],
    }, indent=2), encoding="utf-8")

    (OUT_DIR / "TASK120_PUBLIC_REFERENCE_ALTERNATIVES_REPORT.md").write_text(f"""# TASK 120 — PUBLIC SATELLITE-DERIVED CROP REFERENCE INVESTIGATION

## Final Decision: `{decision}`

- **Verified AP-Native Cotton Labels:** `0`
- **Verified AP-Native Non-Cotton Labels:** `0`
- **Public AP Cropland Mask (No Cotton Class):** **ESA WorldCereal 2021** (`10 m`, `CC BY 4.0`) covers AP for temporary crops, cereals, maize, and irrigation.
- **External Indian Benchmarks:** **SICKLE** (Tamil Nadu, 21 crops, no cotton) and **AgriFieldNet India** (UP/RJ/OD/BR, 13 crops, no cotton).
- **Conclusion:** Supervised AP cotton classification cannot proceed without institutional AP-native cotton labels (e.g., AP e-Panta or MNCFC FASAL).
""", encoding="utf-8")
    print("TASK120_DONE", decision)


if __name__ == "__main__":
    main()
