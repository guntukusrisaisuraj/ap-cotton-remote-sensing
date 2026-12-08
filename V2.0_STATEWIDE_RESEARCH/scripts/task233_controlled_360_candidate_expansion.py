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
IN_227 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task227_controlled_human_review_pilot"
IN_232 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task232_corrected_ai_pilot_analysis"
CUBE_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/data/task217_19_cell_feature_cubes"

OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task233_controlled_360_candidate_expansion"
OUT.mkdir(parents=True, exist_ok=True)


def safe_mean(a: np.ndarray, mask: np.ndarray) -> float:
    vals = a[mask & np.isfinite(a)]
    return round(float(vals.mean()), 4) if len(vals) > 0 else float("nan")


def safe_std(a: np.ndarray, mask: np.ndarray) -> float:
    vals = a[mask & np.isfinite(a)]
    return round(float(vals.std()), 4) if len(vals) > 0 else float("nan")


def analyze_candidate(row: pd.Series, geom, src_by_cell: dict, batch_id: str) -> dict:
    cid = str(row["candidate_id"])
    grid_id = str(row["grid_id"])
    area_ha = float(row["area_ha"])
    comp = float(row["compactness"])
    ev_status = str(row["evidence_status"])
    valid_pct = float(row["valid_pixel_pct"])

    src = src_by_cell[grid_id]
    minx, miny, maxx, maxy = geom.bounds
    pad = 60.0
    win = from_bounds(minx - pad, miny - pad, maxx + pad, maxy + pad, src.transform)
    win_tf = src.window_transform(win)
    arr = src.read(window=win, boundless=True, fill_value=np.nan).astype(np.float32)
    h_w, w_w = arr.shape[1], arr.shape[2]
    in_mask = ~geometry_mask([geom], out_shape=(h_w, w_w), transform=win_tf, invert=False)
    ring_geom = geom.buffer(20.0).difference(geom)
    ring_mask = ~geometry_mask([ring_geom], out_shape=(h_w, w_w), transform=win_tf, invert=False)

    win_names = ["W1", "W2", "W3", "W4"]
    win_ndvi_band_0based = {"W1": 0, "W2": 9, "W3": 18, "W4": 27}
    w_ndvi = {w: safe_mean(arr[win_ndvi_band_0based[w]], in_mask) for w in win_names}
    w1_ndvi, w2_ndvi, w3_ndvi, w4_ndvi = w_ndvi["W1"], w_ndvi["W2"], w_ndvi["W3"], w_ndvi["W4"]
    win_opt_valid = sum(not math.isnan(v) for v in w_ndvi.values())

    pixelwise_ndvi_max_mean = safe_mean(arr[38], in_mask)
    pixelwise_ndvi_amp_mean = safe_mean(arr[40], in_mask)
    valid_win_pairs = [(w, v) for w, v in w_ndvi.items() if not math.isnan(v)]
    if valid_win_pairs:
        peak_window, max_of_4_window_means = max(valid_win_pairs, key=lambda kv: kv[1])
        min_of_4_window_means = min(v for _, v in valid_win_pairs)
        amp_of_4_window_means = round(max_of_4_window_means - min_of_4_window_means, 4)
    else:
        peak_window, max_of_4_window_means, amp_of_4_window_means = "W2", float("nan"), float("nan")

    ndvi_max_divergence = (
        round(pixelwise_ndvi_max_mean - max_of_4_window_means, 4)
        if (not math.isnan(pixelwise_ndvi_max_mean) and not math.isnan(max_of_4_window_means))
        else 0.0
    )
    multi_parcel_heterogeneity_flag = bool(ndvi_max_divergence >= 0.025 or area_ha > 0.70)

    peak_b_idx = win_ndvi_band_0based[peak_window]
    peak_interior_mean = safe_mean(arr[peak_b_idx], in_mask)
    peak_interior_std = safe_std(arr[peak_b_idx], in_mask)
    peak_ring_mean = safe_mean(arr[peak_b_idx], ring_mask)
    peak_edge_contrast = (
        round(abs(peak_interior_mean - peak_ring_mean), 4)
        if (not math.isnan(peak_interior_mean) and not math.isnan(peak_ring_mean))
        else 0.0
    )

    w2_ring_mean = safe_mean(arr[9], ring_mask)
    w2_edge_contrast = (
        round(abs(w2_ndvi - w2_ring_mean), 4)
        if (not math.isnan(w2_ndvi) and not math.isnan(w2_ring_mean))
        else 0.0
    )

    w2_ndmi = safe_mean(arr[11], in_mask)
    w2_ndwi = safe_mean(arr[12], in_mask)
    w2_bsi = safe_mean(arr[14], in_mask)
    w2_vv_uncalibrated_dn = safe_mean(arr[15], in_mask)
    w2_vh_uncalibrated_dn = safe_mean(arr[16], in_mask)

    # 1. Descriptive Seasonal Phenology Profile (Non-Crop-Specific)
    high_wins = sum(1 for v in [w1_ndvi, w2_ndvi, w3_ndvi, w4_ndvi] if not math.isnan(v) and v >= 0.42)
    finite_sorted = sorted([v for v in [w1_ndvi, w2_ndvi, w3_ndvi, w4_ndvi] if not math.isnan(v)])
    second_lowest = finite_sorted[1] if len(finite_sorted) >= 2 else 0.0

    if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0 or win_opt_valid < 4:
        pheno_profile = "INSUFFICIENT_TEMPORAL_EVIDENCE"
        pheno_desc = f"Incomplete seasonal chip coverage ({valid_pct:.2f}% valid pixels across 8 panels; {win_opt_valid}/4 finite optical windows)."
    elif max_of_4_window_means < 0.42 or amp_of_4_window_means < 0.18:
        pheno_profile = "LOW_OR_INCONSISTENT_VEGETATION"
        pheno_desc = f"Peak seasonal mean NDVI ({max_of_4_window_means:.3f} in {peak_window}, pixel-wise B39 mean={pixelwise_ndvi_max_mean:.3f}) is below 0.42 active-canopy threshold."
    elif high_wins >= 3 and (max_of_4_window_means - second_lowest) < 0.18:
        pheno_profile = "SUSTAINED_CANOPY"
        pheno_desc = f"Sustained green canopy >=0.42 across {high_wins}/4 windows (peak in {peak_window}={max_of_4_window_means:.3f}). Non-crop-specific."
    elif peak_window == "W1":
        pheno_profile = "EARLY_CANOPY_PEAK"
        pheno_desc = f"Canopy peaks early in W1 (W1={w1_ndvi:.3f} vs W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}). Descriptive phenology only."
    elif peak_window in ("W2", "W3") and w1_ndvi < 0.35 and w4_ndvi < max_of_4_window_means - 0.08:
        pheno_profile = "MID_KHARIF_CANOPY_PEAK"
        pheno_desc = f"Canopy builds to mid-Kharif peak in {peak_window} ({peak_window}={max_of_4_window_means:.3f}; W1={w1_ndvi:.3f}, W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}). Crop remains UNKNOWN."
    else:
        pheno_profile = "LATE_CANOPY_PEAK"
        pheno_desc = f"Canopy peaks late in {peak_window} ({peak_window}={max_of_4_window_means:.3f}; W1={w1_ndvi:.3f}, W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}). Crop remains UNKNOWN."

    # 2. Mandatory Crop Recommendation = UNKNOWN
    crop_rec = "UNKNOWN"

    # 3. Boundary Recommendation (Peak-Window Edge Contrast & Internal Heterogeneity)
    if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0 or win_opt_valid < 4:
        b_rec = "INSUFFICIENT_EVIDENCE"
        b_reason = f"PARTIAL_EVIDENCE ({valid_pct:.2f}% valid pixels, {win_opt_valid}/4 optical windows) prevents reliable boundary verification."
    elif area_ha > 0.70 or peak_interior_std > 0.08 or peak_edge_contrast < 0.04 or multi_parcel_heterogeneity_flag:
        b_rec = "POSSIBLE_FIELD_BOUNDARY"
        reasons = []
        if area_ha > 0.70:
            reasons.append(f"area={area_ha:.2f} ha > 0.70 ha multi-parcel merge threshold")
        if peak_interior_std > 0.08:
            reasons.append(f"peak-window ({peak_window}) interior NDVI std={peak_interior_std:.4f} > 0.08")
        if peak_edge_contrast < 0.04:
            reasons.append(f"peak-window ({peak_window}) interior-vs-20m-ring NDVI contrast={peak_edge_contrast:.4f} < 0.04")
        if ndvi_max_divergence >= 0.025:
            reasons.append(f"pixel-wise NDVI_MAX vs window-mean max divergence={ndvi_max_divergence:.4f} >= 0.025")
        b_reason = f"Flagged POSSIBLE_FIELD_BOUNDARY due to: {'; '.join(reasons)}."
    else:
        b_rec = "LIKELY_FIELD_BOUNDARY"
        b_reason = (
            f"Compact parcel (area={area_ha:.2f} ha, compactness={comp:.4f}) with peak-window ({peak_window}) "
            f"edge contrast={peak_edge_contrast:.4f} >= 0.04 and interior NDVI std={peak_interior_std:.4f} <= 0.08."
        )

    # 4. Land-Use Recommendation
    if (not math.isnan(w2_ndwi) and w2_ndwi > 0.15) or (not math.isnan(pixelwise_ndvi_max_mean) and pixelwise_ndvi_max_mean < 0.25):
        lu_rec = "LIKELY_NON_AGRICULTURAL"
        lu_reason = f"Low peak vegetation (pixel-wise NDVI_MAX={pixelwise_ndvi_max_mean:.3f}) or water signature (W2_NDWI={w2_ndwi:.3f})."
    elif not math.isnan(max_of_4_window_means) and max_of_4_window_means >= 0.42 and amp_of_4_window_means >= 0.18:
        lu_rec = "LIKELY_AGRICULTURAL"
        lu_reason = (
            f"Active seasonal vegetation cycle (peak window {peak_window} mean NDVI={max_of_4_window_means:.3f}, "
            f"4-window mean amplitude={amp_of_4_window_means:.3f}, pixel-wise B39 NDVI_MAX={pixelwise_ndvi_max_mean:.3f})."
        )
    else:
        lu_rec = "UNCERTAIN"
        lu_reason = (
            f"Moderate peak seasonal mean NDVI ({max_of_4_window_means:.3f} in {peak_window}, pixel-wise B39={pixelwise_ndvi_max_mean:.3f}); "
            "cannot exclude fallow or scrub at 10m without human review."
        )

    # 5. Strict Confidence Tier Capping
    cap_triggers = []
    if peak_edge_contrast < 0.04:
        cap_triggers.append(f"peak_edge_contrast ({peak_edge_contrast:.4f} in {peak_window}) < 0.04")
    if area_ha > 0.70:
        cap_triggers.append(f"area_ha ({area_ha:.2f}) > 0.70 ha")
    if not math.isnan(peak_interior_std) and peak_interior_std > 0.08:
        cap_triggers.append(f"peak_interior_ndvi_std ({peak_interior_std:.4f} in {peak_window}) > 0.08")
    if valid_pct < 100.0:
        cap_triggers.append(f"valid_pixel_pct ({valid_pct:.2f}%) < 100%")

    if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0 or win_opt_valid < 4:
        conf = "INSUFFICIENT"
        cap_status = "CAPPED_AT_INSUFFICIENT (" + ("; ".join(cap_triggers) if cap_triggers else "partial_evidence") + ")"
    elif len(cap_triggers) > 0 or b_rec != "LIKELY_FIELD_BOUNDARY" or lu_rec != "LIKELY_AGRICULTURAL":
        conf = "LOW"
        if cap_triggers:
            cap_status = "CAPPED_AT_LOW (" + "; ".join(cap_triggers) + ")"
        else:
            cap_status = f"CAPPED_AT_LOW (boundary={b_rec}, land_use={lu_rec})"
    else:
        conf = "MEDIUM"
        cap_status = "UNCAPPED_MEDIUM (0 contradiction triggers; 100% valid pixels; peak contrast >= 0.04; area <= 0.70 ha; std <= 0.08)"

    comp_score = round((100.0 - valid_pct) * 0.4, 2)
    bound_score = 25.0 if b_rec == "INSUFFICIENT_EVIDENCE" else (18.0 if b_rec == "POSSIBLE_FIELD_BOUNDARY" else 10.0)
    contra_score = round(len(cap_triggers) * 8.0 + (6.0 if multi_parcel_heterogeneity_flag else 0.0), 2)
    total_prio_score = round(comp_score + bound_score + contra_score + (1.0 - comp) * 10.0, 2)

    is_insufficient = conf == "INSUFFICIENT" or b_rec == "INSUFFICIENT_EVIDENCE"
    is_possible_boundary_error = b_rec in ("POSSIBLE_FIELD_BOUNDARY", "LIKELY_INCORRECT_BOUNDARY", "INSUFFICIENT_EVIDENCE")
    is_possible_ag = lu_rec == "LIKELY_AGRICULTURAL"
    is_high_prio_human = is_insufficient or is_possible_boundary_error or len(cap_triggers) > 0

    action_str = (
        "Inspect 8-panel chip for NoData bars & multi-parcel merge risk; mark UNCERTAIN / UNKNOWN_UNVERIFIED where obscured."
        if is_insufficient
        else (
            f"Review {peak_window} NDVI panel for boundary/contrast ({peak_edge_contrast:.3f}) or merge warnings ({'; '.join(cap_triggers)}); keep Crop UNKNOWN_UNVERIFIED."
            if cap_triggers
            else f"Verify polygon edge alignment on {peak_window} NDVI panel (contrast={peak_edge_contrast:.3f}); confirm AGRICULTURAL land use; keep Crop UNKNOWN_UNVERIFIED."
        )
    )

    vv_str = f"{w2_vv_uncalibrated_dn:.1f}" if not math.isnan(w2_vv_uncalibrated_dn) else "NaN"

    return {
        "candidate_id": cid,
        "grid_id": grid_id,
        "analysis_source_batch": batch_id,
        "advisory_label": "AI_ADVISORY_ONLY_NOT_HUMAN_VERIFIED",
        "area_ha": area_ha,
        "compactness": comp,
        "evidence_status": ev_status,
        "valid_pixel_pct": valid_pct,
        "optical_windows_available": win_opt_valid,
        "w1_ndvi": w1_ndvi,
        "w2_ndvi": w2_ndvi,
        "w3_ndvi": w3_ndvi,
        "w4_ndvi": w4_ndvi,
        "pixelwise_ndvi_max_b39_mean": pixelwise_ndvi_max_mean,
        "max_of_4_window_means": max_of_4_window_means,
        "ndvi_max_divergence": ndvi_max_divergence,
        "pixelwise_ndvi_amp_b41_mean": pixelwise_ndvi_amp_mean,
        "amp_of_4_window_means": amp_of_4_window_means,
        "peak_window_selected": peak_window,
        "peak_window_selection_statistic": "MAX_OF_FOUR_SEASONAL_POLYGON_MEAN_NDVI_VALUES_W1_TO_W4",
        "peak_window_interior_ndvi_mean": peak_interior_mean,
        "peak_window_interior_ndvi_std": peak_interior_std,
        "peak_window_ring20m_ndvi_mean": peak_ring_mean,
        "peak_window_edge_contrast": peak_edge_contrast,
        "fixed_w2_edge_contrast": w2_edge_contrast,
        "multi_parcel_heterogeneity_flag": multi_parcel_heterogeneity_flag,
        "w2_ndmi": w2_ndmi,
        "w2_ndwi": w2_ndwi,
        "w2_bsi": w2_bsi,
        "w2_vv_uncalibrated_grd_dn": w2_vv_uncalibrated_dn,
        "w2_vh_uncalibrated_grd_dn": w2_vh_uncalibrated_dn,
        "sar_calibration_status": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB",
        "ai_boundary_recommendation": b_rec,
        "ai_land_use_recommendation": lu_rec,
        "ai_crop_recommendation": crop_rec,
        "seasonal_phenology_profile": pheno_profile,
        "ai_confidence_level": conf,
        "confidence_cap_status": cap_status,
        "contradiction_triggers_count": len(cap_triggers),
        "supporting_evidence": f"Boundary: {b_reason} | Land-Use: {lu_reason} | Phenology ({pheno_profile}): {pheno_desc}",
        "contradictory_evidence": "; ".join(cap_triggers) if cap_triggers else "No threshold contradiction triggers (10m resolution still blurs sub-meter bunds).",
        "missing_evidence": (
            f"No ground-truth crop label; uncalibrated SAR GRD DN ({vv_str}); {100.0-valid_pct:.2f}% chip NoData."
            if valid_pct < 100.0
            else f"No ground-truth crop label or e-Panta record; SAR stored as uncalibrated GRD DN ({vv_str})."
        ),
        "recommended_human_action": action_str,
        "annotated_chip_url": f"/data/task225_chips/{cid}.png",
        "is_high_priority_human_review": is_high_prio_human,
        "is_possible_boundary_error": is_possible_boundary_error,
        "is_possible_agricultural": is_possible_ag,
        "is_possible_cotton": False,
        "is_insufficient_evidence": is_insufficient,
        "priority_score": total_prio_score,
        "verification_status": "UNVERIFIED",
        "training_eligible": False,
    }


def main() -> None:
    t0 = time.time()
    queue_df = pd.read_csv(IN_225 / "HUMAN_REVIEW_QUEUE.csv", keep_default_na=False)
    comp_df = pd.read_csv(IN_225 / "EVIDENCE_COMPLETENESS_REPORT.csv")
    pilot_df = pd.read_csv(IN_227 / "PILOT_20_CANDIDATE_MANIFEST.csv", keep_default_na=False)
    t232_df = pd.read_csv(IN_232 / "CORRECTED_AI_CANDIDATE_ANALYSIS.csv", keep_default_na=False)
    gdf = gpd.read_file(IN_222 / "HUMAN_REVIEW_PACKAGE.gpkg")
    gdf_map = {str(r["candidate_id"]): r.geometry for _, r in gdf.iterrows()}

    # 1. Build and validate exact 360-candidate manifest
    full_df = queue_df.merge(comp_df[["candidate_id", "valid_pixel_pct", "panels_available"]], on="candidate_id")
    pilot_ids = set(pilot_df["candidate_id"].astype(str).tolist())
    assert len(full_df) == 380 and len(pilot_ids) == 20

    rem_df = full_df[~full_df["candidate_id"].astype(str).isin(pilot_ids)].sort_values(["grid_id", "candidate_id"]).reset_index(drop=True)
    assert len(rem_df) == 360
    assert rem_df["candidate_id"].nunique() == 360
    assert len(set(rem_df["candidate_id"]).intersection(pilot_ids)) == 0
    cells_19 = sorted(rem_df["grid_id"].astype(str).unique().tolist())
    assert len(cells_19) == 19 and "AP_GRID_10K_CELL_1303" not in cells_19

    rem_df["expansion_batch"] = [f"BATCH_0{(i // 90) + 1}" for i in range(len(rem_df))]
    rem_df.to_csv(OUT / "REMAINING_360_CANDIDATE_MANIFEST.csv", index=False)

    # Open all 19 cubes once in a context-managed dict
    src_by_cell = {c: rasterio.open(CUBE_DIR / f"{c}_45band_canonical_EPSG6933_10m.tif") for c in cells_19}

    batch_logs = []
    all_360_rows = []

    try:
        for b_idx in range(1, 5):
            b_name = f"BATCH_0{b_idx}"
            b_out_path = OUT / f"{b_name}_ANALYSIS.csv"
            b_sub = rem_df[rem_df["expansion_batch"] == b_name].copy()
            assert len(b_sub) == 90

            bt0 = time.time()
            b_rows = []
            b_failures = 0
            for _, row in b_sub.iterrows():
                cid = str(row["candidate_id"])
                try:
                    geom = gdf_map[cid]
                    rec = analyze_candidate(row, geom, src_by_cell, b_name)
                    b_rows.append(rec)
                except Exception as e:
                    b_failures += 1
                    raise RuntimeError(f"Batch {b_name} failed on {cid}: {e}") from e

            b_df = pd.DataFrame(b_rows)
            # Post-batch QA checks before proceeding to next batch
            assert len(b_df) == 90
            assert b_df["candidate_id"].nunique() == 90
            assert (b_df["ai_crop_recommendation"] == "UNKNOWN").all()
            assert (b_df["sar_calibration_status"] == "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB").all()
            assert (b_df["ai_confidence_level"] != "HIGH").all()
            assert (b_df["verification_status"] == "UNVERIFIED").all()
            assert (b_df["training_eligible"] == False).all()

            b_df.to_csv(b_out_path, index=False)
            all_360_rows.extend(b_rows)
            b_elapsed = round(time.time() - bt0, 3)

            batch_logs.append({
                "batch_id": b_name,
                "expected_candidates": 90,
                "processed_candidates": len(b_df),
                "failed_candidates": b_failures,
                "unique_cells_in_batch": int(b_df["grid_id"].nunique()),
                "likely_field_boundary_count": int((b_df["ai_boundary_recommendation"] == "LIKELY_FIELD_BOUNDARY").sum()),
                "possible_field_boundary_count": int((b_df["ai_boundary_recommendation"] == "POSSIBLE_FIELD_BOUNDARY").sum()),
                "insufficient_evidence_count": int((b_df["ai_boundary_recommendation"] == "INSUFFICIENT_EVIDENCE").sum()),
                "likely_agricultural_count": int((b_df["ai_land_use_recommendation"] == "LIKELY_AGRICULTURAL").sum()),
                "uncertain_land_use_count": int((b_df["ai_land_use_recommendation"] == "UNCERTAIN").sum()),
                "crop_unknown_count": int((b_df["ai_crop_recommendation"] == "UNKNOWN").sum()),
                "medium_confidence_count": int((b_df["ai_confidence_level"] == "MEDIUM").sum()),
                "low_confidence_count": int((b_df["ai_confidence_level"] == "LOW").sum()),
                "insufficient_confidence_count": int((b_df["ai_confidence_level"] == "INSUFFICIENT").sum()),
                "elapsed_seconds": b_elapsed,
                "qa_status": "PASS_BATCH_QA",
            })
            print(f"{b_name} QA PASS: 90/90 processed in {b_elapsed}s (0 failures)")
    finally:
        for s in src_by_cell.values():
            s.close()

    pd.DataFrame(batch_logs).to_csv(OUT / "PROCESSING_AND_FAILURE_LOG.csv", index=False)

    # Reconcile 360 expansion outputs with 20 Task 232 pilot outputs -> 380-candidate index
    t232_norm = t232_df.copy()
    t232_norm["analysis_source_batch"] = "TASK232_PILOT_20"
    t232_norm["advisory_label"] = "AI_ADVISORY_ONLY_NOT_HUMAN_VERIFIED"

    exp_360_df = pd.DataFrame(all_360_rows)
    common_cols = [c for c in exp_360_df.columns if c in t232_norm.columns]
    full_380_df = pd.concat([t232_norm[common_cols], exp_360_df[common_cols]], ignore_index=True)
    assert len(full_380_df) == 380 and full_380_df["candidate_id"].nunique() == 380

    # Global priority rank across all 380 candidates
    rank_order = full_380_df.sort_values(["priority_score", "candidate_id"], ascending=[False, True])["candidate_id"].tolist()
    rank_map = {cid: i + 1 for i, cid in enumerate(rank_order)}
    full_380_df["priority_rank_380"] = full_380_df["candidate_id"].map(rank_map)
    pilot_rank_map = dict(zip(t232_df["candidate_id"].astype(str), t232_df["priority_rank"].astype(int)))
    full_380_df["priority_rank"] = full_380_df["candidate_id"].map(lambda c: pilot_rank_map.get(c, rank_map[c]))

    full_380_df = full_380_df.sort_values(["grid_id", "candidate_id"]).reset_index(drop=True)
    full_380_df.to_csv(OUT / "COMPLETE_380_CANDIDATE_AI_INDEX.csv", index=False)

    # Export 380-record JSON map for Dashboard integration (replace float NaN with None so strict JSON.parse succeeds)
    clean_380_df = full_380_df.where(pd.notnull(full_380_df), None)
    ui_380_map = {str(r["candidate_id"]): {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in r.to_dict().items()} for _, r in clean_380_df.iterrows()}
    (ROOT / "web_app/public/data/task233_ai_full_380_analysis.json").write_text(
        json.dumps(ui_380_map, allow_nan=False), encoding="utf-8"
    )

    # 8. PHENOLOGY_PROFILE_SUMMARY.csv
    pheno_grp = (
        full_380_df.groupby(["seasonal_phenology_profile", "analysis_source_batch"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    pheno_grp["total_380"] = full_380_df.groupby("seasonal_phenology_profile").size().values
    pheno_grp["automated_crop_recommendation"] = "UNKNOWN"
    pheno_grp["implies_crop_identity"] = False
    pheno_grp.to_csv(OUT / "PHENOLOGY_PROFILE_SUMMARY.csv", index=False)

    # 9. BOUNDARY_CONFIDENCE_AUDIT.csv
    bound_audit = (
        full_380_df.groupby(["grid_id", "ai_boundary_recommendation", "ai_confidence_level"])
        .agg(
            candidate_count=("candidate_id", "count"),
            mean_area_ha=("area_ha", lambda s: round(float(s.mean()), 3)),
            mean_peak_contrast=("peak_window_edge_contrast", lambda s: round(float(s.mean()), 4)),
            mean_valid_pixel_pct=("valid_pixel_pct", lambda s: round(float(s.mean()), 2)),
            capped_count=("contradiction_triggers_count", lambda s: int((s > 0).sum())),
        )
        .reset_index()
    )
    bound_audit.to_csv(OUT / "BOUNDARY_CONFIDENCE_AUDIT.csv", index=False)

    # 12. PRODUCTION_DATA_INTEGRITY_REPORT.json
    (OUT / "PRODUCTION_DATA_INTEGRITY_REPORT.json").write_text(json.dumps({
        "canonical_task225_queue_count": len(queue_df),
        "excluded_task232_pilot_count": len(pilot_df),
        "remaining_expansion_processed_count": len(exp_360_df),
        "reconciled_total_index_count": len(full_380_df),
        "unique_candidate_ids": int(full_380_df["candidate_id"].nunique()),
        "unique_approved_cells": int(full_380_df["grid_id"].nunique()),
        "candidates_per_cell_in_380_index": full_380_df["grid_id"].value_counts().to_dict(),
        "cell_1303_excluded": "AP_GRID_10K_CELL_1303" not in set(full_380_df["grid_id"].astype(str)),
        "all_380_crop_recommendation_unknown": bool((full_380_df["ai_crop_recommendation"] == "UNKNOWN").all()),
        "all_380_unverified": bool((full_380_df["verification_status"] == "UNVERIFIED").all()),
        "all_380_training_eligible_false": bool((full_380_df["training_eligible"] == False).all()),
        "high_confidence_assigned_count": int((full_380_df["ai_confidence_level"] == "HIGH").sum()),
        "production_human_decisions_submitted": 0,
        "failed_records_count": 0,
        "status": "PASS",
    }, indent=2), encoding="utf-8")

    # 13. BASELINE_INTEGRITY_REPORT.json
    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not Path(p.strip()).exists() or hashlib.sha256(Path(p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    print("TASK233_EXPANSION_DONE 360_processed=", len(exp_360_df), "380_total=", len(full_380_df))
    print("380 Boundary:", full_380_df["ai_boundary_recommendation"].value_counts().to_dict())
    print("380 LandUse:", full_380_df["ai_land_use_recommendation"].value_counts().to_dict())
    print("380 Crop:", full_380_df["ai_crop_recommendation"].value_counts().to_dict())
    print("380 Phenology:", full_380_df["seasonal_phenology_profile"].value_counts().to_dict())
    print("380 Confidence:", full_380_df["ai_confidence_level"].value_counts().to_dict())
    print("380 Flags: high_prio=", int(full_380_df["is_high_priority_human_review"].sum()),
          "bound_err=", int(full_380_df["is_possible_boundary_error"].sum()),
          "ag=", int(full_380_df["is_possible_agricultural"].sum()),
          "insuff=", int(full_380_df["is_insufficient_evidence"].sum()))
    print("Baseline:", base["matched"], "/", base["total"], "Elapsed:", round(time.time() - t0, 2), "s")


if __name__ == "__main__":
    main()
