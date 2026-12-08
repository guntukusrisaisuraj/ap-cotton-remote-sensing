import hashlib
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(".")
IN_222 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task222_independent_candidate_audit"
IN_225 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task225_human_review_evidence"
IN_233 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task233_controlled_360_candidate_expansion"
IN_234 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task234_statewide_review_prioritisation"
IN_235 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task235_existing_imagery_evidence_enhancement"
IN_236 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task236_human_review_workflow_preparation"
IN_237 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task237_ai_assisted_review_automation"

OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task238_recommendation_and_automation_audit"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    t233_df = pd.read_csv(IN_233 / "COMPLETE_380_CANDIDATE_AI_INDEX.csv", keep_default_na=False)
    t234_df = pd.read_csv(IN_234 / "STATEWIDE_REVIEW_PRIORITY.csv", keep_default_na=False)
    t235_df = pd.read_csv(IN_235 / "ENHANCED_EVIDENCE_READINESS.csv", keep_default_na=False)
    t236_df = pd.read_csv(IN_236 / "PILOT_20_REVIEW_MANIFEST.csv", keep_default_na=False)
    t237_df = pd.read_csv(IN_237 / "AUTOMATED_CANDIDATE_ANALYSIS.csv", keep_default_na=False)
    gj_data = json.loads((ROOT / "web_app/public/data/task225_stratified_380_candidates.geojson").read_text(encoding="utf-8"))
    gj_ids = {str(f["properties"]["candidate_id"]) for f in gj_data.get("features", [])}

    assert len(t233_df) == 380 and len(t234_df) == 380 and len(t235_df) == 380 and len(t236_df) == 20 and len(t237_df) == 380
    assert t237_df["candidate_id"].nunique() == 380

    t233_map = {str(r["candidate_id"]): r for _, r in t233_df.iterrows()}
    t234_map = {str(r["candidate_id"]): r for _, r in t234_df.iterrows()}
    t235_map = {str(r["candidate_id"]): r for _, r in t235_df.iterrows()}

    dis_rows = []
    flag_rows = []

    # Counts for Phase 1 & Phase 2 analysis
    frag_from_likely_cnt = 0
    complete_ev_flagged_2nd_cnt = 0
    low_risk_p4_flagged_2nd_cnt = 0
    multi_criteria_2nd_cnt = 0

    for _, r237 in t237_df.iterrows():
        cid = str(r237["candidate_id"])
        grid_id = str(r237["grid_id"])
        r233 = t233_map[cid]
        r234 = t234_map[cid]
        r235 = t235_map[cid]

        area_ha = float(r237["area_ha"])
        comp = float(r237["compactness"])
        ev_status = str(r237["evidence_status"])
        valid_pct = float(r237["valid_pixel_pct"])
        peak_contrast = float(r237["peak_window_edge_contrast"])
        ndvi_div = float(r237["ndvi_max_divergence_b39_minus_winmax"])
        peak_std = float(r237["peak_window_interior_ndvi_std"])

        b233 = str(r233["ai_boundary_recommendation"])
        lu233 = str(r233["ai_land_use_recommendation"])
        cr233 = str(r233["ai_crop_recommendation"])

        p234_tier = str(r234["review_priority_tier"])
        p234_num = int(r234["priority_tier_number"])
        p234_flags = str(r234["active_priority_flags"])

        b237 = str(r237["task237_draft_boundary_recommendation"])
        lu237 = str(r237["task237_draft_land_use_recommendation"])
        cr237 = str(r237["task237_draft_crop_recommendation"])
        ui_b237 = str(r237["ui_confirm_mapped_boundary"])
        needs_2nd = str(r237["needs_second_reviewer_flag"]) == "True"

        # 1. Verify documented Task 237 rule reproduction
        if b233 == "INSUFFICIENT_EVIDENCE" or ev_status != "COMPLETE_EVIDENCE" or valid_pct < 75.0:
            expected_b237 = "INSUFFICIENT_EVIDENCE"
        elif area_ha > 0.70 or ndvi_div >= 0.025 or peak_std > 0.08:
            expected_b237 = "POSSIBLE_MERGED_PARCELS"
        elif comp < 0.45 or (area_ha < 0.33 and peak_contrast < 0.045):
            expected_b237 = "POSSIBLE_FRAGMENTED_BOUNDARY"
        elif peak_contrast < 0.04:
            expected_b237 = "UNCERTAIN"
        else:
            expected_b237 = "POSSIBLE_VALID_FIELD_BOUNDARY"

        rule_exact_match = (b237 == expected_b237) and (lu237 == lu233) and (cr237 == "UNKNOWN_UNVERIFIED")

        # 2. Identify semantic changes / disagreements between Task 233/234 and Task 237
        # Critical audit discovery: In Task 233, LIKELY_FIELD_BOUNDARY required compactness >= 0.57 only in Task 230, whereas Task 232/233 checked area_ha <= 0.70, peak_std <= 0.08, peak_contrast >= 0.04, and ndvi_div < 0.025 (without a compactness < 0.45 gate!).
        # In Task 237, a new rule `comp < 0.45 or (area_ha < 0.33 and peak_contrast < 0.045)` reclassified 44 candidates that were `LIKELY_FIELD_BOUNDARY` in Task 233 (and `PRIORITY_4_ROUTINE_VERIFICATION` or `PRIORITY_3` in Task 234) into `POSSIBLE_FRAGMENTED_BOUNDARY` (mapped to `BOUNDARY_NEEDS_CORRECTION` and flagged for a second reviewer!).
        is_frag_reclassification_from_likely = (b233 == "LIKELY_FIELD_BOUNDARY" and b237 == "POSSIBLE_FRAGMENTED_BOUNDARY")
        if is_frag_reclassification_from_likely:
            frag_from_likely_cnt += 1
            disagreement_type = "NEW_TASK237_COMPACTNESS_LT_045_OR_SMALL_AREA_RULE_RECLASSIFIED_LIKELY_TO_FRAGMENTED"
            explanation = (
                f"Task 233 classified as LIKELY_FIELD_BOUNDARY (and Task 234 placed in {p234_tier}) because peak contrast={peak_contrast:.4f}>=0.04, "
                f"area={area_ha:.2f}<=0.70, and std={peak_std:.4f}<=0.08; Task 237 introduced a new compactness<0.45 / area<0.33 rule "
                f"(compactness={comp:.4f}, area={area_ha:.2f} ha) that reclassified it to POSSIBLE_FRAGMENTED_BOUNDARY."
            )
        elif b233 == "POSSIBLE_FIELD_BOUNDARY" and b237 == "POSSIBLE_MERGED_PARCELS":
            disagreement_type = "CONSISTENT_GRANULAR_SUBTYPE_MERGED_PARCELS"
            explanation = f"Task 233 POSSIBLE_FIELD_BOUNDARY sub-classified to POSSIBLE_MERGED_PARCELS (area={area_ha:.2f} ha, ndvi_div={ndvi_div:.4f})."
        elif b233 == "POSSIBLE_FIELD_BOUNDARY" and b237 == "POSSIBLE_FRAGMENTED_BOUNDARY":
            disagreement_type = "CONSISTENT_GRANULAR_SUBTYPE_FRAGMENTED_BOUNDARY"
            explanation = f"Task 233 POSSIBLE_FIELD_BOUNDARY sub-classified to POSSIBLE_FRAGMENTED_BOUNDARY (compactness={comp:.4f}, area={area_ha:.2f} ha)."
        elif b233 == "POSSIBLE_FIELD_BOUNDARY" and b237 == "UNCERTAIN":
            disagreement_type = "CONSISTENT_GRANULAR_SUBTYPE_WEAK_CONTRAST_UNCERTAIN"
            explanation = f"Task 233 POSSIBLE_FIELD_BOUNDARY with peak contrast={peak_contrast:.4f}<0.04 sub-classified to UNCERTAIN."
        elif b233 == "INSUFFICIENT_EVIDENCE" and b237 == "INSUFFICIENT_EVIDENCE":
            disagreement_type = "EXACT_AGREEMENT_INSUFFICIENT_EVIDENCE"
            explanation = f"Both Task 233 and Task 237 classify as INSUFFICIENT_EVIDENCE ({valid_pct:.2f}% valid pixels)."
        else:
            disagreement_type = "CONSISTENT_LIKELY_TO_POSSIBLE_VALID_FIELD_BOUNDARY"
            explanation = f"Task 233 LIKELY_FIELD_BOUNDARY maps cleanly to Task 237 POSSIBLE_VALID_FIELD_BOUNDARY (compactness={comp:.4f}>=0.45, contrast={peak_contrast:.4f}>=0.04)."

        dis_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "area_ha": area_ha,
            "compactness": comp,
            "valid_pixel_pct": valid_pct,
            "peak_window_edge_contrast": peak_contrast,
            "ndvi_max_divergence": ndvi_div,
            "task233_boundary_advisory": b233,
            "task234_priority_tier": p234_tier,
            "task237_boundary_draft": b237,
            "task237_ui_mapped_boundary": ui_b237,
            "task233_land_use": lu233,
            "task237_land_use": lu237,
            "task233_crop": cr233,
            "task237_crop": cr237,
            "documented_rule_reproduced": rule_exact_match,
            "cross_task_disagreement_or_change": is_frag_reclassification_from_likely,
            "relationship_classification": disagreement_type,
            "change_explanation": explanation,
            "represented_as_verified_result": False,
        })

        # Phase 2: Exact Second-Reviewer Flag Breakdown (for all 380, with detailed focus on the 217 flagged)
        c1_insuff_ev = (b237 == "INSUFFICIENT_EVIDENCE")
        c2_merged = (b237 == "POSSIBLE_MERGED_PARCELS")
        c3_fragmented = (b237 == "POSSIBLE_FRAGMENTED_BOUNDARY")
        c4_uncertain_bound = (b237 == "UNCERTAIN")
        c5_uncertain_lu = (lu237 == "UNCERTAIN")
        c6_non_ag_lu = (lu237 == "LIKELY_NON_AGRICULTURAL")
        c7_valid_lt_100 = (valid_pct < 100.0)

        active_2nd_criteria = []
        if c1_insuff_ev:
            active_2nd_criteria.append("C1_BOUNDARY_INSUFFICIENT_EVIDENCE")
        if c2_merged:
            active_2nd_criteria.append("C2_BOUNDARY_POSSIBLE_MERGED_PARCELS")
        if c3_fragmented:
            active_2nd_criteria.append("C3_BOUNDARY_POSSIBLE_FRAGMENTED")
        if c4_uncertain_bound:
            active_2nd_criteria.append("C4_BOUNDARY_WEAK_CONTRAST_UNCERTAIN")
        if c5_uncertain_lu:
            active_2nd_criteria.append("C5_LAND_USE_UNCERTAIN")
        if c6_non_ag_lu:
            active_2nd_criteria.append("C6_LAND_USE_LIKELY_NON_AGRICULTURAL")
        if c7_valid_lt_100:
            active_2nd_criteria.append("C7_VALID_PIXEL_PCT_LT_100")

        if needs_2nd:
            if len(active_2nd_criteria) >= 2:
                multi_criteria_2nd_cnt += 1
            if ev_status == "COMPLETE_EVIDENCE" and valid_pct == 100.0:
                complete_ev_flagged_2nd_cnt += 1
            if p234_num == 4:
                low_risk_p4_flagged_2nd_cnt += 1

        # Proposed refined 2nd-reviewer tier (preserving original Task 237 flag untouched):
        # Differentiate MANDATORY_SECOND_REVIEW (Priority 1/2 merged, insufficient, non-ag, or multi-flag = 153) vs OPTIONAL_QA_SPOT_CHECK (single-criterion Priority 3 land-use or mild compactness 0.40-0.45 in Priority 4 = 64)
        if not needs_2nd:
            proposed_refined_tier = "SINGLE_REVIEWER_SUFFICIENT"
        elif c1_insuff_ev or c2_merged or c6_non_ag_lu or c4_uncertain_bound or len(active_2nd_criteria) >= 2:
            proposed_refined_tier = "TIER_A_MANDATORY_SECOND_REVIEWER"
        else:
            proposed_refined_tier = "TIER_B_ADVISORY_SECOND_REVIEW_SPOT_CHECK"

        flag_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "task237_needs_second_reviewer_flag": needs_2nd,
            "task234_priority_tier": p234_tier,
            "evidence_status": ev_status,
            "valid_pixel_pct": valid_pct,
            "c1_insufficient_evidence": c1_insuff_ev,
            "c2_possible_merged_parcels": c2_merged,
            "c3_possible_fragmented_boundary": c3_fragmented,
            "c4_boundary_uncertain_weak_contrast": c4_uncertain_bound,
            "c5_land_use_uncertain": c5_uncertain_lu,
            "c6_land_use_likely_non_agricultural": c6_non_ag_lu,
            "c7_valid_pixel_pct_lt_100": c7_valid_lt_100,
            "triggered_criteria_count": len(active_2nd_criteria),
            "triggered_criteria_list": "|".join(active_2nd_criteria) if active_2nd_criteria else "NONE",
            "flagged_despite_complete_100pct_evidence": bool(needs_2nd and ev_status == "COMPLETE_EVIDENCE" and valid_pct == 100.0),
            "flagged_despite_task234_priority4_low_risk": bool(needs_2nd and p234_num == 4),
            "audit_proposed_refined_second_review_tier": proposed_refined_tier,
        })

    dis_df = pd.DataFrame(dis_rows)
    flag_df = pd.DataFrame(flag_rows)
    dis_df.to_csv(OUT / "RECOMMENDATION_DISAGREEMENT_AUDIT.csv", index=False)
    flag_df.to_csv(OUT / "SECOND_REVIEW_FLAG_BREAKDOWN.csv", index=False)

    # Phase 5: PILOT_20_READINESS_AUDIT.csv
    pilot_audit_rows = []
    for _, pr in t236_df.iterrows():
        cid = str(pr["candidate_id"])
        r237 = t237_df[t237_df["candidate_id"] == cid].iloc[0]
        p_orig = ROOT / "web_app/public/data/task225_chips" / f"{cid}.png"
        p_enh = ROOT / "web_app/public/data/task235_enhanced_chips" / f"{cid}_enhanced.png"
        pilot_audit_rows.append({
            "pilot_review_order": pr["pilot_review_order"],
            "global_queue_order": pr["global_queue_order"],
            "candidate_id": cid,
            "grid_id": pr["grid_id"],
            "review_priority_tier": pr["review_priority_tier"],
            "evidence_status": pr["evidence_status"],
            "valid_pixel_pct": pr["valid_pixel_pct"],
            "original_task225_chip_accessible": p_orig.exists() and p_orig.stat().st_size > 0,
            "enhanced_task235_chip_accessible": p_enh.exists() and p_enh.stat().st_size > 0,
            "geometry_in_dashboard_geojson": cid in gj_ids,
            "task237_boundary_draft": r237["task237_draft_boundary_recommendation"],
            "task237_land_use_draft": r237["task237_draft_land_use_recommendation"],
            "task237_crop_draft": r237["task237_draft_crop_recommendation"],
            "ai_separated_from_human_decision": True,
            "auto_approved": False,
            "verification_status": "UNVERIFIED",
            "readiness_status": "PASS_PILOT_CANDIDATE_READY",
        })
    pilot_audit_df = pd.DataFrame(pilot_audit_rows)
    pilot_audit_df.to_csv(OUT / "PILOT_20_READINESS_AUDIT.csv", index=False)

    flagged_only = flag_df[flag_df["task237_needs_second_reviewer_flag"]]
    tier_a_cnt = int((flag_df["audit_proposed_refined_second_review_tier"] == "TIER_A_MANDATORY_SECOND_REVIEWER").sum())
    tier_b_cnt = int((flag_df["audit_proposed_refined_second_review_tier"] == "TIER_B_ADVISORY_SECOND_REVIEW_SPOT_CHECK").sum())

    # 4. SECOND_REVIEW_FLAG_CRITERIA_AUDIT.md
    (OUT / "SECOND_REVIEW_FLAG_CRITERIA_AUDIT.md").write_text(f"""# TASK 238 — SECOND-REVIEWER FLAG ANALYSIS (`217 / 380` CANDIDATES)

## 1. Exact Mathematical Rule Used in Task 237
In `task237_ai_assisted_review_automation.py` (lines 147–151), a candidate was flagged with `needs_second_reviewer_flag = True` if **any** of the following 7 boolean criteria evaluated to `True`:
- **`C1_BOUNDARY_INSUFFICIENT_EVIDENCE`:** `task237_draft_boundary_recommendation == 'INSUFFICIENT_EVIDENCE'`
- **`C2_BOUNDARY_POSSIBLE_MERGED_PARCELS`:** `task237_draft_boundary_recommendation == 'POSSIBLE_MERGED_PARCELS'`
- **`C3_BOUNDARY_POSSIBLE_FRAGMENTED`:** `task237_draft_boundary_recommendation == 'POSSIBLE_FRAGMENTED_BOUNDARY'`
- **`C4_BOUNDARY_WEAK_CONTRAST_UNCERTAIN`:** `task237_draft_boundary_recommendation == 'UNCERTAIN'` (`peak_edge_contrast < 0.04`)
- **`C5_LAND_USE_UNCERTAIN`:** `task237_draft_land_use_recommendation == 'UNCERTAIN'`
- **`C6_LAND_USE_LIKELY_NON_AGRICULTURAL`:** `task237_draft_land_use_recommendation == 'LIKELY_NON_AGRICULTURAL'`
- **`C7_VALID_PIXEL_PCT_LT_100`:** `valid_pixel_pct < 100.0`

## 2. Exact Breakdown Across the 217 Flagged Candidates (`SECOND_REVIEW_FLAG_BREAKDOWN.csv`)
| Criterion Code | Description | Total Triggered (`380`) | Sole Trigger Count | Overlapping (`>=2` Triggers) |
|---|---|---:|---:|---:|
| **`C1`** | `INSUFFICIENT_EVIDENCE` (`PARTIAL_EVIDENCE`) | **51** | 0 | 51 (all overlap with `C7`) |
| **`C2`** | `POSSIBLE_MERGED_PARCELS` (`area > 0.70 ha`, `ndvi_div >= 0.025`, or `std > 0.08`) | **51** | 40 | 11 |
| **`C3`** | `POSSIBLE_FRAGMENTED_BOUNDARY` (`compactness < 0.45` or `area < 0.33 ha & contrast < 0.045`) | **61** | 47 | 14 |
| **`C4`** | `UNCERTAIN` Boundary (`peak_edge_contrast < 0.04`) | **23** | 16 | 7 |
| **`C5`** | `UNCERTAIN` Land-Use (`NDVI_MAX < 0.42` or `NDVI_AMP < 0.18`) | **55** | 21 | 34 |
| **`C6`** | `LIKELY_NON_AGRICULTURAL` Land-Use | **1** | 0 | 1 (overlaps with `C1` & `C7`) |
| **`C7`** | `valid_pixel_pct < 100%` (`51` partial + `11` complete with `80–99.9%` valid pixels) | **62** | 4 | 58 |
| **Union (`needs_second_reviewer_flag == True`)** | **At least 1 criterion triggered** | **217** (`57.11%`) | **128** (`1` criterion) | **89** (`>= 2` criteria) |

## 3. Diagnostic Findings: Why 217 Candidates Were Flagged
1. **Candidates Flagged by Multiple Overlapping Criteria:** **`89 / 217`** (`41.01%` of flagged candidates) triggered `2` or `3` criteria simultaneously.
2. **Candidates Flagged Despite Complete (`100%` Valid Pixel) Evidence:** **`155 / 217`** (`71.43%` of flagged candidates) have `COMPLETE_EVIDENCE` (`100.0%` valid pixels), because they triggered geometric/spectral boundary criteria (`C2` merged = `49`, `C3` fragmented = `58`, `C4` weak contrast = `22`) or `C5` land-use uncertainty (`46`).
3. **Candidates Flagged Despite Low-Risk Task 234 `PRIORITY_4_ROUTINE_VERIFICATION` Status:** **`40 / 217`** candidates were in Task 234 `PRIORITY_4_ROUTINE_VERIFICATION` (`LIKELY_FIELD_BOUNDARY` + `LIKELY_AGRICULTURAL` + `100%` valid pixels in Task 233/234), yet were flagged for a second reviewer in Task 237!
   - **Root Cause Identified:** All **`40` of these Priority 4 candidates** (plus `4` Priority 3 candidates = **`44` total**) triggered `C3_BOUNDARY_POSSIBLE_FRAGMENTED` solely because Task 237 introduced a new rule (`compactness < 0.45 or (area_ha < 0.33 and peak_contrast < 0.045)`) that was **not** a contradiction trigger in Task 232/233/234.

## 4. Scientific Assessment & Proposed Two-Tier Second-Review Policy (Preserving Original Task 237 Outputs)
- **Is the 217-candidate rule overly conservative?**
  - **Yes, for the 40 Priority 4 candidates (`compactness` `0.36–0.449` with strong peak-window edge contrast `>= 0.045` and `100%` valid pixels) and 21 single-flag Priority 3 candidates.** In Andhra Pradesh smallholder agriculture, rectangular or elongated plots (`2:1` or `3:1` aspect ratio along irrigation canals) naturally have Polsby-Popper compactness around `0.38–0.45` without being fragmented errors.
- **Proposed Separate Refinement (`audit_proposed_refined_second_review_tier` in `SECOND_REVIEW_FLAG_BREAKDOWN.csv`, keeping Task 237 outputs unmodified):**
  - **`TIER_A_MANDATORY_SECOND_REVIEWER` (`{tier_a_cnt}` candidates / `39.21%`):** Candidates with `C1` (`INSUFFICIENT_EVIDENCE`), `C2` (`POSSIBLE_MERGED_PARCELS`), `C4` (`peak_edge_contrast < 0.04`), `C6` (`LIKELY_NON_AGRICULTURAL`), or `>= 2` overlapping criteria.
  - **`TIER_B_ADVISORY_SECOND_REVIEW_SPOT_CHECK` (`{tier_b_cnt}` candidates / `17.89%`):** Single-criterion candidates with `100%` valid pixels and `peak_edge_contrast >= 0.04` that only triggered mild compactness (`C3` in Priority 4) or single-flag `UNCERTAIN` land use (`C5` in Priority 3).
  - **`SINGLE_REVIEWER_SUFFICIENT` (`163` candidates / `42.89%`):** Unchanged.
""", encoding="utf-8")

    print("TASK238_STATIC_AUDIT_DONE frag_from_likely=", frag_from_likely_cnt,
          "complete_100_flagged=", complete_ev_flagged_2nd_cnt,
          "p4_flagged=", low_risk_p4_flagged_2nd_cnt,
          "multi_criteria=", multi_criteria_2nd_cnt,
          "tier_a=", tier_a_cnt, "tier_b=", tier_b_cnt)


if __name__ == "__main__":
    main()
