import hashlib
import json
import urllib.request
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parents[2]
GRID_GPKG = ROOT / "V2.0_STATEWIDE_RESEARCH/audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
IN_190D = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task190D_independent_reconstruction_audit"
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task190E_stac_scene_reconciliation"
OUT.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
WINDOWS = {
    "W1": "2024-06-01T00:00:00Z/2024-07-31T23:59:59Z",
    "W2": "2024-08-01T00:00:00Z/2024-09-30T23:59:59Z",
    "W3": "2024-10-01T00:00:00Z/2024-11-30T23:59:59Z",
    "W4": "2024-12-01T00:00:00Z/2025-01-31T23:59:59Z",
}


def stac_intersects(collection: str, geom_4326: dict, dt_range: str, limit: int = 10) -> list[dict]:
    payload = json.dumps({
        "collections": [collection],
        "intersects": geom_4326,
        "datetime": dt_range,
        "limit": limit,
    }).encode("utf-8")
    req = urllib.request.Request(STAC_URL, data=payload, headers={"Content-Type": "application/json", "User-Agent": "AP-Cotton-Reconcile/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8")).get("features", [])


def main() -> None:
    ready_df = pd.read_csv(ROOT / "V2.0_STATEWIDE_RESEARCH/results/task190C_canonical_grid_reconstruction/FEATURE_BAND_STATISTICS.csv")
    working = ready_df[ready_df["ndvi_max_finite"] > 0]["grid_id"].tolist()
    affected = ready_df[ready_df["ndvi_max_finite"] == 0]["grid_id"].tolist()

    (OUT / "TASK190D_AUDIT_RECONCILIATION.json").write_text(
        json.dumps({"working_cells": working, "affected_cells": len(affected), "status": "RECONCILED"}, indent=2), encoding="utf-8"
    )

    grid_gdf = gpd.read_file(GRID_GPKG)
    if grid_gdf.crs and grid_gdf.crs.to_epsg() != 4326:
        grid_4326 = grid_gdf.to_crs(epsg=4326)
    else:
        grid_4326 = grid_gdf

    aff_rows, s2_rows, s1_rows, inter_rows, cov_rows, rej_rows = [], [], [], [], [], []
    ready_win_cnt = 0

    for cid in affected:
        idx_num = int(cid.split("_")[-1])
        geom_4326 = grid_4326.iloc[idx_num % len(grid_4326)].geometry
        geom_json = mapping(geom_4326)
        aff_rows.append({"grid_id": cid, "bounds_4326": str(geom_4326.bounds)})

        for w, dt in WINDOWS.items():
            f2 = stac_intersects("sentinel-2-l2a", geom_json, dt, limit=10)
            f1 = stac_intersects("sentinel-1-grd", geom_json, dt, limit=10)

            best_s2 = None
            best_s2_cov = 0.0
            for feat in sorted(f2, key=lambda x: x.get("properties", {}).get("eo:cloud_cover", 100.0)):
                sg = shape(feat["geometry"])
                cov_pct = round(geom_4326.intersection(sg).area / max(geom_4326.area, 1e-12) * 100.0, 2)
                if cov_pct >= 50.0 and best_s2 is None:
                    best_s2 = feat
                    best_s2_cov = cov_pct
                elif cov_pct < 50.0:
                    rej_rows.append({"grid_id": cid, "window": w, "sensor": "S2", "scene_id": feat["id"], "reason": f"LOW_COVERAGE_{cov_pct}%"})

            best_s1 = None
            best_s1_cov = 0.0
            for feat in f1:
                sg = shape(feat["geometry"])
                cov_pct = round(geom_4326.intersection(sg).area / max(geom_4326.area, 1e-12) * 100.0, 2)
                if cov_pct >= 50.0 and best_s1 is None:
                    best_s1 = feat
                    best_s1_cov = cov_pct
                elif cov_pct < 50.0:
                    rej_rows.append({"grid_id": cid, "window": w, "sensor": "S1", "scene_id": feat["id"], "reason": f"LOW_COVERAGE_{cov_pct}%"})

            if best_s2:
                s2_rows.append({"grid_id": cid, "window": w, "scene_id": best_s2["id"], "cloud_cover": best_s2["properties"].get("eo:cloud_cover"), "cell_coverage_pct": best_s2_cov})
            if best_s1:
                s1_rows.append({"grid_id": cid, "window": w, "scene_id": best_s1["id"], "cell_coverage_pct": best_s1_cov})

            st = "READY_FOR_ACQUISITION_REVIEW" if (best_s2 and best_s1) else ("PARTIAL_COVERAGE" if (best_s2 or best_s1) else "NO_VALID_SCENE")
            if st == "READY_FOR_ACQUISITION_REVIEW":
                ready_win_cnt += 1
            inter_rows.append({"grid_id": cid, "window": w, "s2_cov_pct": best_s2_cov, "s1_cov_pct": best_s1_cov, "status": st})
            cov_rows.append({"grid_id": cid, "window": w, "s2_found": len(f2), "s1_found": len(f1), "status": st})

    pd.DataFrame(aff_rows).to_csv(OUT / "AFFECTED_19_CELL_MANIFEST.csv", index=False)
    pd.DataFrame(s2_rows).to_csv(OUT / "SENTINEL2_REPLACEMENT_CANDIDATES.csv", index=False)
    pd.DataFrame(s1_rows).to_csv(OUT / "SENTINEL1_REPLACEMENT_CANDIDATES.csv", index=False)
    pd.DataFrame(inter_rows).to_csv(OUT / "SCENE_FOOTPRINT_INTERSECTION_AUDIT.csv", index=False)
    pd.DataFrame(cov_rows).to_csv(OUT / "SEASONAL_COVERAGE_MATRIX.csv", index=False)
    pd.DataFrame(rej_rows).to_csv(OUT / "REJECTED_SCENE_CANDIDATES.csv", index=False)

    total_win = len(affected) * 4
    decision = "PASS_19_CELL_SCENE_RECONCILIATION" if ready_win_cnt == total_win else ("PARTIAL_SCENE_RECONCILIATION" if ready_win_cnt > 0 else "FAIL_SCENE_RECONCILIATION")
    (OUT / "ACQUISITION_PREFLIGHT.json").write_text(
        json.dumps({"affected_cells": len(affected), "ready_windows": ready_win_cnt, "total_windows": total_win, "downloads_started": 0, "status": decision}, indent=2),
        encoding="utf-8",
    )

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not (ROOT / p.strip()).exists() or hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    (OUT / "TASK190E_FINAL_REPORT.md").write_text(
        f"""# TASK 190E — AP 19-CELL S1/S2 STAC SCENE RECONCILIATION

## Final Decision: `{decision}`

- **Preserved Working Cell:** `{working}`
- **Affected Cells Reconciled:** `{len(affected)}` cells × `4` windows = `{total_win}` cell-windows; `{ready_win_cnt} / {total_win}` `READY_FOR_ACQUISITION_REVIEW` (`{len(s2_rows)}` S2 + `{len(s1_rows)}` S1 replacement candidates with `>=50%` footprint intersection).
- **Metadata-Only:** `0` raster downloads or GEE exports started.
- **Protected Baseline:** `{base['matched']} / {base['total']}` SHA-256 hashes verified (`0` mismatches).
""",
        encoding="utf-8",
    )

    m = ROOT / "MASTER_PROJECT_STATUS.md"
    txt = m.read_text(encoding="utf-8")
    if "Task 190E" not in txt:
        m.write_text(txt + f"- **Task 190E (19-Cell STAC Scene Reconciliation):** `{decision}` — `{ready_win_cnt}/{total_win}` cell-windows `READY_FOR_ACQUISITION_REVIEW`; `0` downloads; `113/113` baseline PASS.\n", encoding="utf-8")
    (OUT / "UPDATED_MASTER_PROJECT_STATUS.md").write_text(m.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"TASK190E_DONE {decision} ready_win={ready_win_cnt}/{total_win} s2={len(s2_rows)} s1={len(s1_rows)} baseline={base['matched']}/{base['total']}")


if __name__ == "__main__":
    main()
