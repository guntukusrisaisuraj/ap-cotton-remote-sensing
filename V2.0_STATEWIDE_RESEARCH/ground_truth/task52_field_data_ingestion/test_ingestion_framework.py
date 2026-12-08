import json
from pathlib import Path
from evidence_validation import validate_survey_row

OUT_DIR = Path(__file__).resolve().parent


def main():
    base_valid = {
        "survey_id": "TEST_001",
        "latitude": "18.74",
        "longitude": "84.30",
        "gps_accuracy_m": "3.2",
        "consent_status": "GRANTED",
        "photo_filenames": "n.jpg;s.jpg;e.jpg;w.jpg;c.jpg",
        "crop_category": "COTTON",
        "geometry_valid": "True",
    }
    cases = {
        "missing_coordinates": {**base_valid, "survey_id": "TEST_002", "latitude": "", "longitude": ""},
        "poor_gps_accuracy": {**base_valid, "survey_id": "TEST_003", "gps_accuracy_m": "12.5"},
        "duplicate_id": {**base_valid, "survey_id": "TEST_001"},
        "missing_photographs": {**base_valid, "survey_id": "TEST_004", "photo_filenames": ""},
        "invalid_geometry": {**base_valid, "survey_id": "TEST_005", "geometry_valid": "False"},
        "missing_consent": {**base_valid, "survey_id": "TEST_006", "consent_status": "DENIED"},
        "unknown_crop_identity": {**base_valid, "survey_id": "TEST_007", "crop_category": "UNKNOWN_UNVERIFIED"},
        "incomplete_record": {"survey_id": ""},
    }

    seen = {"TEST_001"}
    results = {}
    for name, row in cases.items():
        errs = validate_survey_row(row, seen)
        results[name] = {"detected_errors": errs, "passed": len(errs) > 0}

    all_passed = all(v["passed"] for v in results.values())
    out = {"test_data_only": True, "all_tests_passed": all_passed, "cases": results}
    (OUT_DIR / "test_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("TASK52_DONE", json.dumps({"all_tests_passed": all_passed, "num_cases": len(results)}))


if __name__ == "__main__":
    main()
