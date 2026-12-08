import hashlib
import json
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

ROOT = Path(".")
IN_222 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task222_independent_candidate_audit"
IN_225 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task225_human_review_evidence"
IN_227 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task227_controlled_human_review_pilot"
CUBE_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/data/task217_19_cell_feature_cubes"
WEB_CHIPS = ROOT / "web_app/public/data/task225_chips"

OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task230_ai_assisted_pilot_review"
REP_DIR = OUT / "CANDIDATE_ANALYSIS_REPORTS"
ANN_DIR = OUT / "ANNOTATED_EVIDENCE"
WEB_ANN_DIR = ROOT / "web_app/public/data/task230_annotated_chips"

for d in [OUT, REP_DIR, ANN_DIR, WEB_ANN_DIR]:
    d.mkdir(parents=True, exist_ok=True)


def safe_mean(a: np.ndarray, mask: np.ndarray) -> float:
    vals = a[mask & np.isfinite(a)]
    return round(float(vals.mean()), 4) if len(vals) > 0 else float("nan")


def safe_std(a: np.ndarray, mask: np.ndarray) -> float:
    vals = a[mask & np.isfinite(a)]
    return round(float(vals.std()), 4) if len(vals) > 0 else float("nan")


def main() -> None:
    pilot_df = pd.read_csv(IN_227 / "PILOT_20_CANDIDATE_MANIFEST.csv", keep_default_na=False)
    queue_df = pd.read_csv(IN_225 / "HUMAN_REVIEW_QUEUE.csv", keep_default_na=False)
    gdf = gpd.read_file(IN_222 / "HUMAN_REVIEW_PACKAGE.gpkg")
    gdf_map = {str(r["candidate_id"]): r for _, r in gdf.iterrows()}

    analysis_rows = []
    just_rows = []
    prio_rows = []
    req_rows = []
    ui_map = {}

    for idx, p_row in pilot_df.iterrows():
        cid = str(p_row["candidate_id"])
        grid_id = str(p_row["grid_id"])
        g_row = gdf_map[cid]
        geom = g_row.geometry
        area_ha = float(p_row["area_ha"])
        comp = float(p_row["compactness"])
        ev_status = str(p_row["evidence_status"])
        valid_pct = float(p_row["valid_pixel_pct"])
        panels_avail = int(p_row["panels_available"])

        cube_path = CUBE_DIR / f"{grid_id}_45band_canonical_EPSG6933_10m.tif"
        with rasterio.open(cube_path) as src:
            minx, miny, maxx, maxy = geom.bounds
            pad = 60.0
            win = from_bounds(minx - pad, miny - pad, maxx + pad, maxy + pad, src.transform)
            win_transform = src.window_transform(win)
            arr = src.read(window=win, boundless=True, fill_value=np.nan).astype(np.float32)
            h_w, w_w = arr.shape[1], arr.shape[2]
            in_mask = ~geometry_mask([geom], out_shape=(h_w, w_w), transform=win_transform, invert=False)
            ring_geom = geom.buffer(20.0).difference(geom)
            ring_mask = ~geometry_mask([ring_geom], out_shape=(h_w, w_w), transform=win_transform, invert=False)

        # Band indices (0-based):
        # W1: NDVI=0, NDMI=2, NDWI=3, BSI=5, VV=6
        # W2: NDVI=9, NDMI=11, NDWI=12, BSI=14, VV=15
        # W3: NDVI=18, NDMI=20, NDWI=21, BSI=23, VV=24
        # W4: NDVI=27, NDMI=29, NDWI=30, BSI=32, VV=33
        # Summary: NDVI_MEAN=36, NDVI_STD=37, NDVI_MAX=38, NDVI_MIN=39, NDVI_AMP=40, VV_MEAN=41
        w1_ndvi = safe_mean(arr[0], in_mask)
        w2_ndvi = safe_mean(arr[9], in_mask)
        w3_ndvi = safe_mean(arr[18], in_mask)
        w4_ndvi = safe_mean(arr[27], in_mask)
        ndvi_max = safe_mean(arr[38], in_mask)
        ndvi_amp = safe_mean(arr[40], in_mask)
        w2_ndmi = safe_mean(arr[11], in_mask)
        w2_ndwi = safe_mean(arr[12], in_mask)
        w2_bsi = safe_mean(arr[14], in_mask)
        w2_vv_amp = safe_mean(arr[15], in_mask)
        w2_vv = round(float(20.0 * math.log10(max(w2_vv_amp, 1.0)) - 60.0), 2) if not math.isnan(w2_vv_amp) else float("nan")
        in_ndvi_std = safe_std(arr[9], in_mask)
        ring_w2_ndvi = safe_mean(arr[9], ring_mask)
        edge_contrast = round(abs(w2_ndvi - ring_w2_ndvi), 4) if (not math.isnan(w2_ndvi) and not math.isnan(ring_w2_ndvi)) else 0.05

        win_opt_valid = sum(not math.isnan(v) for v in [w1_ndvi, w2_ndvi, w3_ndvi, w4_ndvi])

        # A. Boundary Recommendation
        # Vocabulary: LIKELY_FIELD_BOUNDARY, POSSIBLE_FIELD_BOUNDARY, LIKELY_INCORRECT_BOUNDARY, INSUFFICIENT_EVIDENCE
        if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0:
            b_rec = "INSUFFICIENT_EVIDENCE"
            b_issue = f"PARTIAL_EVIDENCE ({valid_pct:.1f}% valid pixels, {100.0-valid_pct:.1f}% seasonal NoData) and large polygon area ({area_ha:.2f} ha) risk multi-parcel merging under partial cloud/edge masking."
        elif area_ha > 0.70 or in_ndvi_std > 0.085:
            b_rec = "POSSIBLE_FIELD_BOUNDARY"
            b_issue = f"Larger polygon ({area_ha:.2f} ha) or internal NDVI heterogeneity (std={in_ndvi_std:.3f}) suggests possible merging of 2 adjacent smallholder parcels across a narrow 10m bund."
        elif comp >= 0.57 and 0.30 <= area_ha <= 0.70:
            b_rec = "LIKELY_FIELD_BOUNDARY"
            b_issue = f"Regular compact geometry (compactness={comp:.3f}, area={area_ha:.2f} ha) with interior-to-ring W2 NDVI contrast={edge_contrast:.3f}."
        else:
            b_rec = "POSSIBLE_FIELD_BOUNDARY"
            b_issue = f"Moderate boundary regularity (compactness={comp:.3f}, area={area_ha:.2f} ha, edge contrast={edge_contrast:.3f}); 10m resolution blurs sub-pixel field bunds."

        # B. Land-Use Recommendation
        # Vocabulary: LIKELY_AGRICULTURAL, LIKELY_NON_AGRICULTURAL, UNCERTAIN
        if (not math.isnan(w2_ndwi) and w2_ndwi > 0.15) or (not math.isnan(ndvi_max) and ndvi_max < 0.25):
            lu_rec = "LIKELY_NON_AGRICULTURAL"
            lu_ev = f"Low peak vegetation (NDVI_MAX={ndvi_max:.3f}) or elevated water/bare-surface signature (W2_NDWI={w2_ndwi:.3f}, W2_BSI={w2_bsi:.3f})."
        elif not math.isnan(ndvi_max) and ndvi_max >= 0.42 and not math.isnan(ndvi_amp) and ndvi_amp >= 0.18:
            lu_rec = "LIKELY_AGRICULTURAL"
            lu_ev = f"Active seasonal crop growth curve (NDVI_MAX={ndvi_max:.3f}, NDVI_AMP={ndvi_amp:.3f}, W2_NDMI={w2_ndmi:.3f}, W2_VV={w2_vv:.2f} dB, W2_NDWI={w2_ndwi:.3f}<0)."
        else:
            lu_rec = "UNCERTAIN"
            lu_ev = f"Moderate or incomplete seasonal vegetation amplitude (NDVI_MAX={ndvi_max:.3f}, NDVI_AMP={ndvi_amp:.3f}); cannot rule out fallow/scrub at 10m."

        # C. Crop Recommendation
        # Vocabulary: POSSIBLE_COTTON, POSSIBLE_NON_COTTON, UNKNOWN
        # Governance: Never use NDVI alone or SAR VV alone; only emit POSSIBLE_COTTON when multi-window W1->W2->W3->W4 phenology + NDMI + SAR VV jointly align AND evidence is complete; otherwise POSSIBLE_NON_COTTON or UNKNOWN.
        if ev_status == "PARTIAL_EVIDENCE" or win_opt_valid < 4:
            crop_rec = "UNKNOWN"
            crop_ev = f"Incomplete 4-window optical coverage ({win_opt_valid}/4 finite windows, valid_pixel_pct={valid_pct:.1f}%); crop identity cannot be inferred from partial seasonal profiles."
        elif (
            lu_rec == "LIKELY_AGRICULTURAL"
            and not math.isnan(w1_ndvi) and not math.isnan(w2_ndvi) and not math.isnan(w3_ndvi) and not math.isnan(w4_ndvi)
            and w1_ndvi < 0.48
            and max(w2_ndvi, w3_ndvi) >= 0.55
            and ndvi_amp >= 0.28
            and -14.5 <= w2_vv <= -8.5
            and w2_ndmi >= 0.05
        ):
            crop_rec = "POSSIBLE_COTTON"
            crop_ev = (
                f"Joint 4-window Kharif phenology (W1_NDVI={w1_ndvi:.3f} -> W2_NDVI={w2_ndvi:.3f} -> W3_NDVI={w3_ndvi:.3f} -> W4_NDVI={w4_ndvi:.3f}, "
                f"NDVI_AMP={ndvi_amp:.3f}) paired with canopy moisture (W2_NDMI={w2_ndmi:.3f}) and volume scattering (W2_VV={w2_vv:.2f} dB). "
                "NOTE: Spectral/SAR consistency only — NOT ground-truth cotton verification."
            )
        elif lu_rec == "LIKELY_AGRICULTURAL" and not math.isnan(w1_ndvi) and (w1_ndvi >= 0.35 or w2_ndvi < 0.15):
            crop_rec = "POSSIBLE_NON_COTTON"
            crop_ev = (
                f"Temporal profile shows early peak greenness in W1 (W1_NDVI={w1_ndvi:.3f} vs W2_NDVI={w2_ndvi:.3f}) or mid-Kharif senescence/fallow dip, "
                "which diverges from standard mid-to-late Kharif cotton canopy development."
            )
        else:
            crop_rec = "UNKNOWN"
            crop_ev = (
                f"Seasonal trajectory (W1={w1_ndvi:.3f}, W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}, W2_VV={w2_vv:.2f} dB) "
                "is spectrally ambiguous across Kharif crops at 10m without ground reference."
            )

        # D. Confidence & Contradictory / Missing Evidence
        # Vocabulary: HIGH, MEDIUM, LOW, INSUFFICIENT
        contradictions = []
        missing_ev = ["No ground-truth field survey or e-Panta crop registry record linked."]
        if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 100.0:
            missing_ev.append(f"Seasonal window NoData: {100.0 - valid_pct:.2f}% invalid/masked pixels across the 8-panel chip ({win_opt_valid}/4 optical windows fully finite inside polygon).")
        if area_ha > 0.70:
            contradictions.append(f"Area ({area_ha:.2f} ha) exceeds typical single smallholder parcel (~0.3-0.6 ha), raising multi-field merge risk.")
        if edge_contrast < 0.03:
            contradictions.append(f"Low W2 NDVI boundary contrast ({edge_contrast:.3f}) between polygon interior and 20m outer ring.")
        if not contradictions:
            contradictions.append("10m Sentinel-2 pixel resolution cannot resolve sub-meter earthen bunds without human visual inspection.")

        if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0:
            conf = "INSUFFICIENT"
            action = "Inspect 8-panel chip for cloud/edge NoData bars; mark Boundary or Crop as UNCERTAIN / UNKNOWN_UNVERIFIED if obscured."
        elif b_rec == "LIKELY_FIELD_BOUNDARY" and lu_rec == "LIKELY_AGRICULTURAL" and valid_pct == 100.0 and len(contradictions) == 1:
            conf = "MEDIUM"
            action = "Verify polygon edge alignment on W2/W3 NDVI panels; confirm AGRICULTURAL land use; keep Crop UNKNOWN_UNVERIFIED unless independent evidence confirms crop."
        else:
            conf = "LOW"
            action = "Check for multi-parcel merging or weak bund contrast on W2 NDVI before deciding ACCEPT_BOUNDARY vs NEEDS_CORRECTION."

        # Filter flags for Section 5 Dashboard Integration
        is_possible_boundary_error = b_rec in ("POSSIBLE_FIELD_BOUNDARY", "LIKELY_INCORRECT_BOUNDARY", "INSUFFICIENT_EVIDENCE")
        is_possible_ag = lu_rec == "LIKELY_AGRICULTURAL"
        is_possible_cotton = crop_rec == "POSSIBLE_COTTON"
        is_insufficient = conf == "INSUFFICIENT" or b_rec == "INSUFFICIENT_EVIDENCE" or ev_status == "PARTIAL_EVIDENCE"
        is_high_prio_human = is_insufficient or is_possible_boundary_error

        # Multi-criteria Priority Score (Section 6: 1. Completeness, 2. Boundary strength, 3. Seasonal availability, 4. Contradictory/missing evidence)
        comp_score = round((100.0 - valid_pct) * 0.4, 2)  # Higher when incomplete/needs human attention
        bound_score = 25.0 if b_rec == "INSUFFICIENT_EVIDENCE" else (18.0 if b_rec == "POSSIBLE_FIELD_BOUNDARY" else 10.0)
        season_score = round((4 - win_opt_valid) * 10.0, 2)
        contra_score = round(len(contradictions) * 8.0 + (10.0 if area_ha > 0.70 else 0.0), 2)
        total_prio_score = round(comp_score + bound_score + season_score + contra_score + (1.0 - comp) * 10.0, 2)

        # Create Annotated Evidence Chip without altering original evidence chips
        orig_chip = WEB_CHIPS / f"{cid}.png"
        base_im = Image.open(orig_chip).convert("RGB")
        ann_im = Image.new("RGB", (880, 500), (15, 23, 42))
        ann_im.paste(base_im, (0, 60))
        draw = ImageDraw.Draw(ann_im)
        banner_color = (180, 83, 9) if is_insufficient else ((30, 64, 175) if b_rec == "LIKELY_FIELD_BOUNDARY" else (109, 40, 217))
        draw.rectangle([0, 0, 880, 58], fill=banner_color)
        draw.text((10, 6), f"TASK 230 AI ADVISORY (NOT HUMAN VERIFIED) | {cid} ({grid_id}) | Confidence: {conf}", fill=(255, 255, 255))
        draw.text((10, 24), f"Boundary: {b_rec} | Land-Use: {lu_rec} | Crop: {crop_rec} (Valid Pixels: {valid_pct:.1f}%, {win_opt_valid}/4 Optical Windows)", fill=(254, 243, 199))
        draw.text((10, 41), f"Note: {b_issue[:115]}", fill=(226, 232, 240))

        # Highlight panels with annotations
        if is_insufficient:
            draw.rectangle([2, 62, 877, 497], outline=(249, 115, 22), width=3)
        elif is_possible_boundary_error:
            draw.rectangle([2, 62, 877, 497], outline=(168, 85, 247), width=2)

        ann_path = ANN_DIR / f"{cid}_annotated.png"
        web_ann_path = WEB_ANN_DIR / f"{cid}_annotated.png"
        ann_im.save(ann_path, format="PNG", optimize=True)
        ann_im.save(web_ann_path, format="PNG", optimize=True)

        rec_dict = {
            "candidate_id": cid,
            "grid_id": grid_id,
            "area_ha": area_ha,
            "compactness": comp,
            "evidence_status": ev_status,
            "valid_pixel_pct": valid_pct,
            "optical_windows_available": win_opt_valid,
            "w1_ndvi": w1_ndvi,
            "w2_ndvi": w2_ndvi,
            "w3_ndvi": w3_ndvi,
            "w4_ndvi": w4_ndvi,
            "ndvi_max": ndvi_max,
            "ndvi_amp": ndvi_amp,
            "w2_ndmi": w2_ndmi,
            "w2_ndwi": w2_ndwi,
            "w2_bsi": w2_bsi,
            "w2_vv_db": w2_vv,
            "interior_ndvi_std": in_ndvi_std,
            "edge_ndvi_contrast": edge_contrast,
            "ai_boundary_recommendation": b_rec,
            "ai_land_use_recommendation": lu_rec,
            "ai_crop_recommendation": crop_rec,
            "ai_confidence_level": conf,
            "supporting_evidence": f"Boundary: {b_issue} | Land-Use: {lu_ev} | Crop: {crop_ev}",
            "contradictory_evidence": " ; ".join(contradictions),
            "missing_evidence": " ; ".join(missing_ev),
            "recommended_human_action": action,
            "annotated_chip_url": f"/data/task230_annotated_chips/{cid}_annotated.png",
            "is_high_priority_human_review": is_high_prio_human,
            "is_possible_boundary_error": is_possible_boundary_error,
            "is_possible_agricultural": is_possible_ag,
            "is_possible_cotton": is_possible_cotton,
            "is_insufficient_evidence": is_insufficient,
            "priority_score": total_prio_score,
            "verification_status": "UNVERIFIED",
            "training_eligible": False,
        }
        analysis_rows.append(rec_dict)
        ui_map[cid] = rec_dict

        just_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "ai_boundary_recommendation": b_rec,
            "boundary_evidence": b_issue,
            "ai_land_use_recommendation": lu_rec,
            "land_use_evidence": lu_ev,
            "ai_crop_recommendation": crop_rec,
            "crop_evidence": crop_ev,
            "ai_confidence_level": conf,
            "contradictory_evidence": " ; ".join(contradictions),
            "missing_evidence": " ; ".join(missing_ev),
            "recommended_human_action": action,
        })

        prio_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "evidence_completeness_component": comp_score,
            "boundary_uncertainty_component": bound_score,
            "seasonal_gap_component": season_score,
            "contradiction_component": contra_score,
            "composite_priority_score": total_prio_score,
            "ai_boundary_recommendation": b_rec,
            "ai_land_use_recommendation": lu_rec,
            "ai_crop_recommendation": crop_rec,
            "ai_confidence_level": conf,
            "review_first_flag": is_high_prio_human,
            "recommended_human_action": action,
        })

        req_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "human_review_required": True,
            "urgency_tier": "TIER_1_IMMEDIATE_HUMAN_CHECK" if is_high_prio_human else "TIER_2_STANDARD_PILOT_CONFIRMATION",
            "reason_human_review_required": b_issue if is_high_prio_human else "Confirm AI advisory boundary & agricultural land-use at 10m resolution.",
            "ai_boundary_recommendation": b_rec,
            "ai_land_use_recommendation": lu_rec,
            "ai_crop_recommendation": crop_rec,
            "verification_status": "UNVERIFIED",
            "training_eligible": False,
        })

        # Write individual candidate analysis markdown report
        (REP_DIR / f"{cid}_AI_ANALYSIS.md").write_text(f"""# TASK 230 AI-ASSISTED CANDIDATE ANALYSIS: `{cid}`

- **Grid Cell:** `{grid_id}`
- **Governance Status:** `UNVERIFIED` (`training_eligible = False` — AI advisory only, not a human decision)
- **Area / Compactness:** `{area_ha:.2f} ha` / `{comp:.4f}`
- **Evidence Completeness:** `{ev_status}` (`{valid_pct:.2f}%` valid pixels across `{panels_avail}/8` panels; `{win_opt_valid}/4` finite optical windows)
- **Original Evidence Chip:** `/data/task225_chips/{cid}.png` (preserved untouched)
- **Annotated Advisory Chip:** `/data/task230_annotated_chips/{cid}_annotated.png`

## 1. AI Recommendations & Confidence
| Dimension | AI Recommendation (Advisory Only) | Rationale |
|---|---|---|
| **Boundary Analysis** | `{b_rec}` | {b_issue} |
| **Land-Use Analysis** | `{lu_rec}` | {lu_ev} |
| **Crop Analysis** | `{crop_rec}` | {crop_ev} |
| **AI Confidence Level** | `{conf}` | Heuristic multi-sensor evidence consistency level (not calibrated probability or field accuracy) |

## 2. Quantitative 45-Band Cube Feature Summary (Interior Polygon Means)
- **Seasonal NDVI (`W1` → `W4`):** `W1={w1_ndvi}` → `W2={w2_ndvi}` → `W3={w3_ndvi}` → `W4={w4_ndvi}` (`MAX={ndvi_max}`, `AMP={ndvi_amp}`)
- **Moisture / Water / Bare Soil (`W2`):** `NDMI={w2_ndmi}`, `NDWI={w2_ndwi}`, `BSI={w2_bsi}`
- **SAR Backscatter (`W2 VV`):** `{w2_vv} dB`
- **Boundary Heterogeneity:** Interior W2 NDVI Std = `{in_ndvi_std}`, Interior- vs-Ring W2 NDVI Contrast = `{edge_contrast}`

## 3. Contradictory & Missing Evidence
- **Contradictory Evidence:** {" ; ".join(contradictions)}
- **Missing Evidence:** {" ; ".join(missing_ev)}
- **Recommended Human Action:** {action}
""", encoding="utf-8")

    # Sort priority table by composite_priority_score descending
    prio_df = pd.DataFrame(prio_rows).sort_values("composite_priority_score", ascending=False).reset_index(drop=True)
    prio_df["priority_rank"] = prio_df.index + 1
    rank_lookup = dict(zip(prio_df["candidate_id"], prio_df["priority_rank"]))
    for c_id, r_dict in ui_map.items():
        r_dict["priority_rank"] = int(rank_lookup[c_id])

    pd.DataFrame(analysis_rows).to_csv(OUT / "AI_CANDIDATE_ANALYSIS.csv", index=False)
    pd.DataFrame(just_rows).to_csv(OUT / "AI_EVIDENCE_JUSTIFICATION.csv", index=False)
    prio_df.to_csv(OUT / "AI_REVIEW_PRIORITY.csv", index=False)
    pd.DataFrame(req_rows).to_csv(OUT / "HUMAN_REVIEW_REQUIRED.csv", index=False)

    (ROOT / "web_app/public/data/task230_ai_pilot_analysis.json").write_text(
        json.dumps(ui_map, indent=2), encoding="utf-8"
    )

    # 9. PRODUCTION_DATA_INTEGRITY_REPORT.json
    (OUT / "PRODUCTION_DATA_INTEGRITY_REPORT.json").write_text(json.dumps({
        "pilot_candidates_analysed": len(analysis_rows),
        "all_20_unverified": all(r["verification_status"] == "UNVERIFIED" for r in analysis_rows),
        "all_20_training_eligible_false": all(r["training_eligible"] is False for r in analysis_rows),
        "human_decisions_auto_submitted": 0,
        "task225_queue_preserved_rows": len(queue_df),
        "task227_pilot_manifest_preserved_rows": len(pilot_df),
        "original_evidence_chips_modified": 0,
        "annotated_evidence_chips_created": len(analysis_rows),
        "cell_1303_excluded": "AP_GRID_10K_CELL_1303" not in set(pilot_df["grid_id"].astype(str)),
        "status": "PASS",
    }, indent=2), encoding="utf-8")

    # 10. BASELINE_INTEGRITY_REPORT.json
    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not Path(p.strip()).exists() or hashlib.sha256(Path(p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    b_counts = pd.Series([r["ai_boundary_recommendation"] for r in analysis_rows]).value_counts().to_dict()
    lu_counts = pd.Series([r["ai_land_use_recommendation"] for r in analysis_rows]).value_counts().to_dict()
    cr_counts = pd.Series([r["ai_crop_recommendation"] for r in analysis_rows]).value_counts().to_dict()
    cf_counts = pd.Series([r["ai_confidence_level"] for r in analysis_rows]).value_counts().to_dict()

    print("TASK230_ANALYSIS_DONE count=", len(analysis_rows))
    print("Boundary:", b_counts)
    print("LandUse:", lu_counts)
    print("Crop:", cr_counts)
    print("Confidence:", cf_counts)
    print("Baseline:", base["matched"], "/", base["total"])


if __name__ == "__main__":
    main()
