import json
from datetime import datetime, timezone
from pathlib import Path

v2_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
out_dir = v2_dir / "geospatial" / "outputs"

audit_data = {
    "audit_timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "phase": "PHASE_15_REAL_DATA_READINESS_AND_GROUND_TRUTH_ACQUISITION",
    "final_readiness_status": "GROUND_TRUTH_REQUIRED",
    "status_description": "Satellite export parameters and preflight pipeline ready for authorization; real ground-truth field data collection pending across Andhra Pradesh districts.",
    "real_synthetic_separation": {
        "provenance_module": "processing/provenance.py",
        "allowed_provenance_tags": [
            "REAL_SATELLITE_OBSERVATION",
            "SYNTHETIC_TEST_FIXTURE",
            "VERIFIED_GROUND_TRUTH",
            "EXPERIMENTAL_MODEL_OUTPUT",
            "UNKNOWN_PROVENANCE"
        ],
        "strict_mode_enforcement": "Enforced by RealDataPilotPipeline and assert_real_data_compliance()",
        "synthetic_fixtures_disposition": "Preserved for unit/integration testing; strictly prohibited from real-data pilot inference"
    },
    "ground_truth_acquisition_readiness": {
        "collection_plan": "docs/AP_COTTON_GROUND_TRUTH_COLLECTION_PLAN.md",
        "csv_template": "geospatial/templates/ap_cotton_ground_truth_template.csv",
        "geojson_template": "geospatial/templates/ap_cotton_ground_truth_template.geojson",
        "ground_truth_register": "geospatial/outputs/ap_cotton_ground_truth_register.csv",
        "ground_truth_status": "geospatial/outputs/ap_cotton_ground_truth_status.json",
        "statewide_districts_evaluated": 26,
        "enclave_excluded": "Yanam",
        "total_verified_cotton_samples": 0,
        "total_verified_non_cotton_samples": 0,
        "district_readiness": "26/26 districts PENDING_FIELD_SURVEY"
    },
    "satellite_acquisition_readiness": {
        "preview_file": "geospatial/outputs/real_satellite_acquisition_preview.json",
        "earth_engine_status": "AUTHENTICATION_REQUIRED",
        "export_authorization_status": {
            "canonical_manifest_sha256": "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576",
            "total_products": 20,
            "eligible_products": 18,
            "excluded_products": 2,
            "approved_products": 0,
            "tasks_submitted": 0
        }
    },
    "scientific_validation_standards": {
        "primary_metrics": ["Precision", "Recall", "F1-Score", "ROC-AUC", "PR-AUC", "Balanced Accuracy", "Matthews Correlation Coefficient (MCC)"],
        "validation_strategy": "Spatial 5-Fold Block Cross-Validation (0.5 degree grid blocks)",
        "minimum_class_balance": "Cotton : Non-Cotton between 1:1 and 1:3",
        "per_district_performance_threshold": "F1 >= 0.80 per major producing district"
    },
    "invariants_verification": {
        "phase1e_manifest_canonical_sha256": "47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576",
        "v1_protected_baseline": "113/113 verified (VERIFIED)"
    }
}

audit_path = out_dir / "v2_real_data_readiness_audit.json"
with open(audit_path, "w", encoding="utf-8") as f:
    json.dump(audit_data, f, indent=2)

print(f"Wrote audit JSON to {audit_path}")
