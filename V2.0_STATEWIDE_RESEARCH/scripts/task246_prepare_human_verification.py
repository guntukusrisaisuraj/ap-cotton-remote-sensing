import json
import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
R = ROOT / "V2.0_STATEWIDE_RESEARCH" / "results"
OUT = R / "task246_human_verification_preparation"
OUT.mkdir(parents=True, exist_ok=True)

t244 = pd.read_csv(R / "task244_edge_case_robustness_audit" / "EDGE_SUPPORT_REGRESSION_380.csv")
t245_rec = pd.read_csv(R / "task245_independent_m3_validation" / "TASK244_CLASSIFICATION_RECONCILIATION.csv").set_index("candidate_id")

# Map M3 classes to Task 246 Priority Groups 1..5
PRIO_GROUP_MAP = {
    "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE": (1, "P1_HIGH_QUALITY_COHERENT_CANDIDATES"),
    "POSSIBLE_MERGED_ADJACENT_FIELDS": (2, "P2_POTENTIAL_MERGED_ADJACENT_FIELDS"),
    "IRREGULAR_OR_AMBIGUOUS_BOUNDARY": (3, "P3_IRREGULAR_AND_AMBIGUOUS_BOUNDARIES"),
    "POSSIBLE_FRAGMENTED_FIELD": (4, "P4_FRAGMENTED_SUB_FIELDS"),
    "INSUFFICIENT_VISUAL_EVIDENCE": (5, "P5_INSUFFICIENT_EVIDENCE"),
}

# Carefully selected 10-candidate Human-Review Pilot covering all 5 classes + RT07, RT08, and Task 245 exception
PILOT_10 = {
    "AP_GRID_10K_CELL_1210_M0577": (1, "COHERENT_BASELINE_TEXTBOOK_PARCEL"),
    "AP_GRID_10K_CELL_1396_M0042": (2, "COHERENT_WEDGE_GEOMETRY_RT06"),
    "AP_GRID_10K_CELL_1675_M0273": (3, "TASK245_ROUNDING_BOUNDARY_EXCEPTION"),
    "AP_GRID_10K_CELL_0466_M0107": (4, "RT08_PERIPHERAL_EMERGENCE_MERGED_SPLIT"),
    "AP_GRID_10K_CELL_1582_M0063": (5, "MERGED_MULTI_PARCEL_HARVEST_SPLIT"),
    "AP_GRID_10K_CELL_0652_M0309": (6, "RT07_ONE_PIXEL_WESTERN_SLIVER"),
    "AP_GRID_10K_CELL_1489_M0070": (7, "RT08_PERIPHERAL_TRANSITING_HARVEST_SPLIT"),
    "AP_GRID_10K_CELL_1768_M0105": (8, "FRAGMENTED_SMALL_SUBFIELD_0.30HA"),
    "AP_GRID_10K_CELL_0373_M0614": (9, "INSUFFICIENT_EVIDENCE_TILE_EDGE_CLIP"),
    "AP_GRID_10K_CELL_0094_M0530": (10, "INSUFFICIENT_EVIDENCE_3_MISSING_WINDOWS"),
}

rows = []
ref_rows = []
for _, r in t244.iterrows():
    cid = str(r["candidate_id"])
    m3_cls = str(r["task244_selected_m3_boundary"])
    pg_num, pg_name = PRIO_GROUP_MAP[m3_cls]
    rec245 = t245_rec.loc[cid]
    is_p10 = cid in PILOT_10
    p10_ord = PILOT_10[cid][0] if is_p10 else ""
    p10_role = PILOT_10[cid][1] if is_p10 else ""

    area_ha = float(r["area_ha"])
    nodata_pct = float(r["max_opt_nodata_pct"])
    fragile = bool(rec245["threshold_fragile"])
    t245_mismatch = not bool(rec245["labels_match"])

    # Determine higher-resolution reference imagery need (honest, no purchase/download)
    vhr_reasons = []
    if area_ha < 0.40:
        vhr_reasons.append("SMALL_PARCEL_LT_0.40HA_10M_BUND_BLUR")
    if m3_cls in ("IRREGULAR_OR_AMBIGUOUS_BOUNDARY", "POSSIBLE_FRAGMENTED_FIELD"):
        vhr_reasons.append(f"M3_BOUNDARY_UNCERTAINTY_{m3_cls}")
    if m3_cls == "INSUFFICIENT_VISUAL_EVIDENCE" or nodata_pct > 5.0:
        vhr_reasons.append("MISSING_SEASONAL_OPTICAL_WINDOWS_OR_TILE_CLIP")
    if fragile or t245_mismatch:
        vhr_reasons.append("TASK245_THRESHOLD_FRAGILE_OR_ROUNDING_EDGE")

    if len(vhr_reasons) == 0:
        vhr_need = "EXISTING_10M_S2_AND_CHIPS_SUFFICIENT_FOR_INITIAL_REVIEW"
        recommended_source = "Existing Task 225 + Task 235 8-panel chips & 45-band cube"
    elif "MISSING_SEASONAL_OPTICAL_WINDOWS_OR_TILE_CLIP" in vhr_reasons:
        vhr_need = "REQUIRES_CLOUD_FREE_OPTICAL_OR_VHR_REFERENCE_APPROVAL"
        recommended_source = "Authorized cloud-free S2 replacement or VHR (<2m) reference (requires approval)"
    else:
        vhr_need = "VHR_REFERENCE_RECOMMENDED_FOR_SUB_10M_BUNDS"
        recommended_source = "Authorized VHR (<2m) / Bhuvan / cadastral reference (no purchase without approval)"

    rows.append({
        "candidate_id": cid,
        "grid_cell": str(r["grid_cell"]),
        "task246_priority_group_num": pg_num,
        "task246_priority_group": pg_name,
        "pilot_10_selected": is_p10,
        "pilot_10_order": p10_ord,
        "pilot_10_role": p10_role,
        "m3_boundary_classification": m3_cls,
        "m3_land_use_classification": str(r["task244_selected_m3_land_use"]),
        "task245_independent_m3_label": str(rec245["independent_m3_label"]),
        "task245_labels_match": bool(rec245["labels_match"]),
        "task245_threshold_fragile": fragile,
        "area_ha": area_ha,
        "compactness": float(r["compactness"]),
        "best_loso_10m": float(r["best_loso_10m"]),
        "single_side_energy_share_10m": float(r["single_side_energy_share_10m"]),
        "max_opt_nodata_pct": nodata_pct,
        "task225_chip_url": f"/data/task225_chips/{cid}.png",
        "task235_chip_url": f"/data/task235_enhanced_chips/{cid}_enhanced.png",
        "reference_imagery_requirement": vhr_need,
        "human_decision": "NOT_REVIEWED",
        "verification_status": "UNVERIFIED",
        "crop_identity": "UNKNOWN_UNVERIFIED",
        "training_eligible": False,
    })

    ref_rows.append({
        "candidate_id": cid,
        "grid_cell": str(r["grid_cell"]),
        "area_ha": area_ha,
        "m3_boundary_classification": m3_cls,
        "max_opt_nodata_pct": nodata_pct,
        "reference_imagery_requirement": vhr_need,
        "reasons": "|".join(vhr_reasons) if vhr_reasons else "NONE_EXISTING_10M_SUFFICIENT",
        "recommended_authorized_source": recommended_source,
        "approval_required_before_acquisition": vhr_need != "EXISTING_10M_S2_AND_CHIPS_SUFFICIENT_FOR_INITIAL_REVIEW",
    })

q_df = pd.DataFrame(rows).sort_values(
    ["pilot_10_selected", "task246_priority_group_num", "best_loso_10m", "candidate_id"],
    ascending=[False, True, False, True],
).reset_index(drop=True)
q_df.insert(0, "task246_review_queue_rank", range(1, len(q_df) + 1))

ref_df = pd.DataFrame(ref_rows)

q_df.to_csv(OUT / "HUMAN_REVIEW_PRIORITY_380.csv", index=False)
ref_df.to_csv(OUT / "REFERENCE_IMAGERY_REQUIREMENTS.csv", index=False)

queue_payload = {
    "schema_version": "task246_human_review_queue_v1",
    "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "total_candidates": len(q_df),
    "pilot_10_count": int(q_df["pilot_10_selected"].sum()),
    "remaining_370_count": int((~q_df["pilot_10_selected"]).sum()),
    "reviewed_count": 0,
    "verified_count": 0,
    "priority_group_counts": q_df["task246_priority_group"].value_counts().to_dict(),
    "queue": q_df.to_dict(orient="records"),
}
(OUT / "HUMAN_REVIEW_QUEUE.json").write_text(json.dumps(queue_payload, indent=2), encoding="utf-8")
(ROOT / "web_app" / "public" / "data" / "task246_human_review_queue.json").write_text(
    json.dumps(queue_payload, indent=2), encoding="utf-8"
)

annotation_schema = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "AP Cotton Task 246 Human Field Boundary Annotation Record",
    "type": "object",
    "required": [
        "candidate_id",
        "reviewer_id",
        "review_date",
        "original_polygon_geojson",
        "corrected_polygon_geojson",
        "decision",
        "confidence",
        "evidence_source",
        "reason_for_decision",
        "crop_identity",
        "verification_status",
        "training_eligible",
    ],
    "properties": {
        "candidate_id": {"type": "string"},
        "grid_cell": {"type": "string"},
        "district_name": {"type": "string"},
        "reviewer_id": {"type": "string", "minLength": 2},
        "review_date": {"type": "string", "format": "date"},
        "original_polygon_geojson": {"type": "object"},
        "corrected_polygon_geojson": {"type": ["object", "null"]},
        "decision": {
            "type": "string",
            "enum": [
                "VERIFIED_FIELD",
                "VERIFIED_NON_FIELD",
                "MERGED_ADJACENT_FIELDS",
                "FRAGMENTED_FIELD",
                "AMBIGUOUS",
                "INSUFFICIENT_REFERENCE_IMAGERY",
            ],
        },
        "confidence": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
        "evidence_source": {"type": "string", "minLength": 3},
        "reason_for_decision": {"type": "string", "minLength": 5},
        "crop_identity": {
            "type": "string",
            "enum": ["UNKNOWN_UNVERIFIED", "VERIFIED_COTTON", "VERIFIED_NON_COTTON"],
            "default": "UNKNOWN_UNVERIFIED",
        },
        "verification_status": {"type": "string", "enum": ["HUMAN_VERIFIED", "UNVERIFIED"]},
        "training_eligible": {"type": "boolean"},
    },
}
(OUT / "HUMAN_REVIEW_ANNOTATION_SCHEMA.json").write_text(json.dumps(annotation_schema, indent=2), encoding="utf-8")

print("TASK246_DONE:", len(q_df), "pilot10:", int(q_df["pilot_10_selected"].sum()),
      "vhr_counts:", ref_df["reference_imagery_requirement"].value_counts().to_dict())
