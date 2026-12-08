import json
from pathlib import Path
from typing import Dict, List
from metadata_validator import validate_metadata_record


def import_records(records: List[Dict], out_json: Path) -> Dict:
    seen = set()
    valid, invalid = [], []
    for r in records:
        errs = validate_metadata_record(r, seen)
        if r.get("product_id"):
            seen.add(r["product_id"])
        if errs:
            invalid.append({"record": r, "errors": errs})
        else:
            valid.append(r)
    out_json.write_text(json.dumps({"records": valid}, indent=2), encoding="utf-8")
    return {"imported": len(valid), "rejected": len(invalid)}
