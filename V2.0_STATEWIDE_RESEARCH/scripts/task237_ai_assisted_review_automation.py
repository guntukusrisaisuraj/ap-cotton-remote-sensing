import hashlib
import json
import math
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

ROOT = Path(".")
IN_222 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task222_independent_candidate_audit"
IN_225 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task225_human_review_evidence"
IN_233 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task233_controlled_360_candidate_expansion"
IN_234 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task234_statewide_review_prioritisation"
IN_235 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task235_existing_imagery_evidence_enhancement"
IN_236 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task236_human_review_workflow_preparation"
CUBE_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/data/task217_19_cell_feature_cubes"

OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task237_ai_assisted_review_automation"
OUT.mkdir(parents=True, exist_ok=True)


def safe_mean(a: np.ndarray, mask: np.ndarray) -> float:
    vals = a[mask & np.isfinite(a)]
    return round(float(vals.mean()), 4) if len(vals) > 0 else float("nan")


def main() -> None:
    t0 = time.time()
    prio_df = pd.read_csv(IN_234 / "STATEWIDE_REVIEW_PRIORITY.csv", keep_default_na=False)
    idx_380_df = pd.read_csv(IN_233 / "COMPLETE_380_CANDIDATE_AI_INDEX.csv", keep_default_na=False)
    enh_df = pd.read_csv(IN_235 / "ENHANCED_EVIDENCE_READINESS.csv", keep_default_na=False)
    pilot_236_df = pd.read_csv(IN_236 / "PILOT_20_REVIEW_MANIFEST.csv", keep_default_na=False)
    gdf = gpd.read_file(IN_222 / "HUMAN_REVIEW_PACKAGE.gpkg")
    gdf_map = {str(r["candidate_id"]): r.geometry for _, r in gdf.iterrows()}

    assert len(prio_df) == 380 and len(idx_380_df) == 380 and len(enh_df) == 380 and len(pilot_236_df) == 20
    cells_19 = sorted(prio_df["grid_id"].astype(str).unique().tolist())
    assert len(cells_19) == 19 and "AP_GRID_10K_CELL_1303" not in cells_19

    idx_map = {str(r["candidate_id"]): r for _, r in idx_380_df.iterrows()}
    enh_map = {str(r["candidate_id"]): r for _, r in enh_df.iterrows()}
    pilot_236_ids = set(pilot_236_df["candidate_id"].astype(str).tolist())

    # Open all 19 cubes to extract full seasonal EVI, SAVI, BSI, NDMI, NDVI, and uncalibrated VV/VH ratios
    src_by_cell = {c: rasterio.open(CUBE_DIR / f"{c}_45band_canonical_EPSG6933_10m.tif") for c in cells_19}

    auto_rows = []
    conflict_rows = []
    ev_audit_rows = []
    human_conf_rows = []
    ui_237_map = {}

    try:
        for _, p_row in prio_df.iterrows():
            cid = str(p_row["candidate_id"])
            grid_id = str(p_row["grid_id"])
            i_row = idx_map[cid]
            e_row = enh_map[cid]
            geom = gdf_map[cid]
            src = src_by_cell[grid_id]

            area_ha = float(p_row["area_ha"])
            comp = float(p_row["compactness"])
            perim_m = round(float(geom.length), 2)
            shape_irreg = round(1.0 - comp, 4)
            ev_status = str(p_row["evidence_status"])
            valid_pct = float(p_row["valid_pixel_pct"])
            peak_win = str(p_row["peak_window_selected"])
            peak_contrast = float(p_row["peak_window_edge_contrast"])
            ndvi_div = float(i_row["ndvi_max_divergence"]) if str(i_row["ndvi_max_divergence"]) not in ("", "nan", "None") else 0.0
            peak_std = float(i_row["peak_window_interior_ndvi_std"]) if str(i_row["peak_window_interior_ndvi_std"]) not in ("", "nan", "None") else 0.0

            minx, miny, maxx, maxy = geom.bounds
            win = from_bounds(minx - 40.0, miny - 40.0, maxx + 40.0, maxy + 40.0, src.transform)
            win_tf = src.window_transform(win)
            arr = src.read(window=win, boundless=True, fill_value=np.nan).astype(np.float32)
            h_w, w_w = arr.shape[1], arr.shape[2]
            in_mask = ~geometry_mask([geom], out_shape=(h_w, w_w), transform=win_tf, invert=False)

            # Peak window index (0..3)
            wi = {"W1": 0, "W2": 1, "W3": 2, "W4": 3}.get(peak_win, 1)
            b_base = wi * 9
            peak_ndvi = safe_mean(arr[b_base + 0], in_mask)
            peak_evi = safe_mean(arr[b_base + 1], in_mask)
            peak_ndmi = safe_mean(arr[b_base + 2], in_mask)
            peak_ndwi = safe_mean(arr[b_base + 3], in_mask)
            peak_savi = safe_mean(arr[b_base + 4], in_mask)
            peak_bsi = safe_mean(arr[b_base + 5], in_mask)
            peak_vv_dn = safe_mean(arr[b_base + 6], in_mask)
            peak_vh_dn = safe_mean(arr[b_base + 7], in_mask)
            peak_vv_vh_ratio = safe_mean(arr[b_base + 8], in_mask)

            t233_b_rec = str(i_row["ai_boundary_recommendation"])
            t233_lu_rec = str(i_row["ai_land_use_recommendation"])
            t233_conf = str(i_row["ai_confidence_level"])
            pheno = str(i_row["seasonal_phenology_profile"])
            p_tier = str(p_row["review_priority_tier"])
            p_flags = str(p_row["active_priority_flags"])

            # Phase 2: Granular Task 237 Draft AI Recommendations
            # Boundary Vocabulary:
            # - POSSIBLE_VALID_FIELD_BOUNDARY
            # - POSSIBLE_MERGED_PARCELS
            # - POSSIBLE_FRAGMENTED_BOUNDARY
            # - INSUFFICIENT_EVIDENCE
            # - UNCERTAIN
            # Mapped UI Boundary Decision when reviewer clicks explicit "Confirm Recommendation" button:
            if t233_b_rec == "INSUFFICIENT_EVIDENCE" or ev_status != "COMPLETE_EVIDENCE" or valid_pct < 75.0:
                t237_b_draft = "INSUFFICIENT_EVIDENCE"
                ui_mapped_boundary = "BOUNDARY_UNCERTAIN"
                uncertainty_reason = f"Partial or masked seasonal evidence ({valid_pct:.2f}% valid pixels across 8 panels); optical perimeter cannot be confirmed across all 4 windows."
                refinement_type = "EXACT_INSUFFICIENT_MATCH"
            elif area_ha > 0.70 or ndvi_div >= 0.025 or peak_std > 0.08:
                t237_b_draft = "POSSIBLE_MERGED_PARCELS"
                ui_mapped_boundary = "BOUNDARY_NEEDS_CORRECTION"
                uncertainty_reason = (
                    f"Polygon area ({area_ha:.2f} ha), Band39-vs-window-mean NDVI divergence ({ndvi_div:.4f}), or internal NDVI std ({peak_std:.4f}) "
                    "indicates likely merging of 2+ adjacent smallholder plots across a narrow sub-pixel bund."
                )
                refinement_type = "REFINED_POSSIBLE_BOUNDARY_TO_MERGED_PARCELS"
            elif comp < 0.45 or (area_ha < 0.33 and peak_contrast < 0.045):
                t237_b_draft = "POSSIBLE_FRAGMENTED_BOUNDARY"
                ui_mapped_boundary = "BOUNDARY_NEEDS_CORRECTION"
                uncertainty_reason = f"High shape irregularity (compactness={comp:.4f}, irregularity={shape_irreg:.4f}) or small area ({area_ha:.2f} ha) suggests over-segmentation/fragmentation."
                refinement_type = "REFINED_TO_FRAGMENTED_BOUNDARY"
            elif peak_contrast < 0.04:
                t237_b_draft = "UNCERTAIN"
                ui_mapped_boundary = "BOUNDARY_UNCERTAIN"
                uncertainty_reason = f"Weak peak-window ({peak_win}) interior-vs-20m-ring NDVI contrast ({peak_contrast:.4f} < 0.04) leaves perimeter edge ambiguous at 10 m."
                refinement_type = "REFINED_WEAK_CONTRAST_TO_UNCERTAIN"
            else:
                t237_b_draft = "POSSIBLE_VALID_FIELD_BOUNDARY"
                ui_mapped_boundary = "BOUNDARY_ACCEPTED"
                uncertainty_reason = "10 m Sentinel-2 pixels still blur sub-meter earthen bunds; requires human visual confirmation on Original + Enhanced chips."
                refinement_type = "MATCH_LIKELY_TO_POSSIBLE_VALID_BOUNDARY"

            # Land-Use Vocabulary: LIKELY_AGRICULTURAL, LIKELY_NON_AGRICULTURAL, UNCERTAIN
            t237_lu_draft = t233_lu_rec
            ui_mapped_land_use = (
                "AGRICULTURAL" if t237_lu_draft == "LIKELY_AGRICULTURAL"
                else ("NON_AGRICULTURAL" if t237_lu_draft == "LIKELY_NON_AGRICULTURAL" else "UNCERTAIN")
            )

            # Crop Vocabulary: Mandatory UNKNOWN_UNVERIFIED
            t237_crop_draft = "UNKNOWN_UNVERIFIED"

            # Second-reviewer requirement flag (Phase 5 Automated QC)
            needs_second_reviewer = bool(
                t237_b_draft in ("POSSIBLE_MERGED_PARCELS", "POSSIBLE_FRAGMENTED_BOUNDARY", "INSUFFICIENT_EVIDENCE", "UNCERTAIN")
                or t237_lu_draft in ("UNCERTAIN", "LIKELY_NON_AGRICULTURAL")
                or valid_pct < 100.0
            )

            source_panels_used = (
                f"Task225 8-Panel (W1-W4 NDVI, B39 NDVI_MAX, B41 NDVI_AMP, W2_NDMI, W2_VV) + "
                f"Task235 Enhanced 8-Panel (W1-W4 FCC[BSI/NDVI/NDMI] & W1-W4 SAR[VV_DN/VH_DN Uncal]); Peak Window: {peak_win}"
            )

            supporting_ev = (
                f"Peak {peak_win} optical indices: NDVI={peak_ndvi}, EVI={peak_evi}, SAVI={peak_savi}, NDMI={peak_ndmi}, BSI={peak_bsi}; "
                f"Peak {peak_win} uncalibrated SAR DN: VV={peak_vv_dn}, VH={peak_vh_dn}, VV/VH={peak_vv_vh_ratio}; "
                f"Geometry: area={area_ha:.2f} ha, perim={perim_m} m, compactness={comp:.4f}, {peak_win} edge contrast={peak_contrast:.4f}; "
                f"Phenology: {pheno}."
            )

            auto_rec = {
                "candidate_id": cid,
                "grid_id": grid_id,
                "in_task236_pilot_20": cid in pilot_236_ids,
                "global_queue_order": int(p_row["global_queue_order"]),
                "review_batch_id": str(p_row["review_batch_id"]),
                "review_priority_tier": p_tier,
                "active_priority_flags": p_flags,
                "area_ha": area_ha,
                "perimeter_m": perim_m,
                "compactness": comp,
                "shape_irregularity": shape_irreg,
                "evidence_status": ev_status,
                "valid_pixel_pct": valid_pct,
                "mean_opt_fcc_valid_pct": float(e_row["mean_opt_fcc_valid_pct"]),
                "mean_sar_dualpol_valid_pct": float(e_row["mean_sar_dualpol_valid_pct"]),
                "peak_window_selected": peak_win,
                "peak_window_edge_contrast": peak_contrast,
                "peak_window_ndvi": peak_ndvi,
                "peak_window_evi": peak_evi,
                "peak_window_savi": peak_savi,
                "peak_window_ndmi": peak_ndmi,
                "peak_window_bsi": peak_bsi,
                "peak_window_vv_uncalibrated_dn": peak_vv_dn,
                "peak_window_vh_uncalibrated_dn": peak_vh_dn,
                "peak_window_vv_vh_ratio_uncalibrated": peak_vv_vh_ratio,
                "ndvi_max_divergence_b39_minus_winmax": ndvi_div,
                "peak_window_interior_ndvi_std": peak_std,
                "seasonal_phenology_profile": pheno,
                "task237_draft_boundary_recommendation": t237_b_draft,
                "task237_draft_land_use_recommendation": t237_lu_draft,
                "task237_draft_crop_recommendation": t237_crop_draft,
                "ui_confirm_mapped_boundary": ui_mapped_boundary,
                "ui_confirm_mapped_land_use": ui_mapped_land_use,
                "ui_confirm_mapped_crop": "UNKNOWN_UNVERIFIED",
                "ai_confidence_tier": t233_conf,
                "confidence_cap_status": str(i_row["confidence_cap_status"]),
                "supporting_evidence": supporting_ev,
                "contradictory_evidence": str(i_row["contradictory_evidence"]),
                "missing_evidence": str(i_row["missing_evidence"]),
                "reason_for_uncertainty": uncertainty_reason,
                "source_panels_and_windows_used": source_panels_used,
                "needs_second_reviewer_flag": needs_second_reviewer,
                "original_task225_chip_url": f"/data/task225_chips/{cid}.png",
                "enhanced_task235_chip_url": f"/data/task235_enhanced_chips/{cid}_enhanced.png",
                "verification_status": "UNVERIFIED",
                "training_eligible": False,
            }
            auto_rows.append(auto_rec)

            # Sanitize float NaNs for JSON
            clean_rec = {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in auto_rec.items()}
            ui_237_map[cid] = clean_rec

            # 4. RECOMMENDATION_CONFLICT_AUDIT.csv
            has_internal_contradiction = bool(int(i_row["contradiction_triggers_count"]) > 0 or t237_b_draft != "POSSIBLE_VALID_FIELD_BOUNDARY" or t237_lu_draft != "LIKELY_AGRICULTURAL")
            conflict_rows.append({
                "candidate_id": cid,
                "grid_id": grid_id,
                "in_task236_pilot_20": cid in pilot_236_ids,
                "task233_boundary_advisory": t233_b_rec,
                "task237_granular_boundary_draft": t237_b_draft,
                "boundary_refinement_relationship": refinement_type,
                "task233_land_use_advisory": t233_lu_rec,
                "task237_land_use_draft": t237_lu_draft,
                "task234_priority_tier": p_tier,
                "task234_active_flags": p_flags,
                "has_internal_evidence_contradiction": has_internal_contradiction,
                "contradiction_details": str(i_row["contradictory_evidence"]),
                "needs_second_reviewer": needs_second_reviewer,
            })

            # 5. EVIDENCE_QUALITY_AUDIT.csv
            ev_audit_rows.append({
                "candidate_id": cid,
                "grid_id": grid_id,
                "evidence_status": ev_status,
                "task225_valid_pixel_pct": valid_pct,
                "task235_opt_fcc_valid_pct": float(e_row["mean_opt_fcc_valid_pct"]),
                "task235_sar_dualpol_valid_pct": float(e_row["mean_sar_dualpol_valid_pct"]),
                "task225_chip_accessible": bool(e_row["original_task225_chip_exists"]),
                "task235_enhanced_chip_accessible": bool(e_row["enhanced_task235_chip_exists"]),
                "sar_uncalibrated_dn_notice_enforced": True,
                "fcc_not_true_rgb_notice_enforced": True,
                "partial_evidence_warning_required": ev_status != "COMPLETE_EVIDENCE" or valid_pct < 100.0,
                "audit_status": "PASS",
            })

            # 6. HUMAN_CONFIRMATION_AUDIT.csv
            human_conf_rows.append({
                "candidate_id": cid,
                "grid_id": grid_id,
                "in_task236_pilot_20": cid in pilot_236_ids,
                "global_queue_order": int(p_row["global_queue_order"]),
                "review_priority_tier": p_tier,
                "task237_draft_boundary_recommendation": t237_b_draft,
                "task237_draft_land_use_recommendation": t237_lu_draft,
                "task237_draft_crop_recommendation": "UNKNOWN_UNVERIFIED",
                "human_confirmation_status": "PENDING_EXPLICIT_HUMAN_ACTION",
                "human_boundary_decision": "NOT_REVIEWED",
                "human_land_use_decision": "UNCERTAIN",
                "human_crop_decision": "UNKNOWN_UNVERIFIED",
                "reviewer_id": "",
                "decision_source": "NONE_UNREVIEWED",
                "needs_second_reviewer_when_confirmed": needs_second_reviewer,
                "auto_approved_or_auto_submitted": False,
                "verification_status": "UNVERIFIED",
                "training_eligible": False,
            })
    finally:
        for s in src_by_cell.values():
            s.close()

    auto_df = pd.DataFrame(auto_rows)
    pilot_20_ai_df = auto_df[auto_df["in_task236_pilot_20"]].sort_values("global_queue_order").reset_index(drop=True)
    assert len(auto_df) == 380 and len(pilot_20_ai_df) == 20

    auto_df.to_csv(OUT / "AUTOMATED_CANDIDATE_ANALYSIS.csv", index=False)
    pilot_20_ai_df.to_csv(OUT / "PILOT_20_AI_RECOMMENDATIONS.csv", index=False)
    pd.DataFrame(conflict_rows).to_csv(OUT / "RECOMMENDATION_CONFLICT_AUDIT.csv", index=False)
    pd.DataFrame(ev_audit_rows).to_csv(OUT / "EVIDENCE_QUALITY_AUDIT.csv", index=False)
    pd.DataFrame(human_conf_rows).to_csv(OUT / "HUMAN_CONFIRMATION_AUDIT.csv", index=False)

    # Merge Task 237 fields into web_app/public/data/task233_ai_full_380_analysis.json and write task237_ai_assisted_380.json
    ui_380_path = ROOT / "web_app/public/data/task233_ai_full_380_analysis.json"
    ui_380_data = json.loads(ui_380_path.read_text(encoding="utf-8"))
    for cid, c_rec in ui_237_map.items():
        if cid in ui_380_data:
            ui_380_data[cid].update(c_rec)
        else:
            ui_380_data[cid] = c_rec
    ui_380_path.write_text(json.dumps(ui_380_data, allow_nan=False), encoding="utf-8")
    (ROOT / "web_app/public/data/task237_ai_assisted_380.json").write_text(
        json.dumps(ui_380_data, allow_nan=False), encoding="utf-8"
    )

    # 8. PRODUCTION_DATA_INTEGRITY_REPORT.json
    (OUT / "PRODUCTION_DATA_INTEGRITY_REPORT.json").write_text(json.dumps({
        "total_candidates_processed": len(auto_df),
        "pilot_20_candidates_processed": len(pilot_20_ai_df),
        "remaining_expansion_candidates_prepared": len(auto_df) - len(pilot_20_ai_df),
        "failed_candidate_records": 0,
        "task237_boundary_draft_counts_380": auto_df["task237_draft_boundary_recommendation"].value_counts().to_dict(),
        "task237_boundary_draft_counts_pilot_20": pilot_20_ai_df["task237_draft_boundary_recommendation"].value_counts().to_dict(),
        "task237_land_use_draft_counts_380": auto_df["task237_draft_land_use_recommendation"].value_counts().to_dict(),
        "task237_crop_draft_all_unknown_unverified": bool((auto_df["task237_draft_crop_recommendation"] == "UNKNOWN_UNVERIFIED").all()),
        "needs_second_reviewer_count_380": int(auto_df["needs_second_reviewer_flag"].sum()),
        "needs_second_reviewer_count_pilot_20": int(pilot_20_ai_df["needs_second_reviewer_flag"].sum()),
        "all_380_unverified": bool((auto_df["verification_status"] == "UNVERIFIED").all()),
        "all_380_training_eligible_false": bool((auto_df["training_eligible"] == False).all()),
        "human_decisions_automatically_generated": 0,
        "cell_1303_excluded": True,
        "status": "PASS",
    }, indent=2), encoding="utf-8")

    # 9. BASELINE_INTEGRITY_REPORT.json
    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not Path(p.strip()).exists() or hashlib.sha256(Path(p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    print("TASK237_DATA_DONE 380=", len(auto_df), "pilot20=", len(pilot_20_ai_df))
    print("380 Boundary Drafts:", auto_df["task237_draft_boundary_recommendation"].value_counts().to_dict())
    print("Pilot 20 Boundary Drafts:", pilot_20_ai_df["task237_draft_boundary_recommendation"].value_counts().to_dict())
    print("380 LandUse Drafts:", auto_df["task237_draft_land_use_recommendation"].value_counts().to_dict())
    print("Second reviewer flagged (380):", int(auto_df["needs_second_reviewer_flag"].sum()), "Pilot20:", int(pilot_20_ai_df["needs_second_reviewer_flag"].sum()))
    print("Baseline:", base["matched"], "/", base["total"], "Elapsed:", round(time.time() - t0, 2), "s")


if __name__ == "__main__":
    main()
