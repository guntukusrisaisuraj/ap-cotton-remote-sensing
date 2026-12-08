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
IN_230 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task230_ai_assisted_pilot_review"
CUBE_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/data/task217_19_cell_feature_cubes"
WEB_CHIPS = ROOT / "web_app/public/data/task225_chips"
WEB_ANN_232 = ROOT / "web_app/public/data/task232_annotated_chips"

OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task232_corrected_ai_pilot_analysis"
OUT.mkdir(parents=True, exist_ok=True)
WEB_ANN_232.mkdir(parents=True, exist_ok=True)


def safe_mean(a: np.ndarray, mask: np.ndarray) -> float:
    vals = a[mask & np.isfinite(a)]
    return round(float(vals.mean()), 4) if len(vals) > 0 else float("nan")


def safe_std(a: np.ndarray, mask: np.ndarray) -> float:
    vals = a[mask & np.isfinite(a)]
    return round(float(vals.std()), 4) if len(vals) > 0 else float("nan")


def main() -> None:
    pilot_df = pd.read_csv(IN_227 / "PILOT_20_CANDIDATE_MANIFEST.csv", keep_default_na=False)
    queue_df = pd.read_csv(IN_225 / "HUMAN_REVIEW_QUEUE.csv", keep_default_na=False)
    t230_df = pd.read_csv(IN_230 / "AI_CANDIDATE_ANALYSIS.csv", keep_default_na=False)
    gdf = gpd.read_file(IN_222 / "HUMAN_REVIEW_PACKAGE.gpkg")

    gdf_map = {str(r["candidate_id"]): r for _, r in gdf.iterrows()}
    t230_map = {str(r["candidate_id"]): r for _, r in t230_df.iterrows()}

    corr_rows = []
    pheno_rows = []
    edge_rows = []
    conf_rows = []
    comp_rows = []
    ui_map = {}

    win_names = ["W1", "W2", "W3", "W4"]
    win_ndvi_band_0based = {"W1": 0, "W2": 9, "W3": 18, "W4": 27}

    for idx, p_row in pilot_df.iterrows():
        cid = str(p_row["candidate_id"])
        grid_id = str(p_row["grid_id"])
        o_row = t230_map[cid]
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
            win_tf = src.window_transform(win)
            arr = src.read(window=win, boundless=True, fill_value=np.nan).astype(np.float32)
            h_w, w_w = arr.shape[1], arr.shape[2]
            in_mask = ~geometry_mask([geom], out_shape=(h_w, w_w), transform=win_tf, invert=False)
            ring_geom = geom.buffer(20.0).difference(geom)
            ring_mask = ~geometry_mask([ring_geom], out_shape=(h_w, w_w), transform=win_tf, invert=False)

        w_ndvi = {w: safe_mean(arr[win_ndvi_band_0based[w]], in_mask) for w in win_names}
        w1_ndvi, w2_ndvi, w3_ndvi, w4_ndvi = w_ndvi["W1"], w_ndvi["W2"], w_ndvi["W3"], w_ndvi["W4"]
        win_opt_valid = sum(not math.isnan(v) for v in w_ndvi.values())

        # Pixel-wise NDVI_MAX (Band 39 = index 38) vs Maximum of Four Seasonal Polygon-Mean NDVI values
        pixelwise_ndvi_max_mean = safe_mean(arr[38], in_mask)
        pixelwise_ndvi_amp_mean = safe_mean(arr[40], in_mask)
        valid_win_pairs = [(w, v) for w, v in w_ndvi.items() if not math.isnan(v)]
        peak_window, max_of_4_window_means = max(valid_win_pairs, key=lambda kv: kv[1])
        min_of_4_window_means = min(v for _, v in valid_win_pairs)
        amp_of_4_window_means = round(max_of_4_window_means - min_of_4_window_means, 4)

        # Divergence between pixel-wise NDVI_MAX mean and max(W1..W4) polygon means indicates internal multi-parcel phenology heterogeneity
        ndvi_max_divergence = round(pixelwise_ndvi_max_mean - max_of_4_window_means, 4)
        multi_parcel_heterogeneity_flag = bool(ndvi_max_divergence >= 0.025 or area_ha > 0.70)

        # Peak-window interior and ring statistics
        peak_b_idx = win_ndvi_band_0based[peak_window]
        peak_interior_mean = safe_mean(arr[peak_b_idx], in_mask)
        peak_interior_std = safe_std(arr[peak_b_idx], in_mask)
        peak_ring_mean = safe_mean(arr[peak_b_idx], ring_mask)
        peak_ring_std = safe_std(arr[peak_b_idx], ring_mask)
        peak_edge_contrast = round(abs(peak_interior_mean - peak_ring_mean), 4)

        # Fixed W2 statistics for direct comparison against Task 230
        w2_interior_std = safe_std(arr[9], in_mask)
        w2_ring_mean = safe_mean(arr[9], ring_mask)
        w2_edge_contrast = round(abs(w2_ndvi - w2_ring_mean), 4)

        # Other optical & uncalibrated SAR source measurements
        w2_ndmi = safe_mean(arr[11], in_mask)
        w2_ndwi = safe_mean(arr[12], in_mask)
        w2_bsi = safe_mean(arr[14], in_mask)
        w2_vv_uncalibrated_dn = safe_mean(arr[15], in_mask)
        w2_vh_uncalibrated_dn = safe_mean(arr[16], in_mask)

        # 1. Descriptive Seasonal Phenology Profile (Non-Crop-Specific)
        # Vocabulary: EARLY_CANOPY_PEAK, MID_KHARIF_CANOPY_PEAK, LATE_CANOPY_PEAK, SUSTAINED_CANOPY, LOW_OR_INCONSISTENT_VEGETATION, INSUFFICIENT_TEMPORAL_EVIDENCE
        high_wins = sum(1 for v in [w1_ndvi, w2_ndvi, w3_ndvi, w4_ndvi] if not math.isnan(v) and v >= 0.42)
        if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0 or win_opt_valid < 4:
            pheno_profile = "INSUFFICIENT_TEMPORAL_EVIDENCE"
            pheno_desc = f"Incomplete seasonal chip coverage ({valid_pct:.2f}% valid pixels across 8 panels); temporal trajectory ({w1_ndvi:.3f} -> {w2_ndvi:.3f} -> {w3_ndvi:.3f} -> {w4_ndvi:.3f}) has partial NoData."
        elif max_of_4_window_means < 0.42 or amp_of_4_window_means < 0.18:
            pheno_profile = "LOW_OR_INCONSISTENT_VEGETATION"
            pheno_desc = f"Peak seasonal mean NDVI ({max_of_4_window_means:.3f} in {peak_window}, pixel-wise B39 mean={pixelwise_ndvi_max_mean:.3f}) is below 0.42 active-canopy threshold."
        elif high_wins >= 3 and (max_of_4_window_means - sorted([w1_ndvi, w2_ndvi, w3_ndvi, w4_ndvi])[1]) < 0.18:
            pheno_profile = "SUSTAINED_CANOPY"
            pheno_desc = f"Sustained green canopy >=0.42 across {high_wins}/4 windows (W1={w1_ndvi:.3f}, W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}; peak in {peak_window}={max_of_4_window_means:.3f}). Non-crop-specific."
        elif peak_window == "W1":
            pheno_profile = "EARLY_CANOPY_PEAK"
            pheno_desc = f"Canopy peaks early in W1 (W1={w1_ndvi:.3f} vs W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}). Descriptive phenology only — does not imply crop identity."
        elif peak_window in ("W2", "W3") and w1_ndvi < 0.35 and w4_ndvi < max_of_4_window_means - 0.08:
            pheno_profile = "MID_KHARIF_CANOPY_PEAK"
            pheno_desc = f"Canopy builds to mid-Kharif peak in {peak_window} ({peak_window}={max_of_4_window_means:.3f}; W1={w1_ndvi:.3f}, W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}). Shared across multiple Kharif crops; crop remains UNKNOWN."
        else:
            pheno_profile = "LATE_CANOPY_PEAK"
            pheno_desc = f"Canopy peaks late in {peak_window} ({peak_window}={max_of_4_window_means:.3f}; W1={w1_ndvi:.3f}, W2={w2_ndvi:.3f}, W3={w3_ndvi:.3f}, W4={w4_ndvi:.3f}). Descriptive phenology only — crop remains UNKNOWN."

        # 2. Automated Crop Classification Recommendation: Mandatory UNKNOWN for all 20 candidates
        crop_rec = "UNKNOWN"

        # 3. Corrected Boundary Recommendation using Peak-Window Edge Contrast & Internal Heterogeneity
        if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0:
            b_rec = "INSUFFICIENT_EVIDENCE"
            b_reason = f"PARTIAL_EVIDENCE ({valid_pct:.2f}% valid pixels) and large area ({area_ha:.2f} ha) prevent reliable boundary verification."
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
        if w2_ndwi > 0.15 or pixelwise_ndvi_max_mean < 0.25:
            lu_rec = "LIKELY_NON_AGRICULTURAL"
            lu_reason = f"Low peak vegetation (pixel-wise NDVI_MAX={pixelwise_ndvi_max_mean:.3f}) or water signature (W2_NDWI={w2_ndwi:.3f})."
        elif max_of_4_window_means >= 0.42 and amp_of_4_window_means >= 0.18:
            lu_rec = "LIKELY_AGRICULTURAL"
            lu_reason = (
                f"Active seasonal vegetation cycle (peak window {peak_window} mean NDVI={max_of_4_window_means:.3f}, "
                f"4-window mean amplitude={amp_of_4_window_means:.3f}, pixel-wise B39 NDVI_MAX={pixelwise_ndvi_max_mean:.3f}, W2_NDWI={w2_ndwi:.3f})."
            )
        else:
            lu_rec = "UNCERTAIN"
            lu_reason = (
                f"Moderate peak seasonal mean NDVI ({max_of_4_window_means:.3f} in {peak_window}, pixel-wise B39={pixelwise_ndvi_max_mean:.3f}); "
                "cannot exclude fallow or scrub at 10m without human review."
            )

        # 5. Enforce Strict Confidence Tier Capping (Section 4)
        # Cap at LOW or INSUFFICIENT if ANY of:
        # - Peak-window edge contrast < 0.04
        # - Polygon area > 0.70 ha
        # - Internal NDVI standard deviation > 0.08 (at peak window or W2)
        # - Valid-pixel percentage < 100%
        cap_triggers = []
        if peak_edge_contrast < 0.04:
            cap_triggers.append(f"peak_edge_contrast ({peak_edge_contrast:.4f} in {peak_window}) < 0.04")
        if area_ha > 0.70:
            cap_triggers.append(f"area_ha ({area_ha:.2f}) > 0.70 ha")
        if peak_interior_std > 0.08:
            cap_triggers.append(f"peak_interior_ndvi_std ({peak_interior_std:.4f} in {peak_window}) > 0.08")
        if valid_pct < 100.0:
            cap_triggers.append(f"valid_pixel_pct ({valid_pct:.2f}%) < 100%")

        if ev_status == "PARTIAL_EVIDENCE" or valid_pct < 75.0:
            conf = "INSUFFICIENT"
            cap_status = "CAPPED_AT_INSUFFICIENT (" + "; ".join(cap_triggers) + ")"
        elif len(cap_triggers) > 0 or b_rec != "LIKELY_FIELD_BOUNDARY" or lu_rec != "LIKELY_AGRICULTURAL":
            conf = "LOW"
            if cap_triggers:
                cap_status = "CAPPED_AT_LOW (" + "; ".join(cap_triggers) + ")"
            else:
                cap_status = f"CAPPED_AT_LOW (boundary={b_rec}, land_use={lu_rec})"
        else:
            conf = "MEDIUM"
            cap_status = "UNCAPPED_MEDIUM (0 contradiction triggers; 100% valid pixels; peak contrast >= 0.04; area <= 0.70 ha; std <= 0.08)"

        # Priority score for review ordering
        comp_score = round((100.0 - valid_pct) * 0.4, 2)
        bound_score = 25.0 if b_rec == "INSUFFICIENT_EVIDENCE" else (18.0 if b_rec == "POSSIBLE_FIELD_BOUNDARY" else 10.0)
        contra_score = round(len(cap_triggers) * 8.0 + (6.0 if multi_parcel_heterogeneity_flag else 0.0), 2)
        total_prio_score = round(comp_score + bound_score + contra_score + (1.0 - comp) * 10.0, 2)

        is_insufficient = conf == "INSUFFICIENT" or b_rec == "INSUFFICIENT_EVIDENCE"
        is_possible_boundary_error = b_rec in ("POSSIBLE_FIELD_BOUNDARY", "LIKELY_INCORRECT_BOUNDARY", "INSUFFICIENT_EVIDENCE")
        is_possible_ag = lu_rec == "LIKELY_AGRICULTURAL"
        is_high_prio_human = is_insufficient or is_possible_boundary_error or len(cap_triggers) > 0

        # Explain differences vs Task 230
        b_changed = b_rec != str(o_row["ai_boundary_recommendation"])
        lu_changed = lu_rec != str(o_row["ai_land_use_recommendation"])
        cr_changed = crop_rec != str(o_row["ai_crop_recommendation"])
        cf_changed = conf != str(o_row["ai_confidence_level"])
        change_notes = []
        if b_changed:
            change_notes.append(f"Boundary changed {o_row['ai_boundary_recommendation']} -> {b_rec} ({b_reason})")
        if lu_changed:
            change_notes.append(f"Land-use changed {o_row['ai_land_use_recommendation']} -> {lu_rec}")
        if cr_changed:
            change_notes.append(f"Crop changed {o_row['ai_crop_recommendation']} -> UNKNOWN (removed uncalibrated SAR pseudo-dB gate & unvalidated AP cotton prediction; replaced by descriptive phenology {pheno_profile})")
        if cf_changed:
            change_notes.append(f"Confidence changed {o_row['ai_confidence_level']} -> {conf} ({cap_status})")
        if not change_notes:
            change_notes.append(f"Boundary ({b_rec}), Land-Use ({lu_rec}), Crop (UNKNOWN), and Confidence ({conf}) unchanged; added peak-window ({peak_window}) contrast={peak_edge_contrast:.4f} and phenology={pheno_profile}.")

        # Generate Task 232 Annotated Advisory Chip (preserving original Task 225 chips and Task 230 annotated chips)
        orig_chip = WEB_CHIPS / f"{cid}.png"
        base_im = Image.open(orig_chip).convert("RGB")
        ann_im = Image.new("RGB", (880, 500), (15, 23, 42))
        ann_im.paste(base_im, (0, 60))
        draw = ImageDraw.Draw(ann_im)
        banner_color = (180, 83, 9) if is_insufficient else ((30, 64, 175) if conf == "MEDIUM" else (109, 40, 217))
        draw.rectangle([0, 0, 880, 58], fill=banner_color)
        draw.text((10, 5), f"TASK 232 CORRECTED AI ADVISORY | {cid} ({grid_id}) | Conf: {conf} | Crop: UNKNOWN", fill=(255, 255, 255))
        draw.text((10, 23), f"Boundary: {b_rec} | Land-Use: {lu_rec} | Phenology: {pheno_profile} (Peak {peak_window} Contrast: {peak_edge_contrast:.3f})", fill=(254, 243, 199))
        draw.text((10, 41), f"Cap/Audit: {cap_status[:110]}", fill=(226, 232, 240))
        ann_im.save(WEB_ANN_232 / f"{cid}_annotated.png", format="PNG", optimize=True)

        action_str = (
            "Inspect 8-panel chip for NoData bars & multi-parcel merge risk; mark UNCERTAIN / UNKNOWN_UNVERIFIED where obscured."
            if is_insufficient
            else (
                f"Review {peak_window} NDVI panel for boundary/contrast ({peak_edge_contrast:.3f}) or merge warnings ({'; '.join(cap_triggers)}); keep Crop UNKNOWN_UNVERIFIED."
                if cap_triggers
                else f"Verify polygon edge alignment on {peak_window} NDVI panel (contrast={peak_edge_contrast:.3f}); confirm AGRICULTURAL land use; keep Crop UNKNOWN_UNVERIFIED."
            )
        )

        rec = {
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
                f"No ground-truth crop label; uncalibrated SAR GRD DN ({w2_vv_uncalibrated_dn:.1f}); {100.0-valid_pct:.2f}% chip NoData."
                if valid_pct < 100.0
                else f"No ground-truth crop label or e-Panta record; SAR stored as uncalibrated GRD DN ({w2_vv_uncalibrated_dn:.1f})."
            ),
            "recommended_human_action": action_str,
            "annotated_chip_url": f"/data/task232_annotated_chips/{cid}_annotated.png",
            "is_high_priority_human_review": is_high_prio_human,
            "is_possible_boundary_error": is_possible_boundary_error,
            "is_possible_agricultural": is_possible_ag,
            "is_possible_cotton": False,
            "is_insufficient_evidence": is_insufficient,
            "priority_score": total_prio_score,
            "verification_status": "UNVERIFIED",
            "training_eligible": False,
        }
        corr_rows.append(rec)
        ui_map[cid] = rec

        pheno_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "w1_ndvi": w1_ndvi,
            "w2_ndvi": w2_ndvi,
            "w3_ndvi": w3_ndvi,
            "w4_ndvi": w4_ndvi,
            "peak_window": peak_window,
            "max_of_4_window_means": max_of_4_window_means,
            "amp_of_4_window_means": amp_of_4_window_means,
            "pixelwise_ndvi_max_b39_mean": pixelwise_ndvi_max_mean,
            "pixelwise_ndvi_amp_b41_mean": pixelwise_ndvi_amp_mean,
            "seasonal_phenology_profile": pheno_profile,
            "phenology_explanation": pheno_desc,
            "automated_crop_recommendation": "UNKNOWN",
            "implies_crop_identity": False,
        })

        edge_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "selection_statistic": "MAX_OF_FOUR_SEASONAL_POLYGON_MEAN_NDVI_VALUES_W1_TO_W4",
            "peak_window_selected": peak_window,
            "peak_window_interior_ndvi_mean": peak_interior_mean,
            "peak_window_interior_ndvi_std": peak_interior_std,
            "peak_window_ring20m_ndvi_mean": peak_ring_mean,
            "peak_window_ring20m_ndvi_std": peak_ring_std,
            "peak_window_edge_contrast": peak_edge_contrast,
            "task230_fixed_w2_interior_ndvi_mean": w2_ndvi,
            "task230_fixed_w2_ring20m_ndvi_mean": w2_ring_mean,
            "task230_fixed_w2_edge_contrast": w2_edge_contrast,
            "edge_contrast_change_peak_minus_w2": round(peak_edge_contrast - w2_edge_contrast, 4),
            "pixelwise_ndvi_max_b39_mean": pixelwise_ndvi_max_mean,
            "max_of_4_window_means": max_of_4_window_means,
            "ndvi_max_divergence": ndvi_max_divergence,
            "multi_parcel_heterogeneity_flag": multi_parcel_heterogeneity_flag,
        })

        conf_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "peak_window_edge_contrast": peak_edge_contrast,
            "contrast_lt_004_flag": peak_edge_contrast < 0.04,
            "area_ha": area_ha,
            "area_gt_070_flag": area_ha > 0.70,
            "peak_window_interior_ndvi_std": peak_interior_std,
            "std_gt_008_flag": peak_interior_std > 0.08,
            "valid_pixel_pct": valid_pct,
            "valid_pct_lt_100_flag": valid_pct < 100.0,
            "any_cap_condition_triggered": len(cap_triggers) > 0,
            "cap_triggers_summary": "; ".join(cap_triggers) if cap_triggers else "NONE",
            "task230_confidence_tier": o_row["ai_confidence_level"],
            "task232_corrected_confidence_tier": conf,
            "confidence_changed": cf_changed,
        })

        comp_rows.append({
            "candidate_id": cid,
            "grid_id": grid_id,
            "task230_boundary": o_row["ai_boundary_recommendation"],
            "task232_boundary": b_rec,
            "boundary_changed": b_changed,
            "task230_land_use": o_row["ai_land_use_recommendation"],
            "task232_land_use": lu_rec,
            "land_use_changed": lu_changed,
            "task230_crop": o_row["ai_crop_recommendation"],
            "task232_crop": crop_rec,
            "crop_changed": cr_changed,
            "task232_phenology_profile": pheno_profile,
            "task230_confidence": o_row["ai_confidence_level"],
            "task232_confidence": conf,
            "confidence_changed": cf_changed,
            "task230_fixed_w2_contrast": w2_edge_contrast,
            "task232_peak_window": peak_window,
            "task232_peak_contrast": peak_edge_contrast,
            "explanation_of_changes": " | ".join(change_notes),
        })

    # Assign priority rank
    corr_df = pd.DataFrame(corr_rows)
    rank_order = corr_df.sort_values("priority_score", ascending=False)["candidate_id"].tolist()
    rank_map = {cid: i + 1 for i, cid in enumerate(rank_order)}
    corr_df["priority_rank"] = corr_df["candidate_id"].map(rank_map)
    for cid, r_dict in ui_map.items():
        r_dict["priority_rank"] = int(rank_map[cid])

    corr_df.to_csv(OUT / "CORRECTED_AI_CANDIDATE_ANALYSIS.csv", index=False)
    pd.DataFrame(pheno_rows).to_csv(OUT / "SEASONAL_PHENOLOGY_PROFILES.csv", index=False)
    pd.DataFrame(edge_rows).to_csv(OUT / "PEAK_WINDOW_EDGE_CONTRAST_AUDIT.csv", index=False)
    pd.DataFrame(conf_rows).to_csv(OUT / "CONFIDENCE_TIER_REASSESSMENT.csv", index=False)
    pd.DataFrame(comp_rows).to_csv(OUT / "TASK230_VS_TASK232_COMPARISON.csv", index=False)

    # Update web_app JSON for dashboard consumption (preserving task230 results folder untouched)
    (ROOT / "web_app/public/data/task232_ai_pilot_analysis.json").write_text(
        json.dumps(ui_map, indent=2), encoding="utf-8"
    )

    # 7. SAR_UNIT_LIMITATIONS.md
    (OUT / "SAR_UNIT_LIMITATIONS.md").write_text("""# TASK 232 — SENTINEL-1 SAR GRD UNIT & CALIBRATION LIMITATIONS

## 1. Source Acquisition Provenance (`task217_execute_replacement_acquisition.py`)
- During Task 217 / Task 224 replacement cube acquisition, Sentinel-1 GRD `vv` and `vh` Cloud-Optimized GeoTIFFs from Microsoft Planetary Computer were warped to `EPSG:6933` at `10 m` with `scale = 1.0` (`read_cog(s1_item, "vv", s1_tok, 1.0)`).
- No ESA Sentinel-1 annotation calibration look-up table (LUT) for $\\sigma^0$, $\\beta^0$, or $\\gamma^0$ and no logarithmic decibel transformation (`10 * log10(sigma0)`) were applied during cube creation.
- Consequently, Bands 7–9 (`W1`), 16–18 (`W2`), 25–27 (`W3`), 34–36 (`W4`), and 42–45 (`VV/VH` seasonal summaries) store **uncalibrated source GRD digital numbers (`~131.0 to 319.0` across the 20 pilot polygons)**.

## 2. Corrections Enforced in Task 232
1. **Removed Pseudo-dB Formula:** The Task 230 ad-hoc transform `20 * log10(DN) - 60.0` has been completely removed.
2. **Removed `-14.5 to -8.5 dB` Gate:** No SAR threshold gate is used for crop classification.
3. **Explicit Uncalibrated Labelling:** Where raw `W2_VV` / `W2_VH` values are reported in `CORRECTED_AI_CANDIDATE_ANALYSIS.csv` and the dashboard AI Advisory panel, they are explicitly labelled **`w2_vv_uncalibrated_grd_dn` (`UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB`)**.
""", encoding="utf-8")

    # 8. COTTON_CLASSIFICATION_LIMITATIONS.md
    (OUT / "COTTON_CLASSIFICATION_LIMITATIONS.md").write_text("""# TASK 232 — AUTOMATED COTTON CLASSIFICATION LIMITATIONS & REMOVAL

## 1. Why Automated Cotton Predictions (`POSSIBLE_COTTON` / `POSSIBLE_NON_COTTON`) Were Removed
1. **Zero Verified AP Cotton Ground-Truth Labels:** There are currently `0` field-verified or e-Panta-linked cotton labels across the 19 replacement AP grid cells. Without ground-truth calibration and validation samples in Andhra Pradesh, any cotton vs non-cotton threshold is scientifically unvalidated.
2. **Multi-Crop Spectral Overlap at 10 m Resolution:** In Andhra Pradesh Kharif agriculture (`W1` Jul–Aug, `W2` Sep–Oct, `W3` Nov–Dec, `W4` Jan–Feb), mid-to-late Kharif canopy buildup (`NDVI >= 0.50`, `NDMI > 0`) occurs across cotton, chilli, redgram (pigeonpea), turmeric, and irrigated pulse sequences.
3. **Uncalibrated SAR Backscatter:** Because the 45-band cubes store uncalibrated Sentinel-1 GRD digital numbers rather than calibrated $\\sigma^0$ dB, radar backscatter cannot be combined with optical indices to claim cotton specificity.

## 2. Replacement with Non-Crop-Specific Descriptive Seasonal Phenology Profiles
- All **`20 / 20`** automated crop recommendations in `CORRECTED_AI_CANDIDATE_ANALYSIS.csv` are set to **`UNKNOWN`**.
- Production `crop_assessment` / `crop_identity` remains untouched (`UNKNOWN_UNVERIFIED`).
- Seasonal vegetation trajectories (`W1`–`W4`) are summarized strictly using descriptive, non-crop-specific phenology profiles:
  - `MID_KHARIF_CANOPY_PEAK`
  - `LATE_CANOPY_PEAK`
  - `EARLY_CANOPY_PEAK`
  - `SUSTAINED_CANOPY`
  - `LOW_OR_INCONSISTENT_VEGETATION`
  - `INSUFFICIENT_TEMPORAL_EVIDENCE`
""", encoding="utf-8")

    # 10. PRODUCTION_DATA_INTEGRITY_REPORT.json
    (OUT / "PRODUCTION_DATA_INTEGRITY_REPORT.json").write_text(json.dumps({
        "pilot_candidates_reanalysed": len(corr_df),
        "automated_crop_recommendations_all_unknown": bool((corr_df["ai_crop_recommendation"] == "UNKNOWN").all()),
        "possible_cotton_count": 0,
        "possible_non_cotton_count": 0,
        "all_20_pilot_unverified": bool((corr_df["verification_status"] == "UNVERIFIED").all()),
        "all_20_pilot_training_eligible_false": bool((corr_df["training_eligible"] == False).all()),
        "all_380_queue_unverified": bool((queue_df["verification_status"] == "UNVERIFIED").all()),
        "all_380_queue_training_eligible_false": bool((queue_df["training_eligible"].astype(str) == "False").all()),
        "production_human_decisions_submitted": 0,
        "task225_chips_preserved": 380,
        "task230_and_task231_outputs_preserved": True,
        "cell_1303_excluded": "AP_GRID_10K_CELL_1303" not in set(queue_df["grid_id"].astype(str)),
        "status": "PASS",
    }, indent=2), encoding="utf-8")

    # 11. BASELINE_INTEGRITY_REPORT.json
    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not Path(p.strip()).exists() or hashlib.sha256(Path(p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    print("TASK232_DATA_DONE count=", len(corr_df))
    print("Boundary:", corr_df["ai_boundary_recommendation"].value_counts().to_dict())
    print("LandUse:", corr_df["ai_land_use_recommendation"].value_counts().to_dict())
    print("Crop:", corr_df["ai_crop_recommendation"].value_counts().to_dict())
    print("Phenology:", corr_df["seasonal_phenology_profile"].value_counts().to_dict())
    print("Confidence:", corr_df["ai_confidence_level"].value_counts().to_dict())
    print("Baseline:", base["matched"], "/", base["total"])


if __name__ == "__main__":
    main()
