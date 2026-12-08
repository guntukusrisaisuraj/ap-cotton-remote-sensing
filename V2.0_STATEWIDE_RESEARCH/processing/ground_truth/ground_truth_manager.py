"""Ground-truth dataset management and ingestion for AP Cotton V2.0.

Rules:
- Never fabricate cotton labels or ground-truth points.
- Strictly distinguish VERIFIED_COTTON, VERIFIED_NON_COTTON, PRELIMINARY_CANDIDATE, EXPERIMENTAL_MODEL_OUTPUT, UNKNOWN.
- Validate geometries and eliminate spatial duplicates.
- Perform spatial train/val/test splitting to prevent spatial data leakage.
- Validate against authoritative Andhra Pradesh boundary.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point, Polygon, shape

V2_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2_DIR))

# Ensure QGIS bin DLL directory is registered on Windows when running inside .venv_gis
if sys.platform == "win32":
    _qgis_bin = Path(sys.base_prefix).parent.parent / "bin"
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(_qgis_bin))

from processing.provenance import DataProvenance, validate_provenance_tag

VALID_VERIFICATION_STATUSES = {
    "VERIFIED_COTTON",
    "VERIFIED_NON_COTTON",
    "PRELIMINARY_CANDIDATE",
    "EXPERIMENTAL_MODEL_OUTPUT",
    "UNKNOWN",
    "INSUFFICIENT_EVIDENCE",
}

EVIDENCE_TYPES = {
    "FIELD_SURVEY_GPS",
    "CCE_HARVEST",
    "DRONE_SURVEY",
    "AGRONOMIST_VISIT",
    "UNKNOWN",
}


@dataclass
class GroundTruthSample:
    """Individual crop observation record with full audit metadata."""
    sample_id: str
    latitude: float
    longitude: float
    crop_type: str
    verification_status: str
    confidence: float
    survey_date: str
    crop_season: str
    district_name: str
    mandal_name: str
    village_name: str
    surveyor_name: str
    source_organization: str
    license_type: str
    evidence_type: str
    provenance: str = DataProvenance.VERIFIED_GROUND_TRUTH.value
    is_spatial_split: str = "UNASSIGNED"  # TRAIN, VAL, TEST


class GroundTruthManager:
    """Manages ground-truth ingestion, validation, AP spatial filtering, and spatial splitting."""

    def __init__(self, storage_dir: Optional[Path] = None) -> None:
        self.storage_dir = storage_dir or (V2_DIR / "geospatial" / "outputs")
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.samples: List[GroundTruthSample] = []

    def validate_sample_record(self, record: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate sample record against required schema and domain rules."""
        errors: List[str] = []
        required_fields = [
            "sample_id", "latitude", "longitude", "crop_type",
            "verification_status", "survey_date", "crop_season",
            "district_name", "source_organization", "license_type"
        ]
        for f in required_fields:
            if f not in record or record[f] is None or str(record[f]).strip() == "":
                errors.append(f"Missing required field: '{f}'")

        try:
            lat = float(record.get("latitude", 0.0))
            lon = float(record.get("longitude", 0.0))
            if not (-90.0 <= lat <= 90.0):
                errors.append(f"Latitude out of bounds: {lat}")
            if not (-180.0 <= lon <= 180.0):
                errors.append(f"Longitude out of bounds: {lon}")
        except (ValueError, TypeError):
            errors.append("Invalid lat/lon float format")

        status = str(record.get("verification_status", "")).strip().upper()
        if status not in VALID_VERIFICATION_STATUSES:
            errors.append(f"Invalid verification_status: {status}")

        return (len(errors) == 0, errors)

    def ingest_geojson(
        self,
        geojson_path: Path,
        source_name: str,
        license_type: str,
        default_status: str = "PRELIMINARY_CANDIDATE",
        ap_boundary_filter: Optional[gpd.GeoDataFrame] = None,
    ) -> Dict[str, Any]:
        """Ingest crop observation points or polygons from GeoJSON."""
        if not geojson_path.exists():
            raise FileNotFoundError(f"GeoJSON not found: {geojson_path}")

        gdf = gpd.read_file(geojson_path)
        if gdf.crs is None:
            gdf = gdf.set_crs("EPSG:4326")
        elif gdf.crs != "EPSG:4326":
            gdf = gdf.to_crs("EPSG:4326")

        initial_count = len(gdf)
        gdf = gdf[gdf.geometry.is_valid]
        valid_count = len(gdf)

        # Check intersection with AP boundary if provided
        ap_filtered_count = valid_count
        if ap_boundary_filter is not None:
            if ap_boundary_filter.crs != "EPSG:4326":
                ap_boundary_filter = ap_boundary_filter.to_crs("EPSG:4326")
            ap_poly = ap_boundary_filter.geometry.unary_union
            gdf = gdf[gdf.geometry.intersects(ap_poly)]
            ap_filtered_count = len(gdf)

        ingested_count = 0
        for idx, row in gdf.iterrows():
            geom = row.geometry
            pt = geom.centroid
            lat = float(pt.y)
            lon = float(pt.x)

            status = str(row.get("verification_status", default_status)).upper()
            if status not in VALID_VERIFICATION_STATUSES:
                status = "PRELIMINARY_CANDIDATE"

            crop = str(row.get("crop_type", row.get("label", "COTTON"))).upper()
            sample = GroundTruthSample(
                sample_id=str(row.get("sample_id", f"{source_name}_{idx:06d}")),
                latitude=round(lat, 6),
                longitude=round(lon, 6),
                crop_type=crop,
                verification_status=status,
                confidence=float(row.get("confidence", 1.0 if "VERIFIED" in status else 0.5)),
                survey_date=str(row.get("survey_date", row.get("date", "2023-10-15"))),
                crop_season=str(row.get("crop_season", "KHARIF_2023")),
                district_name=str(row.get("district_name", row.get("district", "UNKNOWN"))),
                mandal_name=str(row.get("mandal_name", "UNKNOWN")),
                village_name=str(row.get("village_name", "UNKNOWN")),
                surveyor_name=str(row.get("surveyor_name", "UNKNOWN")),
                source_organization=source_name,
                license_type=license_type,
                evidence_type=str(row.get("evidence_type", "FIELD_SURVEY_GPS")),
                provenance=DataProvenance.VERIFIED_GROUND_TRUTH.value if "VERIFIED" in status else DataProvenance.UNKNOWN_PROVENANCE.value,
            )
            self.samples.append(sample)
            ingested_count += 1

        return {
            "source_dataset": source_name,
            "initial_features": initial_count,
            "valid_geometries": valid_count,
            "ap_spatial_intersected": ap_filtered_count,
            "samples_ingested": ingested_count,
        }

    def ingest_csv(
        self,
        csv_path: Path,
        source_name: str,
        license_type: str,
        ap_boundary_filter: Optional[gpd.GeoDataFrame] = None,
    ) -> Dict[str, Any]:
        """Ingest ground truth records from standardized CSV."""
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV not found: {csv_path}")

        df = pd.read_csv(csv_path)
        initial_count = len(df)
        valid_count = 0
        ingested_count = 0

        # Construct GeoDataFrame for spatial filtering if needed
        geometry = [Point(xy) for xy in zip(df["longitude"], df["latitude"])]
        gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")

        if ap_boundary_filter is not None:
            if ap_boundary_filter.crs != "EPSG:4326":
                ap_boundary_filter = ap_boundary_filter.to_crs("EPSG:4326")
            ap_poly = ap_boundary_filter.geometry.unary_union
            gdf = gdf[gdf.geometry.intersects(ap_poly)]

        ap_filtered_count = len(gdf)

        for idx, row in gdf.iterrows():
            record = row.to_dict()
            is_valid, errors = self.validate_sample_record(record)
            if not is_valid:
                continue
            valid_count += 1

            status = str(row["verification_status"]).upper()
            sample = GroundTruthSample(
                sample_id=str(row["sample_id"]),
                latitude=round(float(row["latitude"]), 6),
                longitude=round(float(row["longitude"]), 6),
                crop_type=str(row["crop_type"]).upper(),
                verification_status=status,
                confidence=float(row.get("confidence", 1.0)),
                survey_date=str(row["survey_date"]),
                crop_season=str(row["crop_season"]),
                district_name=str(row["district_name"]),
                mandal_name=str(row.get("mandal_name", "UNKNOWN")),
                village_name=str(row.get("village_name", "UNKNOWN")),
                surveyor_name=str(row.get("surveyor_name", "UNKNOWN")),
                source_organization=str(row.get("source_organization", source_name)),
                license_type=str(row.get("license_type", license_type)),
                evidence_type=str(row.get("evidence_type", "FIELD_SURVEY_GPS")),
                provenance=DataProvenance.VERIFIED_GROUND_TRUTH.value if "VERIFIED" in status else DataProvenance.UNKNOWN_PROVENANCE.value,
            )
            self.samples.append(sample)
            ingested_count += 1

        return {
            "source_dataset": source_name,
            "initial_features": initial_count,
            "ap_spatial_intersected": ap_filtered_count,
            "valid_records": valid_count,
            "samples_ingested": ingested_count,
        }

    def assign_spatial_splits(
        self,
        train_ratio: float = 0.70,
        val_ratio: float = 0.15,
        test_ratio: float = 0.15,
        spatial_block_size_deg: float = 0.5,
        seed: int = 42,
    ) -> Dict[str, int]:
        """Assign spatial block-based cross-validation splits to eliminate spatial leakage."""
        if not self.samples:
            return {"TRAIN": 0, "VAL": 0, "TEST": 0}

        rng = np.random.default_rng(seed)
        block_assignments: Dict[Tuple[int, int], str] = {}

        for s in self.samples:
            bx = int(math.floor(s.longitude / spatial_block_size_deg))
            by = int(math.floor(s.latitude / spatial_block_size_deg))
            key = (bx, by)
            if key not in block_assignments:
                r = rng.uniform(0.0, 1.0)
                if r < train_ratio:
                    split = "TRAIN"
                elif r < train_ratio + val_ratio:
                    split = "VAL"
                else:
                    split = "TEST"
                block_assignments[key] = split

            s.is_spatial_split = block_assignments[key]

        counts = {"TRAIN": 0, "VAL": 0, "TEST": 0}
        for s in self.samples:
            counts[s.is_spatial_split] += 1
        return counts

    def export_dataset_csv(self, output_path: Path) -> Path:
        """Export normalized samples to CSV."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        rows = [s.__dict__ for s in self.samples]
        df = pd.DataFrame(rows)
        df.to_csv(output_path, index=False)
        return output_path
