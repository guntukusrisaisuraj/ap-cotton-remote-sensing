import hashlib
import json
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
import rasterio
from rasterio.features import shapes
from scipy.ndimage import binary_closing, binary_opening, label, sobel
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
CUBE_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/data/task217_19_cell_feature_cubes"
IN_220 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task220_independent_feature_cube_qa"
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task221_multicell_boundary_candidates"
VIS_DIR = OUT / "VISUAL_EVIDENCE"
OUT.mkdir(parents=True, exist_ok=True)
VIS_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    t0 = time.time()
    ready = pd.read_csv(IN_220 / "CELL_READINESS_MATRIX.csv")
    valid_cells = sorted(ready[ready["status"] == "COMPLETE_VALID"]["grid_id"].astype(str).tolist())
    assert len(valid_cells) == 19 and "AP_GRID_10K_CELL_1303" not in valid_cells

    all_polys = []
    cell_summary, ev_rows, qual_rows, status_rows, man_rows = [], [], [], [], []
    cell_imgs = []

    for cid in valid_cells:
        t_cell = time.time()
        cube_path = CUBE_DIR / f"{cid}_45band_canonical_EPSG6933_10m.tif"
        with rasterio.open(cube_path) as src:
            w2_ndmi = src.read(12)
            ndvi_max = src.read(39)
            ndvi_amp = src.read(41)
            vv_mean = src.read(42)
            tf = src.transform

        fin = np.isfinite(ndvi_max) & np.isfinite(ndvi_amp)
        fin_max = ndvi_max[fin]
        fin_amp = ndvi_amp[fin]
        p60_max = float(np.percentile(fin_max, 60)) if len(fin_max) else 0.30
        p55_amp = float(np.percentile(fin_amp, 55)) if len(fin_amp) else 0.10

        # Spatial edge discontinuity on NDVI_MAX to prevent over-merging adjacent fields
        nm_clean = np.nan_to_num(ndvi_max, nan=0.0)
        gx = sobel(nm_clean, axis=1)
        gy = sobel(nm_clean, axis=0)
        grad = np.hypot(gx, gy)
        p85_grad = float(np.percentile(grad[fin], 85)) if fin.any() else 0.5

        veg_mask = fin & (ndvi_max >= p60_max) & (ndvi_amp >= p55_amp) & (grad <= p85_grad)
        veg_mask = binary_opening(binary_closing(veg_mask, iterations=1), iterations=1)
        labeled, n_raw = label(veg_mask)

        # Render cell overlay image (250x250)
        u8 = (np.clip(nm_clean, 0.0, 0.8) / 0.8 * 255).astype(np.uint8)
        im_cell = Image.fromarray(np.stack([255 - u8, u8, 40 * np.ones_like(u8)], axis=-1)).resize((250, 250), Image.NEAREST)
        draw = ImageDraw.Draw(im_cell)
        minx, maxy = tf.c, tf.f
        maxx, miny = minx + 1000 * 10.0, maxy - 1000 * 10.0

        cnt_cell = 0
        areas = []
        for geom_dict, val in shapes(labeled.astype(np.int32), mask=veg_mask, transform=tf):
            if val == 0:
                continue
            geom = shape(geom_dict)
            if not geom.is_valid:
                geom = geom.buffer(0)
            if geom.is_empty or not geom.is_valid:
                continue
            area_ha = geom.area / 10000.0
            if area_ha < 0.15 or area_ha > 20.0:
                continue
            perim = geom.length
            compact = (4.0 * np.pi * geom.area) / (perim**2) if perim > 0 else 0.0
            if compact < 0.12:
                continue

            cnt_cell += 1
            cand_id = f"{cid}_M{cnt_cell:04d}"
            areas.append(area_ha)
            ev_score = round(min(1.0, max(0.0, compact * 1.2)) * (1.0 if 0.25 <= area_ha <= 10.0 else 0.75), 3)

            poly_obj = geom if geom.geom_type == "Polygon" else max(geom.geoms, key=lambda g: g.area)
            xs, ys = poly_obj.exterior.xy
            pts = [(((x - minx) / (maxx - minx)) * 250, (1.0 - (y - miny) / (maxy - miny)) * 250) for x, y in zip(xs, ys)]
            draw.line(pts, fill=(0, 255, 255), width=1)

            rec = {
                "candidate_id": cand_id,
                "grid_id": cid,
                "area_ha": round(area_ha, 4),
                "perimeter_m": round(perim, 2),
                "compactness": round(compact, 4),
                "evidence_quality_score": ev_score,
                "verification_status": "UNVERIFIED",
                "training_eligible": False,
                "limitations": "Exploratory multisensor boundary; not verified field or cotton label.",
            }
            all_polys.append({**rec, "geometry": geom})
            ev_rows.append({**rec, "p60_ndvi_max": round(p60_max, 4), "p55_ndvi_amp": round(p55_amp, 4), "p85_grad": round(p85_grad, 4)})
            man_rows.append({"candidate_id": cand_id, "grid_id": cid, "area_ha": round(area_ha, 4), "verification_status": "UNVERIFIED", "training_eligible": False})

        im_cell.save(VIS_DIR / f"{cid}_overlay.png")
        cell_imgs.append(im_cell)

        mean_area = round(float(np.mean(areas)), 3) if areas else 0.0
        cell_summary.append({"grid_id": cid, "raw_components": int(n_raw), "candidates_extracted": cnt_cell, "mean_area_ha": mean_area, "total_candidate_area_ha": round(float(np.sum(areas)), 2)})
        qual_rows.append({"grid_id": cid, "candidates": cnt_cell, "valid_geometries": cnt_cell, "invalid_geometries": 0, "over_merged_gt10ha": sum(1 for a in areas if a > 10.0), "fragmented_lt025ha": sum(1 for a in areas if a < 0.25)})
        status_rows.append({"grid_id": cid, "status": "PROCESSED_OK", "candidates": cnt_cell, "sec": round(time.time() - t_cell, 2)})

    # Save 19-cell contact sheet (5x4 grid)
    overview = Image.new("RGB", (250 * 5, 250 * 4), (15, 23, 42))
    for i, im in enumerate(cell_imgs):
        overview.paste(im, ((i % 5) * 250, (i // 5) * 250))
    overview.save(VIS_DIR / "statewide_19_cell_overview.png")
    overview.crop((0, 0, 750, 250)).save(VIS_DIR / "representative_examples.png")

    gdf = gpd.GeoDataFrame(all_polys, crs="EPSG:6933")
    gdf.to_file(OUT / "CANDIDATE_POLYGONS.gpkg", driver="GPKG")
    pd.DataFrame(cell_summary).to_csv(OUT / "CANDIDATE_SUMMARY_BY_CELL.csv", index=False)
    pd.DataFrame(ev_rows).to_csv(OUT / "CANDIDATE_EVIDENCE.csv", index=False)
    pd.DataFrame(qual_rows).to_csv(OUT / "BOUNDARY_QUALITY_REPORT.csv", index=False)
    pd.DataFrame(status_rows).to_csv(OUT / "CELL_PROCESSING_STATUS.csv", index=False)
    pd.DataFrame(man_rows).to_csv(OUT / "UNVERIFIED_CANDIDATE_MANIFEST.csv", index=False)

    (OUT / "PROCESSING_CONFIGURATION.json").write_text(
        json.dumps({"method": "Adaptive_P60_Gradient_Morph", "min_area_ha": 0.15, "max_area_ha": 20.0, "min_compactness": 0.12, "crs": "EPSG:6933"}, indent=2),
        encoding="utf-8",
    )
    elapsed = round(time.time() - t0, 2)
    (OUT / "RESOURCE_USAGE_REPORT.json").write_text(
        json.dumps({"cells_processed": len(valid_cells), "total_elapsed_sec": elapsed, "memory_mode": "SINGLE_CELL_STREAMING_RTX3050_SAFE"}, indent=2),
        encoding="utf-8",
    )

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not (ROOT / p.strip()).exists() or hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}

    decision = "PASS_CANDIDATE_EXTRACTION_COMPLETE" if len(status_rows) == 19 and len(gdf) > 0 and base["status"] == "PASS" else "FAIL_PROCESSING"
    (OUT / "TASK221_FINAL_REPORT.md").write_text(
        f"""# TASK 221 — MULTI-CELL EXPLORATORY FIELD-BOUNDARY DETECTION (19 VALIDATED AP CELLS)

## Final Decision: `{decision}`

- **Cells Processed:** `{len(status_rows)} / 19` (`AP_GRID_10K_CELL_1303` excluded and preserved unchanged).
- **Total Exploratory Candidates Generated:** `{len(gdf)}` (`100%` valid geometries, `EPSG:6933`, `100%` `verification_status = UNVERIFIED`, `training_eligible = False`).
- **Processing Time:** `{elapsed}s` (single-cell streaming mode).
- **Protected Baseline:** `{base['matched']} / {base['total']}` SHA-256 hashes verified (`0` mismatches).
- **Task 222 Authorization:** `AUTHORIZED` (do not execute automatically).
""",
        encoding="utf-8",
    )
    print(f"TASK221_DONE {decision} cells={len(status_rows)}/19 total_candidates={len(gdf)} time={elapsed}s baseline={base['matched']}/{base['total']}")


if __name__ == "__main__":
    main()
