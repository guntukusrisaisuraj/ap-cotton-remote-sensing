import csv
from pathlib import Path

fields = [
    "sample_id", "field_id", "crop_type", "verification_status",
    "latitude", "longitude", "tile_id", "temporal_window",
    "survey_date", "acquisition_start_date", "acquisition_end_date",
    "is_temporally_compatible", "is_spatially_contained",
    "field_coverage_pct", "valid_pixel_pct", "match_status",
    "rejection_reason", "spatial_split_group"
]

out_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs")
report_csv = out_dir / "ap_field_satellite_match_report.csv"

# Example demonstration records representing the audit state:
# 1. Pilot demonstration sample
# 2. Xinjiang synthetic sample (rejected due to spatial mismatch)
rows = [
    {
        "sample_id": "AP_GT_SAMPLE_000001",
        "field_id": "FIELD_KURNOOL_001",
        "crop_type": "COTTON",
        "verification_status": "VERIFIED_COTTON",
        "latitude": 15.828125,
        "longitude": 78.037109,
        "tile_id": "AP_TILE_R0036_C0019",
        "temporal_window": "WINDOW_A",
        "survey_date": "2023-10-15",
        "acquisition_start_date": "2020-09-01",
        "acquisition_end_date": "2020-09-30",
        "is_temporally_compatible": False,
        "is_spatially_contained": True,
        "field_coverage_pct": 100.0,
        "valid_pixel_pct": 100.0,
        "match_status": "TEMPORAL_MISMATCH",
        "rejection_reason": "Survey date 2023-10-15 exceeds 45 days tolerance from 2020-09-30 (1110 days delta)",
        "spatial_split_group": "TRAIN"
    },
    {
        "sample_id": "XINJIANG_FIXTURE_0001",
        "field_id": "FIELD_XINJIANG_001",
        "crop_type": "COTTON",
        "verification_status": "PRELIMINARY_CANDIDATE",
        "latitude": 40.521800,
        "longitude": 81.284500,
        "tile_id": "AP_TILE_R0036_C0019",
        "temporal_window": "WINDOW_A",
        "survey_date": "2020-09-15",
        "acquisition_start_date": "2020-09-01",
        "acquisition_end_date": "2020-09-30",
        "is_temporally_compatible": True,
        "is_spatially_contained": False,
        "field_coverage_pct": 0.0,
        "valid_pixel_pct": 100.0,
        "match_status": "SPATIAL_MISMATCH",
        "rejection_reason": "Sample outside tile coordinates (77.85, 15.65, 78.25, 16.05) - Xinjiang coordinate detected",
        "spatial_split_group": "UNASSIGNED"
    }
]

with open(report_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated match report: {report_csv} ({len(rows)} rows)")
