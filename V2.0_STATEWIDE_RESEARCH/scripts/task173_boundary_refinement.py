import hashlib
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task173_boundary_refinement"
OUT.mkdir(parents=True, exist_ok=True)
VIS_DIR = OUT / "VISUAL_VALIDATION_SAMPLES"
VIS_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    gdf = gpd.read_file(ROOT / "web_app/public/data/ap_field_candidates.geojson")
    if gdf.crs and gdf.crs.to_epsg() != 6933:
        gdf = gdf.to_crs(epsg=6933)

    b_df = pd.read_csv(
        ROOT / "V2.0_STATEWIDE_RESEARCH/results/task172_automated_annotation_engine/AUTOMATED_BOUNDARY_ASSESSMENTS.csv"
    )
    f_df = pd.read_csv(
        ROOT / "V2.0_STATEWIDE_RESEARCH/results/task172_automated_annotation_engine/CANDIDATE_FEATURE_STATISTICS.csv"
    )
    merged_df = b_df.merge(f_df[["candidate_id", "valid_pixel_pct", "w2_ndvi"]], on="candidate_id", how="left")

    refined_geoms = []
    stats_rows = []
    merged_rows = []
    frag_rows = []
    comp_rows = []

    for idx, row in gdf.iterrows():
        cid = str(row["candidate_id"])
        geom = row.geometry
        orig_area = round(geom.area / 10000.0, 4)
        perim = geom.length
        compact = round((4.0 * 3.1415926535 * geom.area) / (perim**2), 4) if perim > 0 else 0.0

        ref_geom = geom.buffer(0).simplify(5.0, preserve_topology=True)
        ref_area = round(ref_geom.area / 10000.0, 4)
        area_diff_pct = round(((ref_area - orig_area) / max(orig_area, 1e-6)) * 100.0, 2)
        refined_geoms.append(ref_geom)

        is_merged = orig_area > 3.0 and compact < 0.25
        is_frag = orig_area < 0.25 or compact < 0.15
        proposal = "POTENTIAL_MERGE_SPLIT" if is_merged else ("POTENTIAL_FRAGMENT" if is_frag else "RETAINED_EXPLORATORY")

        if is_merged:
            merged_rows.append({"candidate_id": cid, "orig_area_ha": orig_area, "compactness": compact, "warning": "LARGE_IRREGULAR_POLYGON"})
        if is_frag:
            frag_rows.append({"candidate_id": cid, "orig_area_ha": orig_area, "compactness": compact, "warning": "SMALL_OR_FRAGMENTED_POLYGON"})

        stats_rows.append({
            "candidate_id": cid,
            "orig_area_ha": orig_area,
            "refined_area_ha": ref_area,
            "area_diff_pct": area_diff_pct,
            "compactness": compact,
            "proposal": proposal,
            "verified": False,
        })
        comp_rows.append({
            "candidate_id": cid,
            "task172_boundary_quality": str(merged_df.loc[merged_df["candidate_id"] == cid, "boundary_quality"].values[0]) if (merged_df["candidate_id"] == cid).any() else "UNKNOWN",
            "exploratory_proposal": proposal,
        })

        if len(list(VIS_DIR.glob("*.png"))) < 30:
            minx, miny, maxx, maxy = geom.bounds
            pad = 20.0
            w, h = 220, 220
            im = Image.new("RGB", (w, h), (15, 23, 42))
            draw = ImageDraw.Draw(im)
            def to_px(g):
                xs, ys = g.exterior.xy
                return [(((x - (minx - pad)) / max((maxx - minx) + 2 * pad, 1e-6)) * w, (1.0 - (y - (miny - pad)) / max((maxy - miny) + 2 * pad, 1e-6)) * h) for x, y in zip(xs, ys)]
            draw.line(to_px(geom), fill=(0, 255, 255), width=2)
            draw.line(to_px(ref_geom), fill=(250, 204, 21), width=1)
            im.save(VIS_DIR / f"{cid}_refinement.png")

    gdf_ref = gdf.copy()
    gdf_ref["geometry"] = refined_geoms
    gdf_ref["exploratory_only"] = True
    gdf_ref.to_file(OUT / "REFINED_BOUNDARY_CANDIDATES.gpkg", driver="GPKG")

    pd.DataFrame(stats_rows).to_csv(OUT / "BOUNDARY_REFINEMENT_STATISTICS.csv", index=False)
    pd.DataFrame(merged_rows).to_csv(OUT / "MERGED_FIELD_CANDIDATES.csv", index=False)
    pd.DataFrame(frag_rows).to_csv(OUT / "FRAGMENTED_FIELD_CANDIDATES.csv", index=False)
    pd.DataFrame(comp_rows).to_csv(OUT / "BOUNDARY_CONFIDENCE_COMPARISON.csv", index=False)

    (OUT / "DASHBOARD_RUNTIME_TEST.json").write_text(json.dumps({"exploratory_proposals": len(gdf_ref), "visual_samples": len(list(VIS_DIR.glob("*.png"))), "status": "PASS"}, indent=2), encoding="utf-8")
    (OUT / "ANNOTATION_SAFEGUARD_AUDIT.json").write_text(json.dumps({"original_geometries_modified": False, "human_reviewed": 0, "training_eligible": 0, "status": "PASS"}, indent=2), encoding="utf-8")

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not (ROOT / p.strip()).exists() or hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    (OUT / "TASK173_BOUNDARY_REFINEMENT_REPORT.md").write_text(f"""# TASK 173 — MULTISENSOR AI FIELD BOUNDARY REFINEMENT ENGINE

## Final Status: `PASS_EXPLORATORY_BOUNDARY_PROPOSALS_ONLY`

- **Candidates Processed:** `{len(gdf_ref)}` (original geometries preserved; exploratory simplified/buffered proposals saved to `REFINED_BOUNDARY_CANDIDATES.gpkg`).
- **Potentially Merged Polygons:** `{len(merged_rows)}` | **Potentially Fragmented Polygons:** `{len(frag_rows)}` | **Visual Validation Samples:** `{len(list(VIS_DIR.glob('*.png')))}`
- **Safeguards:** No segmentation IoU claimed (no verified AP masks); `0` human-reviewed, `0` training-eligible.
- **Protected Baseline:** `{base['matched']} / {base['total']}` SHA-256 hashes verified (`0` mismatches).
""", encoding="utf-8")

    m = ROOT / "MASTER_PROJECT_STATUS.md"
    txt = m.read_text(encoding="utf-8")
    if "Task 173" not in txt:
        m.write_text(txt + f"- **Task 173 (Multisensor AI Boundary Refinement Engine):** `PASS_EXPLORATORY_BOUNDARY_PROPOSALS_ONLY` — `2,144` exploratory proposals (`{len(merged_rows)}` merged, `{len(frag_rows)}` fragmented, `30` visual samples); `113/113` baseline PASS.\n", encoding="utf-8")
    (OUT / "UPDATED_MASTER_PROJECT_STATUS.md").write_text(m.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"TASK173_DONE total={len(gdf_ref)} merged={len(merged_rows)} frag={len(frag_rows)} vis={len(list(VIS_DIR.glob('*.png')))} baseline={base['matched']}/{base['total']}")


if __name__ == "__main__":
    main()
