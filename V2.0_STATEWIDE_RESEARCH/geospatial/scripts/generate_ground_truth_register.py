import csv
import json
from datetime import datetime, timezone
from pathlib import Path

districts_26 = [
    'Alluri Sitharama Raju', 'Anakapalli', 'Anantapur', 'Annamayya', 'Bapatla',
    'Chittoor', 'Dr. B.R. Ambedkar Konaseema', 'East Godavari', 'Eluru', 'Guntur',
    'Kakinada', 'Krishna', 'Kurnool', 'NTR', 'Nandyal', 'Palnadu',
    'Parvathipuram Manyam', 'Prakasam', 'Sri Potti Sriramulu Nellore', 'Sri Sathya Sai',
    'Srikakulam', 'Tirupati', 'Visakhapatnam', 'Vizianagaram', 'West Godavari', 'YSR'
]

seasons = ['KHARIF_2020', 'KHARIF_2021', 'KHARIF_2022', 'KHARIF_2023', 'KHARIF_2024']

register_rows = []
for d in sorted(districts_26):
    for s in seasons:
        register_rows.append({
            'district_name': d,
            'crop_season': s,
            'verified_cotton_samples': 0,
            'verified_non_cotton_samples': 0,
            'preliminary_samples': 0,
            'collection_status': 'PENDING_FIELD_SURVEY',
            'target_sample_size': 500,
            'primary_survey_method': 'GPS_FIELD_APP_AND_CCE',
            'responsible_agency': 'AP_DEPT_OF_AGRICULTURE_AND_DES',
            'readiness_for_training': 'INSUFFICIENT_DATA'
        })

out_dir = Path(r'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs')
reg_csv_path = out_dir / 'ap_cotton_ground_truth_register.csv'
with open(reg_csv_path, 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=list(register_rows[0].keys()))
    writer.writeheader()
    writer.writerows(register_rows)

print(f'Wrote {len(register_rows)} rows to {reg_csv_path}')

status_json = {
    'audit_timestamp_utc': datetime.now(timezone.utc).isoformat(),
    'overall_ground_truth_status': 'GROUND_TRUTH_REQUIRED',
    'statewide_districts_evaluated': 26,
    'enclave_excluded': 'Yanam (Puducherry UT)',
    'seasons_monitored': seasons,
    'total_verified_cotton_samples_ap': 0,
    'total_verified_non_cotton_samples_ap': 0,
    'total_candidate_samples_ap': 0,
    'xinjiang_samples_disposition': {
        'total_samples': 2983,
        'location': 'Aksu / Alaer, Xinjiang, China (lat 40-42 N, lon 80-82 E)',
        'ap_spatial_overlap_percentage': 0.0,
        'classification': 'SYNTHETIC_TEST_FIXTURE_ONLY',
        'real_training_eligible': False
    },
    'district_readiness_summary': {
        'districts_ready_for_real_training': 0,
        'districts_pending_collection': 26
    },
    'minimum_requirements_for_real_model_training': {
        'min_samples_per_district': 100,
        'min_statewide_samples': 2500,
        'cotton_non_cotton_ratio': '1:1 to 1:3 balanced',
        'validation_protocol': 'Spatial 5-Fold Block Cross-Validation (0.5 deg blocks)',
        'mandated_fields': [
            'sample_id', 'latitude', 'longitude', 'crop_type',
            'verification_status', 'survey_date', 'crop_season',
            'district_name', 'source_organization', 'license_type'
        ]
    }
}

status_json_path = out_dir / 'ap_cotton_ground_truth_status.json'
with open(status_json_path, 'w', encoding='utf-8') as f:
    json.dump(status_json, f, indent=2)

print(f'Wrote status JSON to {status_json_path}')
