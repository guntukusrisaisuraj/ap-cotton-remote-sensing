import math
from typing import Dict, List


def validate_survey_row(row: Dict, seen_ids: set, max_gps_m: float = 5.0) -> List[str]:
    errors = []
    sid = str(row.get("survey_id", "")).strip()
    if not sid:
        errors.append("MISSING_SURVEY_ID")
    elif sid in seen_ids:
        errors.append("DUPLICATE_SURVEY_ID")

    try:
        lat = float(row.get("latitude", ""))
        lon = float(row.get("longitude", ""))
        if math.isnan(lat) or math.isnan(lon) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            errors.append("INVALID_COORDINATES")
    except Exception:
        errors.append("MISSING_COORDINATES")

    try:
        acc = float(row.get("gps_accuracy_m", ""))
        if math.isnan(acc) or acc > max_gps_m:
            errors.append("POOR_GPS_ACCURACY")
    except Exception:
        errors.append("MISSING_GPS_ACCURACY")

    if str(row.get("consent_status", "")).strip().upper() not in {"GRANTED", "YES"}:
        errors.append("MISSING_OR_DENIED_CONSENT")

    if not str(row.get("photo_filenames", "")).strip():
        errors.append("MISSING_PHOTOGRAPHS")

    if str(row.get("crop_category", "")).strip().upper() in {"", "UNKNOWN", "UNKNOWN_UNVERIFIED"}:
        errors.append("UNKNOWN_CROP_IDENTITY")

    if str(row.get("geometry_valid", "True")).strip().lower() == "false":
        errors.append("INVALID_GEOMETRY")

    return errors
