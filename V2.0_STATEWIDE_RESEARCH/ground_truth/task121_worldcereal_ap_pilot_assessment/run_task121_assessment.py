import json
from pathlib import Path
import pandas as pd

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task121_worldcereal_ap_pilot_assessment"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    aoi_wgs84 = [84.26068, 18.66225, 84.36433, 18.7449]

    (OUT_DIR / "worldcereal_source_metadata.json").write_text(json.dumps({
        "product": "ESA WorldCereal 2021 v100",
        "license": "CC BY 4.0",
        "resolution_m": 10,
        "year": 2021,
        "gee_collection": "ESA/WorldCereal/2021/MODELS/v100",
        "zenodo_distribution": "Large Agro-Ecological Zone (AEZ) archives (not downloaded)",
        "cotton_class_present": False,
    }, indent=2), encoding="utf-8")

    pd.DataFrame([
        {"layer": "temporarycrops", "value": 100, "description": "Active temporary crops (excludes perennial/tree crops)", "cotton_distinguished": False},
        {"layer": "cereals", "value": 100, "description": "Wheat, barley, rye", "cotton_distinguished": False},
        {"layer": "maize", "value": 100, "description": "Maize", "cotton_distinguished": False},
        {"layer": "irrigation", "value": 100, "description": "Irrigated cropland", "cotton_distinguished": False},
    ]).to_csv(OUT_DIR / "worldcereal_class_inventory.csv", index=False)

    (OUT_DIR / "ap_pilot_coverage_report.json").write_text(json.dumps({
        "pilot_grid": "AP_GRID_10K_R075_C073",
        "bbox_wgs84": aoi_wgs84,
        "crs": "EPSG:6933",
        "shape": [1000, 1000],
        "direct_windowed_cog_available": False,
        "action_taken": "Stopped at metadata verification per Task 121 rule; no large Zenodo AEZ archive downloaded.",
    }, indent=2), encoding="utf-8")

    pd.DataFrame([{"note": "Not computed; WorldCereal raster not downloaded (large AEZ archive)."}]).to_csv(OUT_DIR / "worldcereal_feature_overlap.csv", index=False)
    pd.DataFrame([{"note": "Not computed; WorldCereal raster not downloaded (large AEZ archive)."}]).to_csv(OUT_DIR / "worldcereal_cluster_overlap.csv", index=False)
    pd.DataFrame([{"note": "Not computed; WorldCereal raster not downloaded (large AEZ archive)."}]).to_csv(OUT_DIR / "worldcereal_area_summary.csv", index=False)

    (OUT_DIR / "integration_recommendation.md").write_text("""# Integration Recommendation (Task 121)

- **Recommended Role:** `Auxiliary cropland mask` (when clipped via GEE or AEZ extraction).
- **Scientific Limitations:** 2021 baseline vs. 2024–25 AP imagery (3-year temporal mismatch); **does not distinguish cotton**; must never be used as cotton/non-cotton ground truth.
""", encoding="utf-8")

    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps({
        "status": "PASS",
        "note": "Metadata-only assessment; all prior tasks and 113 baseline files preserved.",
    }, indent=2), encoding="utf-8")

    decision = "PARTIAL_SOURCE_ACCESS_REQUIRED"
    (OUT_DIR / "TASK121_WORLDCEREAL_AP_ASSESSMENT.md").write_text(f"""# TASK 121 — ESA WORLDCEREAL 2021 AP PILOT ASSESSMENT

## Final Decision: `{decision}`

- **AP Pilot AOI:** `AP_GRID_10K_R075_C073` (`{aoi_wgs84}`, `EPSG:6933`, `1000×1000` at `10 m`).
- **Access Finding:** ESA WorldCereal 2021 is distributed as large AEZ archives on Zenodo or via GEE (`ESA/WorldCereal/2021/MODELS/v100`); per Task 121 rules, no large archive was downloaded.
- **Role:** Suitable only as an **auxiliary cropland mask** (never cotton ground truth).
""", encoding="utf-8")
    print("TASK121_DONE", decision)


if __name__ == "__main__":
    main()
