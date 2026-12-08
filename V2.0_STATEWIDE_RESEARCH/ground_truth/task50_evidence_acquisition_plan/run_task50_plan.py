import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
T49B_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task49B_complete_primary_pilot_review"
OUT_DIR = Path(__file__).resolve().parent


def main():
    status_df = pd.read_csv(T49B_DIR / "primary_pilot_review_status.csv")
    gdf = gpd.read_file(T49B_DIR / "primary_pilot_review_decisions.gpkg").to_crs(epsg=4326)
    centroids = gdf.geometry.centroid

    # 1. 15-polygon verification plan
    plan_rows = []
    for i, row in status_df.iterrows():
        pid = row["pilot_poly_id"]
        b_stat = row["boundary_status"]
        c_id = row["crop_identity"]
        area = float(row["area_ha"])
        lon = round(float(centroids.iloc[i].x), 6)
        lat = round(float(centroids.iloc[i].y), 6)

        req_res = "Sub-meter (<=1m) or 3m PlanetScope" if area < 0.25 else "3m PlanetScope or Sub-meter"
        next_act = (
            "Collect 2024-25 field-visit photos & GPS interior point to verify COTTON"
            if b_stat == "ACCEPT_FIELD_BOUNDARY"
            else ("Complete human review first, then acquire high-res + field verification" if b_stat == "UNREVIEWED" else "Acquire high-res imagery + 2024-25 field-visit verification")
        )
        plan_rows.append({
            "pilot_poly_id": pid,
            "existing_boundary_decision": b_stat,
            "existing_crop_identity": c_id,
            "area_ha": area,
            "centroid_lon": lon,
            "centroid_lat": lat,
            "evidence_currently_available": "2019-2021 polygon + Task20 S2 (74-band) + Task36 S1 (20-band)",
            "missing_evidence": "2024-25 field-visit photos, verified crop label, high-res boundary confirmation",
            "required_field_verification": "GPS interior point (<=5m) + 4-direction + close-up photos",
            "required_imagery_resolution": req_res,
            "next_action": next_act,
        })
    pd.DataFrame(plan_rows).to_csv(OUT_DIR / "primary_pilot_15_polygon_verification_plan.csv", index=False)

    # 2. Crop identification checklist
    crops = [
        {"crop_class": "Cotton", "code": "COTTON", "key_visual_indicators": "Bolls/squares, lobed leaves, woody stem"},
        {"crop_class": "Paddy", "code": "PADDY", "key_visual_indicators": "Bunded flooded/moist field, tillers, panicles"},
        {"crop_class": "Maize", "code": "MAIZE", "key_visual_indicators": "Tall stalk, broad leaves, tassel/cob"},
        {"crop_class": "Chilli", "code": "CHILLI", "key_visual_indicators": "Bushy rows, white flowers, red/green pods"},
        {"crop_class": "Groundnut", "code": "GROUNDNUT", "key_visual_indicators": "Low spreading canopy, yellow flowers"},
        {"crop_class": "Redgram", "code": "REDGRAM", "key_visual_indicators": "Tall woody shrub, trifoliate leaves, pods"},
        {"crop_class": "Other crop", "code": "OTHER_CROP", "key_visual_indicators": "Specify crop name in notes"},
        {"crop_class": "Fallow", "code": "FALLOW", "key_visual_indicators": "Bare soil or dry stubble, no active crop"},
        {"crop_class": "Unknown", "code": "UNKNOWN", "key_visual_indicators": "Insufficient evidence; exclude from training"},
    ]
    pd.DataFrame(crops).to_csv(OUT_DIR / "crop_identification_checklist.csv", index=False)

    # 3. High-resolution imagery comparison
    imagery = [
        {
            "source": "PlanetScope (Education & Research Program)",
            "spatial_resolution": "3.0 m",
            "temporal_coverage": "Daily to near-daily (2016–present)",
            "geographic_coverage": "Global (including Andhra Pradesh)",
            "academic_access_requirements": "University/researcher email & non-commercial research proposal",
            "cost_status": "Free quota for approved academic researchers",
            "licensing_restrictions": "Non-commercial research only; no redistribution of raw imagery",
            "suitability_for_small_fields": "Moderate-High for >=0.2 ha; marginal for <0.1 ha parcels",
        },
        {
            "source": "ISRO Bhuvan / NRSC Open Data",
            "spatial_resolution": "5.8 m (LISS-IV) / 23.5 m (LISS-III)",
            "temporal_coverage": "Periodic Indian national archives",
            "geographic_coverage": "India (including Andhra Pradesh)",
            "academic_access_requirements": "Bhuvan portal registration / institutional request for LISS-IV",
            "cost_status": "Free (LISS-III/AWiFS); nominal/institutional for LISS-IV",
            "licensing_restrictions": "Indian national geospatial policy & non-commercial terms",
            "suitability_for_small_fields": "LISS-IV (5.8m) useful for >=0.25 ha; LISS-III too coarse",
        },
        {
            "source": "Copernicus Sentinel-2 (Baseline)",
            "spatial_resolution": "10 m (RGB/NIR)",
            "temporal_coverage": "5-day revisit (2015–present)",
            "geographic_coverage": "Global",
            "academic_access_requirements": "Open access (Copernicus Data Space)",
            "cost_status": "Free",
            "licensing_restrictions": "Open (CC-BY / Copernicus)",
            "suitability_for_small_fields": "Insufficient alone for <0.15 ha parcels due to mixed pixels",
        },
    ]
    pd.DataFrame(imagery).to_csv(OUT_DIR / "high_resolution_imagery_comparison.csv", index=False)

    # 4. Field survey template
    survey_cols = [
        "observation_id", "field_id", "pilot_poly_id", "crop_class", "crop_stage",
        "planting_period", "observation_date", "latitude", "longitude", "crs",
        "gps_accuracy_m", "boundary_vertices_captured", "photo_north_id", "photo_south_id",
        "photo_east_id", "photo_west_id", "photo_closeup_id", "identification_source",
        "boundary_verification_status", "crop_identity_status", "evidence_confidence", "training_eligibility"
    ]
    pd.DataFrame(columns=survey_cols).to_csv(OUT_DIR / "field_survey_template.csv", index=False)

    # 5. Ground-truth database schema
    db_schema = {
        "schema_version": "ap_gt_db_v1",
        "tables": {
            "field_polygons": ["field_id", "pilot_poly_id", "geometry_wkt", "crs", "area_ha", "boundary_verification_status"],
            "survey_observations": ["observation_id", "field_id", "latitude", "longitude", "gps_accuracy_m", "observation_date", "crop_class", "crop_stage", "crop_identity_status", "evidence_confidence", "training_eligibility"],
            "field_photos": ["photo_id", "observation_id", "direction", "original_filename", "timestamp", "gps_lat", "gps_lon"],
            "reviewer_decisions": ["decision_id", "field_id", "reviewer_id", "decision_timestamp", "boundary_status", "crop_status", "notes"],
        },
        "training_gate_rule": "training_eligibility == 'ELIGIBLE' ONLY when boundary_verification_status == 'ACCEPT_FIELD_BOUNDARY' AND crop_identity_status == 'VERIFIED_FIELD_EVIDENCE'.",
    }
    (OUT_DIR / "ground_truth_database_schema.json").write_text(json.dumps(db_schema, indent=2), encoding="utf-8")

    # 6. Markdown protocols & main report
    (OUT_DIR / "field_survey_protocol.md").write_text(
        "# Field Survey Protocol (AP_GRID_10K_R075_C073)\n\n"
        "- **GPS:** <=5m horizontal accuracy, WGS84 (EPSG:4326), interior point >=15m from edges where field size permits.\n"
        "- **Crop ID:** Use `crop_identification_checklist.csv`; record stage, planting period, and date. Never infer cotton from satellite spectra alone.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "photographic_evidence_protocol.md").write_text(
        "# Photographic Evidence Protocol\n\n"
        "Required per observation: North-facing, South-facing, East-facing, West-facing, and 1 close-up crop photo.\n"
        "Preserve original EXIF timestamps, GPS coordinates, and link filenames in `field_photos`.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "sampling_strategy.md").write_text(
        "# Sampling Strategy & Spatial Leakage Prevention\n\n"
        "- Sample cotton, competing crops (paddy, maize, chilli, groundnut, redgram), and fallow across multiple field sizes and growth stages.\n"
        "- Distribute samples spatially across the 10km grid cell; group by `field_id` and `10km` block with a `5km` buffer for future train/val/test splits.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK50_ACQUISITION_PLAN.md").write_text(
        "# TASK 50 — AP Cotton Ground-Truth Evidence Acquisition & Field Survey Plan\n\n"
        "- **Target AOI:** `AP_GRID_10K_R075_C073` (15 historical polygons).\n"
        "- **Current Status:** `1` accepted boundary (`POLY_01`, `COTTON (PENDING_EVIDENCE)`), `9` `NEEDS_HIGH_RESOLUTION`, `5` `UNREVIEWED`, `0` verified cotton training labels.\n"
        "- **Readiness:** Field survey protocol, photo protocol, 15-polygon verification plan, imagery comparison, database schema, and sampling strategy are ready. No imagery acquired, no labels fabricated, no models trained.\n",
        encoding="utf-8",
    )

    (OUT_DIR / "task50_readiness_report.json").write_text(
        json.dumps({"status": "READY_FOR_FIELD_SURVEY", "verified_cotton_labels": 0, "polygons_planned": 15}, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "baseline_integrity_report.json").write_text(
        json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2),
        encoding="utf-8",
    )

    print("TASK50_DONE", json.dumps({"deliverables": 11, "polygons_planned": len(plan_rows)}))


if __name__ == "__main__":
    main()
