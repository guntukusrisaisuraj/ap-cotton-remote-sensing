import hashlib
import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(".")
IN_225 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task225_human_review_evidence"
IN_233 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task233_controlled_360_candidate_expansion"
WEB_CHIPS = ROOT / "web_app/public/data/task225_chips"

OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task234_statewide_review_prioritisation"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    df = pd.read_csv(IN_233 / "COMPLETE_380_CANDIDATE_AI_INDEX.csv", keep_default_na=False)
    queue_df = pd.read_csv(IN_225 / "HUMAN_REVIEW_QUEUE.csv", keep_default_na=False)

    # 1. Input Validation
    assert len(df) == 380, f"Expected 380 rows, got {len(df)}"
    assert df["candidate_id"].nunique() == 380, "Duplicate candidate_ids found"
    cells = sorted(df["grid_id"].astype(str).unique().tolist())
    assert len(cells) == 19, f"Expected 19 cells, got {len(cells)}"
    assert "AP_GRID_10K_CELL_1303" not in cells, "Cell1303 must be excluded"
    assert (df.groupby("grid_id").size() == 20).all(), "Each cell must have exactly 20 candidates"
    assert (df["verification_status"] == "UNVERIFIED").all(), "All 380 candidates must be UNVERIFIED"
    assert (df["training_eligible"].astype(str) == "False").all(), "All 380 candidates must have training_eligible=False"
    assert (df["ai_crop_recommendation"] == "UNKNOWN").all(), "All 380 crop recommendations must be UNKNOWN"

    # 2. Separate Review Priority Classification Flags (Multiple flags permitted per candidate)
    prio_rows = []
    ev_rows = []
    ui_prio_map = {}

    for _, r in df.iterrows():
        cid = str(r["candidate_id"])
        grid_id = str(r["grid_id"])
        area_ha = float(r["area_ha"])
        comp = float(r["compactness"])
        ev_status = str(r["evidence_status"])
        valid_pct = float(r["valid_pixel_pct"])
        opt_wins = int(r["optical_windows_available"])
        b_rec = str(r["ai_boundary_recommendation"])
        lu_rec = str(r["ai_land_use_recommendation"])
        pheno = str(r["seasonal_phenology_profile"])
        peak_win = str(r["peak_window_selected"])
        peak_contrast = float(r["peak_window_edge_contrast"])
        peak_std = float(r["peak_window_interior_ndvi_std"]) if str(r["peak_window_interior_ndvi_std"]) not in ("", "nan", "None") else 0.0
        ndvi_div = float(r["ndvi_max_divergence"]) if str(r["ndvi_max_divergence"]) not in ("", "nan", "None") else 0.0
        multi_het = str(r["multi_parcel_heterogeneity_flag"]) == "True"

        # 6 Separate Boolean Flags
        f_insuff_bound = b_rec == "INSUFFICIENT_EVIDENCE"
        f_poss_bound = b_rec == "POSSIBLE_FIELD_BOUNDARY"
        f_unc_lu = lu_rec == "UNCERTAIN"
        f_non_ag = lu_rec == "LIKELY_NON_AGRICULTURAL"
        f_partial_ev = ev_status != "COMPLETE_EVIDENCE" or valid_pct < 100.0 or opt_wins < 4
        f_multi_het = bool(multi_het or area_ha > 0.70 or ndvi_div >= 0.025 or peak_std > 0.08)

        active_flags = []
        if f_insuff_bound:
            active_flags.append("INSUFFICIENT_BOUNDARY_EVIDENCE")
        if f_poss_bound:
            active_flags.append("POSSIBLE_FIELD_BOUNDARY")
        if f_unc_lu:
            active_flags.append("UNCERTAIN_LAND_USE")
        if f_non_ag:
            active_flags.append("LIKELY_NON_AGRICULTURAL")
        if f_partial_ev:
            active_flags.append("PARTIAL_OR_MISSING_EVIDENCE")
        if f_multi_het:
            active_flags.append("POSSIBLE_MULTI_PARCEL_HETEROGENEITY")

        flags_str = "|".join(active_flags) if active_flags else "ROUTINE_VERIFICATION_NO_WARNING_FLAGS"

        # 3. Review Queue Assignment (Priority 1 to Priority 4)
        # Priority 1: Candidates requiring additional evidence or boundary inspection (INSUFFICIENT_BOUNDARY_EVIDENCE, PARTIAL_OR_MISSING_EVIDENCE, or LIKELY_NON_AGRICULTURAL)
        # Priority 2: Candidates with possible field-boundary issues (POSSIBLE_FIELD_BOUNDARY or POSSIBLE_MULTI_PARCEL_HETEROGENEITY)
        # Priority 3: Candidates with land-use uncertainty (UNCERTAIN_LAND_USE)
        # Priority 4: Remaining candidates requiring routine verification
        if f_insuff_bound or f_partial_ev or f_non_ag:
            q_tier = "PRIORITY_1_ADDITIONAL_EVIDENCE_OR_BOUNDARY_INSPECTION"
            q_num = 1
            reason_parts = []
            if f_insuff_bound:
                reason_parts.append(f"insufficient boundary evidence ({valid_pct:.1f}% valid pixels)")
            if f_partial_ev and not f_insuff_bound:
                reason_parts.append(f"partial/masked seasonal chip ({valid_pct:.1f}% valid pixels across {opt_wins}/4 windows)")
            if f_non_ag:
                reason_parts.append("non-agricultural spectral signature requires exclusion check")
            if f_poss_bound or f_multi_het:
                reason_parts.append(f"overlapping boundary/merge risk (area={area_ha:.2f} ha, contrast={peak_contrast:.4f})")
            if f_unc_lu:
                reason_parts.append("overlapping land-use uncertainty")
            prio_reason = "Priority 1: " + "; ".join(reason_parts) + "."
        elif f_poss_bound or f_multi_het:
            q_tier = "PRIORITY_2_POSSIBLE_FIELD_BOUNDARY_ISSUES"
            q_num = 2
            reason_parts = []
            if area_ha > 0.70:
                reason_parts.append(f"area={area_ha:.2f} ha > 0.70 ha multi-parcel merge threshold")
            if peak_contrast < 0.04:
                reason_parts.append(f"weak {peak_win} peak edge contrast={peak_contrast:.4f} < 0.04")
            if ndvi_div >= 0.025:
                reason_parts.append(f"Band39 vs window-mean NDVI divergence={ndvi_div:.4f} >= 0.025")
            if peak_std > 0.08:
                reason_parts.append(f"internal NDVI std={peak_std:.4f} > 0.08")
            if f_unc_lu:
                reason_parts.append("overlapping land-use uncertainty")
            prio_reason = "Priority 2: " + ("; ".join(reason_parts) if reason_parts else "possible boundary irregularity") + "."
        elif f_unc_lu:
            q_tier = "PRIORITY_3_LAND_USE_UNCERTAINTY"
            q_num = 3
            prio_reason = (
                f"Priority 3: Compact complete-evidence boundary (area={area_ha:.2f} ha, {peak_win} contrast={peak_contrast:.4f}) "
                f"but moderate seasonal vegetation (phenology={pheno}) requires agricultural vs fallow/scrub confirmation."
            )
        else:
            q_tier = "PRIORITY_4_ROUTINE_VERIFICATION"
            q_num = 4
            prio_reason = (
                f"Priority 4: Routine verification of complete-evidence compact parcel (area={area_ha:.2f} ha, "
                f"{peak_win} contrast={peak_contrast:.4f}, phenology={pheno}); keep Crop UNKNOWN_UNVERIFIED without ground truth."
            )

        # Composite score components (higher = review earlier):
        # 1. Evidence completeness gap (0..30)
        c_ev = round((100.0 - valid_pct) * 0.6 + (4 - opt_wins) * 5.0, 2)
        # 2. Boundary uncertainty (0..25)
        c_bd = 25.0 if f_insuff_bound else (18.0 if f_poss_bound else round(max(0.0, (0.08 - peak_contrast) * 100.0), 2))
        # 3. Land-use uncertainty (0..20)
        c_lu = 20.0 if f_non_ag else (14.0 if f_unc_lu else 0.0)
        # 4. Geometry irregularity & multi-parcel heterogeneity (0..20)
        c_gm = round((1.0 - comp) * 12.0 + (8.0 if area_ha > 0.70 else 0.0) + (6.0 if ndvi_div >= 0.025 else 0.0), 2)
        # 5. Contradictory seasonal evidence (0..15)
        c_se = round(int(r["contradiction_triggers_count"]) * 5.0, 2)

        composite_score = round((5 - q_num) * 100.0 + c_ev + c_bd + c_lu + c_gm + c_se, 2)

        # 4. Evidence Readiness Audit (Check local chip accessibility + identify beneficial supplementary views from existing local 45-band cube)
        chip_p = WEB_CHIPS / f"{cid}.png"
        chip_exists = chip_p.exists() and chip_p.stat().st_size > 0
        chip_bytes = chip_p.stat().st_size if chip_exists else 0

        benefit_natural_or_fcc = bool(f_unc_lu or f_non_ag or f_partial_ev)
        benefit_sar_vv_vh = bool(f_partial_ev or f_unc_lu)
        benefit_boundary_zoom = bool(f_poss_bound or f_multi_het or peak_contrast < 0.05)
        rec_views = []
        if benefit_natural_or_fcc:
            rec_views.append("SEASONAL_FALSE_COLOUR_AND_OPTICAL_CONTEXT")
        if benefit_sar_vv_vh:
            rec_views.append("EXISTING_CUBE_SAR_VV_VH_COMPARISON_UNCALIBRATED_DN")
        if benefit_boundary_zoom:
            rec_views.append(f"PEAK_WINDOW_{peak_win}_BOUNDARY_CONTRAST_ZOOM")
        if not rec_views:
            rec_views.append("STANDARD_8_PANEL_TASK225_CHIP_SUFFICIENT")

        prio_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "review_priority_tier": q_tier,
            "priority_tier_number": q_num,
            "composite_priority_score": composite_score,
            "flag_insufficient_boundary_evidence": f_insuff_bound,
            "flag_possible_field_boundary": f_poss_bound,
            "flag_uncertain_land_use": f_unc_lu,
            "flag_likely_non_agricultural": f_non_ag,
            "flag_partial_or_missing_evidence": f_partial_ev,
            "flag_possible_multi_parcel_heterogeneity": f_multi_het,
            "active_flag_count": len(active_flags),
            "active_priority_flags": flags_str,
            "prioritisation_reason": prio_reason,
            "evidence_completeness_component": c_ev,
            "boundary_uncertainty_component": c_bd,
            "land_use_uncertainty_component": c_lu,
            "geometry_irregularity_component": c_gm,
            "contradictory_seasonal_component": c_se,
            "ai_boundary_advisory": b_rec,
            "ai_land_use_advisory": lu_rec,
            "ai_crop_advisory": "UNKNOWN",
            "seasonal_phenology_profile": pheno,
            "evidence_status": ev_status,
            "valid_pixel_pct": valid_pct,
            "peak_window_selected": peak_win,
            "peak_window_edge_contrast": peak_contrast,
            "area_ha": area_ha,
            "compactness": comp,
            "ai_confidence_level": r["ai_confidence_level"],
            "verification_status": "UNVERIFIED",
            "training_eligible": False,
        })

        ev_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "review_priority_tier": q_tier,
            "task225_chip_url": f"/data/task225_chips/{cid}.png",
            "task225_chip_accessible_on_disk": chip_exists,
            "task225_chip_bytes": chip_bytes,
            "evidence_status": ev_status,
            "valid_pixel_pct": valid_pct,
            "optical_windows_available": opt_wins,
            "benefit_from_seasonal_false_colour_comparison": benefit_natural_or_fcc,
            "benefit_from_existing_sar_vv_vh_comparison": benefit_sar_vv_vh,
            "benefit_from_enhanced_boundary_visualisation": benefit_boundary_zoom,
            "recommended_supplementary_local_views": "|".join(rec_views),
        })

    prio_df = pd.DataFrame(prio_rows)

    # Deterministic candidate ordering preserving grid-cell representation (round-robin across the 19 cells within each Priority Tier)
    prio_df = prio_df.sort_values(
        ["priority_tier_number", "composite_priority_score", "grid_id", "candidate_id"],
        ascending=[True, False, True, True],
    ).reset_index(drop=True)
    prio_df[" within_cell_tier_rank"] = prio_df.groupby(["priority_tier_number", "grid_id"]).cumcount() + 1
    prio_df = prio_df.sort_values(
        ["priority_tier_number", " within_cell_tier_rank", "composite_priority_score", "grid_id", "candidate_id"],
        ascending=[True, True, False, True, True],
    ).reset_index(drop=True)
    prio_df = prio_df.drop(columns=[" within_cell_tier_rank"])
    prio_df["global_queue_order"] = prio_df.index + 1

    # Assign structured human-review batches of 20 candidates (19 batches × 20 = 380)
    prio_df["review_batch_id"] = [f"STATEWIDE_REVIEW_BATCH_{(i // 20) + 1:02d}" for i in range(len(prio_df))]
    prio_df.to_csv(OUT / "STATEWIDE_REVIEW_PRIORITY.csv", index=False)

    # 3. REVIEW_QUEUE_BY_GRID_CELL.csv
    cell_q = (
        prio_df.groupby(["grid_id", "review_priority_tier"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    for col in [
        "PRIORITY_1_ADDITIONAL_EVIDENCE_OR_BOUNDARY_INSPECTION",
        "PRIORITY_2_POSSIBLE_FIELD_BOUNDARY_ISSUES",
        "PRIORITY_3_LAND_USE_UNCERTAINTY",
        "PRIORITY_4_ROUTINE_VERIFICATION",
    ]:
        if col not in cell_q.columns:
            cell_q[col] = 0
    cell_q["total_candidates"] = cell_q[
        [
            "PRIORITY_1_ADDITIONAL_EVIDENCE_OR_BOUNDARY_INSPECTION",
            "PRIORITY_2_POSSIBLE_FIELD_BOUNDARY_ISSUES",
            "PRIORITY_3_LAND_USE_UNCERTAINTY",
            "PRIORITY_4_ROUTINE_VERIFICATION",
        ]
    ].sum(axis=1)
    cell_q.to_csv(OUT / "REVIEW_QUEUE_BY_GRID_CELL.csv", index=False)

    # 4. REVIEW_PRIORITY_SUMMARY.csv
    tier_sum = (
        prio_df.groupby(["priority_tier_number", "review_priority_tier"])
        .agg(
            candidate_count=("candidate_id", "count"),
            share_pct=("candidate_id", lambda s: round(len(s) / 380.0 * 100.0, 2)),
            unique_cells_covered=("grid_id", "nunique"),
            mean_composite_score=("composite_priority_score", lambda s: round(float(s.mean()), 2)),
            flag_insufficient_boundary_count=("flag_insufficient_boundary_evidence", "sum"),
            flag_possible_boundary_count=("flag_possible_field_boundary", "sum"),
            flag_uncertain_land_use_count=("flag_uncertain_land_use", "sum"),
            flag_likely_non_ag_count=("flag_likely_non_agricultural", "sum"),
            flag_partial_evidence_count=("flag_partial_or_missing_evidence", "sum"),
            flag_multi_parcel_het_count=("flag_possible_multi_parcel_heterogeneity", "sum"),
            multi_flag_candidates_count=("active_flag_count", lambda s: int((s >= 2).sum())),
        )
        .reset_index()
    )
    tier_sum.to_csv(OUT / "REVIEW_PRIORITY_SUMMARY.csv", index=False)

    # 5. EVIDENCE_READINESS_AUDIT.csv
    ev_df = pd.DataFrame(ev_rows)
    assert ev_df["task225_chip_accessible_on_disk"].all(), "All 380 Task 225 chips must be accessible on disk"
    ev_df.to_csv(OUT / "EVIDENCE_READINESS_AUDIT.csv", index=False)

    # 6. HUMAN_REVIEW_BATCH_MANIFEST.csv
    batch_man = (
        prio_df.groupby("review_batch_id")
        .agg(
            batch_size=("candidate_id", "count"),
            min_queue_order=("global_queue_order", "min"),
            max_queue_order=("global_queue_order", "max"),
            unique_cells_in_batch=("grid_id", "nunique"),
            primary_priority_tiers=("review_priority_tier", lambda s: "|".join(sorted(s.unique()))),
            first_candidate_id=("candidate_id", "first"),
            last_candidate_id=("candidate_id", "last"),
        )
        .reset_index()
    )
    batch_man.to_csv(OUT / "HUMAN_REVIEW_BATCH_MANIFEST.csv", index=False)

    # Update web_app JSON map with Task 234 priority tier, flags, queue order, batch_id, and prioritisation_reason
    ui_380_path = ROOT / "web_app/public/data/task233_ai_full_380_analysis.json"
    ui_380_data = json.loads(ui_380_path.read_text(encoding="utf-8"))
    for _, r in prio_df.iterrows():
        cid = str(r["candidate_id"])
        if cid in ui_380_data:
            ui_380_data[cid]["review_priority_tier"] = str(r["review_priority_tier"])
            ui_380_data[cid]["priority_tier_number"] = int(r["priority_tier_number"])
            ui_380_data[cid]["global_queue_order"] = int(r["global_queue_order"])
            ui_380_data[cid]["review_batch_id"] = str(r["review_batch_id"])
            ui_380_data[cid]["active_priority_flags"] = str(r["active_priority_flags"])
            ui_380_data[cid]["prioritisation_reason"] = str(r["prioritisation_reason"])
            ui_380_data[cid]["composite_priority_score"] = float(r["composite_priority_score"])

    ui_380_path.write_text(json.dumps(ui_380_data, allow_nan=False), encoding="utf-8")
    (ROOT / "web_app/public/data/task234_statewide_review_priority.json").write_text(
        json.dumps(ui_380_data, allow_nan=False), encoding="utf-8"
    )

    # 8. PRODUCTION_DATA_INTEGRITY_REPORT.json
    (OUT / "PRODUCTION_DATA_INTEGRITY_REPORT.json").write_text(json.dumps({
        "total_candidates_prioritised": len(prio_df),
        "unique_candidate_ids": int(prio_df["candidate_id"].nunique()),
        "unique_approved_cells": int(prio_df["grid_id"].nunique()),
        "candidates_per_cell": 20,
        "cell_1303_excluded": "AP_GRID_10K_CELL_1303" not in set(prio_df["grid_id"].astype(str)),
        "all_380_unverified": bool((prio_df["verification_status"] == "UNVERIFIED").all()),
        "all_380_training_eligible_false": bool((prio_df["training_eligible"] == False).all()),
        "all_380_crop_advisory_unknown": bool((prio_df["ai_crop_advisory"] == "UNKNOWN").all()),
        "task225_chips_accessible_count": int(ev_df["task225_chip_accessible_on_disk"].sum()),
        "human_decisions_created": 0,
        "priority_tier_counts": prio_df["review_priority_tier"].value_counts().to_dict(),
        "individual_flag_counts": {
            "INSUFFICIENT_BOUNDARY_EVIDENCE": int(prio_df["flag_insufficient_boundary_evidence"].sum()),
            "POSSIBLE_FIELD_BOUNDARY": int(prio_df["flag_possible_field_boundary"].sum()),
            "UNCERTAIN_LAND_USE": int(prio_df["flag_uncertain_land_use"].sum()),
            "LIKELY_NON_AGRICULTURAL": int(prio_df["flag_likely_non_agricultural"].sum()),
            "PARTIAL_OR_MISSING_EVIDENCE": int(prio_df["flag_partial_or_missing_evidence"].sum()),
            "POSSIBLE_MULTI_PARCEL_HETEROGENEITY": int(prio_df["flag_possible_multi_parcel_heterogeneity"].sum()),
        },
        "overlapping_multi_flag_candidates_count": int((prio_df["active_flag_count"] >= 2).sum()),
        "status": "PASS",
    }, indent=2), encoding="utf-8")

    # 9. BASELINE_INTEGRITY_REPORT.json
    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not Path(p.strip()).exists() or hashlib.sha256(Path(p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    print("TASK234_DONE total=", len(prio_df), "chips_ok=", int(ev_df["task225_chip_accessible_on_disk"].sum()))
    print("Tiers:", prio_df["review_priority_tier"].value_counts().to_dict())
    print("Multi-flag count:", int((prio_df["active_flag_count"] >= 2).sum()))
    print("Flags:", {
        "INSUFFICIENT_BOUNDARY_EVIDENCE": int(prio_df["flag_insufficient_boundary_evidence"].sum()),
        "POSSIBLE_FIELD_BOUNDARY": int(prio_df["flag_possible_field_boundary"].sum()),
        "UNCERTAIN_LAND_USE": int(prio_df["flag_uncertain_land_use"].sum()),
        "LIKELY_NON_AGRICULTURAL": int(prio_df["flag_likely_non_agricultural"].sum()),
        "PARTIAL_OR_MISSING_EVIDENCE": int(prio_df["flag_partial_or_missing_evidence"].sum()),
        "POSSIBLE_MULTI_PARCEL_HETEROGENEITY": int(prio_df["flag_possible_multi_parcel_heterogeneity"].sum()),
    })
    print("Baseline:", base["matched"], "/", base["total"])


if __name__ == "__main__":
    main()
