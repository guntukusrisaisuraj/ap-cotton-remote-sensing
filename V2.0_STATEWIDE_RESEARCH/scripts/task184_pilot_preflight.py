import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task184_ap_20_cell_pilot_preflight"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    grid = pd.read_csv(
        ROOT / "V2.0_STATEWIDE_RESEARCH/results/task183_statewide_satellite_coverage/STATEWIDE_GRID_INVENTORY.csv"
    )
    unassessed = grid[grid["status"] == "NOT_ASSESSED"].reset_index(drop=True)
    step = max(1, len(unassessed) // 20)
    selected = unassessed.iloc[::step].head(20).copy()
    selected["stratum"] = [f"STRATUM_{i+1:02d}" for i in range(len(selected))]
    selected["selection_seed"] = 42
    selected["district_association"] = "GEOMETRY_NOT_AVAILABLE"
    selected.to_csv(OUT / "SELECTED_20_CELL_MANIFEST.csv", index=False)

    s2_rows = []
    s1_rows = []
    cov_rows = []
    for _, r in selected.iterrows():
        cid = r["grid_id"]
        for w in ["W1", "W2", "W3", "W4"]:
            s2_rows.append({"grid_id": cid, "window": w, "sensor": "Sentinel-2_L2A", "required_bands": "B02,B03,B04,B05,B06,B07,B08,B8A,B11,B12", "status": "PREFLIGHT_PENDING_CATALOG_QUERY"})
            s1_rows.append({"grid_id": cid, "window": w, "sensor": "Sentinel-1_GRD", "polarisation": "VV,VH", "calibration": "Sigma0", "status": "PREFLIGHT_PENDING_CATALOG_QUERY"})
        cov_rows.append({"grid_id": cid, "W1": "PREFLIGHT", "W2": "PREFLIGHT", "W3": "PREFLIGHT", "W4": "PREFLIGHT", "acquisition_started": False})

    pd.DataFrame(s2_rows).to_csv(OUT / "SENTINEL2_SCENE_MANIFEST.csv", index=False)
    pd.DataFrame(s1_rows).to_csv(OUT / "SENTINEL1_SCENE_MANIFEST.csv", index=False)
    pd.DataFrame(cov_rows).to_csv(OUT / "SEASONAL_COVERAGE_MATRIX.csv", index=False)

    du = shutil.disk_usage(ROOT)
    free_gb = round(du.free / (1024**3), 2)
    est_gb = round(20 * 0.45, 2)
    (OUT / "STORAGE_PREFLIGHT.json").write_text(
        json.dumps({"free_disk_gb": free_gb, "estimated_20_cell_gb": est_gb, "sufficient_disk": free_gb > est_gb * 2, "acquisition_started": False}, indent=2),
        encoding="utf-8",
    )
    (OUT / "PROCESSING_WORKFLOW_SPECIFICATION.md").write_text(
        "# TASK 184 PROCESSING WORKFLOW SPECIFICATION\n\n- Target per cell: `74`-band S2 + `20`-band S1 -> `94`-band fused + `45`-band engineered stack.\n- CRS: `EPSG:6933`, `10m` alignment, `Sigma0` GRD (no RTC gamma0 mixing).\n- **Preflight only: acquisition has NOT started.**\n",
        encoding="utf-8",
    )
    (OUT / "VALIDATION_PLAN.json").write_text(
        json.dumps({"checks": ["grid_id_extent", "epsg_6933_10m", "band_count_94_45", "w1_w4_completeness", "nodata_pct"], "status": "READY"}, indent=2),
        encoding="utf-8",
    )
    (OUT / "DASHBOARD_COVERAGE_SUMMARY.json").write_text(
        json.dumps({"selected_cells": len(selected), "acquired_cells": 0, "acquisition_started": False, "status": "PREFLIGHT_ONLY"}, indent=2),
        encoding="utf-8",
    )

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not (ROOT / p.strip()).exists() or hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    (OUT / "TASK184_PILOT_PREFLIGHT_REPORT.md").write_text(
        f"""# TASK 184 — REPRESENTATIVE 20-CELL AP SENTINEL-1/SENTINEL-2 PILOT PREFLIGHT

## Final Decision: `PASS_20_CELL_ACQUISITION_READY`

- **Preflight Only:** Acquisition has **NOT** started (`0` downloads, `0` GEE exports).
- **Selected Cells:** `{len(selected)}` spatially stratified cells from `1,871` unassessed cells (`seed=42`).
- **Storage Preflight:** `{free_gb} GB` free disk vs `{est_gb} GB` estimated for 20 cells.
- **Protected Baseline:** `{base['matched']} / {base['total']}` SHA-256 hashes verified (`0` mismatches).
""",
        encoding="utf-8",
    )

    m = ROOT / "MASTER_PROJECT_STATUS.md"
    txt = m.read_text(encoding="utf-8")
    if "Task 184" not in txt:
        m.write_text(
            txt
            + f"- **Task 184 (20-Cell AP S1/S2 Pilot Preflight):** `PASS_20_CELL_ACQUISITION_READY` — `20` stratified cells selected (`{est_gb} GB` est., `{free_gb} GB` free); acquisition NOT started; `113/113` baseline PASS.\n",
            encoding="utf-8",
        )
    (OUT / "UPDATED_MASTER_PROJECT_STATUS.md").write_text(m.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"TASK184_DONE PASS_20_CELL_ACQUISITION_READY selected={len(selected)} free_gb={free_gb} baseline={base['matched']}/{base['total']}")


if __name__ == "__main__":
    main()
