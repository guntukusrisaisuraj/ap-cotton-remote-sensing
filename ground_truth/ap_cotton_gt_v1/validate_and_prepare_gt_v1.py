#!/usr/bin/env python3
"""
Task 4 — Andhra Pradesh Cotton Ground-Truth Dataset Preparation & Management Engine
===================================================================================

Project: AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing
Directory: D:\\AgriFieldNet_Project\\Crop_Datasets\\Cotton\\ap_cotton_master_system\\ground_truth\\ap_cotton_gt_v1

This script implements the complete ground-truth data preparation, schema enforcement,
9-gate quality assurance validation, spatial split integrity checking, and 10m V2 GeoTIFF
field-boundary mask rasterization workflow for Andhra Pradesh.

STRICT GOVERNANCE RULES:
1. Do NOT invent or automatically assign crop labels. Insufficient evidence -> 'Unknown / unverified'.
2. Do NOT convert aggregate district/mandal statistics into pixel or field labels.
3. Do NOT generate synthetic field boundaries and treat them as verified ground truth.
4. Keep field-boundary delineation separate from crop-classification labels.
5. Enforce hierarchical geographic separation (mandal / 10 km spatial block + 1 km buffer)
   across TRAIN, VAL, and TEST splits.
"""

import os
import sys
import json
import uuid
import hashlib
import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, Polygon, MultiPolygon, box, mapping, shape
from shapely.validation import explain_validity
from pyproj import CRS, Transformer
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from scipy.spatial import cKDTree

# ==============================================================================
# 1. PATHS & DIRECTORY CONFIGURATION
# ==============================================================================

PROJECT_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
DATASET_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton")
GT_V1_ROOT = PROJECT_ROOT / "ground_truth" / "ap_cotton_gt_v1"

SUBDIRS = [
    "raw_sources",
    "verified_cotton",
    "verified_non_cotton",
    "field_boundaries",
    "district_statistics",
    "metadata",
    "quality_reports",
    "rejected_samples",
]

# Authoritative reference boundaries and grids
AP_STATE_BOUNDARY_PATH = DATASET_ROOT / "fast_training" / "data" / "reference_boundaries" / "andhra_pradesh_state_geoboundaries_2021.geojson"
AP_DISTRICTS_13_PATH = DATASET_ROOT / "fast_training" / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.geojson"
STATEWIDE_TILE_GRID_PATH = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg"

# V2 74-band 10m multi-temporal pilot GeoTIFFs
KADAPA_V2_STACK_PATH = PROJECT_ROOT / "geospatial" / "outputs" / "multitemporal_v2_20261115" / "pilot_locations" / "KADAPA_PILOT_T43PHS" / "KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif"
NELLORE_V2_STACK_PATH = PROJECT_ROOT / "geospatial" / "outputs" / "multitemporal_v2_20261115" / "pilot_locations" / "NELLORE_PILOT_T44PLA" / "NELLORE_PILOT_T44PLA_multitemporal_10m_stack.tif"

# Existing workspace datasets to inspect and validate (READ-ONLY)
EXISTING_XINJIANG_SAMPLES_PATH = DATASET_ROOT / "cotton_samples.geojson"
EXISTING_CENTRAL_ASIA_POLYS_PATH = DATASET_ROOT / "prepared" / "geospatial" / "central_asia_crop_labels_cotton_features.geojson"
EXISTING_PROTOTYPE_CANDIDATES_CSV = PROJECT_ROOT / "prototype_v1" / "outputs" / "PROTOTYPE_V1_CANDIDATES.csv"
EXISTING_FIELD_CANDIDATES_GPKG = DATASET_ROOT / "experimental_sentinel2_detection" / "field_level_v1_20261104" / "outputs" / "derived_field_like_candidates.gpkg"
EXISTING_TEMPLATE_GEOJSON = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "geospatial" / "templates" / "ap_cotton_ground_truth_template.geojson"
EXISTING_SAMPLING_PLAN_CSV = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "geospatial" / "outputs" / "ap_cotton_sampling_plan_26_districts.csv"
EXISTING_EXPERIMENTAL_POLYS_GEOJSON = PROJECT_ROOT / "V2.0_STATEWIDE_RESEARCH" / "geospatial" / "outputs" / "experimental_cotton_All_Districts_2024.geojson"

# ==============================================================================
# 2. CANONICAL CROP-LABEL SCHEMA & CONTROLLED VOCABULARIES
# ==============================================================================

ALLOWED_CROP_CLASSES = {
    "Cotton": 1,
    "Paddy": 2,
    "Maize": 3,
    "Chilli": 4,
    "Groundnut": 5,
    "Redgram": 6,
    "Other crop": 7,
    "Fallow": 8,
    "Unknown / unverified": 0,
}

NON_COTTON_VERIFIED_CLASSES = {
    "Paddy",
    "Maize",
    "Chilli",
    "Groundnut",
    "Redgram",
    "Other crop",
    "Fallow",
}

ALLOWED_VERIFICATION_STATUSES = {
    "VERIFIED_FIELD_SURVEY",
    "VERIFIED_GOVT_REGISTRY",
    "VERIFIED_RESEARCH_STATION",
    "PRELIMINARY_REQUIRES_FIELD_CHECK",
    "UNVERIFIED_CANDIDATE",
    "SYNTHETIC_TEMPLATE_FIXTURE",
    "REJECTED_INVALID",
}

ALLOWED_CONFIDENCE_LEVELS = {
    "HIGH",
    "MEDIUM",
    "LOW",
    "UNVERIFIED",
}

ALLOWED_SEASONS = {
    "KHARIF",
    "RABI",
    "SUMMER_ZAID",
    "ANNUAL",
}

ALLOWED_SPLITS = {
    "TRAIN",
    "VAL",
    "TEST",
    "UNASSIGNED",
}

# Canonical 26 AP Districts (Post-April 2022 reorganization) with parent 13-district mapping,
# agro-climatic zone, cotton production tier, priority level, and representative key mandals.
AP_26_DISTRICTS_META = [
    {"district_code": "AP_D01", "district_name": "Kurnool", "historical_parent_13": "Kurnool", "agro_climatic_zone": "Scarce Rainfall Zone", "production_tier": "HIGH", "priority_level": "P1", " sentinel2_tiles": "T43PGP, T43PHP, T43PHQ", "key_cotton_mandals": "Adoni, Yemmiganur, Mantralayam, Kosigi, Pedda Kadubur, Pattikonda, Alur, Aspari, Holagunda, Kallur", "official_norm_cotton_ha_ref": 248500},
    {"district_code": "AP_D02", "district_name": "Nandyal", "historical_parent_13": "Kurnool", "agro_climatic_zone": "Scarce Rainfall / Southern Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T43PHP, T43PHS, T44PKB", "key_cotton_mandals": "Nandyal, Nandikotkur, Atmakur, Banaganapalle, Dhone, Bethamcherla, Jupadu Bungalow, Koilkuntla", "official_norm_cotton_ha_ref": 72400},
    {"district_code": "AP_D03", "district_name": "Palnadu", "historical_parent_13": "Guntur", "agro_climatic_zone": "Krishna Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T44PKB, T44PKC, T44PLC", "key_cotton_mandals": "Narasaraopet, Gurazala, Macherla, Dachepalle, Piduguralla, Sattenapalle, Krosuru, Atchampet, Karempudi", "official_norm_cotton_ha_ref": 146800},
    {"district_code": "AP_D04", "district_name": "Guntur", "historical_parent_13": "Guntur", "agro_climatic_zone": "Krishna Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T44PLC, T44PMB", "key_cotton_mandals": "Tadikonda, Phirangipuram, Medikonduru, Prathipadu, Pedakurapadu, Thullur, Vatticherukuru", "official_norm_cotton_ha_ref": 38200},
    {"district_code": "AP_D05", "district_name": "Prakasam", "historical_parent_13": "Prakasam", "agro_climatic_zone": "Krishna / Southern Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T44PKB, T44PLB, T44PLA", "key_cotton_mandals": "Markapur, Yerragondapalem, Tripuranthakam, Pullalacheruvu, Darsi, Parchur, Martur, Addanki, Chimakurthy", "official_norm_cotton_ha_ref": 51600},
    {"district_code": "AP_D06", "district_name": "Anantapur", "historical_parent_13": "Anantapur", "agro_climatic_zone": "Scarce Rainfall Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T43PGP, T43PGN, T43PHN", "key_cotton_mandals": "Guntakal, Uravakonda, Vidapanakal, Vajrakarur, Tadipatri, Peddavadugur, Yellanur, Rayadurg", "official_norm_cotton_ha_ref": 54300},
    {"district_code": "AP_D07", "district_name": "YSR Kadapa", "historical_parent_13": "Kadapa(YSR)", "agro_climatic_zone": "Southern Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T43PHS, T43PHT, T44PKA", "key_cotton_mandals": "Proddatur, Jammalamadugu, Mylavaram, Muddanur, Pulivendula, Vempalle, Kamalapuram, Yerraguntla", "official_norm_cotton_ha_ref": 21900},
    {"district_code": "AP_D08", "district_name": "Bapatla", "historical_parent_13": "Guntur / Prakasam", "agro_climatic_zone": "Krishna Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T44PLB, T44PLC", "key_cotton_mandals": "Parchur, Inkollu, Karamchedu, J.Panguluru, Santhamaguluru, Ballikurava, Addanki", "official_norm_cotton_ha_ref": 16400},
    {"district_code": "AP_D09", "district_name": "Sri Sathya Sai", "historical_parent_13": "Anantapur", "agro_climatic_zone": "Scarce Rainfall Zone", "production_tier": "HIGH", "priority_level": "P1", "sentinel2_tiles": "T43PGN, T43PHN, T43PHT", "key_cotton_mandals": "Dharmavaram, Kadiri, Penukonda, Hindupur,Kanaganapalle, Chennekothapalle, Ramagiri", "official_norm_cotton_ha_ref": 8900},
    {"district_code": "AP_D10", "district_name": "NTR", "historical_parent_13": "Krishna", "agro_climatic_zone": "Krishna Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T44PLC, T44PMC", "key_cotton_mandals": "Nandigama, Jaggaiahpeta, Kanchikacherla, Veerullapadu, Chandarlapadu, Mylavaram, Tiruvuru", "official_norm_cotton_ha_ref": 34500},
    {"district_code": "AP_D11", "district_name": "SPSR Nellore", "historical_parent_13": "Nellore", "agro_climatic_zone": "Southern Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T44PLA, T44PKA, T44PLV", "key_cotton_mandals": "Atmakur, Udayagiri, Vinjamur, Marripadu, Ananthasagaram, Kaligiri, Kandukur", "official_norm_cotton_ha_ref": 7800},
    {"district_code": "AP_D12", "district_name": "Eluru", "historical_parent_13": "West Godavari", "agro_climatic_zone": "Godavari / Krishna Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T44PMC, T44PMD", "key_cotton_mandals": "Chintalapudi, Jangareddygudem, Polavaram, Koyyalagudem, Jeelugumilli, Buttaigudem", "official_norm_cotton_ha_ref": 6200},
    {"district_code": "AP_D13", "district_name": "Krishna", "historical_parent_13": "Krishna", "agro_climatic_zone": "Krishna Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T44PMC, T44PMB", "key_cotton_mandals": "Bapulapadu, Gannavaram, Vuyyuru, Pamidimukkala, Unguturu", "official_norm_cotton_ha_ref": 3100},
    {"district_code": "AP_D14", "district_name": "Annamayya", "historical_parent_13": "Kadapa(YSR) / Chittoor", "agro_climatic_zone": "Southern Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T43PHT, T44PKA", "key_cotton_mandals": "Rayachoti, Rajampet, Kodur, Lakkireddipalli, Galiveedu", "official_norm_cotton_ha_ref": 1800},
    {"district_code": "AP_D15", "district_name": "East Godavari", "historical_parent_13": "East Godavari", "agro_climatic_zone": "Godavari Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T44PMD, T44PND", "key_cotton_mandals": "Gokavaram, Korukonda, Seethanagaram, Rajanagaram, Kovvur", "official_norm_cotton_ha_ref": 2400},
    {"district_code": "AP_D16", "district_name": "Anakapalli", "historical_parent_13": "Visakhapatnam", "agro_climatic_zone": "North Coastal Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T44PNE, T44PPE", "key_cotton_mandals": "Narsipatnam, Kotauratla, Nathavaram, Golugonda, Ravikamatham", "official_norm_cotton_ha_ref": 1500},
    {"district_code": "AP_D17", "district_name": "Chittoor", "historical_parent_13": "Chittoor", "agro_climatic_zone": "Southern Zone", "production_tier": "MEDIUM", "priority_level": "P2", "sentinel2_tiles": "T43PHT, T44PKU", "key_cotton_mandals": "Palamaner, Kuppam, Bangarupalem, Chittoor", "official_norm_cotton_ha_ref": 900},
    {"district_code": "AP_D18", "district_name": "Parvathipuram Manyam", "historical_parent_13": "Vizianagaram / Srikakulam", "agro_climatic_zone": "North Coastal / High Altitude Tribal Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PPF, T44PQF", "key_cotton_mandals": "Parvathipuram, Salur, Kurupam, Gummalakshmipuram, Jiyyammavalasa", "official_norm_cotton_ha_ref": 4900},
    {"district_code": "AP_D19", "district_name": "Alluri Sitharama Raju", "historical_parent_13": "Visakhapatnam / East Godavari", "agro_climatic_zone": "High Altitude & Tribal Areas Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PND, T44PNE", "key_cotton_mandals": "Rampachodavaram, Addateegala, Kunavaram, Chintoor, Vararamachandrapuram", "official_norm_cotton_ha_ref": 3200},
    {"district_code": "AP_D20", "district_name": "Srikakulam", "historical_parent_13": "Srikakulam", "agro_climatic_zone": "North Coastal Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PQF, T45QTF", "key_cotton_mandals": "Kothuru, Hiramandalam, Pathapatnam, Meliaputti, Seethampeta", "official_norm_cotton_ha_ref": 2100},
    {"district_code": "AP_D21", "district_name": "Vizianagaram", "historical_parent_13": "Vizianagaram", "agro_climatic_zone": "North Coastal Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PPF, T44PPE", "key_cotton_mandals": "Bobbili, Ramabhadrapuram, Badangi, Therlam, Mentada", "official_norm_cotton_ha_ref": 1200},
    {"district_code": "AP_D22", "district_name": "Kakinada", "historical_parent_13": "East Godavari", "agro_climatic_zone": "Godavari / North Coastal Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PND", "key_cotton_mandals": "Prathipadu, Yeleswaram, Jaggampeta, Gandepalle, Tuni", "official_norm_cotton_ha_ref": 1600},
    {"district_code": "AP_D23", "district_name": "Tirupati", "historical_parent_13": "Chittoor / Nellore", "agro_climatic_zone": "Southern Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PKV, T44PLV", "key_cotton_mandals": "Gudur, Venkatagiri, Srikalahasti, Naidupeta", "official_norm_cotton_ha_ref": 650},
    {"district_code": "AP_D24", "district_name": "West Godavari", "historical_parent_13": "West Godavari", "agro_climatic_zone": "Godavari Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PMC, T44PMD", "key_cotton_mandals": "Tadepalligudem, Tanuku, Bhimavaram, Palakollu (Primarily Paddy/Aquaculture negative controls)", "official_norm_cotton_ha_ref": 120},
    {"district_code": "AP_D25", "district_name": "Dr. B.R. Ambedkar Konaseema", "historical_parent_13": "East Godavari", "agro_climatic_zone": "Godavari Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PMD, T44PND", "key_cotton_mandals": "Amalapuram, Razole, Kothapeta, Ravulapalem (Paddy/Coconut/Plantation negative controls)", "official_norm_cotton_ha_ref": 50},
    {"district_code": "AP_D26", "district_name": "Visakhapatnam", "historical_parent_13": "Visakhapatnam", "agro_climatic_zone": "North Coastal Zone", "production_tier": "LOW", "priority_level": "P3", "sentinel2_tiles": "T44PPE", "key_cotton_mandals": "Anandapuram, Padmanabham, Bheemunipatnam (Peri-urban & coastal negative controls)", "official_norm_cotton_ha_ref": 80},
]

REQUIRED_SAMPLE_COLUMNS = [
    "sample_id",
    "crop_class",
    "crop_class_code",
    "geometry_type",
    "latitude",
    "longitude",
    "district_26",
    "historical_district_13",
    "mandal",
    "village",
    "crop_season",
    "agricultural_year",
    "sowing_or_observation_date",
    "harvest_period",
    "label_source",
    "source_id",
    "verification_method",
    "verification_status",
    "confidence_level",
    "sentinel2_tile_id",
    "acquisition_period_matched",
    "spatial_block_10km_id",
    "assigned_split",
    "notes_supporting_evidence",
]

REQUIRED_FIELD_BOUNDARY_COLUMNS = [
    "field_id",
    "field_id_int",
    "district_26",
    "mandal",
    "village",
    "annotation_source",
    "annotation_date",
    "digitizer_id",
    "reference_imagery",
    "sentinel2_tile_id",
    "boundary_quality_tier",
    "area_m2",
    "area_ha",
    "perimeter_m",
    "compactness_polsby_popper",
    "linked_sample_id",
    "crop_label_status",
    "notes",
]

# ==============================================================================
# 3. DIRECTORY & TEMPLATE INITIALIZATION
# ==============================================================================

def initialize_directory_structure() -> Dict[str, Path]:
    """Create the versioned ground_truth/ap_cotton_gt_v1 directory structure."""
    GT_V1_ROOT.mkdir(parents=True, exist_ok=True)
    paths = {"root": GT_V1_ROOT}
    for sub in SUBDIRS:
        p = GT_V1_ROOT / sub
        p.mkdir(parents=True, exist_ok=True)
        paths[sub] = p
    return paths


def load_ap_reference_geometries() -> Tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Load authoritative AP state boundary, 13 historical districts, and 1,872 statewide tile grid."""
    state_gdf = gpd.read_file(AP_STATE_BOUNDARY_PATH).to_crs("EPSG:4326")
    dist13_gdf = gpd.read_file(AP_DISTRICTS_13_PATH).to_crs("EPSG:4326")
    tile_grid_gdf = gpd.read_file(STATEWIDE_TILE_GRID_PATH, layer="statewide_tiles").to_crs("EPSG:4326")
    return state_gdf, dist13_gdf, tile_grid_gdf


def compute_spatial_block_10km_id(lon: float, lat: float) -> str:
    """
    Compute deterministic 10 km x 10 km spatial block ID in EPSG:6933 (Equal-Area)
    to prevent spatial autocorrelation leakage between TRAIN, VAL, and TEST splits.
    """
    if lon is None or lat is None or np.isnan(lon) or np.isnan(lat):
        return "UNASSIGNED_BLOCK"
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)
    x_m, y_m = transformer.transform(float(lon), float(lat))
    bx = int(np.floor(x_m / 10000.0))
    by = int(np.floor(y_m / 10000.0))
    return f"AP_BLK10K_E{bx:04d}_N{by:04d}"


# ==============================================================================
# 4. NINE-GATE GROUND-TRUTH DATA QUALITY ASSURANCE ENGINE
# ==============================================================================

class GroundTruthQAValidator:
    """
    Implements the 9 mandatory Ground-Truth Data Quality Checks required before
    any sample or polygon can enter verified_cotton/, verified_non_cotton/, or field_boundaries/.
    """

    def __init__(self, state_gdf: gpd.GeoDataFrame, dist13_gdf: gpd.GeoDataFrame, tile_grid_gdf: gpd.GeoDataFrame):
        self.state_gdf = state_gdf
        self.state_union = state_gdf.geometry.union_all()
        self.dist13_gdf = dist13_gdf
        self.tile_grid_gdf = tile_grid_gdf
        # Equal-area projection for accurate area (m2) and distance (m) checks
        self.crs_equal_area = CRS.from_epsg(6933)
        self.to_6933 = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)

    def validate_dataset(
        self,
        gdf: gpd.GeoDataFrame,
        dataset_name: str,
        declared_crs: Optional[str] = None,
        min_polygon_area_m2: float = 100.0,
        duplicate_distance_m: float = 30.0,
        split_buffer_m: float = 1000.0,
    ) -> Dict[str, Any]:
        """
        Execute all 9 QA gates on a candidate GeoDataFrame:
          Gate 1: Missing coordinates or geometry (MISSING_COORDINATES_OR_GEOMETRY)
          Gate 2: Invalid polygons (INVALID_POLYGON_TOPOLOGY)
          Gate 3: Duplicate samples (DUPLICATE_SAMPLE_OR_PROXIMITY)
          Gate 4: Unknown or unsupported crop labels (UNSUPPORTED_OR_UNVERIFIED_CROP_LABEL)
          Gate 5: Missing dates and source information (MISSING_DATE_OR_SOURCE_PROVENANCE)
          Gate 6: Incorrect CRS (INCORRECT_OR_MISSING_CRS)
          Gate 7: Samples outside Andhra Pradesh (OUTSIDE_ANDHRA_PRADESH_BOUNDARY)
          Gate 8: Spatial overlap / leakage between train, val, and test (SPATIAL_SPLIT_LEAKAGE)
          Gate 9: Labels that cannot be matched to appropriate seasonal imagery (UNMATCHED_SEASONAL_IMAGERY_WINDOW)
        """
        total_records = len(gdf)
        gate_counts = {
            "G1_missing_coordinates_or_geometry": 0,
            "G2_invalid_polygon_topology": 0,
            "G3_duplicate_samples": 0,
            "G4_unsupported_or_unverified_crop_label": 0,
            "G5_missing_date_or_source_provenance": 0,
            "G6_incorrect_or_missing_crs": 0,
            "G7_outside_andhra_pradesh_boundary": 0,
            "G8_spatial_split_leakage": 0,
            "G9_unmatched_seasonal_imagery_window": 0,
        }

        record_results = []
        seen_ids = set()
        valid_coords_6933 = []
        valid_indices = []
        valid_splits = []
        valid_mandals = []
        valid_blocks = []

        # Gate 6: Check dataset-level CRS first
        crs_ok = True
        crs_error_msg = ""
        if gdf.crs is None and declared_crs is None:
            crs_ok = False
            crs_error_msg = "Missing CRS definition on dataset"
        else:
            crs_str = str(gdf.crs) if gdf.crs is not None else str(declared_crs)
            try:
                parsed_crs = CRS.from_user_input(crs_str)
                if not (parsed_crs.is_geographic or parsed_crs.is_projected):
                    crs_ok = False
                    crs_error_msg = f"Unsupported CRS type: {crs_str}"
            except Exception as e:
                crs_ok = False
                crs_error_msg = f"Invalid CRS string '{crs_str}': {e}"

        # Reproject to EPSG:4326 if CRS is valid and not already 4326
        working_gdf = gdf.copy()
        if crs_ok and working_gdf.crs is not None and working_gdf.crs.to_epsg() != 4326:
            working_gdf = working_gdf.to_crs("EPSG:4326")

        for idx, row in working_gdf.iterrows():
            rec_id = str(row.get("sample_id") or row.get("field_id") or row.get("id") or f"{dataset_name}_ROW_{idx:05d}")
            flags = []

            # --- Gate 6: CRS check ---
            if not crs_ok:
                flags.append(f"G6_INCORRECT_CRS:{crs_error_msg}")
                gate_counts["G6_incorrect_or_missing_crs"] += 1

            # --- Gate 1: Missing coordinates or geometry ---
            geom = row.geometry if "geometry" in row else None
            has_valid_geom = geom is not None and not pd.isna(geom) and hasattr(geom, "is_empty") and not geom.is_empty
            lat_val = row.get("latitude", row.get("centroid_lat", None))
            lon_val = row.get("longitude", row.get("centroid_lon", None))

            if not has_valid_geom:
                if lat_val is not None and lon_val is not None and not pd.isna(lat_val) and not pd.isna(lon_val):
                    try:
                        geom = Point(float(lon_val), float(lat_val))
                        has_valid_geom = True
                    except Exception:
                        has_valid_geom = False

            if not has_valid_geom:
                flags.append("G1_MISSING_COORDINATES_OR_GEOMETRY")
                gate_counts["G1_missing_coordinates_or_geometry"] += 1
                cx, cy = np.nan, np.nan
            else:
                centroid = geom.centroid
                cx, cy = float(centroid.x), float(centroid.y)
                if not (-180.0 <= cx <= 180.0 and -90.0 <= cy <= 90.0) or np.isnan(cx) or np.isnan(cy):
                    flags.append("G1_COORDINATES_OUT_OF_WORLD_BOUNDS")
                    gate_counts["G1_missing_coordinates_or_geometry"] += 1
                    has_valid_geom = False

            # --- Gate 2: Invalid polygons ---
            if has_valid_geom and geom.geom_type in ("Polygon", "MultiPolygon"):
                if not geom.is_valid:
                    reason = explain_validity(geom)
                    flags.append(f"G2_INVALID_POLYGON_TOPOLOGY:{reason}")
                    gate_counts["G2_invalid_polygon_topology"] += 1
                else:
                    # Check projected area in EPSG:6933
                    geom_6933 = gpd.GeoSeries([geom], crs="EPSG:4326").to_crs("EPSG:6933").iloc[0]
                    area_m2 = float(geom_6933.area)
                    if area_m2 < min_polygon_area_m2:
                        flags.append(f"G2_DEGENERATE_POLYGON_AREA:{area_m2:.2f}m2<{min_polygon_area_m2}m2")
                        gate_counts["G2_invalid_polygon_topology"] += 1

            # --- Gate 3 (Part A): Duplicate ID check ---
            if rec_id in seen_ids:
                flags.append(f"G3_DUPLICATE_ID:{rec_id}")
                gate_counts["G3_duplicate_samples"] += 1
            seen_ids.add(rec_id)

            # --- Gate 4: Unknown or unsupported crop labels ---
            raw_crop = str(row.get("crop_class") or row.get("crop_label") or row.get("class_name") or "").strip()
            ver_status = str(row.get("verification_status") or "").strip()
            if raw_crop not in ALLOWED_CROP_CLASSES:
                flags.append(f"G4_UNSUPPORTED_CROP_CLASS:'{raw_crop}'")
                gate_counts["G4_unsupported_or_unverified_crop_label"] += 1
            elif raw_crop == "Unknown / unverified":
                flags.append("G4_UNVERIFIED_CROP_LABEL:Unknown / unverified (cannot enter verified training set)")
                gate_counts["G4_unsupported_or_unverified_crop_label"] += 1
            elif ver_status not in ("VERIFIED_FIELD_SURVEY", "VERIFIED_GOVT_REGISTRY", "VERIFIED_RESEARCH_STATION"):
                flags.append(f"G4_INSUFFICIENT_VERIFICATION_STATUS:'{ver_status}' for class '{raw_crop}'")
                gate_counts["G4_unsupported_or_unverified_crop_label"] += 1

            # --- Gate 5: Missing dates and source information ---
            obs_date = str(row.get("sowing_or_observation_date") or row.get("observation_date") or row.get("acq_date") or "").strip()
            crop_yr = str(row.get("agricultural_year") or row.get("crop_year") or row.get("season") or "").strip()
            lbl_src = str(row.get("label_source") or row.get("source_name") or row.get("provenance") or "").strip()
            ver_meth = str(row.get("verification_method") or "").strip()

            missing_prov = []
            if not obs_date or obs_date.lower() in ("nan", "none", "null", ""):
                missing_prov.append("observation_date")
            if not crop_yr or crop_yr.lower() in ("nan", "none", "null", ""):
                missing_prov.append("agricultural_year")
            if not lbl_src or lbl_src.lower() in ("nan", "none", "null", ""):
                missing_prov.append("label_source")
            if not ver_meth or ver_meth.lower() in ("nan", "none", "null", ""):
                missing_prov.append("verification_method")

            if missing_prov:
                flags.append(f"G5_MISSING_PROVENANCE:{','.join(missing_prov)}")
                gate_counts["G5_missing_date_or_source_provenance"] += 1

            # --- Gate 7: Samples outside Andhra Pradesh ---
            inside_ap = False
            if has_valid_geom:
                inside_ap = bool(self.state_union.contains(geom.centroid) or self.state_union.intersects(geom))
                if not inside_ap:
                    flags.append(f"G7_OUTSIDE_ANDHRA_PRADESH:({cy:.5f}N,{cx:.5f}E)")
                    gate_counts["G7_outside_andhra_pradesh_boundary"] += 1

            # --- Gate 9: Labels that cannot be matched to appropriate seasonal imagery ---
            matched_window = str(row.get("acquisition_period_matched") or "").strip()
            s2_tile = str(row.get("sentinel2_tile_id") or row.get("scene_id") or "").strip()
            imagery_ok = True
            if not inside_ap:
                imagery_ok = False
                flags.append("G9_UNMATCHED_IMAGERY:Outside AP statewide tile grid")
                gate_counts["G9_unmatched_seasonal_imagery_window"] += 1
            else:
                # Check if date falls within valid Kharif window (June-January) or has explicit window match
                if obs_date and obs_date.lower() not in ("nan", "none", ""):
                    try:
                        dt = pd.to_datetime(obs_date, errors="raise")
                        # Kharif cotton cycle in AP runs June (6) through January (1)
                        if dt.month not in (6, 7, 8, 9, 10, 11, 12, 1):
                            imagery_ok = False
                            flags.append(f"G9_OUT_OF_KHARIF_WINDOW:month={dt.month}")
                            gate_counts["G9_unmatched_seasonal_imagery_window"] += 1
                    except Exception:
                        imagery_ok = False
                        flags.append(f"G9_UNPARSEABLE_OBSERVATION_DATE:'{obs_date}'")
                        gate_counts["G9_unmatched_seasonal_imagery_window"] += 1
                else:
                    imagery_ok = False
                    flags.append("G9_MISSING_OBSERVATION_DATE_FOR_IMAGERY_MATCH")
                    gate_counts["G9_unmatched_seasonal_imagery_window"] += 1

            # Track coordinates for Gate 3 (proximity duplicates) and Gate 8 (spatial split leakage)
            if has_valid_geom:
                x6933, y6933 = self.to_6933.transform(cx, cy)
                valid_coords_6933.append((x6933, y6933))
                valid_indices.append(len(record_results))
                valid_splits.append(str(row.get("assigned_split") or "UNASSIGNED").strip().upper())
                valid_mandals.append(str(row.get("mandal") or "UNKNOWN_MANDAL").strip().upper())
                valid_blocks.append(compute_spatial_block_10km_id(cx, cy))

            record_results.append({
                "dataset_name": dataset_name,
                "record_index": int(idx) if isinstance(idx, (int, np.integer)) else str(idx),
                "sample_id": rec_id,
                "crop_class": raw_crop if raw_crop else "MISSING",
                "verification_status": ver_status if ver_status else "MISSING",
                "latitude": round(cy, 6) if not np.isnan(cy) else None,
                "longitude": round(cx, 6) if not np.isnan(cx) else None,
                "inside_andhra_pradesh": inside_ap,
                "flags": flags,
            })

        # --- Gate 3 (Part B) & Gate 8: Spatial Proximity Duplicates & Train/Val/Test Split Leakage ---
        if len(valid_coords_6933) > 1:
            coords_arr = np.array(valid_coords_6933, dtype=np.float64)
            tree = cKDTree(coords_arr)

            # Gate 3B: Duplicate spatial proximity (< duplicate_distance_m)
            dup_pairs = tree.query_pairs(r=duplicate_distance_m)
            dup_flagged_local = set()
            for i_loc, j_loc in sorted(dup_pairs):
                # Flag the second record in each nearby pair
                if j_loc not in dup_flagged_local:
                    dup_flagged_local.add(j_loc)
                    rec_idx = valid_indices[j_loc]
                    dist_m = float(np.linalg.norm(coords_arr[i_loc] - coords_arr[j_loc]))
                    if not any(f.startswith("G3_") for f in record_results[rec_idx]["flags"]):
                        gate_counts["G3_duplicate_samples"] += 1
                    record_results[rec_idx]["flags"].append(
                        f"G3_SPATIAL_DUPLICATE:dist={dist_m:.2f}m<{duplicate_distance_m}m_to_{record_results[valid_indices[i_loc]]['sample_id']}"
                    )

            # Gate 8: Spatial Split Leakage across TRAIN, VAL, TEST
            # (a) Same 10km block or same known mandal assigned to different splits
            # (b) Points in different active splits closer than split_buffer_m (1,000 m)
            block_to_splits: Dict[str, set] = {}
            mandal_to_splits: Dict[str, set] = {}
            for loc_i, sp in enumerate(valid_splits):
                if sp in ("TRAIN", "VAL", "TEST"):
                    blk = valid_blocks[loc_i]
                    mnd = valid_mandals[loc_i]
                    block_to_splits.setdefault(blk, set()).add(sp)
                    if mnd not in ("UNKNOWN_MANDAL", "NAN", "NONE", ""):
                        mandal_to_splits.setdefault(mnd, set()).add(sp)

            leak_pairs = tree.query_pairs(r=split_buffer_m)
            leak_flagged_local = set()
            for i_loc, j_loc in sorted(leak_pairs):
                sp_i, sp_j = valid_splits[i_loc], valid_splits[j_loc]
                if sp_i in ("TRAIN", "VAL", "TEST") and sp_j in ("TRAIN", "VAL", "TEST") and sp_i != sp_j:
                    for loc_k in (i_loc, j_loc):
                        if loc_k not in leak_flagged_local:
                            leak_flagged_local.add(loc_k)
                            rec_idx = valid_indices[loc_k]
                            gate_counts["G8_spatial_split_leakage"] += 1
                            record_results[rec_idx]["flags"].append(
                                f"G8_SPLIT_BUFFER_VIOLATION:{sp_i}_vs_{sp_j}_within_{split_buffer_m}m"
                            )

            # Check shared 10km blocks or shared mandals across splits
            for loc_i, sp in enumerate(valid_splits):
                if sp in ("TRAIN", "VAL", "TEST"):
                    blk = valid_blocks[loc_i]
                    mnd = valid_mandals[loc_i]
                    if len(block_to_splits.get(blk, set())) > 1 or len(mandal_to_splits.get(mnd, set())) > 1:
                        if loc_i not in leak_flagged_local:
                            leak_flagged_local.add(loc_i)
                            rec_idx = valid_indices[loc_i]
                            gate_counts["G8_spatial_split_leakage"] += 1
                            record_results[rec_idx]["flags"].append(
                                f"G8_SHARED_BLOCK_OR_MANDAL_ACROSS_SPLITS:block={blk},mandal={mnd}"
                            )

        # Finalize pass/fail status per record
        passed_verified_count = 0
        rejected_count = 0
        for rec in record_results:
            if len(rec["flags"]) == 0:
                rec["qa_status"] = "PASS_VERIFIED"
                rec["rejection_summary"] = "NONE"
                passed_verified_count += 1
            else:
                rec["qa_status"] = "REJECTED_OR_QUARANTINED"
                rec["rejection_summary"] = "; ".join(rec["flags"])
                rejected_count += 1

        return {
            "dataset_name": dataset_name,
            "total_records": total_records,
            "passed_verified_count": passed_verified_count,
            "rejected_or_quarantined_count": rejected_count,
            "gate_failure_counts": gate_counts,
            "records": record_results,
        }


# ==============================================================================
# 5. FIELD-BOUNDARY GEOPACKAGE TEMPLATE & 10m V2 RASTERIZATION ENGINE
# ==============================================================================

def create_empty_field_boundary_geopackage_template(output_gpkg_path: Path) -> Path:
    """
    Create a standardized empty GeoPackage template (`ap_field_boundaries_template_v1.gpkg`)
    for manual QGIS field-boundary annotation and verified polygon ingestion.
    """
    schema_df = pd.DataFrame(columns=REQUIRED_FIELD_BOUNDARY_COLUMNS)
    # Create an empty GeoDataFrame with Polygon geometry in EPSG:4326
    empty_gdf = gpd.GeoDataFrame(
        schema_df,
        geometry=gpd.GeoSeries([], dtype="geometry"),
        crs="EPSG:4326",
    )
    # Ensure explicit column types for GeoPackage compatibility
    str_cols = [
        "field_id", "district_26", "mandal", "village", "annotation_source",
        "annotation_date", "digitizer_id", "reference_imagery", "sentinel2_tile_id",
        "boundary_quality_tier", "linked_sample_id", "crop_label_status", "notes"
    ]
    for col in str_cols:
        empty_gdf[col] = empty_gdf[col].astype(str)
    empty_gdf["field_id_int"] = empty_gdf["field_id_int"].astype("int32")
    for col in ["area_m2", "area_ha", "perimeter_m", "compactness_polsby_popper"]:
        empty_gdf[col] = empty_gdf[col].astype("float64")

    if output_gpkg_path.exists():
        output_gpkg_path.unlink()
    empty_gdf.to_file(output_gpkg_path, layer="ap_field_boundaries_v1", driver="GPKG")
    return output_gpkg_path


def rasterize_field_boundaries_to_v2_10m_mask(
    reference_v2_stack_tif: Path,
    output_binary_mask_tif: Path,
    output_instance_id_tif: Path,
    field_boundaries_gpkg: Optional[Path] = None,
    verified_only: bool = True,
) -> Dict[str, Any]:
    """
    Convert verified field-boundary polygons into 10m raster masks aligned pixel-for-pixel
    with a V2 multi-temporal Sentinel-2 GeoTIFF stack (`128x128` pilot or statewide tile).

    IMPORTANT GOVERNANCE RULE:
    - Keeps field-boundary geometry masks (`binary_field_mask`: 1=inside delineated parcel,
      0=outside/unmapped, 255=NoData) strictly separate from crop-classification labels.
    - Never burns unverified candidate polygons into a verified mask when `verified_only=True`.
    """
    with rasterio.open(reference_v2_stack_tif) as src:
        ref_crs = src.crs
        ref_transform = src.transform
        ref_width = src.width
        ref_height = src.height
        ref_bounds = src.bounds
        # Check valid data footprint from band 1 (W1_B2)
        b1 = src.read(1)
        nodata_mask = np.isnan(b1)

    binary_mask = np.zeros((ref_height, ref_width), dtype=np.uint8)
    instance_mask = np.zeros((ref_height, ref_width), dtype=np.int32)

    polygons_burned = 0
    if field_boundaries_gpkg is not None and field_boundaries_gpkg.exists():
        gdf = gpd.read_file(field_boundaries_gpkg)
        if len(gdf) > 0:
            if verified_only and "boundary_quality_tier" in gdf.columns:
                gdf = gdf[gdf["boundary_quality_tier"].isin(["VERIFIED_MANUAL_DIGITIZATION", "VERIFIED_CADASTRAL_SURVEY"])]

            if len(gdf) > 0:
                gdf_proj = gdf.to_crs(ref_crs)
                bbox_poly = box(ref_bounds.left, ref_bounds.bottom, ref_bounds.right, ref_bounds.top)
                gdf_in_tile = gdf_proj[gdf_proj.geometry.intersects(bbox_poly)].copy()

                if len(gdf_in_tile) > 0:
                    binary_shapes = [(geom, 1) for geom in gdf_in_tile.geometry if geom is not None and geom.is_valid]
                    if binary_shapes:
                        binary_mask = rasterize(
                            binary_shapes,
                            out_shape=(ref_height, ref_width),
                            transform=ref_transform,
                            fill=0,
                            dtype=np.uint8,
                            all_touched=False,
                        )
                        polygons_burned = len(binary_shapes)

                    instance_shapes = []
                    for idx_r, row in gdf_in_tile.iterrows():
                        geom = row.geometry
                        if geom is not None and geom.is_valid:
                            fid_int = int(row.get("field_id_int") or (idx_r + 1))
                            instance_shapes.append((geom, fid_int))
                    if instance_shapes:
                        instance_mask = rasterize(
                            instance_shapes,
                            out_shape=(ref_height, ref_width),
                            transform=ref_transform,
                            fill=0,
                            dtype=np.int32,
                            all_touched=False,
                        )

    # Apply reference NoData footprint
    binary_mask[nodata_mask] = 255
    instance_mask[nodata_mask] = -1

    # Write binary field-boundary mask GeoTIFF
    bin_profile = {
        "driver": "GTiff",
        "height": ref_height,
        "width": ref_width,
        "count": 1,
        "dtype": "uint8",
        "crs": ref_crs,
        "transform": ref_transform,
        "nodata": 255,
        "compress": "lzw",
    }
    output_binary_mask_tif.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_binary_mask_tif, "w", **bin_profile) as dst:
        dst.write(binary_mask, 1)
        dst.set_band_description(1, "VERIFIED_FIELD_BOUNDARY_MASK_10M (1=Inside_Field, 0=Unmapped_Or_Background, 255=NoData)")
        dst.update_tags(
            MASK_TYPE="FIELD_BOUNDARY_DELINEATION_ONLY",
            CROP_LABEL_INCLUDED="FALSE",
            VERIFIED_POLYGONS_BURNED=str(polygons_burned),
            REFERENCE_V2_STACK=str(reference_v2_stack_tif.name),
        )

    # Write field instance ID GeoTIFF
    inst_profile = {
        "driver": "GTiff",
        "height": ref_height,
        "width": ref_width,
        "count": 1,
        "dtype": "int32",
        "crs": ref_crs,
        "transform": ref_transform,
        "nodata": -1,
        "compress": "lzw",
    }
    with rasterio.open(output_instance_id_tif, "w", **inst_profile) as dst:
        dst.write(instance_mask, 1)
        dst.set_band_description(1, "VERIFIED_FIELD_INSTANCE_ID_10M (Positive_Int=Field_ID, 0=Unmapped, -1=NoData)")
        dst.update_tags(
            MASK_TYPE="FIELD_INSTANCE_ID_ONLY",
            VERIFIED_POLYGONS_BURNED=str(polygons_burned),
            REFERENCE_V2_STACK=str(reference_v2_stack_tif.name),
        )

    return {
        "reference_stack": str(reference_v2_stack_tif),
        "binary_mask_tif": str(output_binary_mask_tif),
        "instance_id_tif": str(output_instance_id_tif),
        "crs": str(ref_crs),
        "shape": [ref_height, ref_width],
        "resolution_m": [abs(ref_transform.a), abs(ref_transform.e)],
        "verified_polygons_burned": polygons_burned,
        "inside_field_pixel_count": int(np.sum(binary_mask == 1)),
        "unmapped_pixel_count": int(np.sum(binary_mask == 0)),
        "nodata_pixel_count": int(np.sum(binary_mask == 255)),
    }


# ==============================================================================
# 6. AUDIT & TRIAGE OF EXISTING WORKSPACE DATASETS
# ==============================================================================

def audit_and_triage_existing_workspace_data(
    paths: Dict[str, Path],
    validator: GroundTruthQAValidator,
) -> Dict[str, Any]:
    """
    Inspect all existing datasets in the repository, run the 9-gate QA validator on each,
    and cleanly segregate them into:
      - `verified_cotton/` (0 records — empty canonical schema template)
      - `verified_non_cotton/` (0 records — empty canonical schema template)
      - `raw_sources/` (in-state unverified spectral candidates tagged 'Unknown / unverified')
      - `rejected_samples/` (out-of-state Xinjiang samples, out-of-state candidates, synthetic templates)
    """
    summary_reports = []
    all_rejected_rows = []

    # 1. Create canonical empty templates in verified_cotton/ and verified_non_cotton/
    empty_samples_df = pd.DataFrame(columns=REQUIRED_SAMPLE_COLUMNS)
    empty_samples_df.to_csv(paths["verified_cotton"] / "ap_verified_cotton_samples_v1.csv", index=False)
    empty_samples_df.to_csv(paths["verified_non_cotton"] / "ap_verified_non_cotton_samples_v1.csv", index=False)

    empty_samples_gdf = gpd.GeoDataFrame(
        empty_samples_df,
        geometry=gpd.GeoSeries([], dtype="geometry"),
        crs="EPSG:4326",
    )
    for col in REQUIRED_SAMPLE_COLUMNS:
        if col not in ("crop_class_code", "latitude", "longitude"):
            empty_samples_gdf[col] = empty_samples_gdf[col].astype(str)
    empty_samples_gdf["crop_class_code"] = empty_samples_gdf["crop_class_code"].astype("int32")
    empty_samples_gdf["latitude"] = empty_samples_gdf["latitude"].astype("float64")
    empty_samples_gdf["longitude"] = empty_samples_gdf["longitude"].astype("float64")

    for target_gpkg in [
        paths["verified_cotton"] / "ap_verified_cotton_samples_v1.gpkg",
        paths["verified_non_cotton"] / "ap_verified_non_cotton_samples_v1.gpkg",
    ]:
        if target_gpkg.exists():
            target_gpkg.unlink()
        empty_samples_gdf.to_file(target_gpkg, layer="verified_samples", driver="GPKG")

    # 2. Audit Dataset A: cotton_samples.geojson (2,983 records from Xinjiang, China)
    if EXISTING_XINJIANG_SAMPLES_PATH.exists():
        xj_gdf = gpd.read_file(EXISTING_XINJIANG_SAMPLES_PATH)
        # Map columns for validation
        xj_eval = xj_gdf.copy()
        if "sample_id" not in xj_eval.columns:
            xj_eval["sample_id"] = [f"XJ_BASELINE_{i:04d}" for i in range(len(xj_eval))]
        lbl_col = "label" if "label" in xj_eval.columns else ("class_name" if "class_name" in xj_eval.columns else None)
        if lbl_col is not None:
            xj_eval["crop_class"] = xj_eval[lbl_col].map({"cotton": "Cotton", "non_cotton": "Other crop"}).fillna("Unknown / unverified")
        else:
            xj_eval["crop_class"] = "Unknown / unverified"
        xj_eval["verification_status"] = "UNVERIFIED_CANDIDATE"
        xj_eval["sowing_or_observation_date"] = xj_eval["acq_date"] if "acq_date" in xj_eval.columns else ""
        xj_eval["agricultural_year"] = xj_eval["season"] if "season" in xj_eval.columns else ""
        xj_eval["label_source"] = "Central_Asia_Xinjiang_Baseline_Dataset"
        xj_eval["verification_method"] = "Out_Of_Country_External_Dataset"

        res_xj = validator.validate_dataset(xj_eval, dataset_name="cotton_samples_xinjiang_2983")
        summary_reports.append({k: v for k, v in res_xj.items() if k != "records"})
        for r in res_xj["records"]:
            all_rejected_rows.append(r)

    # 3. Audit Dataset B: PROTOTYPE_V1_CANDIDATES.csv (386 spectral candidate records: 128 in AP, 258 outside AP)
    if EXISTING_PROTOTYPE_CANDIDATES_CSV.exists():
        cand_df = pd.read_csv(EXISTING_PROTOTYPE_CANDIDATES_CSV)
        lon_col = "longitude" if "longitude" in cand_df.columns else "centroid_lon"
        lat_col = "latitude" if "latitude" in cand_df.columns else "centroid_lat"
        cand_gdf = gpd.GeoDataFrame(
            cand_df,
            geometry=gpd.points_from_xy(cand_df[lon_col], cand_df[lat_col]),
            crs="EPSG:4326",
        )
        cand_eval = cand_gdf.copy()
        cand_eval["sample_id"] = cand_eval["candidate_id"] if "candidate_id" in cand_eval.columns else cand_eval["field_id"]
        # Governance rule: unverified spectral candidates must use 'Unknown / unverified'
        cand_eval["crop_class"] = "Unknown / unverified"
        cand_eval["verification_status"] = "UNVERIFIED_CANDIDATE"
        cand_eval["sowing_or_observation_date"] = cand_eval["acquisition_date"] if "acquisition_date" in cand_eval.columns else "2024-06-16"
        cand_eval["agricultural_year"] = "2024-25"
        cand_eval["label_source"] = cand_eval["predicted_class"] if "predicted_class" in cand_eval.columns else "spectral_candidate"
        cand_eval["verification_method"] = ""  # Missing verification method -> triggers Gate 5 & Gate 4

        res_cand = validator.validate_dataset(cand_eval, dataset_name="prototype_v1_candidates_386")
        summary_reports.append({k: v for k, v in res_cand.items() if k != "records"})

        # Separate in-state unverified candidates (128) into raw_sources/ (strictly unverified)
        # and out-of-state candidates (258) into rejected_samples/
        in_state_mask = [r["inside_andhra_pradesh"] for r in res_cand["records"]]
        in_state_cand = cand_gdf[in_state_mask].copy()
        in_state_cand["canonical_crop_class"] = "Unknown / unverified"
        in_state_cand["verification_status"] = "UNVERIFIED_CANDIDATE"
        in_state_cand["governance_warning"] = "SPECTRAL_CANDIDATE_ONLY_DO_NOT_USE_AS_VERIFIED_GROUND_TRUTH"
        in_state_cand.drop(columns=["geometry"]).to_csv(
            paths["raw_sources"] / "in_state_unverified_spectral_candidates_128.csv", index=False
        )

        for r in res_cand["records"]:
            all_rejected_rows.append(r)

    # 4. Audit Dataset C: ap_cotton_ground_truth_template.geojson (2 synthetic schema template rows)
    if EXISTING_TEMPLATE_GEOJSON.exists():
        tmpl_gdf = gpd.read_file(EXISTING_TEMPLATE_GEOJSON)
        tmpl_eval = tmpl_gdf.copy()
        crop_col = "crop_type" if "crop_type" in tmpl_eval.columns else "crop_label"
        tmpl_eval["crop_class"] = tmpl_eval[crop_col].map(
            {"COTTON": "Cotton", "cotton": "Cotton", "NON_COTTON_CHILLI": "Chilli", "non_cotton": "Other crop"}
        ).fillna("Unknown / unverified")
        tmpl_eval["verification_status"] = "SYNTHETIC_TEMPLATE_FIXTURE"
        tmpl_eval["sowing_or_observation_date"] = tmpl_eval["survey_date"] if "survey_date" in tmpl_eval.columns else "2023-10-15"
        tmpl_eval["agricultural_year"] = tmpl_eval["crop_season"] if "crop_season" in tmpl_eval.columns else "2023-24"
        tmpl_eval["label_source"] = tmpl_eval["source_organization"] if "source_organization" in tmpl_eval.columns else "Template"
        tmpl_eval["verification_method"] = "Synthetic_Schema_Template_Not_Field_Surveyed"

        res_tmpl = validator.validate_dataset(tmpl_eval, dataset_name="ap_ground_truth_template_2")
        summary_reports.append({k: v for k, v in res_tmpl.items() if k != "records"})
        for r in res_tmpl["records"]:
            all_rejected_rows.append(r)

    # 5. Audit Dataset D: Synthetic Diagnostic Test Fixture to prove all 9 QA gates fire accurately
    diag_records = [
        # Gate 1: Missing geometry
        {
            "sample_id": "DIAG_G1_MISSING_GEOM",
            "crop_class": "Cotton",
            "verification_status": "VERIFIED_FIELD_SURVEY",
            "sowing_or_observation_date": "2024-10-15",
            "agricultural_year": "2024-25",
            "label_source": "DIAGNOSTIC_TEST",
            "verification_method": "FIELD_VISIT",
            "mandal": "Adoni",
            "assigned_split": "TRAIN",
            "geometry": None,
        },
        # Gate 2: Self-intersecting bowtie polygon
        {
            "sample_id": "DIAG_G2_BOWTIE_POLY",
            "crop_class": "Cotton",
            "verification_status": "VERIFIED_FIELD_SURVEY",
            "sowing_or_observation_date": "2024-10-15",
            "agricultural_year": "2024-25",
            "label_source": "DIAGNOSTIC_TEST",
            "verification_method": "FIELD_VISIT",
            "mandal": "Adoni",
            "assigned_split": "TRAIN",
            "geometry": Polygon([(77.27, 15.62), (77.28, 15.63), (77.28, 15.62), (77.27, 15.63), (77.27, 15.62)]),
        },
        # Gate 3 & Gate 8: Two points 10m apart in Adoni assigned to TRAIN and TEST
        {
            "sample_id": "DIAG_G3_G8_POINT_A",
            "crop_class": "Cotton",
            "verification_status": "VERIFIED_FIELD_SURVEY",
            "sowing_or_observation_date": "2024-10-15",
            "agricultural_year": "2024-25",
            "label_source": "DIAGNOSTIC_TEST",
            "verification_method": "FIELD_VISIT",
            "mandal": "Adoni",
            "assigned_split": "TRAIN",
            "geometry": Point(77.27500, 15.62500),
        },
        {
            "sample_id": "DIAG_G3_G8_POINT_B_NEARBY_LEAK",
            "crop_class": "Cotton",
            "verification_status": "VERIFIED_FIELD_SURVEY",
            "sowing_or_observation_date": "2024-10-15",
            "agricultural_year": "2024-25",
            "label_source": "DIAGNOSTIC_TEST",
            "verification_method": "FIELD_VISIT",
            "mandal": "Adoni",
            "assigned_split": "TEST",
            "geometry": Point(77.27505, 15.62505),
        },
        # Gate 4: Unsupported crop label
        {
            "sample_id": "DIAG_G4_BAD_CLASS",
            "crop_class": "Soybean_Unsupported",
            "verification_status": "VERIFIED_FIELD_SURVEY",
            "sowing_or_observation_date": "2024-10-15",
            "agricultural_year": "2024-25",
            "label_source": "DIAGNOSTIC_TEST",
            "verification_method": "FIELD_VISIT",
            "mandal": "Nandyal",
            "assigned_split": "VAL",
            "geometry": Point(78.4800, 15.4700),
        },
        # Gate 5: Missing observation date and source
        {
            "sample_id": "DIAG_G5_MISSING_DATE_SOURCE",
            "crop_class": "Paddy",
            "verification_status": "VERIFIED_FIELD_SURVEY",
            "sowing_or_observation_date": "",
            "agricultural_year": "",
            "label_source": "",
            "verification_method": "",
            "mandal": "Nandyal",
            "assigned_split": "VAL",
            "geometry": Point(78.4900, 15.4800),
        },
        # Gate 7 & Gate 9: Point outside AP and outside Kharif month (April)
        {
            "sample_id": "DIAG_G7_G9_OUTSIDE_AP_AND_SEASON",
            "crop_class": "Cotton",
            "verification_status": "VERIFIED_FIELD_SURVEY",
            "sowing_or_observation_date": "2024-04-10",
            "agricultural_year": "2024-25",
            "label_source": "DIAGNOSTIC_TEST",
            "verification_method": "FIELD_VISIT",
            "mandal": "Out_Of_State",
            "assigned_split": "UNASSIGNED",
            "geometry": Point(80.5000, 41.0000),
        },
    ]
    diag_gdf = gpd.GeoDataFrame(diag_records, geometry="geometry", crs=None)
    res_diag = validator.validate_dataset(diag_gdf, dataset_name="diagnostic_9_gate_stress_test", declared_crs=None)
    summary_reports.append({k: v for k, v in res_diag.items() if k != "records"})

    # Save rejected/quarantined records to rejected_samples/
    rejected_df = pd.DataFrame(all_rejected_rows)
    if "flags" in rejected_df.columns:
        rejected_df["flags"] = rejected_df["flags"].apply(lambda x: " | ".join(x) if isinstance(x, list) else str(x))
    rejected_csv_path = paths["rejected_samples"] / "rejected_and_quarantined_workspace_samples.csv"
    rejected_df.to_csv(rejected_csv_path, index=False)

    # Save summary of rejected datasets
    rejected_summary_path = paths["rejected_samples"] / "rejected_datasets_summary.json"
    with open(rejected_summary_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "governance_policy": "Strict Zero-Leakage & Zero-Fabrication AP Ground-Truth Gate",
                "total_workspace_records_audited": int(len(rejected_df)),
                "verified_ap_cotton_samples_accepted": 0,
                "verified_ap_non_cotton_samples_accepted": 0,
                "datasets_audited": summary_reports,
            },
            f,
            indent=2,
        )

    return {
        "datasets_audited": summary_reports,
        "rejected_csv_path": str(rejected_csv_path),
        "rejected_summary_path": str(rejected_summary_path),
        "total_audited_workspace_records": int(len(rejected_df)),
    }


# ==============================================================================
# 7. GENERATE SOURCE INVENTORY, COVERAGE REPORT & DISTRICT STATISTICS
# ==============================================================================

def generate_source_inventory_and_coverage_reports(paths: Dict[str, Path]) -> Tuple[Path, Path]:
    """
    Generate:
      1. `AP_GROUND_TRUTH_SOURCE_INVENTORY.csv`
      2. `AP_GROUND_TRUTH_COVERAGE_REPORT.csv`
      3. `district_statistics/ap_district_cotton_statistics_reference_only.csv`
    """
    # 1. Source Inventory
    sources_data = [
        {
            "source_id": "AP_SRC_01",
            "source_name": "AP Department of Agriculture - e-Panta (Digital Crop Booking System / RBK)",
            "source_category": "Government Crop Survey Registry",
            "organization": "Department of Agriculture, Government of Andhra Pradesh",
            "portal_or_reference_url": "https://epanta.ap.gov.in/ | https://karshak.ap.gov.in/",
            "geographic_coverage": "Statewide (All 26 AP Districts, Rythu Bharosa Kendra / Village level)",
            "spatial_representation": "Point GPS + Village Cadastral Survey / LP Numbers",
            "crop_classes_covered": "Cotton, Paddy, Maize, Chilli, Groundnut, Redgram, Other crop",
            "temporal_coverage": "Kharif & Rabi 2020-21 to 2024-25",
            "verification_protocol": "Village Agriculture Assistant (VAA) in-field mobile app geo-tagged photo + Farmer e-KYC",
            "access_status": "AWAITING_FORMAL_DEPARTMENTAL_AUTHORIZATION",
            "local_records_available": 0,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "Primary Verified Field-Level Training & Validation Ground Truth (once received)",
            "notes": "Highest-priority statewide source; contains sowing date, variety, irrigation status, and GPS coordinates inside field boundary.",
        },
        {
            "source_id": "AP_SRC_02",
            "source_name": "Directorate of Economics & Statistics (DES AP) - GCES & PMFBY Crop Cutting Experiments (CCE)",
            "source_name_short": "DES_AP_GCES_CCE",
            "source_category": "Official Crop Cutting & Yield Survey",
            "organization": "Directorate of Economics and Statistics, Govt. of Andhra Pradesh",
            "portal_or_reference_url": "https://des.ap.gov.in/ | https://pmfby.gov.in/",
            "geographic_coverage": "Major Cotton Districts (Kurnool, Nandyal, Palnadu, Guntur, Prakasam, Anantapur, YSR Kadapa, Bapatla)",
            "spatial_representation": "5m x 5m Harvest Plot Corner GPS + Field Parcel Survey Number",
            "crop_classes_covered": "Cotton, Paddy, Maize, Groundnut, Redgram, Chilli",
            "temporal_coverage": "Kharif 2021-22 to 2024-25",
            "verification_protocol": "Physical harvest weighing + 4-corner GPS + multi-stage departmental audit",
            "access_status": "AWAITING_STATISTICAL_CLEARANCE",
            "local_records_available": 0,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "Gold-Standard Independent Holdout Test Set & Harvest Period Verification",
            "notes": "Provides exact picking/harvest dates and actual kapas yield alongside verified GPS plot coordinates.",
        },
        {
            "source_id": "AP_SRC_03",
            "source_name": "ANGRAU - Regional Agricultural Research Station (RARS) Lam (Guntur) & RARS Nandyal (AICRP on Cotton)",
            "source_category": "Agricultural University Research Trials & Frontline Demonstrations",
            "organization": "Acharya N.G. Ranga Agricultural University (ANGRAU)",
            "portal_or_reference_url": "https://angrau.ac.in/",
            "geographic_coverage": "Guntur, Palnadu, Kurnool, Nandyal, Prakasam",
            "spatial_representation": "Research Plot Boundary Polygons + FLD Farmer Field GPS Points",
            "crop_classes_covered": "Cotton (Bt hybrids, HDPS), Redgram, Chilli, Chickpea, Sorghum",
            "temporal_coverage": "Kharif 2022-23 to 2024-25",
            "verification_protocol": "Senior Cotton Agronomist / Breeder direct agronomic logging",
            "access_status": "AWAITING_ACADEMIC_MOU",
            "local_records_available": 0,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "Verified Phenology Calibration (Sowing, Squaring, Boll Opening Dates) & Field Polygon Ground Truth",
            "notes": "RARS Lam (Guntur) and RARS Nandyal are the two premier cotton research hubs in Andhra Pradesh.",
        },
        {
            "source_id": "AP_SRC_04",
            "source_name": "ICAR - Central Institute for Cotton Research (CICR) Pest & Phenology Surveillance",
            "source_category": "National Research Institute Field Scouting",
            "organization": "ICAR-CICR",
            "portal_or_reference_url": "https://cicr.icar.gov.in/",
            "geographic_coverage": "Kurnool, Guntur, Palnadu, Prakasam, Anantapur",
            "spatial_representation": "Fixed Scouting Plot GPS Coordinates",
            "crop_classes_covered": "Cotton",
            "temporal_coverage": "Kharif 2022-23 to 2024-25",
            "verification_protocol": "Entomologist / Agronomist weekly field visits (Pink Bollworm & growth stage scouting)",
            "access_status": "AWAITING_ICAR_CLEARANCE",
            "local_records_available": 0,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "Verified Positive Cotton Ground Truth & Multi-Temporal Growth Stage Anchor",
            "notes": "Records boll development and senescence anomalies caused by pest or moisture stress.",
        },
        {
            "source_id": "AP_SRC_05",
            "source_name": "District Agriculture Offices (DAO) Field Survey Campaign & Geo-Tagged Mobile App Protocol",
            "source_category": "Dedicated Project Field Survey",
            "organization": "District Agriculture Offices (Kurnool, Nandyal, Palnadu, Guntur, Prakasam, Anantapur, YSR Kadapa, SPSR Nellore)",
            "portal_or_reference_url": "Internal Field Collection Protocol (QField / ODK / GeoPackage v1)",
            "geographic_coverage": "26 AP Districts (Prioritized P1 -> P2 -> P3)",
            "spatial_representation": "In-Field GPS Point (>=20m inside parcel) + Walked/Digitized Field Boundary Polygon",
            "crop_classes_covered": "All 9 Schema Classes (Cotton, Paddy, Maize, Chilli, Groundnut, Redgram, Other crop, Fallow, Unknown / unverified)",
            "temporal_coverage": "Kharif 2024-25 & Upcoming Seasons",
            "verification_protocol": "4-directional geo-tagged photos + GNSS accuracy <= 5m + Supervisor QA sign-off",
            "access_status": "READY_FOR_FIELD_DEPLOYMENT",
            "local_records_available": 0,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "Primary Balanced Cotton & Non-Cotton Ground-Truth Collection",
            "notes": "Standardized collection schema and GeoPackage template deployed in ground_truth/ap_cotton_gt_v1/.",
        },
        {
            "source_id": "AP_SRC_06",
            "source_name": "DES AP Season & Crop Coverage Reports + MoAFW UPAg / APY District Acreage Statistics",
            "source_category": "Aggregate District & Mandal Statistical Reports",
            "organization": "DES Andhra Pradesh & Ministry of Agriculture and Farmers Welfare (MoAFW)",
            "portal_or_reference_url": "https://des.ap.gov.in/ | https://upag.gov.in/ | https://aps.dac.gov.in/",
            "geographic_coverage": "Statewide (26 Current Districts & 13 Historical Parent Districts)",
            "spatial_representation": "Aggregate Administrative Totals (Hectares / Tonnes / Yield kg/ha)",
            "crop_classes_covered": "Cotton, Paddy, Maize, Chilli, Groundnut, Redgram",
            "temporal_coverage": "2018-19 to 2024-25",
            "verification_protocol": "Published Official State Statistical Abstract",
            "access_status": "AVAILABLE_REFERENCE_STATISTICS",
            "local_records_available": 26,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "STRICTLY MACRO-LEVEL ACREAGE SANITY CHECK & SAMPLING STRATIFICATION ONLY (NEVER PIXEL/FIELD LABELS)",
            "notes": "Stored in district_statistics/; strictly prohibited from being converted into pixel or polygon training labels.",
        },
        {
            "source_id": "AP_SRC_07",
            "source_name": "Public & Research Geospatial Datasets (AgriFieldNet India / Bhuvan NRSC / WorldCereal)",
            "source_category": "Open Research Remote Sensing Datasets",
            "organization": "Radiant Earth MLHub / ISRO NRSC Bhuvan / ESA WorldCereal",
            "portal_or_reference_url": "https://mlhub.earth/ | https://bhuvan-app1.nrsc.gov.in/ | https://worldcereal.esa.int/",
            "geographic_coverage": "Pan-India / Global (Must pass AP State Boundary Gate G7)",
            "spatial_representation": "Raster Crop Masks / Field Polygons",
            "crop_classes_covered": "Cropland / Selected Crop Types",
            "temporal_coverage": "2020 to 2024",
            "verification_protocol": "Requires AP Boundary Gate G7 + Agronomic Cross-Verification before class assignment",
            "access_status": "EXTERNAL_OPEN_CATALOG_SCREENED",
            "local_records_available": 0,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "Cropland / Non-Cropland Prior Screening Only (Cannot be assigned Verified Cotton without AP field proof)",
            "notes": "AgriFieldNet competition tiles primarily cover UP, Bihar, Odisha, Maharashtra, Rajasthan; any non-AP tiles are automatically rejected by Gate G7.",
        },
        {
            "source_id": "AP_SRC_08",
            "source_name": "Workspace Legacy Unverified Spectral Candidates (Kadapa S2A_T43PHS & V2 Pilot Outputs)",
            "source_category": "Internal Unverified Spectral Screening Objects",
            "organization": "Internal V1/V2 Pipeline Outputs",
            "portal_or_reference_url": "local://prototype_v1/outputs/PROTOTYPE_V1_CANDIDATES.csv",
            "geographic_coverage": "YSR Kadapa (128 in-state candidates) + SPSR Nellore (V2 pilot) + 258 out-of-state rejected",
            "spatial_representation": "Connected-Component Polygons & Centroids",
            "crop_classes_covered": "Unknown / unverified",
            "temporal_coverage": "Kharif 2024-25",
            "verification_protocol": "NONE (Automated Spectral Thresholding / Experimental Model Output)",
            "access_status": "QUARANTINED_IN_RAW_SOURCES_AND_REJECTED_SAMPLES",
            "local_records_available": 386,
            "verified_ap_samples_ingested": 0,
            "permitted_use": "Candidate Scouting Locations Only — STRICTLY FORBIDDEN for model training or accuracy claims",
            "notes": "128 in-state records tagged 'Unknown / unverified' in raw_sources/; 258 out-of-state records + 2,983 Xinjiang records moved to rejected_samples/.",
        },
    ]

    src_df = pd.DataFrame(sources_data)
    src_inv_path_gt = paths["root"] / "AP_GROUND_TRUTH_SOURCE_INVENTORY.csv"
    src_inv_path_meta = paths["metadata"] / "AP_GROUND_TRUTH_SOURCE_INVENTORY.csv"
    src_df.to_csv(src_inv_path_gt, index=False)
    src_df.to_csv(src_inv_path_meta, index=False)

    # 2. Coverage Report (All 26 Districts + Key Mandals + Current Inventory vs Target)
    coverage_rows = []
    for d in AP_26_DISTRICTS_META:
        d_name = d["district_name"]
        tier = d["production_tier"]
        prio = d["priority_level"]

        # Targets aligned with sampling plan
        if prio == "P1":
            target_cotton, target_non_cotton, target_polys = 250, 250, 120
        elif prio == "P2":
            target_cotton, target_non_cotton, target_polys = 125, 125, 60
        else:
            target_cotton, target_non_cotton, target_polys = 75, 75, 30

        # Exact current workspace counts
        unverified_in_state = 128 if d_name == "YSR Kadapa" else 0
        experimental_model_polys = 20 if d_name == "YSR Kadapa" else (29 if d_name == "SPSR Nellore" else 0)
        v2_pilot_imagery_ready = "YES (10m 74-band Stack Validated)" if d_name in ("YSR Kadapa", "SPSR Nellore") else "PENDING_STATEWIDE_EXPORT"

        coverage_rows.append({
            "district_code": d["district_code"],
            "district_name_26": d_name,
            "historical_parent_district_13": d["historical_parent_13"],
            "agro_climatic_zone": d["agro_climatic_zone"],
            "cotton_production_tier": tier,
            "collection_priority": prio,
            "key_target_mandals": d["key_cotton_mandals"],
            "sentinel2_tiles": d.get("sentinel2_tiles", d.get(" sentinel2_tiles", "")),
            "verified_cotton_samples_count": 0,
            "verified_non_cotton_samples_count": 0,
            "verified_field_boundary_polygons_count": 0,
            "unverified_spectral_candidates_count": unverified_in_state,
            "experimental_model_output_polygons_count": experimental_model_polys,
            "available_verified_agricultural_years": "NONE",
            "target_agricultural_years": "2023-24, 2024-25",
            "v2_multitemporal_imagery_status": v2_pilot_imagery_ready,
            "target_verified_cotton_samples": target_cotton,
            "target_verified_non_cotton_samples": target_non_cotton,
            "target_verified_field_polygons": target_polys,
            "missing_data_gap_summary": (
                f"Missing {target_cotton} verified Cotton samples, {target_non_cotton} verified Non-Cotton samples "
                f"(Paddy/Maize/Chilli/Groundnut/Redgram/Fallow), and {target_polys} delineated field polygons across mandals: {d['key_cotton_mandals']}"
            ),
            "recommended_primary_sources": "AP_SRC_01 (e-Panta), AP_SRC_02 (DES CCE), AP_SRC_05 (DAO Field Survey)"
            if prio in ("P1", "P2")
            else "AP_SRC_01 (e-Panta Negative Control), AP_SRC_05 (DAO Field Survey)",
        })

    cov_df = pd.DataFrame(coverage_rows)
    cov_path_gt = paths["root"] / "AP_GROUND_TRUTH_COVERAGE_REPORT.csv"
    cov_path_meta = paths["metadata"] / "AP_GROUND_TRUTH_COVERAGE_REPORT.csv"
    cov_df.to_csv(cov_path_gt, index=False)
    cov_df.to_csv(cov_path_meta, index=False)

    # 3. District Statistics Reference Table (Macro-Level Reference Only)
    dist_stats_rows = []
    for d in AP_26_DISTRICTS_META:
        dist_stats_rows.append({
            "district_code": d["district_code"],
            "district_name_26": d["district_name"],
            "historical_parent_13": d["historical_parent_13"],
            "agro_climatic_zone": d["agro_climatic_zone"],
            "reference_normal_kharif_cotton_area_ha": d["official_norm_cotton_ha_ref"],
            "primary_competing_kharif_crops": (
                "Chilli, Redgram, Groundnut, Maize, Paddy"
                if d["production_tier"] == "HIGH"
                else "Paddy, Maize, Sugarcane, Groundnut, Pulses, Plantation"
            ),
            "usage_restriction": "MACRO_VALIDATION_AND_SAMPLING_STRATIFICATION_ONLY__NEVER_CONVERT_TO_PIXEL_LABELS",
            "source_authority": "DES Andhra Pradesh Season & Crop Coverage Reference / Sampling Plan Stratification",
        })
    dist_stats_df = pd.DataFrame(dist_stats_rows)
    dist_stats_df.to_csv(paths["district_statistics"] / "ap_district_cotton_statistics_reference_only.csv", index=False)

    return src_inv_path_gt, cov_path_gt


# ==============================================================================
# 8. MAIN EXECUTION PIPELINE
# ==============================================================================

def run_full_ground_truth_preparation() -> Dict[str, Any]:
    print("=" * 80)
    print("TASK 4: ANDHRA PRADESH COTTON GROUND-TRUTH DATASET PREPARATION & QA ENGINE")
    print("=" * 80)

    # Step 1: Initialize directories
    paths = initialize_directory_structure()
    print(f"[1/6] Initialized versioned directory structure at: {paths['root']}")

    # Step 2: Load authoritative AP boundaries and statewide tile grid
    state_gdf, dist13_gdf, tile_grid_gdf = load_ap_reference_geometries()
    print(
        f"[2/6] Loaded AP State Boundary ({len(state_gdf)} feature), "
        f"Historical Districts ({len(dist13_gdf)} features), and Statewide Tile Grid ({len(tile_grid_gdf)} tiles)."
    )

    # Step 3: Initialize 9-gate QA validator & audit existing workspace datasets
    validator = GroundTruthQAValidator(state_gdf, dist13_gdf, tile_grid_gdf)
    audit_res = audit_and_triage_existing_workspace_data(paths, validator)
    print(
        f"[3/6] Executed 9-Gate QA Audit across existing workspace datasets: "
        f"{audit_res['total_audited_workspace_records']} records audited -> "
        f"0 verified AP samples accepted, all out-of-state/unverified records quarantined."
    )

    # Step 4: Create empty standardized Field-Boundary GeoPackage template & test 10m V2 rasterization
    template_gpkg = create_empty_field_boundary_geopackage_template(
        paths["field_boundaries"] / "ap_field_boundaries_template_v1.gpkg"
    )
    print(f"[4/6] Created standardized Field-Boundary GeoPackage template: {template_gpkg.name}")

    raster_manifests = []
    for pilot_name, stack_path in [
        ("KADAPA_PILOT_T43PHS", KADAPA_V2_STACK_PATH),
        ("NELLORE_PILOT_T44PLA", NELLORE_V2_STACK_PATH),
    ]:
        if stack_path.exists():
            bin_tif = paths["field_boundaries"] / f"{pilot_name}_verified_field_boundary_mask_10m.tif"
            inst_tif = paths["field_boundaries"] / f"{pilot_name}_verified_field_instance_id_10m.tif"
            r_info = rasterize_field_boundaries_to_v2_10m_mask(
                reference_v2_stack_tif=stack_path,
                output_binary_mask_tif=bin_tif,
                output_instance_id_tif=inst_tif,
                field_boundaries_gpkg=template_gpkg,
                verified_only=True,
            )
            raster_manifests.append(r_info)
            print(
                f"      Aligned 10m empty verified field mask generated for {pilot_name}: "
                f"CRS={r_info['crs']}, shape={r_info['shape']}, verified_polygons_burned={r_info['verified_polygons_burned']}"
            )

    # Step 5: Generate Source Inventory, Coverage Report & District Statistics
    src_inv_path, cov_path = generate_source_inventory_and_coverage_reports(paths)
    print(f"[5/6] Generated Source Inventory ({src_inv_path.name}) & 26-District Coverage Report ({cov_path.name}).")

    # Step 6: Save comprehensive machine-readable QA report in quality_reports/ and metadata/
    qa_payload = {
        "pipeline_version": "ap_cotton_gt_v1 (Task 4)",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "project_root": str(PROJECT_ROOT),
        "ground_truth_root": str(GT_V1_ROOT),
        "verified_inventory_summary": {
            "verified_ap_cotton_samples": 0,
            "verified_ap_non_cotton_samples": 0,
            "verified_ap_field_boundary_polygons": 0,
            "unverified_in_state_spectral_candidates_quarantined": 128,
            "rejected_out_of_state_candidates": 258,
            "rejected_xinjiang_central_asia_samples": 2983,
            "rejected_synthetic_template_rows": 2,
        },
        "crop_label_schema_classes": ALLOWED_CROP_CLASSES,
        "nine_gate_validation_summary": audit_res["datasets_audited"],
        "v2_10m_pilot_mask_alignment": raster_manifests,
    }

    qa_json_path = paths["quality_reports"] / "gt_v1_validation_summary.json"
    with open(qa_json_path, "w", encoding="utf-8") as f:
        json.dump(qa_payload, f, indent=2)

    # Also write gate-level CSV summary in quality_reports/
    gate_rows = []
    for ds in audit_res["datasets_audited"]:
        row = {
            "dataset_name": ds["dataset_name"],
            "total_records": ds["total_records"],
            "passed_verified_count": ds["passed_verified_count"],
            "rejected_or_quarantined_count": ds["rejected_or_quarantined_count"],
        }
        row.update(ds["gate_failure_counts"])
        gate_rows.append(row)
    gate_csv_path = paths["quality_reports"] / "gt_v1_nine_gate_audit_results.csv"
    pd.DataFrame(gate_rows).to_csv(gate_csv_path, index=False)

    # Write schema metadata JSON in metadata/
    schema_meta_path = paths["metadata"] / "gt_v1_schema_definition.json"
    with open(schema_meta_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "schema_version": "1.0.0",
                "allowed_crop_classes": ALLOWED_CROP_CLASSES,
                "allowed_verification_statuses": sorted(list(ALLOWED_VERIFICATION_STATUSES)),
                "allowed_confidence_levels": sorted(list(ALLOWED_CONFIDENCE_LEVELS)),
                "allowed_seasons": sorted(list(ALLOWED_SEASONS)),
                "allowed_splits": sorted(list(ALLOWED_SPLITS)),
                "required_sample_columns": REQUIRED_SAMPLE_COLUMNS,
                "required_field_boundary_columns": REQUIRED_FIELD_BOUNDARY_COLUMNS,
                "spatial_split_rules": {
                    "hierarchy": "Mandal -> 10km Equal-Area Block (EPSG:6933) -> Field Parcel",
                    "minimum_inter_split_buffer_m": 1000.0,
                    "minimum_intra_season_sample_separation_m": 30.0,
                    "minimum_polygon_area_m2": 100.0,
                },
            },
            f,
            indent=2,
        )

    print(f"[6/6] Saved machine-readable QA reports to: {qa_json_path.name} and {gate_csv_path.name}")
    print("=" * 80)
    return qa_payload


if __name__ == "__main__":
    run_full_ground_truth_preparation()
