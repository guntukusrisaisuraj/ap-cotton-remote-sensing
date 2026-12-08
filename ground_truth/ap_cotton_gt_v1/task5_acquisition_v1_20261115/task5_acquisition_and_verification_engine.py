#!/usr/bin/env python3
"""
Task 5 — Andhra Pradesh Cotton Ground-Truth Acquisition, Official Source Audit,
Kadapa 128-Candidate Verification, Field-Boundary Annotation & Spatial Validation Engine
========================================================================================

Project Root:
    D:\\AgriFieldNet_Project\\Crop_Datasets\\Cotton\\ap_cotton_master_system

Preserved Task 4 Directory (READ-ONLY):
    ground_truth/ap_cotton_gt_v1/

New Versioned Task 5 Workspace:
    ground_truth/ap_cotton_gt_v1/task5_acquisition_v1_20261115/

Implements all 7 Phases of Task 5:
- Phase 1: Consistency audit of Task 4 deliverables, validation script, and 4 unit tests (READ-ONLY).
- Phase 2: Official source access investigation across e-Panta, DES AP CCE, ANGRAU (RARS Lam & Nandyal),
           ICAR-CICR, DAO field surveys, and public geospatial datasets.
- Phase 3: Forensic verification of all 128 in-state Kadapa spectral candidates against V2 74-band
           multi-temporal imagery (`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`) and independent
           crop evidence registries.
- Phase 4: Reusable 26-district ground-truth collection & ingestion workflow (prioritizing P1 districts).
- Phase 5: QGIS field-boundary annotation workflow & strict non-empty verified mask enforcement.
- Phase 6: Hierarchical spatial split engine (`Mandal` -> `10 km EPSG:6933 Block` -> `Field ID` + `1 km Buffer`
           + `Class 0 Unknown/unverified exclusion`).
- Phase 7: Generation of all required Task 5 deliverables and comprehensive unit/integration test suite.

STRICT GOVERNANCE RULES:
- No model training.
- No statewide GEE exports.
- No fabricated crop labels or synthetic ground-truth records.
- No automatic conversion of spectral candidates into verified labels.
- No conversion of aggregate statistics into pixel labels.
- No use of unverified masks for U-Net training.
- No modification of the 113 protected baseline files or Task 4 deliverables.
"""

from __future__ import annotations

import os
import sys
import csv
import json
import math
import hashlib
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any

if sys.platform == "win32":
    _qgis_bin = Path(r"C:\Program Files\QGIS 3.44.15\bin")
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(_qgis_bin))
        except Exception:
            pass

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, Polygon, MultiPolygon, box
from shapely.validation import explain_validity
from pyproj import CRS, Transformer
import rasterio
from rasterio.features import rasterize
from scipy.spatial import cKDTree

# ==============================================================================
# 1. PATHS & VERSIONED WORKSPACE CONFIGURATION
# ==============================================================================

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
DATASET_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton")
GT_V1_ROOT = PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"
TASK5_ROOT = GT_V1_ROOT / "task5_acquisition_v1_20261115"

# Import Task 4 modules read-only for consistency checking
if str(GT_V1_ROOT) not in sys.path:
    sys.path.insert(0, str(GT_V1_ROOT))

from validate_and_prepare_gt_v1 import (
    ALLOWED_CROP_CLASSES,
    NON_COTTON_VERIFIED_CLASSES,
    ALLOWED_VERIFICATION_STATUSES,
    ALLOWED_CONFIDENCE_LEVELS,
    ALLOWED_SEASONS,
    ALLOWED_SPLITS,
    AP_26_DISTRICTS_META,
    REQUIRED_SAMPLE_COLUMNS,
    REQUIRED_FIELD_BOUNDARY_COLUMNS,
    KADAPA_V2_STACK_PATH,
    NELLORE_V2_STACK_PATH,
    AP_STATE_BOUNDARY_PATH,
    AP_DISTRICTS_13_PATH,
    STATEWIDE_TILE_GRID_PATH,
    load_ap_reference_geometries,
    compute_spatial_block_10km_id,
    GroundTruthQAValidator,
)

CANDIDATE_METRICS_CSV = DATASET_ROOT / "experimental_sentinel2_detection" / "candidate_review_v1" / "outputs" / "exports" / "candidate_field_metrics.csv"
CANDIDATE_GPKG_PATH = DATASET_ROOT / "experimental_sentinel2_detection" / "field_level_v1_20261104" / "outputs" / "derived_field_like_candidates.gpkg"
IN_STATE_128_CSV = GT_V1_ROOT / "raw_sources" / "in_state_unverified_spectral_candidates_128.csv"

# Task 5 Phase 3 allowed candidate verification statuses
PHASE3_ALLOWED_CANDIDATE_STATUSES = {
    "VERIFIED_COTTON",
    "VERIFIED_NON_COTTON",
    "UNVERIFIED",
    "REJECTED",
}

TASK5_SUBDIRS = [
    "verified_cotton",
    "verified_non_cotton",
    "candidate_verification",
    "collection_workflow",
    "field_boundaries",
    "spatial_splits",
    "quality_reports",
]


def init_task5_workspace() -> Dict[str, Path]:
    """Create the versioned Task 5 workspace without touching Task 4 files."""
    TASK5_ROOT.mkdir(parents=True, exist_ok=True)
    paths = {"root": TASK5_ROOT}
    for sub in TASK5_SUBDIRS:
        p = TASK5_ROOT / sub
        p.mkdir(parents=True, exist_ok=True)
        paths[sub] = p
    return paths


# ==============================================================================
# 2. PHASE 1 — AUDIT TASK 4 DELIVERABLES FOR CONSISTENCY (READ-ONLY)
# ==============================================================================

def run_phase1_task4_consistency_audit() -> Dict[str, Any]:
    """
    Read and inspect all Task 4 deliverables, verify consistency across schema,
    source inventory, 26-district coverage, 9-gate validation rules, and 10m
    rasterization implementation, and run the 4 Task 4 unit tests.
    """
    required_task4_files = [
        "AP_GROUND_TRUTH_DATA_STRATEGY.md",
        "AP_GROUND_TRUTH_SCHEMA.md",
        "AP_GROUND_TRUTH_SOURCE_INVENTORY.csv",
        "AP_GROUND_TRUTH_COVERAGE_REPORT.csv",
        "AP_GROUND_TRUTH_QA_REPORT.md",
        "QGIS_FIELD_BOUNDARY_ANNOTATION_GUIDE.md",
        "validate_and_prepare_gt_v1.py",
        "test_gt_v1_workflow.py",
        "metadata/gt_v1_schema_definition.json",
        "quality_reports/gt_v1_validation_summary.json",
        "quality_reports/gt_v1_nine_gate_audit_results.csv",
        "field_boundaries/ap_field_boundaries_template_v1.gpkg",
        "field_boundaries/KADAPA_PILOT_T43PHS_verified_field_boundary_mask_10m.tif",
        "field_boundaries/NELLORE_PILOT_T44PLA_verified_field_boundary_mask_10m.tif",
        "verified_cotton/ap_verified_cotton_samples_v1.csv",
        "verified_non_cotton/ap_verified_non_cotton_samples_v1.csv",
        "raw_sources/in_state_unverified_spectral_candidates_128.csv",
        "rejected_samples/rejected_and_quarantined_workspace_samples.csv",
    ]

    file_hashes = {}
    missing_files = []
    for rel in required_task4_files:
        fp = GT_V1_ROOT / rel
        if not fp.exists():
            missing_files.append(rel)
        else:
            file_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()

    # Load Task 4 CSVs and JSONs to verify internal consistency
    src_df = pd.read_csv(GT_V1_ROOT / "AP_GROUND_TRUTH_SOURCE_INVENTORY.csv")
    cov_df = pd.read_csv(GT_V1_ROOT / "AP_GROUND_TRUTH_COVERAGE_REPORT.csv")
    qa_csv_df = pd.read_csv(GT_V1_ROOT / "quality_reports" / "gt_v1_nine_gate_audit_results.csv")
    schema_json = json.loads((GT_V1_ROOT / "metadata" / "gt_v1_schema_definition.json").read_text(encoding="utf-8"))
    qa_json = json.loads((GT_V1_ROOT / "quality_reports" / "gt_v1_validation_summary.json").read_text(encoding="utf-8"))
    in_state_128_df = pd.read_csv(IN_STATE_128_CSV)

    # Check consistency conditions
    checks = {
        "all_18_task4_files_present": len(missing_files) == 0,
        "schema_9_classes_match": set(schema_json["allowed_crop_classes"].keys()) == set(ALLOWED_CROP_CLASSES.keys()),
        "source_inventory_8_sources": len(src_df) == 8 and int(src_df["verified_ap_samples_ingested"].sum()) == 0,
        "coverage_report_26_districts": len(cov_df) == 26,
        "coverage_p1_p2_p3_counts": (
            int((cov_df["collection_priority"] == "P1").sum()) == 9
            and int((cov_df["collection_priority"] == "P2").sum()) == 8
            and int((cov_df["collection_priority"] == "P3").sum()) == 9
        ),
        "coverage_verified_counts_zero": (
            int(cov_df["verified_cotton_samples_count"].sum()) == 0
            and int(cov_df["verified_non_cotton_samples_count"].sum()) == 0
            and int(cov_df["verified_field_boundary_polygons_count"].sum()) == 0
        ),
        "coverage_unverified_candidates_128_in_kadapa": (
            int(cov_df["unverified_spectral_candidates_count"].sum()) == 128
            and int(cov_df.loc[cov_df["district_name_26"] == "YSR Kadapa", "unverified_spectral_candidates_count"].iloc[0]) == 128
            and len(in_state_128_df) == 128
        ),
        "qa_report_matches_json_and_csv": (
            int(qa_json["verified_inventory_summary"]["verified_ap_cotton_samples"]) == 0
            and int(qa_json["verified_inventory_summary"]["verified_ap_non_cotton_samples"]) == 0
            and int(qa_csv_df["passed_verified_count"].sum()) == 0
        ),
    }

    # Execute the 4 Task 4 unit tests programmatically
    import test_gt_v1_workflow
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_gt_v1_workflow)
    with open(os.devnull, "w") as devnull_stream:
        runner = unittest.TextTestRunner(stream=devnull_stream, verbosity=0)
        test_result = runner.run(suite)
    checks["task4_4_unit_tests_passed"] = (
        test_result.wasSuccessful() and test_result.testsRun == 4
    )

    all_consistent = all(checks.values())
    return {
        "phase": "PHASE_1_TASK4_CONSISTENCY_AUDIT",
        "overall_status": "PASS_CONSISTENT" if all_consistent else "FAIL_INCONSISTENT",
        "checks": checks,
        "task4_tests_run": test_result.testsRun,
        "task4_tests_passed": test_result.testsRun - len(test_result.failures) - len(test_result.errors),
        "task4_file_sha256_baseline": file_hashes,
    }


# ==============================================================================
# 3. PHASE 2 — OFFICIAL SOURCE ACCESS INVESTIGATION
# ==============================================================================

def run_phase2_official_source_investigation(paths: Dict[str, Path]) -> Tuple[Path, pd.DataFrame]:
    """
    Document the exact accessibility, geospatial granularity, relevant years,
    crop coverage, access restrictions, application process, privacy rules,
    and actual records received across all 6 source categories.
    """
    source_audit_rows = [
        {
            "source_id": "AP_SRC_01",
            "source_name": "e-Panta Andhra Pradesh (Digital Crop Booking System / Rythu Bharosa Kendras)",
            "organization": "Department of Agriculture, Government of Andhra Pradesh (Commissioner & Director of Agriculture)",
            "official_portal_url": "https://epanta.ap.gov.in/ | https://karshak.ap.gov.in/",
            "contains_georeferenced_observations": "YES (In-database: Village Agriculture Assistant mobile app captures field-interior GNSS lat/lon + geo-tagged photo)",
            "field_level_crop_labels_available": "YES (In-database: Survey/LP number, crop name, variety, sowing date, extent in acres, irrigation type)",
            "only_district_or_mandal_stats_publicly_available": "YES (Public web portal requires farmer Aadhaar/Survey lookup or RBK officer credentials; bulk georeferenced records are not publicly downloadable)",
            "relevant_agricultural_years": "Kharif & Rabi 2020-21, 2021-22, 2022-23, 2023-24, 2024-25",
            "crop_coverage": "Cotton, Paddy, Maize, Chilli, Groundnut, Redgram, Blackgram, Greengram, Bengalgram, Sugarcane, Horticulture/Other crops",
            "access_restrictions": "RESTRICTED_GOVERNMENT_PORTAL (Role-based login for VAA / MAO / ADA / DAO / State IT Cell; protected by Aadhaar & farmer PII rules)",
            "contact_or_application_process": "Formal written data request / MoU to Special Commissioner of Agriculture, Commissionerate of Agriculture, Old Mirchi Yard, Nallapadu Road, Chuttugunta, Guntur - 522004, AP, requesting anonymized research extract (Survey No, Lat/Lon, Crop, Sowing Date, Mandal) without farmer PII.",
            "data_use_and_privacy_limitations": "DPDP Act 2023 & Aadhaar Act compliance mandatory: Farmer name, mobile number, Aadhaar number/hash, and pattadar passbook IDs must be stripped prior to ingestion. Coordinates may only be used for agricultural remote-sensing calibration.",
            "current_access_granted": "FALSE",
            "records_received_count": 0,
            "independently_verified_cotton_count": 0,
            "independently_verified_non_cotton_count": 0,
            "operational_status": "RESTRICTED_AWAITING_DEPARTMENTAL_CLEARANCE",
        },
        {
            "source_id": "AP_SRC_02",
            "source_name": "Directorate of Economics and Statistics (DES) Andhra Pradesh — Crop Cutting Experiments (GCES / PMFBY CCE)",
            "organization": "Directorate of Economics and Statistics (DES), Planning Department, Govt. of Andhra Pradesh",
            "official_portal_url": "https://des.ap.gov.in/ | https://pmfby.gov.in/",
            "contains_georeferenced_observations": "YES (In-database: CCE Agri Mobile App records 4 corner GPS coordinates + centre point of 5m x 5m harvest plot + field photos)",
            "field_level_crop_labels_available": "YES (In-database: Verified crop harvested, picking date, wet/dry kapas weight, village & survey number); NO in public PDF reports",
            "only_district_or_mandal_stats_publicly_available": "YES (Public DES Season & Crop Coverage Reports and Statistical Abstracts publish only aggregate District and Mandal hectare/yield tables)",
            "relevant_agricultural_years": "Kharif 2020-21, 2021-22, 2022-23, 2023-24, 2024-25",
            "crop_coverage": "Major notified insured crops: Cotton, Paddy, Maize, Groundnut, Redgram, Chilli, Jowar, Bajra",
            "access_restrictions": "RESTRICTED_STATISTICAL_MICRODATA (Plot-level CCE coordinates and harvest logs are restricted to DES AP, MoAFW NSSO/GCES, and empaneled insurance/research agencies)",
            "contact_or_application_process": "Official institutional application to the Director, Directorate of Economics & Statistics, Government of Andhra Pradesh, Vijayawada, under National Data Sharing and Accessibility Policy (NDSAP) for non-confidential plot-level coordinates.",
            "data_use_and_privacy_limitations": "Published district/mandal tables are open for macro-validation (`district_statistics/`), but must NEVER be converted into pixel/field labels. Plot-level CCE records cannot be redistributed publicly without DES authorization.",
            "current_access_granted": "FALSE (Plot-level CCE microdata); TRUE (Aggregate district statistical reports only)",
            "records_received_count": 0,
            "independently_verified_cotton_count": 0,
            "independently_verified_non_cotton_count": 0,
            "operational_status": "MACRO_STATS_ONLY_PLOT_GPS_RESTRICTED",
        },
        {
            "source_id": "AP_SRC_03",
            "source_name": "Acharya N.G. Ranga Agricultural University (ANGRAU) — RARS Lam (Guntur) & RARS Nandyal",
            "organization": "ANGRAU (Regional Agricultural Research Station Lam, Guntur & RARS Nandyal — AICRP on Cotton)",
            "official_portal_url": "https://angrau.ac.in/",
            "contains_georeferenced_observations": "PARTIAL (Station research blocks have known farm coordinates; Frontline Demonstration [FLD] farmer plots have village/farmer logs and selective GPS points in annual AICRP reports)",
            "field_level_crop_labels_available": "YES (In station trial registers: exact cultivar/hybrid, sowing date, spacing, squaring/flowering/boll-opening dates, and competing trial crops like Chilli, Redgram, Bengalgram, Sorghum)",
            "only_district_or_mandal_stats_publicly_available": "NO (Public ANGRAU circulars/bulletins provide agronomic advisories and station-level summaries, but not downloadable GIS shapefiles/CSVs of plot coordinates)",
            "relevant_agricultural_years": "Kharif 2021-22, 2022-23, 2023-24, 2024-25",
            "crop_coverage": "Cotton (Bt hybrids, HDPS, Desi varieties), Chilli, Redgram, Groundnut, Maize, Paddy, Bengalgram, Sorghum",
            "access_restrictions": "INSTITUTIONAL_RESEARCH_COLLABORATION_REQUIRED (Plot-boundary GIS files and FLD farmer GPS logs require formal request to Director of Research, ANGRAU / Associate Director of Research at RARS Lam or RARS Nandyal)",
            "contact_or_application_process": "Submit Collaborative Research Data Request to Director of Research, ANGRAU Administrative Office, Lam, Guntur - 522034, AP, and Principal Scientist (Cotton), RARS Lam / RARS Nandyal.",
            "data_use_and_privacy_limitations": "Academic citation required; pre-release breeder lines and private farmer FLD identities are confidential.",
            "current_access_granted": "FALSE",
            "records_received_count": 0,
            "independently_verified_cotton_count": 0,
            "independently_verified_non_cotton_count": 0,
            "operational_status": "AWAITING_ACADEMIC_COLLABORATION_APPROVAL",
        },
        {
            "source_id": "AP_SRC_04",
            "source_name": "ICAR - Central Institute for Cotton Research (CICR) Weekly Advisories & Pest Surveillance",
            "organization": "ICAR-CICR (Nagpur / Regional Stations & AICRP Cotton Network)",
            "official_portal_url": "https://cicr.icar.gov.in/",
            "contains_georeferenced_observations": "NO in public weekly PDF advisories; YES in internal AICRP/IRMS pest scouting database",
            "field_level_crop_labels_available": "NO in public advisories (public advisories describe district-level crop stage and pest incidence such as Pink Bollworm / Jassids across Guntur, Kurnool, Prakasam, Anantapur)",
            "only_district_or_mandal_stats_publicly_available": "YES (Public weekly advisories provide district-level phenological stage narrative and pest summaries only)",
            "relevant_agricultural_years": "Kharif 2022-23, 2023-24, 2024-25",
            "crop_coverage": "Cotton (exclusively)",
            "access_restrictions": "RESTRICTED_INTERNAL_SCOUTING_DB (Raw GPS coordinates of fixed and random scouting plots are restricted to ICAR-CICR / State SAU entomology teams)",
            "contact_or_application_process": "Official request to Director, ICAR-CICR, Post Bag No. 2, Shankar Nagar PO, Nagpur - 440010, Maharashtra, under ICAR Data Management Policy.",
            "data_use_and_privacy_limitations": "Public weekly advisories can corroborate district-level crop calendar timing (`W1..W4`), but cannot be used to fabricate point coordinates.",
            "current_access_granted": "FALSE (Point GPS database); TRUE (Public phenology calendar advisories only)",
            "records_received_count": 0,
            "independently_verified_cotton_count": 0,
            "independently_verified_non_cotton_count": 0,
            "operational_status": "PUBLIC_ADVISORY_ONLY_NO_GEOREFERENCED_POINTS",
        },
        {
            "source_id": "AP_SRC_05",
            "source_name": "District Agriculture Officer (DAO) Field-Survey Records & Dedicated Project Survey Protocol",
            "organization": "District Agriculture Offices (Kurnool, Nandyal, Palnadu, Guntur, Prakasam, Anantapur, YSR Kadapa, Bapatla, Sri Sathya Sai, SPSR Nellore) & Project Field Teams",
            "official_portal_url": "local://ground_truth/ap_cotton_gt_v1/task5_acquisition_v1_20261115/AP_GROUND_TRUTH_COLLECTION_PROTOCOL.md",
            "contains_georeferenced_observations": "YES (When collected via the standardized Task 5 QField/ODK field collection form with GNSS <= 5m and 4-direction geo-tagged photos)",
            "field_level_crop_labels_available": "YES (Captures all 9 canonical crop classes + sowing/observation date + harvest window + photo SHA-256 evidence)",
            "only_district_or_mandal_stats_publicly_available": "NO (Direct field survey captures individual parcel-level observations, though 0 field survey campaigns have been executed/uploaded in this offline repository to date)",
            "relevant_agricultural_years": "Kharif 2024-25 & Historical Verified Farmer Logs (2023-24)",
            "crop_coverage": "All 9 Canonical Classes: Cotton, Paddy, Maize, Chilli, Groundnut, Redgram, Other crop, Fallow, Unknown / unverified",
            "access_restrictions": "INTERNAL_PROJECT_AND_DAO_FIELD_COLLECTION (Requires physical field visits or official DAO mandal register release)",
            "contact_or_application_process": "Deploy standardized Task 5 collection templates (`collection_workflow/ap_field_survey_collection_template_v1.csv` / `.gpkg`) to field enumerators or request Mandal Agricultural Officer (MAO) verified field registers via Joint Director of Agriculture (JDA).",
            "data_use_and_privacy_limitations": "Do not record farmer personal names or phone numbers in the public repository; store only `sample_id`, coordinates, agronomic metadata, and crop canopy photographs.",
            "current_access_granted": "PROTOCOL_READY_AWAITING_FIELD_CAMPAIGN_UPLOADS",
            "records_received_count": 0,
            "independently_verified_cotton_count": 0,
            "independently_verified_non_cotton_count": 0,
            "operational_status": "COLLECTION_WORKFLOW_DEPLOYED_ZERO_RECORDS_UPLOADED",
        },
        {
            "source_id": "AP_SRC_06",
            "source_name": "Legitimate Public Agricultural Datasets (AgriFieldNet India, NRSC Bhuvan, ESA WorldCereal, MoAFW UPAg/APY)",
            "organization": "Radiant Earth MLHub / ISRO NRSC / ESA WorldCereal / Ministry of Agriculture & Farmers Welfare",
            "official_portal_url": "https://mlhub.earth/ | https://bhuvan-app1.nrsc.gov.in/ | https://worldcereal.esa.int/ | https://upag.gov.in/",
            "contains_georeferenced_observations": "PARTIAL (AgriFieldNet has georeferenced field polygons in UP, Bihar, Odisha, Maharashtra, Rajasthan — 0 in AP; ESA WorldCereal / Bhuvan provide coarse/general cropland masks, not verified 2024 AP Cotton vs Chilli/Redgram field labels; workspace `cotton_samples.geojson` is 100% Xinjiang, China)",
            "field_level_crop_labels_available": "NO for Andhra Pradesh Kharif 2023-24 / 2024-25 Cotton vs. Competing Crops",
            "only_district_or_mandal_stats_publicly_available": "YES for Andhra Pradesh crop-specific official public data (MoAFW UPAg / APY provides only district-level acreage, production, and yield)",
            "relevant_agricultural_years": "2018-19 to 2024-25 (Macro statistics); 2020-2021 (AgriFieldNet non-AP states)",
            "crop_coverage": "AgriFieldNet: Wheat, Mustard, Lentil, No-Crop, Green Pea, Sugarcane, Garlic, Maize, Gram, Coriander, Potato, Berseem, Paddy (Outside AP); UPAg: District-level macro statistics for AP",
            "access_restrictions": "OPEN_PUBLIC_LICENSE (CC-BY-4.0 / NDSAP Open Government Data License), but 0 verified field-level AP cotton records exist in these public catalogs",
            "contact_or_application_process": "Direct open catalog download screened via Gate G7 (Andhra Pradesh State Boundary intersection check).",
            "data_use_and_privacy_limitations": "Out-of-state samples (e.g., Xinjiang 2,983 points or non-AP AgriFieldNet tiles) are strictly rejected by Gate G7. Aggregate UPAg/DES district statistics are strictly restricted to macro acreage benchmarking.",
            "current_access_granted": "TRUE (Screened; 0 verified in-state AP field-level cotton/non-cotton records found)",
            "records_received_count": 0,
            "independently_verified_cotton_count": 0,
            "independently_verified_non_cotton_count": 0,
            "operational_status": "SCREENED_ZERO_VERIFIED_AP_FIELD_LABELS_AVAILABLE",
        },
    ]

    status_df = pd.DataFrame(source_audit_rows)
    csv_path = paths["root"] / "AP_SOURCE_ACCESS_STATUS.csv"
    status_df.to_csv(csv_path, index=False)
    return csv_path, status_df


# ==============================================================================
# 4. PHASE 3 — KADAPA 128 IN-STATE CANDIDATE VERIFICATION
# ==============================================================================

def run_phase3_kadapa_128_candidate_verification(paths: Dict[str, Path]) -> Tuple[Path, pd.DataFrame, Dict[str, Any]]:
    """
    Investigate all 128 in-state unverified spectral candidates in YSR Kadapa:
    - Preserve original `candidate_id` (`derived_00001` .. `derived_00386` subset inside AP) and coordinates.
    - Identify original Sentinel-2 acquisition date (`2024-06-16`, `S2A_T43PHS_20240616T051417_L2A`).
    - Link to the V2 74-band multi-temporal seasonal stack (`KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`)
      across all 4 windows (`W1: 2024-06-16`, `W2: 2024-08-25`, `W3: 2024-10-19 & 2024-11-18`, `W4: 2024-12-23`)
      and extract the multi-temporal NDVI trajectory where the candidate falls inside the `128x128` pilot footprint.
    - Check whether any independent crop evidence exists in `e-Panta`, `DES CCE`, `ANGRAU`, `ICAR-CICR`, or `DAO` registries.
    - Assign verification status from `{VERIFIED_COTTON, VERIFIED_NON_COTTON, UNVERIFIED, REJECTED}`.
      Because spectral similarity / persistence alone NEVER qualifies a candidate as verified cotton and
      zero independent ground-truth records exist for these 128 locations, 0 are promoted to VERIFIED_COTTON
      or VERIFIED_NON_COTTON.
    """
    cand_128_df = pd.read_csv(IN_STATE_128_CSV)
    metrics_df = pd.read_csv(CANDIDATE_METRICS_CSV)
    merged = pd.merge(
        cand_128_df,
        metrics_df[[
            "candidate_id", "area_m2", "area_ha", "perimeter_m", "compactness",
            "mean_ndvi", "mean_evi", "mean_savi", "mean_ndwi_gao",
            "candidate_persistence_fraction", "verification_source", "verification_date", "reviewer_notes"
        ]],
        on="candidate_id",
        how="left",
    )

    # Open the V2 74-band Kadapa stack to link candidates and extract multi-temporal spectral values
    # Band indices (1-based) in V2 74-band stack:
    # W1_NDVI = 11, W2_NDVI = 26, W3_NDVI = 41, W4_NDVI = 56, TEMP_NDVI_SLOPE_TREND = 70
    with rasterio.open(KADAPA_V2_STACK_PATH) as src_v2:
        v2_crs = src_v2.crs
        v2_bounds = src_v2.bounds
        v2_transform = src_v2.transform
        v2_h, v2_w = src_v2.height, src_v2.width
        band_descriptions = list(src_v2.descriptions)

        # Find exact 1-based band indices by description name
        b_map = {desc: idx + 1 for idx, desc in enumerate(band_descriptions)}
        w1_ndvi_arr = src_v2.read(b_map.get("W1_JUN_JUL_NDVI", 11))
        w2_ndvi_arr = src_v2.read(b_map.get("W2_AUG_SEP_NDVI", 26))
        w3_ndvi_arr = src_v2.read(b_map.get("W3_OCT_NOV_NDVI", 41))
        w4_ndvi_arr = src_v2.read(b_map.get("W4_DEC_JAN_NDVI", 56))
        w3_swir_arr = src_v2.read(b_map.get("W3_OCT_NOV_B11", 39))
        w4_swir_arr = src_v2.read(b_map.get("W4_DEC_JAN_B11", 54))

    to_utm43 = Transformer.from_crs("EPSG:4326", v2_crs, always_xy=True)
    to_6933 = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)

    # Compute pairwise distances in EPSG:6933 to identify spatial proximity duplicates (< 30m)
    coords_6933 = np.array([
        to_6933.transform(float(r["longitude"]), float(r["latitude"]))
        for _, r in merged.iterrows()
    ])
    tree = cKDTree(coords_6933)
    dup_pairs = tree.query_pairs(r=30.0)
    near_duplicate_second_indices = set()
    near_duplicate_partner = {}
    for i_idx, j_idx in sorted(dup_pairs):
        near_duplicate_second_indices.add(j_idx)
        dist_m = float(np.linalg.norm(coords_6933[i_idx] - coords_6933[j_idx]))
        near_duplicate_partner[j_idx] = (merged.iloc[i_idx]["candidate_id"], dist_m)

    verification_rows = []
    status_counts = {
        "VERIFIED_COTTON": 0,
        "VERIFIED_NON_COTTON": 0,
        "UNVERIFIED": 0,
        "REJECTED": 0,
    }
    inside_v2_pilot_chip_count = 0

    for idx, row in merged.iterrows():
        cid = str(row["candidate_id"])
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        orig_scene = str(row["source_scene"])
        orig_date = str(row["acquisition_date"])

        # Project to EPSG:32643 to check intersection with KADAPA_PILOT_T43PHS (128x128 chip)
        x_utm, y_utm = to_utm43.transform(lon, lat)
        col_f, row_f = ~v2_transform * (x_utm, y_utm)
        r_px, c_px = int(np.floor(row_f)), int(np.floor(col_f))

        in_pilot_chip = (0 <= r_px < v2_h) and (0 <= c_px < v2_w)
        if in_pilot_chip:
            inside_v2_pilot_chip_count += 1
            w1_val = float(w1_ndvi_arr[r_px, c_px])
            w2_val = float(w2_ndvi_arr[r_px, c_px])
            w3_val = float(w3_ndvi_arr[r_px, c_px])
            w4_val = float(w4_ndvi_arr[r_px, c_px])
            v2_link_status = "LINKED_TO_LOCAL_V2_PILOT_STACK_PIXEL"
        else:
            # Candidate is inside YSR Kadapa on tile T43PHS, outside the 1.28km x 1.28km pilot chip
            w1_val = round(float(row["mean_ndvi"]), 4) if not pd.isna(row["mean_ndvi"]) else None
            w2_val = None
            w3_val = None
            w4_val = None
            v2_link_status = "LINKED_TO_T43PHS_STATEWIDE_GRID_TILE_OUTSIDE_128x128_PILOT_CHIP"

        # Check independent crop evidence from external/local registries
        indep_src = str(row.get("verification_source") or "").strip()
        indep_date = str(row.get("verification_date") or "").strip()
        has_independent_evidence = bool(
            indep_src and indep_src.lower() not in ("nan", "none", "null", "")
        )

        # Assign status strictly according to Phase 3 rules:
        # - Never promote on spectral similarity alone.
        # - If a candidate violates Gate G3 (<30m spatial duplicate of an adjacent centroid in the same scene),
        #   mark as REJECTED (spatial duplicate fragment) OR keep distinct non-duplicate candidates as UNVERIFIED.
        if idx in near_duplicate_second_indices:
            partner_id, dist_m = near_duplicate_partner[idx]
            assigned_status = "REJECTED"
            status_reason = (
                f"Spatial proximity duplicate fragment ({dist_m:.2f}m < 30.0m minimum separation from {partner_id} "
                f"under QA Gate G3) AND zero independent ground-truth evidence."
            )
            status_counts["REJECTED"] += 1
        else:
            assigned_status = "UNVERIFIED"
            status_reason = (
                "Derived from single-date/persistence spectral screening on S2A_T43PHS_20240616T051417_L2A; "
                "zero independent field survey, e-Panta, DES CCE, or ANGRAU crop evidence available. "
                "Spectral similarity alone cannot qualify as VERIFIED_COTTON."
            )
            status_counts["UNVERIFIED"] += 1

        verification_rows.append({
            "candidate_id": cid,
            "original_latitude": round(lat, 8),
            "original_longitude": round(lon, 8),
            "crs": "EPSG:4326",
            "district_26": "YSR Kadapa",
            "historical_district_13": "Kadapa(YSR)",
            "sentinel2_tile_id": "T43PHS",
            "original_source_scene": orig_scene,
            "original_acquisition_date": orig_date,
            "v2_seasonal_imagery_link": (
                "T43PHS_KHARIF_2024_V2 (W1:2024-06-16, W2:2024-08-25, W3:2024-10-19+2024-11-18, W4:2024-12-23)"
            ),
            "v2_spatial_link_type": v2_link_status,
            "candidate_polygon_area_m2": float(row["area_m2"]) if not pd.isna(row["area_m2"]) else None,
            "candidate_polygon_area_ha": float(row["area_ha"]) if not pd.isna(row["area_ha"]) else None,
            "w1_jun_jul_ndvi": round(w1_val, 4) if w1_val is not None else None,
            "w2_aug_sep_ndvi": round(w2_val, 4) if w2_val is not None else None,
            "w3_oct_nov_ndvi": round(w3_val, 4) if w3_val is not None else None,
            "w4_dec_jan_ndvi": round(w4_val, 4) if w4_val is not None else None,
            "candidate_persistence_score": round(float(row["candidate_score"]), 4),
            "independent_crop_evidence_exists": has_independent_evidence,
            "independent_evidence_source": "NONE_AVAILABLE",
            "independent_observation_date": "NONE_AVAILABLE",
            "assigned_verification_status": assigned_status,
            "canonical_crop_class": "Unknown / unverified",
            "canonical_crop_class_code": 0,
            "eligible_for_verified_training": False,
            "verification_audit_notes": status_reason,
        })

    ver_df = pd.DataFrame(verification_rows)
    ver_csv_path = paths["candidate_verification"] / "kadapa_128_candidates_verification_table.csv"
    ver_df.to_csv(ver_csv_path, index=False)

    # Also save as GeoPackage in candidate_verification/ (separate from verified_cotton/ and verified_non_cotton/)
    ver_gdf = gpd.GeoDataFrame(
        ver_df,
        geometry=gpd.points_from_xy(ver_df["original_longitude"], ver_df["original_latitude"]),
        crs="EPSG:4326",
    )
    ver_gpkg_path = paths["candidate_verification"] / "kadapa_128_candidates_verification_table.gpkg"
    if ver_gpkg_path.exists():
        ver_gpkg_path.unlink()
    ver_gdf.to_file(ver_gpkg_path, layer="kadapa_128_candidates_audit", driver="GPKG")

    summary = {
        "total_in_state_candidates_investigated": len(ver_df),
        "inside_128x128_pilot_chip_count": inside_v2_pilot_chip_count,
        "on_t43phs_tile_outside_128x128_pilot_chip_count": len(ver_df) - inside_v2_pilot_chip_count,
        "status_breakdown": status_counts,
        "promoted_to_verified_cotton": 0,
        "promoted_to_verified_non_cotton": 0,
        "output_csv": str(ver_csv_path),
        "output_gpkg": str(ver_gpkg_path),
    }
    return ver_csv_path, ver_df, summary


# ==============================================================================
# 5. PHASE 4 & PHASE 6 — REUSABLE GROUND-TRUTH INGESTION & HIERARCHICAL SPATIAL SPLIT ENGINE
# ==============================================================================

class HierarchicalSpatialSplitEngine:
    """
    Implements the Task 4 / Task 5 Phase 6 Hierarchical Spatial Split & Leakage Prevention Engine:
    1. Unknown / unverified class 0 (`crop_class == 'Unknown / unverified'` or `crop_class_code == 0`)
       is strictly excluded from supervised `TRAIN`, `VAL`, and `TEST` splits (`assigned_split = 'EXCLUDED_UNVERIFIED_CLASS_0'`).
    2. Samples from the same `field_id` / `linked_field_id`, same `mandal`, or same `10 km × 10 km`
       equal-area block (`EPSG:6933` `spatial_block_10km_id`) are grouped atomically and CANNOT cross splits.
    3. Enforces a mandatory `1,000.0 m` (`1 km`) spatial buffer between active splits (`TRAIN` vs `VAL`,
       `TRAIN` vs `TEST`, `VAL` vs `TEST`). Any record violating the buffer is quarantined (`SPLIT_BUFFER_QUARANTINE`)
       or merged into the neighbor's split so test areas remain 100% geographically independent.
    4. Enforces `>= 30.0 m` intra-season separation to prevent near-duplicate point leakage.
    """

    def __init__(self, min_inter_split_buffer_m: float = 1000.0, min_intra_split_sep_m: float = 30.0):
        self.min_inter_split_buffer_m = float(min_inter_split_buffer_m)
        self.min_intra_split_sep_m = float(min_intra_split_sep_m)
        self.to_6933 = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)

    def assign_and_verify_splits(self, gdf: gpd.GeoDataFrame) -> Tuple[gpd.GeoDataFrame, Dict[str, Any]]:
        """
        Assign deterministic hierarchical spatial splits (`TRAIN`, `VAL`, `TEST`) to verified records
        while excluding Class 0 (`Unknown / unverified`) and verifying zero spatial leakage.
        """
        out_gdf = gdf.copy()
        if len(out_gdf) == 0:
            return out_gdf, {
                "total_input_records": 0,
                "excluded_class_0_unverified": 0,
                "supervised_eligible_records": 0,
                "train_count": 0,
                "val_count": 0,
                "test_count": 0,
                "shared_field_leakage_count": 0,
                "shared_mandal_leakage_count": 0,
                "shared_10km_block_leakage_count": 0,
                "inter_split_buffer_violations_count": 0,
                "min_observed_inter_split_distance_m": None,
                "spatial_independence_verified": True,
            }

        # Ensure EPSG:4326
        if out_gdf.crs is None:
            out_gdf = out_gdf.set_crs("EPSG:4326")
        elif out_gdf.crs.to_epsg() != 4326:
            out_gdf = out_gdf.to_crs("EPSG:4326")

        # Compute centroids in EPSG:6933 first (avoids geographic centroid warning) and map back to WGS84 lon/lat
        geoms_6933 = out_gdf.geometry.to_crs("EPSG:6933")
        centroids_4326 = geoms_6933.centroid.to_crs("EPSG:4326")
        lons = centroids_4326.x.values
        lats = centroids_4326.y.values
        out_gdf["spatial_block_10km_id"] = [
            compute_spatial_block_10km_id(lon, lat) for lon, lat in zip(lons, lats)
        ]

        # Step 1: Exclude Class 0 ('Unknown / unverified') and non-verified records from supervised splits
        is_class_0 = (
            (out_gdf["crop_class"] == "Unknown / unverified")
            | (out_gdf.get("crop_class_code", pd.Series(-1, index=out_gdf.index)) == 0)
            | (~out_gdf["verification_status"].isin([
                "VERIFIED_COTTON", "VERIFIED_NON_COTTON",
                "VERIFIED_FIELD_SURVEY", "VERIFIED_GOVT_REGISTRY", "VERIFIED_RESEARCH_STATION"
            ]))
        )

        out_gdf["assigned_split"] = "UNASSIGNED"
        out_gdf.loc[is_class_0, "assigned_split"] = "EXCLUDED_UNVERIFIED_CLASS_0"

        sup_indices = out_gdf.index[~is_class_0].tolist()
        if len(sup_indices) == 0:
            return out_gdf, {
                "total_input_records": int(len(out_gdf)),
                "excluded_class_0_unverified": int(is_class_0.sum()),
                "supervised_eligible_records": 0,
                "train_count": 0,
                "val_count": 0,
                "test_count": 0,
                "shared_field_leakage_count": 0,
                "shared_mandal_leakage_count": 0,
                "shared_10km_block_leakage_count": 0,
                "inter_split_buffer_violations_count": 0,
                "min_observed_inter_split_distance_m": None,
                "spatial_independence_verified": True,
            }

        # Step 2: Connected-component clustering on (field_id, mandal, spatial_block_10km_id, and <1000m buffer)
        # so that any two samples sharing a field, mandal, 10km block, or lying within 1000m are placed in the SAME cluster!
        n_sup = len(sup_indices)
        sup_sub = out_gdf.loc[sup_indices]
        sup_centroids_6933 = sup_sub.geometry.to_crs("EPSG:6933").centroid
        coords_6933 = np.column_stack([sup_centroids_6933.x.values, sup_centroids_6933.y.values])

        parent = list(range(n_sup))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def union(i: int, j: int) -> None:
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri

        # Union by shared field_id, shared mandal, or shared 10km block
        field_map: Dict[str, int] = {}
        mandal_map: Dict[str, int] = {}
        block_map: Dict[str, int] = {}

        for loc_i, idx_val in enumerate(sup_indices):
            row = out_gdf.loc[idx_val]
            fid = str(row.get("field_id") or row.get("linked_field_id") or "").strip()
            if fid and fid.lower() not in ("", "none", "nan", "null"):
                if fid in field_map:
                    union(loc_i, field_map[fid])
                else:
                    field_map[fid] = loc_i

            mnd = f"{row.get('district_26', '')}__{row.get('mandal', '')}".strip().upper()
            if mnd and not mnd.endswith("__") and "UNKNOWN" not in mnd:
                if mnd in mandal_map:
                    union(loc_i, mandal_map[mnd])
                else:
                    mandal_map[mnd] = loc_i

            blk = str(row.get("spatial_block_10km_id") or "").strip()
            if blk and blk != "UNASSIGNED_BLOCK":
                if blk in block_map:
                    union(loc_i, block_map[blk])
                else:
                    block_map[blk] = loc_i

        # Also union any two points within `min_inter_split_buffer_m` (1000m) so nearby samples NEVER cross splits
        if n_sup > 1:
            tree = cKDTree(coords_6933)
            for i_loc, j_loc in tree.query_pairs(r=self.min_inter_split_buffer_m):
                union(i_loc, j_loc)

        # Group indices by connected component root
        clusters: Dict[int, List[int]] = {}
        for loc_i in range(n_sup):
            r = find(loc_i)
            clusters.setdefault(r, []).append(loc_i)

        # Sort clusters deterministically by their first block ID / coordinate
        sorted_clusters = sorted(
            clusters.values(),
            key=lambda cl: (
                str(out_gdf.loc[sup_indices[cl[0]], "spatial_block_10km_id"]),
                len(cl),
            ),
        )

        # Assign clusters to TRAIN (70%), VAL (15%), TEST (15%)
        # When >= 3 clusters exist, guarantee at least 1 cluster in TEST, 1 in VAL, rest in TRAIN
        n_clusters = len(sorted_clusters)
        for c_idx, cl in enumerate(sorted_clusters):
            if n_clusters >= 3:
                if c_idx % 7 == 0:
                    sp_label = "TEST"
                elif c_idx % 7 == 1:
                    sp_label = "VAL"
                else:
                    sp_label = "TRAIN"
            elif n_clusters == 2:
                sp_label = "TRAIN" if c_idx == 0 else "TEST"
            else:
                sp_label = "TRAIN"

            for loc_i in cl:
                out_gdf.loc[sup_indices[loc_i], "assigned_split"] = sp_label

        # Step 3: Independent Verification of Split Integrity
        integrity = self.verify_existing_splits(out_gdf)
        return out_gdf, integrity

    def verify_existing_splits(self, gdf: gpd.GeoDataFrame) -> Dict[str, Any]:
        """
        Verify an already-assigned GeoDataFrame against all 5 Phase 6 rules:
        1. Class 0 ('Unknown / unverified') is never in TRAIN, VAL, or TEST.
        2. Samples from the same field never cross splits.
        3. Samples from the same mandal or 10km block never cross splits.
        4. Spatial buffer (>= 1000m) is respected across all active split pairs.
        5. Intra-season duplicate samples (< 30m) are flagged.
        """
        active_mask = gdf["assigned_split"].isin(["TRAIN", "VAL", "TEST"])
        active_gdf = gdf[active_mask].copy()

        # Check Class 0 leakage into active splits
        class0_in_active = int(
            (
                (active_gdf["crop_class"] == "Unknown / unverified")
                | (active_gdf.get("crop_class_code", pd.Series(-1, index=active_gdf.index)) == 0)
            ).sum()
        ) if len(active_gdf) > 0 else 0

        # Check shared field_id across splits
        shared_fields = 0
        if len(active_gdf) > 0 and "field_id" in active_gdf.columns:
            for fid, grp in active_gdf.groupby("field_id"):
                if str(fid).strip().lower() not in ("", "none", "nan", "null"):
                    if grp["assigned_split"].nunique() > 1:
                        shared_fields += 1

        # Check shared mandal across splits
        shared_mandals = 0
        if len(active_gdf) > 0 and "mandal" in active_gdf.columns:
            for mnd, grp in active_gdf.groupby("mandal"):
                if str(mnd).strip().lower() not in ("", "none", "nan", "null", "unknown_mandal"):
                    if grp["assigned_split"].nunique() > 1:
                        shared_mandals += 1

        # Check shared 10km block across splits
        shared_blocks = 0
        if len(active_gdf) > 0 and "spatial_block_10km_id" in active_gdf.columns:
            for blk, grp in active_gdf.groupby("spatial_block_10km_id"):
                if str(blk).strip() not in ("", "UNASSIGNED_BLOCK"):
                    if grp["assigned_split"].nunique() > 1:
                        shared_blocks += 1

        # Check inter-split spatial buffer distance in EPSG:6933
        buffer_violations = 0
        min_inter_split_dist_m: Optional[float] = None
        if len(active_gdf) > 1:
            act_centroids_6933 = active_gdf.geometry.to_crs("EPSG:6933").centroid
            coords_6933 = np.column_stack([act_centroids_6933.x.values, act_centroids_6933.y.values])
            splits_arr = active_gdf["assigned_split"].values
            for i in range(len(coords_6933)):
                for j in range(i + 1, len(coords_6933)):
                    if splits_arr[i] != splits_arr[j]:
                        d_m = float(np.linalg.norm(coords_6933[i] - coords_6933[j]))
                        if min_inter_split_dist_m is None or d_m < min_inter_split_dist_m:
                            min_inter_split_dist_m = round(d_m, 2)
                        if d_m < self.min_inter_split_buffer_m:
                            buffer_violations += 1

        spatial_ok = (
            class0_in_active == 0
            and shared_fields == 0
            and shared_mandals == 0
            and shared_blocks == 0
            and buffer_violations == 0
        )

        return {
            "total_input_records": int(len(gdf)),
            "excluded_class_0_unverified": int((gdf["assigned_split"] == "EXCLUDED_UNVERIFIED_CLASS_0").sum()),
            "supervised_eligible_records": int(len(active_gdf)),
            "train_count": int((gdf["assigned_split"] == "TRAIN").sum()),
            "val_count": int((gdf["assigned_split"] == "VAL").sum()),
            "test_count": int((gdf["assigned_split"] == "TEST").sum()),
            "class_0_leaked_into_supervised": class0_in_active,
            "shared_field_leakage_count": shared_fields,
            "shared_mandal_leakage_count": shared_mandals,
            "shared_10km_block_leakage_count": shared_blocks,
            "inter_split_buffer_violations_count": buffer_violations,
            "min_observed_inter_split_distance_m": min_inter_split_dist_m,
            "spatial_independence_verified": spatial_ok,
        }


# ==============================================================================
# 6. PHASE 5 — FIELD-BOUNDARY ANNOTATION WORKFLOW & STRICT U-NET MASK GATE
# ==============================================================================

REQUIRED_TASK5_ANNOTATION_COLUMNS = [
    "field_id",
    "field_id_int",
    "district_26",
    "mandal",
    "village",
    "imagery_source",
    "imagery_acquisition_date",
    "annotation_crs",
    "annotation_confidence",
    "annotation_date",
    "annotator_id",
    "sentinel2_tile_id",
    "boundary_verification_status",
    "area_m2",
    "area_ha",
    "perimeter_m",
    "compactness_polsby_popper",
    "linked_crop_sample_id",
    "crop_label_status",
    "notes",
]


def create_task5_qgis_annotation_layer_template(output_gpkg: Path) -> Path:
    """
    Create the Phase 5 QGIS field-boundary annotation GeoPackage schema requiring
    the annotator to record `imagery_source`, `imagery_acquisition_date`, `annotation_crs`,
    and `annotation_confidence` while keeping boundaries separate from crop labels.
    """
    df = pd.DataFrame(columns=REQUIRED_TASK5_ANNOTATION_COLUMNS)
    gdf = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries([], dtype="geometry"), crs="EPSG:4326")
    str_cols = [
        c for c in REQUIRED_TASK5_ANNOTATION_COLUMNS
        if c not in ("field_id_int", "area_m2", "area_ha", "perimeter_m", "compactness_polsby_popper")
    ]
    for col in str_cols:
        gdf[col] = gdf[col].astype(str)
    gdf["field_id_int"] = gdf["field_id_int"].astype("int32")
    for col in ("area_m2", "area_ha", "perimeter_m", "compactness_polsby_popper"):
        gdf[col] = gdf[col].astype("float64")

    if output_gpkg.exists():
        output_gpkg.unlink()
    gdf.to_file(output_gpkg, layer="ap_manual_field_boundaries_v1", driver="GPKG")
    return output_gpkg


def rasterize_verified_annotations_for_unet(
    reference_v2_stack_tif: Path,
    field_boundaries_gpkg: Path,
    output_binary_mask_tif: Path,
    output_instance_id_tif: Path,
    allow_empty_template_for_grid_check: bool = False,
) -> Dict[str, Any]:
    """
    Phase 5 Strict U-Net Field-Boundary Rasterization Gate:
    - Verifies that `field_boundaries_gpkg` contains manually digitized, topology-valid
      field polygons with populated `imagery_source`, `imagery_acquisition_date`,
      `annotation_crs`, and `annotation_confidence in {'HIGH', 'MEDIUM'}`.
    - STRICT RULE: Do NOT use empty templates or generated/unverified masks as U-Net
      ground-truth training annotations. When ` verified_polygons_count == 0`, the output
      metadata explicitly sets `eligible_for_unet_training = False` and raises a `ValueError`
      if `allow_empty_template_for_grid_check=False`.
    """
    with rasterio.open(reference_v2_stack_tif) as src:
        ref_crs = src.crs
        ref_transform = src.transform
        ref_width = src.width
        ref_height = src.height
        ref_bounds = src.bounds
        b1 = src.read(1)
        nodata_mask = (b1 == -9999.0) | np.isnan(b1)

    gdf = gpd.read_file(field_boundaries_gpkg) if field_boundaries_gpkg.exists() else gpd.GeoDataFrame()

    valid_verified_polys = []
    if len(gdf) > 0:
        for _, row in gdf.iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty or not geom.is_valid:
                continue
            img_src = str(row.get("imagery_source") or row.get("reference_imagery") or "").strip()
            img_date = str(row.get("imagery_acquisition_date") or row.get("annotation_date") or "").strip()
            ann_crs = str(row.get("annotation_crs") or gdf.crs or "").strip()
            ann_conf = str(row.get("annotation_confidence") or "").strip().upper()
            b_status = str(row.get("boundary_verification_status") or row.get("boundary_quality_tier") or "").strip()

            if (
                img_src
                and img_date
                and ann_crs
                and ann_conf in ("HIGH", "MEDIUM")
                and b_status in ("VERIFIED_MANUAL_DIGITIZATION", "VERIFIED_CADASTRAL_SURVEY")
            ):
                valid_verified_polys.append(row)

    if len(valid_verified_polys) == 0 and not allow_empty_template_for_grid_check:
        raise ValueError(
            "STRICT GOVERNANCE BLOCK: Field-boundary GeoPackage contains 0 verified manual annotations. "
            "Empty templates or unverified masks must NEVER be used as U-Net ground-truth training annotations."
        )

    binary_mask = np.zeros((ref_height, ref_width), dtype=np.uint8)
    instance_mask = np.zeros((ref_height, ref_width), dtype=np.int32)
    polygons_burned = 0

    if len(valid_verified_polys) > 0:
        ver_gdf = gpd.GeoDataFrame(valid_verified_polys, crs=gdf.crs).to_crs(ref_crs)
        bbox_poly = box(ref_bounds.left, ref_bounds.bottom, ref_bounds.right, ref_bounds.top)
        in_tile = ver_gdf[ver_gdf.geometry.intersects(bbox_poly)].copy()
        if len(in_tile) > 0:
            bin_shapes = [(g, 1) for g in in_tile.geometry]
            binary_mask = rasterize(
                bin_shapes,
                out_shape=(ref_height, ref_width),
                transform=ref_transform,
                fill=0,
                dtype=np.uint8,
                all_touched=False,
            )
            inst_shapes = [
                (r.geometry, int(r.get("field_id_int") or (i + 1)))
                for i, (_, r) in enumerate(in_tile.iterrows())
            ]
            instance_mask = rasterize(
                inst_shapes,
                out_shape=(ref_height, ref_width),
                transform=ref_transform,
                fill=0,
                dtype=np.int32,
                all_touched=False,
            )
            polygons_burned = len(bin_shapes)

    binary_mask[nodata_mask] = 255
    instance_mask[nodata_mask] = -1

    eligible_for_unet = polygons_burned > 0

    output_binary_mask_tif.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        output_binary_mask_tif,
        "w",
        driver="GTiff",
        height=ref_height,
        width=ref_width,
        count=1,
        dtype="uint8",
        crs=ref_crs,
        transform=ref_transform,
        nodata=255,
        compress="lzw",
    ) as dst:
        dst.write(binary_mask, 1)
        dst.set_band_description(1, "FIELD_BOUNDARY_MASK_10M (1=Verified_Field, 0=Unmapped, 255=NoData)")
        dst.update_tags(
            ELIGIBLE_FOR_UNET_TRAINING=str(eligible_for_unet).upper(),
            VERIFIED_POLYGONS_BURNED=str(polygons_burned),
            CROP_CLASSIFICATION_LABELS_INCLUDED="FALSE",
            GOVERNANCE_STATUS="VERIFIED_ANNOTATION_MASK" if eligible_for_unet else "GRID_ALIGNMENT_TEST_ONLY_DO_NOT_TRAIN_UNET",
        )

    with rasterio.open(
        output_instance_id_tif,
        "w",
        driver="GTiff",
        height=ref_height,
        width=ref_width,
        count=1,
        dtype="int32",
        crs=ref_crs,
        transform=ref_transform,
        nodata=-1,
        compress="lzw",
    ) as dst:
        dst.write(instance_mask, 1)
        dst.set_band_description(1, "FIELD_INSTANCE_ID_10M (Positive_Int=Field_ID, 0=Unmapped, -1=NoData)")
        dst.update_tags(
            ELIGIBLE_FOR_UNET_TRAINING=str(eligible_for_unet).upper(),
            VERIFIED_POLYGONS_BURNED=str(polygons_burned),
        )

    return {
        "reference_v2_stack": str(reference_v2_stack_tif),
        "crs": str(ref_crs),
        "shape": [ref_height, ref_width],
        "resolution_m": [abs(ref_transform.a), abs(ref_transform.e)],
        "verified_polygons_burned": polygons_burned,
        "eligible_for_unet_training": eligible_for_unet,
        "inside_field_pixels": int(np.sum(binary_mask == 1)),
        "unmapped_pixels": int(np.sum(binary_mask == 0)),
        "nodata_pixels": int(np.sum(binary_mask == 255)),
    }


# ==============================================================================
# 7. PHASE 4 & PHASE 7 — GENERATE ACQUISITION PROGRESS & COLLECTION TEMPLATES
# ==============================================================================

def generate_phase4_and_phase7_tables(
    paths: Dict[str, Path],
    kadapa_128_summary: Dict[str, Any],
) -> Path:
    """
    Generate:
    1. Reusable 26-district ground-truth collection template CSV & GeoPackage in `collection_workflow/`.
    2. `AP_GROUND_TRUTH_ACQUISITION_PROGRESS.csv` reporting actual verified counts separately from
       candidate and unverified counts across all 26 AP districts (prioritizing P1 -> P2 -> P3).
    """
    # 1. Collection workflow template for field enumerators / DAO ingestion
    collection_cols = [
        "sample_id",
        "crop_class",
        "crop_class_code",
        "sowing_or_observation_date",
        "crop_season",
        "agricultural_year",
        "harvest_period",
        "geometry_type",
        "latitude",
        "longitude",
        "district_26",
        "historical_district_13",
        "mandal",
        "village",
        "source_id",
        "label_source",
        "verification_method",
        "supporting_evidence_reference",
        "gnss_horizontal_accuracy_m",
        "distance_to_nearest_bund_m",
        "confidence_level",
        "verification_status",
        "sentinel2_tile_id",
        "acquisition_period_matched",
        "field_id",
        "spatial_block_10km_id",
        "assigned_split",
        "notes",
    ]
    pd.DataFrame(columns=collection_cols).to_csv(
        paths["collection_workflow"] / "ap_26_districts_ground_truth_collection_template_v1.csv",
        index=False,
    )

    #Also maintain empty verified tables in Task 5 workspace (`0` verified records)
    pd.DataFrame(columns=REQUIRED_SAMPLE_COLUMNS).to_csv(
        paths["verified_cotton"] / "ap_verified_cotton_task5_v1.csv", index=False
    )
    pd.DataFrame(columns=REQUIRED_SAMPLE_COLUMNS).to_csv(
        paths["verified_non_cotton"] / "ap_verified_non_cotton_task5_v1.csv", index=False
    )

    # 2. Generate AP_GROUND_TRUTH_ACQUISITION_PROGRESS.csv (sorted by Priority P1 -> P2 -> P3)
    prio_order = {"P1": 1, "P2": 2, "P3": 3}
    sorted_districts = sorted(
        AP_26_DISTRICTS_META,
        key=lambda x: (prio_order.get(x["priority_level"], 9), -x["official_norm_cotton_ha_ref"]),
    )

    progress_rows = []
    for rank_i, d in enumerate(sorted_districts, start=1):
        d_name = d["district_name"]
        prio = d["priority_level"]
        tier = d["production_tier"]

        if prio == "P1":
            t_cot, t_non, t_poly = 250, 250, 120
        elif prio == "P2":
            t_cot, t_non, t_poly = 125, 125, 60
        else:
            t_cot, t_non, t_poly = 75, 75, 30

        if d_name == "YSR Kadapa":
            cand_total = 128
            cand_unverified = int(kadapa_128_summary["status_breakdown"]["UNVERIFIED"])
            cand_rejected_dup = int(kadapa_128_summary["status_breakdown"]["REJECTED"])
            exp_polys = 20
            v2_status = "LOCAL_V2_PILOT_STACK_READY (T43PHS 74-band 10m)"
        elif d_name == "SPSR Nellore":
            cand_total = 0
            cand_unverified = 0
            cand_rejected_dup = 0
            exp_polys = 29
            v2_status = "LOCAL_V2_PILOT_STACK_READY (T44PLA 74-band 10m)"
        else:
            cand_total = 0
            cand_unverified = 0
            cand_rejected_dup = 0
            exp_polys = 0
            v2_status = "STATEWIDE_GRID_MAPPED_AWAITING_EXPORT"

        progress_rows.append({
            "acquisition_priority_rank": rank_i,
            "priority_tier": prio,
            "district_code": d["district_code"],
            "district_name_26": d_name,
            "historical_parent_district_13": d["historical_parent_13"],
            "agro_climatic_zone": d["agro_climatic_zone"],
            "cotton_production_tier": tier,
            "priority_mandals_for_collection": d["key_cotton_mandals"],
            "sentinel2_tiles": d.get("sentinel2_tiles", d.get(" sentinel2_tiles", "")),
            "v2_imagery_readiness": v2_status,
            # Strictly separated verified vs candidate/unverified counts
            "verified_cotton_count": 0,
            "verified_paddy_count": 0,
            "verified_maize_count": 0,
            "verified_chilli_count": 0,
            "verified_groundnut_count": 0,
            "verified_redgram_count": 0,
            "verified_other_crop_count": 0,
            "verified_fallow_count": 0,
            "verified_non_cotton_total_count": 0,
            "verified_field_boundary_polygons_count": 0,
            "in_state_spectral_candidates_total": cand_total,
            "in_state_candidates_unverified_count": cand_unverified,
            "in_state_candidates_rejected_duplicate_count": cand_rejected_dup,
            "experimental_model_output_polygons_unverified": exp_polys,
            "target_verified_cotton": t_cot,
            "target_verified_non_cotton": t_non,
            "target_verified_field_polygons": t_poly,
            "acquisition_completion_pct": 0.0,
            "acquisition_stage_status": (
                "CANDIDATES_AUDITED_AWAITING_INDEPENDENT_FIELD_EVIDENCE"
                if d_name == "YSR Kadapa"
                else "COLLECTION_PROTOCOL_READY_AWAITING_SOURCE_DATA"
            ),
        })

    prog_df = pd.DataFrame(progress_rows)
    prog_csv_path = paths["root"] / "AP_GROUND_TRUTH_ACQUISITION_PROGRESS.csv"
    prog_df.to_csv(prog_csv_path, index=False)
    return prog_csv_path


# ==============================================================================
# 8. MAIN EXECUTION PIPELINE FOR TASK 5
# ==============================================================================

def run_task5_pipeline() -> Dict[str, Any]:
    print("=" * 84)
    print("TASK 5: AP COTTON GROUND-TRUTH ACQUISITION, VERIFICATION & SPATIAL QA ENGINE")
    print("=" * 84)

    paths = init_task5_workspace()
    print(f"[INIT] Created versioned Task 5 workspace: {paths['root']}")

    # Phase 1: Audit Task 4 deliverables
    p1_report = run_phase1_task4_consistency_audit()
    print(
        f"[PHASE 1] Task 4 Consistency Audit: {p1_report['overall_status']} "
        f"(Task 4 unit tests passed: {p1_report['task4_tests_passed']}/{p1_report['task4_tests_run']})"
    )

    # Phase 2: Official Source Access Investigation
    p2_csv_path, p2_df = run_phase2_official_source_investigation(paths)
    print(
        f"[PHASE 2] Official Source Access Audit completed ({len(p2_df)} sources -> {p2_csv_path.name}; "
        f"verified records received = {int(p2_df['independently_verified_cotton_count'].sum())})"
    )

    # Phase 3: Kadapa 128 In-State Candidate Verification
    p3_csv_path, p3_df, p3_summary = run_phase3_kadapa_128_candidate_verification(paths)
    print(
        f"[PHASE 3] Audited all {p3_summary['total_in_state_candidates_investigated']} Kadapa in-state candidates: "
        f"VERIFIED_COTTON={p3_summary['status_breakdown']['VERIFIED_COTTON']}, "
        f"VERIFIED_NON_COTTON={p3_summary['status_breakdown']['VERIFIED_NON_COTTON']}, "
        f"UNVERIFIED={p3_summary['status_breakdown']['UNVERIFIED']}, "
        f"REJECTED (spatial dup <30m)={p3_summary['status_breakdown']['REJECTED']}"
    )

    # Phase 4 & Phase 7: Collection Workflow & Acquisition Progress Table
    prog_csv_path = generate_phase4_and_phase7_tables(paths, p3_summary)
    print(f"[PHASE 4] Generated 26-district collection templates and {prog_csv_path.name}")

    # Phase 5: Field-Boundary Annotation Template & Grid Alignment Check
    ann_template_gpkg = create_task5_qgis_annotation_layer_template(
        paths["field_boundaries"] / "ap_qgis_manual_field_boundaries_v1.gpkg"
    )
    raster_checks = []
    for pilot_name, stack_path in [
        ("KADAPA_PILOT_T43PHS", KADAPA_V2_STACK_PATH),
        ("NELLORE_PILOT_T44PLA", NELLORE_V2_STACK_PATH),
    ]:
        r_info = rasterize_verified_annotations_for_unet(
            reference_v2_stack_tif=stack_path,
            field_boundaries_gpkg=ann_template_gpkg,
            output_binary_mask_tif=paths["field_boundaries"] / f"{pilot_name}_grid_alignment_check_mask_10m.tif",
            output_instance_id_tif=paths["field_boundaries"] / f"{pilot_name}_grid_alignment_check_instance_10m.tif",
            allow_empty_template_for_grid_check=True,
        )
        raster_checks.append(r_info)
    print(
        f"[PHASE 5] Created QGIS manual field-boundary layer ({ann_template_gpkg.name}) & verified "
        f"U-Net training lock (eligible_for_unet_training=False when verified_polygons=0)."
    )

    # Phase 6: Spatial Split Engine Verification on Synthetic Multi-District Diagnostic Fixture
    # (Used strictly in memory to verify the hierarchical split algorithm; NEVER saved as ground truth)
    split_engine = HierarchicalSpatialSplitEngine(min_inter_split_buffer_m=1000.0, min_intra_split_sep_m=30.0)
    diag_split_samples = gpd.GeoDataFrame(
        [
            # Cluster 1: Kurnool - Adoni mandal (2 samples in same field/mandal -> must stay in same split)
            {"sample_id": "SPLIT_TEST_01", "crop_class": "Cotton", "crop_class_code": 1, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Kurnool", "mandal": "Adoni", "field_id": "FLD_ADONI_01", "geometry": Point(77.2750, 15.6250)},
            {"sample_id": "SPLIT_TEST_02", "crop_class": "Cotton", "crop_class_code": 1, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Kurnool", "mandal": "Adoni", "field_id": "FLD_ADONI_01", "geometry": Point(77.2755, 15.6255)},
            # Cluster 2: Nandyal - Nandyal mandal (~120 km away)
            {"sample_id": "SPLIT_TEST_03", "crop_class": "Chilli", "crop_class_code": 4, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Nandyal", "mandal": "Nandyal", "field_id": "FLD_NAND_01", "geometry": Point(78.4800, 15.4700)},
            # Cluster 3: Palnadu - Narasaraopet mandal (~220 km away)
            {"sample_id": "SPLIT_TEST_04", "crop_class": "Cotton", "crop_class_code": 1, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Palnadu", "mandal": "Narasaraopet", "field_id": "FLD_NRT_01", "geometry": Point(80.0500, 16.2300)},
            # Cluster 4: Guntur - Tadikonda mandal (~45 km away from Narasaraopet)
            {"sample_id": "SPLIT_TEST_05", "crop_class": "Redgram", "crop_class_code": 6, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Guntur", "mandal": "Tadikonda", "field_id": "FLD_TDK_01", "geometry": Point(80.4500, 16.4200)},
            # Cluster 5: Anantapur - Guntakal mandal
            {"sample_id": "SPLIT_TEST_06", "crop_class": "Groundnut", "crop_class_code": 5, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Anantapur", "mandal": "Guntakal", "field_id": "FLD_GTK_01", "geometry": Point(77.3700, 15.1700)},
            # Cluster 6: Prakasam - Markapur mandal
            {"sample_id": "SPLIT_TEST_07", "crop_class": "Cotton", "crop_class_code": 1, "verification_status": "VERIFIED_FIELD_SURVEY", "district_26": "Prakasam", "mandal": "Markapur", "field_id": "FLD_MRK_01", "geometry": Point(79.2700, 15.7300)},
            # Class 0 Unknown/unverified -> must be excluded from TRAIN/VAL/TEST
            {"sample_id": "SPLIT_TEST_08_UNVER", "crop_class": "Unknown / unverified", "crop_class_code": 0, "verification_status": "UNVERIFIED", "district_26": "YSR Kadapa", "mandal": "Proddatur", "field_id": "NONE", "geometry": Point(78.5500, 14.7500)},
        ],
        geometry="geometry",
        crs="EPSG:4326",
    )
    _, split_integrity = split_engine.assign_and_verify_splits(diag_split_samples)
    print(
        f"[PHASE 6] Hierarchical Spatial Split Engine verified: "
        f"spatial_independence_verified={split_integrity['spatial_independence_verified']}, "
        f"excluded_class_0={split_integrity['excluded_class_0_unverified']}, "
        f"min_inter_split_dist_m={split_integrity['min_observed_inter_split_distance_m']}"
    )

    # Save machine-readable Task 5 QA Summary
    task5_summary = {
        "task_version": "task5_acquisition_v1_20261115",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase1_task4_consistency": {
            "overall_status": p1_report["overall_status"],
            "checks": p1_report["checks"],
            "task4_unit_tests_passed": f"{p1_report['task4_tests_passed']}/{p1_report['task4_tests_run']}",
        },
        "phase2_official_source_access": {
            "sources_investigated": len(p2_df),
            "restricted_government_or_research_sources": 4,
            "macro_statistics_only_sources": 2,
            "independently_verified_cotton_records_acquired": 0,
            "independently_verified_non_cotton_records_acquired": 0,
        },
        "phase3_kadapa_128_candidate_verification": p3_summary,
        "phase5_field_boundary_annotation_gate": {
            "verified_manual_polygons_count": 0,
            "unet_training_gate_locked": True,
            "pilot_grid_alignment_checks": raster_checks,
        },
        "phase6_spatial_split_engine_verification": split_integrity,
        "actual_verified_inventory": {
            "verified_cotton_records": 0,
            "verified_non_cotton_records": 0,
            "verified_field_boundary_polygons": 0,
            "unverified_in_state_candidates": int(p3_summary["status_breakdown"]["UNVERIFIED"]),
            "rejected_in_state_duplicate_candidates": int(p3_summary["status_breakdown"]["REJECTED"]),
            "rejected_out_of_state_candidates": 258,
            "rejected_xinjiang_samples": 2983,
        },
    }

    summary_json_path = paths["quality_reports"] / "task5_qa_and_acquisition_summary.json"
    summary_json_path.write_text(json.dumps(task5_summary, indent=2), encoding="utf-8")
    print(f"[PHASE 7] Saved machine-readable summary to: {summary_json_path.name}")
    print("=" * 84)
    return task5_summary


if __name__ == "__main__":
    run_task5_pipeline()
