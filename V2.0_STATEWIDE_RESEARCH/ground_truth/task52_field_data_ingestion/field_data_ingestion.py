import csv
import json
from pathlib import Path
from typing import Dict, List

from evidence_validation import validate_survey_row


def ingest_survey_csv(csv_path: Path, max_gps_m: float = 5.0) -> Dict:
    seen_ids = set()
    records: List[Dict] = []
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            errs = validate_survey_row(row, seen_ids, max_gps_m=max_gps_m)
            sid = str(row.get("survey_id", "")).strip()
            if sid:
                seen_ids.add(sid)
            status = "PENDING_REVIEW" if not errs else "INSUFFICIENT_EVIDENCE"
            records.append({
                "survey_id": sid,
                "boundary_status": status,
                "crop_status": status,
                "training_eligibility": "EXCLUDED",
                "validation_errors": errs,
            })
    return {"total_rows": len(records), "records": records}
