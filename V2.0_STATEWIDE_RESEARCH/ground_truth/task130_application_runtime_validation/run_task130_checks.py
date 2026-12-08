"""Task 130: real baseline SHA-256 verification + backend API smoke tests + candidate integrity."""
import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task130_application_runtime_validation"
OUT.mkdir(parents=True, exist_ok=True)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def baseline_check() -> dict:
    rows = [l.split("\t") for l in (ROOT / "deployment" / "protected_hashes_baseline.tsv").read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    results, mismatched, missing = [], [], []
    for exp_hash, exp_size, path in rows:
        p = Path(path.strip())
        if not p.exists():
            missing.append(str(p)); results.append({"path": str(p), "status": "MISSING"}); continue
        actual = sha256(p)
        ok = actual == exp_hash.strip().upper()
        if not ok:
            mismatched.append(str(p))
        results.append({"path": str(p), "status": "MATCH" if ok else "MISMATCH"})
    return {"total": len(rows), "matched": len(rows) - len(mismatched) - len(missing),
            "mismatched": mismatched, "missing": missing,
            "status": "PASS" if not mismatched and not missing else "FAIL", "files": results}


def api_check() -> dict:
    base = "http://127.0.0.1:8000"
    out = {}
    for name, method, path in [("state_boundary", "GET", "/api/boundaries/state"), ("locations", "GET", "/api/locations")]:
        try:
            r = requests.request(method, base + path, timeout=(3, 15))
            out[name] = {"status_code": r.status_code, "bytes": len(r.content)}
        except Exception as e:
            out[name] = {"error": type(e).__name__}
    try:
        r = requests.post(base + "/api/auth/login", json={}, timeout=(3, 10))
        out["login_empty_body_rejected"] = {"status_code": r.status_code}
    except Exception as e:
        out["login_empty_body_rejected"] = {"error": type(e).__name__}
    return out


def candidate_check() -> dict:
    import geopandas as gpd
    gpkg = gpd.read_file(ROOT / "V2.0_STATEWIDE_RESEARCH/ground_truth/task125_ap_field_candidate_review/ap_field_candidates.gpkg")
    gj = json.loads((ROOT / "web_app/public/data/ap_field_candidates.geojson").read_text(encoding="utf-8"))
    ids = [f["properties"]["candidate_id"] for f in gj["features"]]
    return {
        "gpkg_count": len(gpkg), "geojson_count": len(ids),
        "id_sets_equal": set(ids) == set(gpkg["candidate_id"]),
        "duplicate_ids": len(ids) - len(set(ids)),
        "null_geometries": int(sum(f["geometry"] is None for f in gj["features"])),
        "invalid_gpkg_geometries": int((~gpkg.geometry.is_valid).sum()),
        "training_eligible_true_count": int(sum(bool(f["properties"].get("training_eligible")) for f in gj["features"])),
        "note": "Browser GeoJSON geometries are simplified (tolerance 0.00005 deg) for display; GPKG is the authoritative geometry.",
    }


if __name__ == "__main__":
    b = baseline_check()
    (OUT / "baseline_integrity_report.json").write_text(json.dumps(b, indent=2), encoding="utf-8")
    a = api_check()
    (OUT / "backend_api_test_results.json").write_text(json.dumps(a, indent=2), encoding="utf-8")
    c = candidate_check()
    (OUT / "candidate_integrity_report.json").write_text(json.dumps(c, indent=2), encoding="utf-8")
    print("BASELINE", b["status"], b["matched"], "/", b["total"], "mismatch", len(b["mismatched"]), "missing", len(b["missing"]))
    print("API", a)
    print("CANDIDATES", c)
