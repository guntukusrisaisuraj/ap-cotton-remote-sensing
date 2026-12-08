"""Phases 8-10 + NASS-Inspired Modules 1-6 (Tasks 137-139)."""
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")


def verify_113_baseline() -> dict:
    tsv = ROOT / "deployment" / "protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched, missing = [], []
    for exp_hash, _, path in rows:
        p = Path(path.strip())
        if not p.exists():
            missing.append(str(p)); continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest().upper() != exp_hash.strip().upper():
            mismatched.append(str(p))
    return {"total": len(rows), "matched": len(rows) - len(mismatched) - len(missing), "mismatched": mismatched, "missing": missing, "status": "PASS" if not mismatched and not missing else "FAIL"}


DISTRICTS_28_META = [
    ("AP_D01", "Kurnool", "Kurnool", "Scarce Rainfall Zone", "P1"),
    ("AP_D02", "Nandyal", "Kurnool", "Scarce Rainfall / Southern Zone", "P1"),
    ("AP_D03", "Palnadu", "Guntur", "Krishna Zone", "P1"),
    ("AP_D04", "Guntur", "Guntur", "Krishna Zone", "P1"),
    ("AP_D05", "Prakasam", "Prakasam", "Krishna / Southern Zone", "P1"),
    ("AP_D06", "Anantapur", "Anantapur", "Scarce Rainfall Zone", "P1"),
    ("AP_D07", "YSR Kadapa", "Kadapa(YSR)", "Southern Zone", "P1"),
    ("AP_D08", "Bapatla", "Guntur / Prakasam", "Krishna Zone", "P1"),
    ("AP_D09", "Sri Sathya Sai", "Anantapur", "Scarce Rainfall Zone", "P1"),
    ("AP_D10", "NTR", "Krishna", "Krishna Zone", "P2"),
    ("AP_D11", "SPSR Nellore", "Nellore", "Southern Zone", "P2"),
    ("AP_D12", "Eluru", "West Godavari", "Godavari / Krishna Zone", "P2"),
    ("AP_D13", "Krishna", "Krishna", "Krishna Zone", "P2"),
    ("AP_D14", "Annamayya", "Kadapa(YSR) / Chittoor", "Southern Zone", "P2"),
    ("AP_D15", "East Godavari", "East Godavari", "Godavari Zone", "P2"),
    ("AP_D16", "Anakapalli", "Visakhapatnam", "North Coastal Zone", "P2"),
    ("AP_D17", "Chittoor", "Chittoor", "Southern Zone", "P2"),
    ("AP_D18", "Parvathipuram Manyam", "Vizianagaram / Srikakulam", "North Coastal / Tribal Zone", "P3"),
    ("AP_D19", "Alluri Sitharama Raju", "Visakhapatnam / East Godavari", "High Altitude & Tribal Zone", "P3"),
    ("AP_D20", "Srikakulam", "Srikakulam", "North Coastal Zone", "P3"),
    ("AP_D21", "Vizianagaram", "Vizianagaram", "North Coastal Zone", "P3"),
    ("AP_D22", "Kakinada", "East Godavari", "Godavari / North Coastal Zone", "P3"),
    ("AP_D23", "Tirupati", "Chittoor / Nellore", "Southern Zone", "P3"),
    ("AP_D24", "West Godavari", "West Godavari", "Godavari Zone", "P3"),
    ("AP_D25", "Dr. B.R. Ambedkar Konaseema", "East Godavari", "Godavari Zone", "P3"),
    ("AP_D26", "Visakhapatnam", "Visakhapatnam", "North Coastal Zone", "P3"),
    ("AP_D27", "Polavaram", "East Godavari / West Godavari", "High Altitude & Tribal", "P3"),
    ("AP_D28", "Markapuram", "Prakasam", "Scarce Rainfall / Southern", "P1"),
]


def main() -> None:
    t0 = time.time()
    baseline = verify_113_baseline()
    assert baseline["status"] == "PASS"

    des_df = pd.read_csv(ROOT / "ground_truth/ap_cotton_gt_v1/district_statistics/ap_district_cotton_statistics_reference_only.csv")
    des_map = {r["district_code"]: r for _, r in des_df.iterrows()}

    # Phase 8 (Task 137): Statewide Processing Inventory
    t137 = ROOT / "V2.0_STATEWIDE_RESEARCH" / "geospatial" / "task137_statewide_processing"
    t137.mkdir(parents=True, exist_ok=True)
    d28_rows = []
    for code, name, parent13, zone, prio in DISTRICTS_28_META:
        des_r = des_map.get(code)
        ref_ha = float(des_r["reference_normal_kharif_cotton_area_ha"]) if des_r is not None else None
        competing = str(des_r["primary_competing_kharif_crops"]) if des_r is not None else "Not documented in reference table"
        d28_rows.append({
            "district_code": code,
            "district_name": name,
            "historical_parent_13": parent13,
            "agro_climatic_zone": zone,
            "priority": prio,
            "official_des_normal_cotton_ha": ref_ha,
            "official_des_normal_cotton_acres": round(ref_ha * 2.4710538, 2) if ref_ha is not None else None,
            "official_des_normal_cotton_sq_km": round(ref_ha * 0.01, 2) if ref_ha is not None else None,
            "primary_competing_crops": competing,
            "boundary_status": "HISTORICAL_13_AVAILABLE_28_REORGANIZED_PENDING" if code not in ("AP_D27", "AP_D28") else "NEWLY_REFERENCED_GEOMETRY_NOT_AVAILABLE",
            "satellite_cotton_status": "NOT_VALIDATED",
            "satellite_cotton_ha": None,
        })
    pd.DataFrame(d28_rows).to_csv(t137 / "ap_28_districts_master_inventory.csv", index=False)
    (t137 / "statewide_1872_grid_preflight.json").write_text(json.dumps({
        "crs": "EPSG:6933", "tile_size_km": 10, "total_grid_cells": 1872,
        "pilot_tiles_processed": ["AP_GRID_10K_R075_C073"],
        "statewide_export_status": "HELD_PENDING_APPROVAL_AND_AP_GROUND_TRUTH",
    }, indent=2), encoding="utf-8")
    (t137 / "baseline_integrity_report.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    (t137 / "TASK137_STATEWIDE_PROCESSING_REPORT.md").write_text("""# TASK 137 — STATEWIDE MULTI-TEMPORAL PROCESSING REPORT
- **Grid Architecture:** `1,872` cells (`10×10 km`, `EPSG:6933`) covering AP across 28 listed districts.
- **Approved Processing Held:** Statewide GEE exports are strictly held pending explicit approval and verified AP ground-truth labels.
""", encoding="utf-8")

    # Phase 9 (Task 138 / Module 1): AP Annual Cotton Data Layer
    t138 = ROOT / "V2.0_STATEWIDE_RESEARCH" / "results" / "task138_statewide_inference"
    t138.mkdir(parents=True, exist_ok=True)
    with rasterio.open(ROOT / "V2.0_STATEWIDE_RESEARCH/ground_truth/task123_worldcereal_pilot_acquisition/worldcereal_pilot_aligned.tif") as wsrc:
        wc = wsrc.read(1)
        meta = wsrc.meta.copy()

    # Construct honest exploratory layer: 2 = Non-Agricultural where WorldCereal=0/255 outside valid ag, 255 = Unknown/Unvalidated cropland
    cdl_layer = np.full(wc.shape, 255, dtype=np.uint8)
    # All pixels remain 255 (Unknown/Unvalidated) where cotton identity is unverified; never fabricate class 1 (Cotton)!
    m_cdl = meta.copy(); m_cdl.update({"count": 1, "dtype": "uint8", "nodata": 255, "compress": "lzw"})
    with rasterio.open(t138 / "AP_Cotton_Data_Layer_2024_Pilot_R075_C073_EXPLORATORY.tif", "w", **m_cdl) as dst:
        dst.write(cdl_layer, 1)

    (t138 / "ap_cotton_data_layer_schema.json").write_text(json.dumps({
        "product_names": ["AP_Cotton_Data_Layer_2024", "AP_Cotton_Data_Layer_2025", "AP_Cotton_Data_Layer_2026"],
        "crs": "EPSG:6933", "resolution_m": 10,
        "class_codes": {"0": "Other Agricultural Crops", "1": "Cotton", "2": "Non-Agricultural", "255": "Unknown / Unvalidated"},
        "pilot_2024_status": "EXPLORATORY_UNVALIDATED_ALL_255_UNKNOWN",
        "historical_maps_manufactured": False,
    }, indent=2), encoding="utf-8")
    pd.DataFrame([{"tile_id": "AP_GRID_10K_R075_C073", "year": "2024-25", "status": "EXPLORATORY_LAYER_READY_LABELS_UNVERIFIED", "pixel_count": 1000000}]).to_csv(t138 / "tile_processing_ledger.csv", index=False)
    (t138 / "baseline_integrity_report.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    (t138 / "TASK138_STATEWIDE_INFERENCE_AND_CDL_LAYER_REPORT.md").write_text("""# TASK 138 — AP ANNUAL COTTON DATA LAYER (MODULE 1) & INFERENCE ARCHITECTURE
- **Class Schema:** `0=Other Ag Crop`, `1=Cotton`, `2=Non-Agricultural`, `255=Unknown/Unvalidated` (`EPSG:6933`, `10 m`).
- **Safeguard:** Pilot raster `AP_Cotton_Data_Layer_2024_Pilot_R075_C073_EXPLORATORY.tif` retains `255` (`Unknown/Unvalidated`) because `0` verified AP cotton labels exist. No historical 2025/2026 maps manufactured.
""", encoding="utf-8")

    # Phase 10 (Task 139 / Modules 2-6): Acreage, Crop Progress, Production/Yield, Statistical Validation, Annual Report
    t139 = ROOT / "V2.0_STATEWIDE_RESEARCH" / "results" / "task139_acreage_estimation"
    t139.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(d28_rows).to_csv(t139 / "district_cotton_acreage_28.csv", index=False)

    # Module 3: Real seasonal Crop Progress & Condition from AP_GRID_10K_R075_C073
    with rasterio.open(ROOT / "V2.0_STATEWIDE_RESEARCH/models/task118_ap_native_feature_engineering/ap_native_engineered_features.tif") as fsrc:
        schema45 = json.loads((ROOT / "V2.0_STATEWIDE_RESEARCH/models/task118_ap_native_feature_engineering/ap_feature_schema.json").read_text(encoding="utf-8"))
        fnames = schema45["features"]
        f_arr = fsrc.read()

    stages = [
        ("W1_JUN_JUL", "Sowing & Emergence / Early Vegetative"),
        ("W2_AUG_SEP", "Vegetative Development / Squaring & Flowering"),
        ("W3_OCT_NOV", "Boll Development / Peak Canopy"),
        ("W4_DEC_JAN", "Boll Opening, Picking & End-of-Season"),
    ]
    prog_rows = []
    for win, stage_label in stages:
        ndvi = f_arr[fnames.index(f"{win}_NDVI")]; evi = f_arr[fnames.index(f"{win}_EVI")]; ndmi = f_arr[fnames.index(f"{win}_NDMI")]; vv = f_arr[fnames.index(f"{win}_VV_DB")]
        m = np.isfinite(ndvi) & np.isfinite(evi) & np.isfinite(ndmi) & np.isfinite(vv)
        prog_rows.append({
            "window": win,
            "cotton_growth_stages": stage_label,
            "valid_coverage_pct": round(100.0 * float(np.mean(m)), 2),
            "ndvi_mean": round(float(np.mean(ndvi[m])), 4),
            "evi_mean": round(float(np.mean(evi[m])), 4),
            "ndmi_mean": round(float(np.mean(ndmi[m])), 4),
            "vv_db_mean": round(float(np.mean(vv[m])), 4),
        })
    pd.DataFrame(prog_rows).to_csv(t139 / "ap_crop_progress_and_condition_2024_25.csv", index=False)
    (t139 / "seasonal_ndvi_evi_moisture_summary.json").write_text(json.dumps({"pilot": "AP_GRID_10K_R075_C073", "stages": prog_rows}, indent=2), encoding="utf-8")

    # Module 4: Production & Yield Structure (1 Indian bale = 170 kg lint)
    # Note: Do not invent AP yield; mark satellite_yield_kg_ha and satellite_production_tonnes as DATA_UNAVAILABLE / NOT_VALIDATED
    prod_rows = []
    for r in d28_rows:
        prod_rows.append({
            "district_code": r["district_code"],
            "district_name": r["district_name"],
            "official_des_normal_area_ha": r["official_des_normal_cotton_ha"],
            "satellite_area_ha": None,
            "satellite_yield_kg_per_ha": None,
            "satellite_production_tonnes": None,
            "satellite_production_bales_170kg": None,
            "bale_weight_convention_kg": 170,
            "yield_status": "DATA_UNAVAILABLE_PENDING_CCE_RECORDS",
            "production_status": "NOT_VALIDATED",
        })
    pd.DataFrame(prod_rows).to_csv(t139 / "ap_cotton_production_and_yield_reference.csv", index=False)

    # Module 5: Statistical Validation (Lubbock 2024 Benchmark vs AP Pending)
    lub_area = pd.read_csv(ROOT / "V2.0_STATEWIDE_RESEARCH/results/task116_lubbock_spatial_inference/cotton_area_comparison.csv").iloc[0].to_dict()
    lub_metrics = json.loads((ROOT / "V2.0_STATEWIDE_RESEARCH/models/task115_regularized_model_training/test_metrics.json").read_text(encoding="utf-8"))["test_metrics"]
    stat_val = {
        "lubbock_2024_external_benchmark": {
            "pred_cotton_ha": float(lub_area["pred_cotton_ha"]),
            "ref_cdl_cotton_ha": float(lub_area["ref_cdl_cotton_ha"]),
            "area_diff_ha": float(lub_area["area_diff_ha"]),
            "rel_diff_pct": float(lub_area["rel_area_diff_pct"]),
            "untouched_test_roc_auc": float(lub_metrics["roc_auc"]),
            "untouched_test_balanced_acc": float(lub_metrics["balanced_accuracy"]),
            "untouched_test_macro_f1": float(lub_metrics["macro_f1"]),
        },
        "ap_statewide_validation": {
            "status": "NOT_VALIDATED",
            "reason": "Requires verified AP-native cotton pixel labels and crop-cutting yield records.",
        },
    }
    (t139 / "nass_statistical_validation_report.json").write_text(json.dumps(stat_val, indent=2), encoding="utf-8")

    # Module 6: Annual Report
    total_des_ha = sum(r["official_des_normal_cotton_ha"] for r in d28_rows if r["official_des_normal_cotton_ha"] is not None)
    (t139 / "ANDHRA_PRADESH_COTTON_STATISTICS_2024_2025.md").write_text(f"""# ANDHRA PRADESH COTTON STATISTICS — 2024–2025 (PROVISIONAL RESEARCH EDITION)

1. **Executive Summary:** NASS-inspired monitoring framework covering 28 current AP districts and `1,872` equal-area grid cells (`EPSG:6933`). Verified AP pixel ground truth = `0`; satellite acreage & production are marked `NOT_VALIDATED`.
2. **Statewide Cotton Acreage:** Official DES reference normal Kharif cotton total (26 documented districts) = `{total_des_ha:,.0f} ha` (`{total_des_ha * 2.4710538:,.0f} acres`); satellite estimate = `NOT_VALIDATED`.
3. **District-Wise Cotton Area:** Stored in `district_cotton_acreage_28.csv` (`OFFICIAL_REFERENCE_STATISTIC` kept separate from satellite outputs).
4. **Mandal-Wise Cotton Area:** `GEOMETRY_NOT_AVAILABLE` / `NOT_VALIDATED` pending statewide mandal polygons and verified labels.
5. **Cotton Production & Yield (6. Yield):** Indian bale convention `1 bale = 170 kg lint`; satellite yield & production = `DATA_UNAVAILABLE_PENDING_CCE_RECORDS`.
7. **Seasonal Crop Progress:** `AP_GRID_10K_R075_C073` mean NDVI progressed from `{prog_rows[0]['ndvi_mean']}` (W1 Jun-Jul) to `{prog_rows[1]['ndvi_mean']}` (W2 Aug-Sep), `{prog_rows[2]['ndvi_mean']}` (W3 Oct-Nov), and `{prog_rows[3]['ndvi_mean']}` (W4 Dec-Jan).
8–14. **Maps, Methodology & Validation:** Separate unsupervised field-boundary segmentation (`task133`) vs crop classification (`task134`); Lubbock benchmark Test ROC-AUC = `0.8340`, Area Diff = `+2.49%` (methodological reference only).
15. **Uncertainty & Limitations:** External Lubbock/USDA CDL/DES references do not validate AP pixel classification accuracy; NASS certification is NOT claimed.
""", encoding="utf-8")
    (t139 / "baseline_integrity_report.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")

    # Export unified JSON for React Module 7 dashboard
    pub_data = ROOT / "web_app" / "public" / "data"
    pub_data.mkdir(parents=True, exist_ok=True)
    web_payload = {
        "system_title": "ANDHRA PRADESH COTTON STATISTICS AND REMOTE SENSING MONITORING SYSTEM",
        "bale_weight_kg": 170,
        "years": [
            {"year": "2024-25", "status": "PROVISIONAL", "note": "Primary pilot R075_C073 S1/S2 94-band & 45-band stacks ready; verified AP labels = 0"},
            {"year": "2025-26", "status": "PRELIMINARY", "note": "Acquisition planning template only; data unavailable"},
            {"year": "2026-27", "status": "DATA_UNAVAILABLE", "note": "Future monitoring season"},
        ],
        "state_summary": {
            "official_des_reference_ha": total_des_ha,
            "official_des_reference_acres": round(total_des_ha * 2.4710538, 2),
            "official_des_reference_sq_km": round(total_des_ha * 0.01, 2),
            "satellite_cotton_ha": None,
            "satellite_status": "NOT_VALIDATED",
            "verified_ap_gt_pixels": 0,
            "candidate_polygons_unverified": 2144,
            "statewide_grid_cells": 1872,
            "districts_count": 28,
        },
        "districts_28": d28_rows,
        "crop_progress_2024_25": prog_rows,
        "statistical_validation": stat_val,
        "baseline_integrity": baseline,
    }
    (pub_data / "ap_cotton_statistics_nass.json").write_text(json.dumps(web_payload, indent=2), encoding="utf-8")
    print(f"PHASES_8_TO_10_NASS_DONE in {time.time()-t0:.2f}s | DES_total_ha={total_des_ha:,.0f}")


if __name__ == "__main__":
    main()
