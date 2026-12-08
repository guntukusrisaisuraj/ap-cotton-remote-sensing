import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

v2_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
out_dir = v2_dir / "geospatial" / "outputs"

cov_df = pd.read_csv(out_dir / "v2_district_detection_coverage.csv")

audit_json = {
    "audit_timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "program_name": "AP Cotton Detection System V2.0",
    "audit_title": "Statewide Cotton Detection Coverage & Root-Cause Gap Audit",
    "summary": {
        "total_current_districts_evaluated": 26,
        "districts_with_frontend_polygons": 2,
        "districts_without_frontend_polygons": 24,
        "enclave_excluded": "Yanam (Puducherry UT)",
        "statewide_grid_tiles_total": 1872
    },
    "root_cause_analysis": {
        "cause_1_backend_data_source": "The React prototype (/api/detect) exclusively queries V1 legacy datasets (PROTOTYPE_V1_CANDIDATES.csv and candidate_review.gpkg), which only contain 128 in-state polygons spanning Kadapa(YSR) (76) and Sri Potti Sriramulu Nellore (52).",
        "cause_2_administrative_boundaries": "The backend_api server loads the 2021 14-entity GeoJSON (13 historical districts + Yanam). The 26 current reorganized districts are defined in V2 crosswalk, but the prototype API does not ingest 26-district boundary vectors.",
        "cause_3_satellite_acquisition_scope": "Only 2 Sentinel-2 scenes exist in the V1 prototype (S2A_T43PHS_20240616 in Kadapa and S2B_T44PLA_20241105 in Nellore). The remaining 24 districts have zero downloaded satellite imagery in the active prototype pipeline.",
        "cause_4_model_distribution_limitations": "The Fast Training Random Forest was trained on Xinjiang/Central Asia cotton points (40-42 N) and produced 0 cotton pixels in AP pilot inference. The 128 displayed polygons are unverified multi-date NDVI persistence candidates, not validated model detections.",
        "cause_5_v2_separation": "V2 master pipeline outputs (e.g., Kurnool AP_TILE_R0036_C0019) are located in V2.0_STATEWIDE_RESEARCH/geospatial/outputs/pipeline_run/ and are not mounted or queried by the prototype backend_api/server.py."
    },
    "district_coverage_status_counts": cov_df["district_coverage_status"].value_counts().to_dict(),
    "district_breakdown": cov_df.to_dict(orient="records"),
    "implementation_recommendations": [
        "1. Do not lower classification thresholds: Zero detections in 24 districts is a data absence issue, not a threshold suppression issue.",
        "2. Multi-district boundary unification: Integrate the 26-district crosswalk into backend_api/server.py so all 26 districts appear in the locations selector.",
        "3. Clear UI Zero-State Display: When an empty district is selected, display 'NO_SATELLITE_DATA' or 'INFERENCE_NOT_RUN' with an informative message explaining that satellite acquisition and ground-truth collection are in progress.",
        "4. Connect V2 Pilot Pipeline Outputs: Bridge the V2 Kurnool pilot outputs (AP_TILE_R0036_C0019) into the prototype API under an explicit 'EXPERIMENTAL_TEST_FIXTURE' toggle.",
        "5. Retain Governance Controls: Strictly preserve the Phase 1E canonical manifest SHA-256 (47bce590...) and V1 protected baseline (113/113)."
    ]
}

audit_path = out_dir / "v2_statewide_detection_gap_audit.json"
with open(audit_path, "w", encoding="utf-8") as f:
    json.dump(audit_json, f, indent=2)

print(f"Generated statewide gap audit JSON: {audit_path}")
