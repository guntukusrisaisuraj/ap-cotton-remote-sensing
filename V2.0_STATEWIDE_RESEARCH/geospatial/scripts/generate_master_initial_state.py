import json
from datetime import datetime, timezone
from pathlib import Path

out_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs")
state_file = out_dir / "v2_master_initial_state.json"

state_data = {
    "audit_timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "master_program_status": "V2_FUNCTIONALLY_COMPLETE_MODEL_UNVALIDATED",
    "verified_invariants": {
        "phase1e_manifest_sha256": "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576",
        "v1_protected_baseline": "113/113 files matched (VERIFIED)",
        "eligible_export_products": 18,
        "review_required_products": 2,
        "approved_exports": 0,
        "submitted_ee_tasks": 0,
        "yanam_enclave_excluded": True,
        "xinjiang_samples_restricted_to_synthetic_fixtures": True
    },
    "data_holdings": {
        "verified_cotton_records": 0,
        "verified_non_cotton_records": 0,
        "pending_inspection_records": 0,
        "rejected_records": 0,
        "authentic_sentinel2_scenes": 0,
        "authentic_sentinel1_scenes": 0
    },
    "controlled_pilot_selection": {
        "pilot_verdict": "NO_REAL_DATA_PILOT_REGION_AVAILABLE",
        "priority_1_candidate": "Kurnool (AP_TILE_R0036_C0019)",
        "priority_2_candidate": "Guntur (AP_TILE_R0036_C0028)"
    },
    "model_training_readiness": {
        "readiness_verdict": "MODEL_TRAINING_BLOCKED_GROUND_TRUTH_REQUIRED",
        "models_trained_on_real_data": 0,
        "real_cotton_hectares_reported": 0.0
    },
    "system_architecture": {
        "rest_api_server": "backend/api_server.py (port 8005)",
        "interactive_web_dashboard": "dashboard/index.html (Leaflet)",
        "launch_scripts": ["launch_web_platform.ps1", "launch_dashboard.ps1"]
    }
}

with open(state_file, "w", encoding="utf-8") as f:
    json.dump(state_data, f, indent=2)

print(f"Generated initial state JSON: {state_file}")
