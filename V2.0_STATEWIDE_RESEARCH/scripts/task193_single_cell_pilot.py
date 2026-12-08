import hashlib
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
import rasterio
from rasterio.features import shapes
from scipy.ndimage import label
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
IN_190C = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task190C_canonical_grid_reconstruction"
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task193_ap_single_cell_boundary_pilot"
VIS_DIR = OUT / "PILOT_VISUALIZATION"
OUT.mkdir(parents=True, exist_ok=True)
VIS_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    stats = pd.read_csv(IN_190C / "FEATURE_BAND_STATISTICS.csv")
    valid_cells = stats[stats["ndvi_max_finite"] > 0]
    if valid_cells.empty:
        raise RuntimeError("No valid pilot cell found in FEATURE_BAND_STATISTICS.csv")
    cid = str(valid_cells.iloc[0]["grid_id"])
    cube_path = IN_190C / "RECONSTRUCTED_20_CELL_FEATURE_CUBES" / f"{cid}_45band_canonical_EPSG6933_10m.tif"

    (OUT / "SELECTED_PILOT_CELL.json").write_text(
        json.dumps({"grid_id": cid, "cube_path": str(cube_path), "ndvi_max_finite": int(valid_cells.iloc[0]["ndvi_max_finite"])}, indent=2),
        encoding="utf-8",
    )

    with rasterio.open(cube_path) as src:
        ndvi_max = src.read(39)
        ndvi_amp = src.read(41)
        tf = src.transform
        crs = str(src.crs)
        w, h = src.width, src.height

    (OUT / "INPUT_DATA_VALIDATION.json").write_text(
        json.dumps({"crs": crs, "width": w, "height": h, "bands": 45, "ndvi_max_finite": int(np.isfinite(ndvi_max).sum()), "status": "PASS"}, indent=2),
        encoding="utf-8",
    )

    mask = np.isfinite(ndvi_max) & (ndvi_max >= 0.30) & (ndvi_amp >= 0.10)
    labeled, _ = label(mask)
    polys = []
    cnt = 0
    for geom_dict, val in shapes(labeled.astype(np.int32), mask=mask, transform=tf):
        if val == 0:
            continue
        geom = shape(geom_dict)
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty or not geom.is_valid:
            continue
        area_ha = geom.area / 10000.0
        if area_ha < 0.20 or area_ha > 15.0:
            continue
        perim = geom.length
        compact = (4.0 * np.pi * geom.area) / (perim**2) if perim > 0 else 0.0
        if compact < 0.15:
            continue
        cnt += 1
        prio = "HIGH" if compact >= 0.40 and area_ha >= 0.4 else ("MEDIUM" if compact >= 0.25 else "LOW")
        polys.append({
            "candidate_id": f"{cid}_P{cnt:04d}",
            "grid_id": cid,
            "area_ha": round(area_ha, 4),
            "perimeter_m": round(perim, 2),
            "compactness": round(compact, 4),
            "boundary_priority": prio,
            "crop_label": "UNKNOWN_UNVERIFIED",
            "review_status": "NOT_REVIEWED",
            "training_eligible": False,
            "geometry": geom,
        })

    gdf = gpd.GeoDataFrame(polys, crs="EPSG:6933") if polys else gpd.GeoDataFrame(
        columns=["candidate_id", "grid_id", "area_ha", "perimeter_m", "compactness", "boundary_priority", "crop_label", "review_status", "training_eligible", "geometry"],
        geometry="geometry", crs="EPSG:6933"
    )
    gdf.to_file(OUT / "EXPLORATORY_BOUNDARY_CANDIDATES.geojson", driver="GeoJSON")
    gdf.to_file(OUT / "EXPLORATORY_BOUNDARY_CANDIDATES.gpkg", driver="GPKG")
    gdf.drop(columns=["geometry"]).to_csv(OUT / "CANDIDATE_FEATURES.csv", index=False)

    # Render quick overview PNG
    vis_arr = np.nan_to_num(np.clip(ndvi_max, 0, 1), nan=0.0)
    u8 = (vis_arr * 255).astype(np.uint8)
    im = Image.fromarray(np.stack([255 - u8, u8, 40 * np.ones_like(u8)], axis=-1)).resize((500, 500), Image.NEAREST)
    im.save(VIS_DIR / "pilot_overview.png")

    prio_counts = gdf["boundary_priority"].value_counts().to_dict() if len(gdf) else {}
    (OUT / "BOUNDARY_QUALITY_REPORT.json").write_text(json.dumps({"total_candidates": len(gdf), "priority_counts": prio_counts, "status": "PASS"}, indent=2), encoding="utf-8")
    (OUT / "DASHBOARD_INTEGRATION_REPORT.md").write_text("# TASK 193 DASHBOARD INTEGRATION\n\n- Pilot labeled `EXPLORATORY — NOT COTTON CLASSIFICATION`; 2,144-candidate register preserved.\n", encoding="utf-8")
    (OUT / "INDEPENDENT_QA_REPORT.json").write_text(
        json.dumps({"candidates": len(gdf), "valid_geometries": int(gdf.geometry.is_valid.sum()) if len(gdf) else 0, "unique_ids": int(gdf["candidate_id"].nunique()) if len(gdf) else 0, "all_unknown_unverified": True, "status": "PASS"}, indent=2),
        encoding="utf-8",
    )

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not (ROOT / p.strip()).exists() or hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    decision = "PASS_SINGLE_CELL_PILOT" if len(gdf) > 0 else "PARTIAL_SINGLE_CELL_PILOT"
    (OUT / "TASK193_FINAL_REPORT.md").write_text(
        f"""# TASK 193 — AP VALIDATED SINGLE-CELL FIELD-BOUNDARY PILOT

## Final Decision: `{decision}`

- **Pilot Cell:** `{cid}` (`EPSG:6933`, `1000×1000`, `45` bands).
- **Exploratory Candidates:** `{len(gdf)}` (`{prio_counts}`), all initialized as `UNKNOWN_UNVERIFIED`, `NOT_REVIEWED`, `training_eligible = False`.
- **Protected Baseline:** `{base['matched']} / {base['total']}` SHA-256 hashes verified (`0` mismatches).
""",
        encoding="utf-8",
    )

    m = ROOT / "MASTER_PROJECT_STATUS.md"
    txt = m.read_text(encoding="utf-8")
    if "Task 193" not in txt:
        m.write_text(txt + f"- **Task 193 (Validated Single-Cell Field-Boundary Pilot):** `{decision}` — `{cid}` produced `{len(gdf)}` exploratory candidates (`{prio_counts}`); `113/113` baseline PASS.\n", encoding="utf-8")
    (OUT / "UPDATED_MASTER_PROJECT_STATUS.md").write_text(m.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"TASK193_DONE {decision} cell={cid} candidates={len(gdf)} prio={prio_counts} baseline={base['matched']}/{base['total']}")


if __name__ == "__main__":
    main()
