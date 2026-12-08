from datetime import datetime
from typing import Dict, List


def validate_metadata_record(rec: Dict, seen_ids: set) -> List[str]:
    errs = []
    pid = rec.get("product_id")
    if not pid:
        errs.append("MISSING_PRODUCT_ID")
    elif pid in seen_ids:
        errs.append("DUPLICATE_PRODUCT_ID")

    ts = rec.get("acquisition_datetime_utc")
    if ts is not None:
        try:
            datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except Exception:
            errs.append("INVALID_UTC_TIMESTAMP")

    c_start = rec.get("composite_start")
    c_end = rec.get("composite_end")
    if c_start and c_end and str(c_start) > str(c_end):
        errs.append("COMPOSITE_DATE_INCONSISTENCY")

    if rec.get("provenance_status") not in {
        "ORIGINAL_SOURCE_LINK_VERIFIED",
        "HISTORICAL_CATALOG_CANDIDATE",
        "PARTIALLY_RECONSTRUCTED",
        "SOURCE_LINK_MISSING",
    }:
        errs.append("INVALID_PROVENANCE_STATUS")

    return errs
