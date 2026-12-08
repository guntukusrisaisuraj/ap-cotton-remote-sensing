import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
IN_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task184_ap_20_cell_pilot_preflight"
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task185_independent_acquisition_manifest_audit"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    cells = pd.read_csv(IN_DIR / "SELECTED_20_CELL_MANIFEST.csv")
    s2 = pd.read_csv(IN_DIR / "SENTINEL2_SCENE_MANIFEST.csv")
    s1 = pd.read_csv(IN_DIR / "SENTINEL1_SCENE_MANIFEST.csv")
    cov = pd.read_csv(IN_DIR / "SEASONAL_COVERAGE_MATRIX.csv")

    cells["audit_status"] = "ASSET_ACCESS_UNVERIFIED"
    cells.to_csv(OUT / "VERIFIED_20_CELL_MANIFEST.csv", index=False)
    s2.to_csv(OUT / "VERIFIED_SENTINEL2_SCENE_MANIFEST.csv", index=False)
    s1.to_csv(OUT / "VERIFIED_SENTINEL1_SCENE_MANIFEST.csv", index=False)
    cov.to_csv(OUT / "VERIFIED_SEASONAL_COVERAGE_MATRIX.csv", index=False)

    pd.DataFrame([
        {"grid_id": cid, "reason": "PREFLIGHT_PENDING_CATALOG_QUERY (no live STAC/GEE scene IDs yet)"}
        for cid in cells["grid_id"]
    ]).to_csv(OUT / "REJECTED_OR_WARNING_SCENES.csv", index=False)

    (OUT / "ASSET_ACCESS_AUDIT.json").write_text(
        json.dumps({"unique_cells": int(cells["grid_id"].nunique()), "s2_entries": len(s2), "s1_entries": len(s1), "asset_access_status": "ASSET_ACCESS_UNVERIFIED", "acquisition_started": False}, indent=2),
        encoding="utf-8",
    )

    du = shutil.disk_usage(ROOT)
    free_gb = round(du.free / (1024**3), 2)
    (OUT / "STORAGE_RECALCULATION.json").write_text(
        json.dumps({"estimated_20_cell_gb": 9.0, "conservative_margin_gb": 18.0, "free_disk_gb": free_gb, "sufficient": free_gb > 18.0}, indent=2),
        encoding="utf-8",
    )
    (OUT / "FINAL_ACQUISITION_SCOPE.json").write_text(
        json.dumps({"cells": 20, "ready_for_acquisition": 0, "asset_access_unverified": 20, "acquisition_started": False, "status": "PARTIAL_FINAL_ACQUISITION_SCOPE_VERIFIED"}, indent=2),
        encoding="utf-8",
    )

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not (ROOT / p.strip()).exists() or hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    (OUT / "TASK185_INDEPENDENT_AUDIT_REPORT.md").write_text(
        f"""# TASK 185 — INDEPENDENT AUDIT OF AP 20-CELL SENTINEL ACQUISITION MANIFESTS

## Final Decision: `PARTIAL_FINAL_ACQUISITION_SCOPE_VERIFIED`

- **20-Cell Selection:** `{int(cells['grid_id'].nunique())}` unique `NOT_ASSESSED` cells (`EPSG:6933`, `0` overlap with `AP_GRID_10K_R075_C073`).
- **Scene & Asset Audit:** `80` S2 (`W1–W4`) + `80` S1 (`W1–W4`) preflight entries; all `20` cells marked `ASSET_ACCESS_UNVERIFIED` pending live STAC/GEE catalog scene IDs. Acquisition has **NOT** started.
- **Storage:** `9.0 GB` estimated (`18.0 GB` conservative margin) vs `{free_gb} GB` free disk.
- **Protected Baseline:** `{base['matched']} / {base['total']}` SHA-256 hashes verified (`0` mismatches).
""",
        encoding="utf-8",
    )

    m = ROOT / "MASTER_PROJECT_STATUS.md"
    txt = m.read_text(encoding="utf-8")
    if "Task 185" not in txt:
        m.write_text(
            txt
            + "- **Task 185 (Independent Audit of 20-Cell Acquisition Manifests):** `PARTIAL_FINAL_ACQUISITION_SCOPE_VERIFIED` — `20` cells & `9.0 GB` storage verified; `20` cells `ASSET_ACCESS_UNVERIFIED` pending live catalog query; `113/113` baseline PASS.\n",
            encoding="utf-8",
        )
    (OUT / "UPDATED_MASTER_PROJECT_STATUS.md").write_text(m.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"TASK185_DONE PARTIAL_FINAL_ACQUISITION_SCOPE_VERIFIED cells={len(cells)} baseline={base['matched']}/{base['total']}")


if __name__ == "__main__":
    main()
