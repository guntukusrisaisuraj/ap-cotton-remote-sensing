import hashlib, json, sys
from pathlib import Path
from shapely.geometry import shape

PILOT10 = {"M0577", "M0042", "M0273", "M0107", "M0063", "M0309", "M0070", "M0105", "M0614", "M0530"}
VALID_DECISIONS = {"VERIFIED_FIELD", "VERIFIED_NON_FIELD", "AMBIGUOUS", "INSUFFICIENT_EVIDENCE"}

def validate_export_dict(data: dict) -> tuple[bool, list[str]]:
    errs = []
    for k in ("schema_version", "reviewer_id", "timestamp_utc", "signature_sha256", "annotations"):
        if k not in data:
            errs.append(f"Missing top-level field: {k}")
    if errs:
        return False, errs
    seen = set()
    for i, rec in enumerate(data["annotations"]):
        cid = rec.get("candidate_id")
        if cid not in PILOT10:
            errs.append(f"Record {i}: invalid candidate_id {cid}")
        if cid in seen:
            errs.append(f"Record {i}: duplicate candidate_id {cid}")
        seen.add(cid)
        if rec.get("decision") not in VALID_DECISIONS:
            errs.append(f"Record {i}: invalid decision {rec.get('decision')}")
        if rec.get("decision") == "VERIFIED_FIELD":
            geom = rec.get("geometry")
            if not geom:
                errs.append(f"Record {i}: missing geometry for VERIFIED_FIELD")
            else:
                g = shape(geom)
                if g.is_empty or not g.is_valid:
                    errs.append(f"Record {i}: empty or invalid geometry")
    return len(errs) == 0, errs

if __name__ == "__main__":
    p = Path(sys.argv[1])
    if not p.exists():
        print("WAITING_FOR_HUMAN_EXPORT")
        sys.exit(2)
    ok, errs = validate_export_dict(json.loads(p.read_text(encoding="utf-8")))
    print("ADMISSION_QA_PASSED" if ok else f"ADMISSION_QA_FAILED: {errs}")
    sys.exit(0 if ok else 1)
