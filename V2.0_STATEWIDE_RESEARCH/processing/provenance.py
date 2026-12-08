"""Provenance and integrity definitions for AP Cotton V2.0.

Mandatory provenance classifications:
- REAL_SATELLITE_OBSERVATION: Authenticated, calibrated satellite imagery from official sensors (e.g., ESA Sentinel-2 L2A, Copernicus Sentinel-1 GRD).
- SYNTHETIC_TEST_FIXTURE: Artificially created raster or feature datasets generated for algorithm testing and offline development.
- VERIFIED_GROUND_TRUTH: Field-collected, GPS-referenced ground truth crop observations verified within Andhra Pradesh.
- EXPERIMENTAL_MODEL_OUTPUT: Predictions, probabilities, or field polygons output by trained machine learning models.
- UNKNOWN_PROVENANCE: Unverified, unvetted, or missing provenance metadata.

Rules:
- Real-data mode strictly prohibits the execution of inference, evaluation, or polygon extraction using SYNTHETIC_TEST_FIXTURE inputs.
- Synthetic fixtures must be explicitly marked as such across all metadata dictionaries, file tags, and API payloads.
"""
from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional, Union
import json


class DataProvenance(str, Enum):
    """Authoritative provenance classification enum."""
    REAL_SATELLITE_OBSERVATION = "REAL_SATELLITE_OBSERVATION"
    SYNTHETIC_TEST_FIXTURE = "SYNTHETIC_TEST_FIXTURE"
    VERIFIED_GROUND_TRUTH = "VERIFIED_GROUND_TRUTH"
    EXPERIMENTAL_MODEL_OUTPUT = "EXPERIMENTAL_MODEL_OUTPUT"
    UNKNOWN_PROVENANCE = "UNKNOWN_PROVENANCE"


PROVENANCE_ALLOWED_VALUES = {e.value for e in DataProvenance}


def validate_provenance_tag(tag: str) -> str:
    """Validate and return normalized provenance tag string."""
    norm = str(tag).strip().upper()
    if norm not in PROVENANCE_ALLOWED_VALUES:
        raise ValueError(
            f"Invalid provenance tag '{tag}'. Allowed: {sorted(PROVENANCE_ALLOWED_VALUES)}"
        )
    return norm


def inspect_raster_provenance(raster_path: Union[str, Path]) -> str:
    """Inspect raster metadata or sidecar to determine provenance.
    
    Checks:
    1. Sidecar .json metadata (e.g., <raster>.json or parent metadata)
    2. Embedded GDAL metadata if accessible
    3. Filename indicators (e.g., 'synthetic' -> SYNTHETIC_TEST_FIXTURE)
    """
    path = Path(raster_path)
    if not path.exists():
        raise FileNotFoundError(f"Raster does not exist: {path}")

    # Check sidecar JSON
    sidecar = path.with_suffix(".json")
    if sidecar.exists():
        try:
            with open(sidecar, "r", encoding="utf-8") as f:
                meta = json.load(f)
                if "provenance" in meta:
                    return validate_provenance_tag(meta["provenance"])
                if meta.get("is_synthetic") is True:
                    return DataProvenance.SYNTHETIC_TEST_FIXTURE.value
        except Exception:
            pass

    # Check filename patterns
    fname = path.name.lower()
    if "synthetic" in fname or "fixture" in fname:
        return DataProvenance.SYNTHETIC_TEST_FIXTURE.value

    # Check GDAL metadata if rasterio is available
    try:
        import rasterio
        with rasterio.open(path) as src:
            tags = src.tags()
            if "PROVENANCE" in tags:
                return validate_provenance_tag(tags["PROVENANCE"])
            if tags.get("IS_SYNTHETIC", "").upper() == "TRUE":
                return DataProvenance.SYNTHETIC_TEST_FIXTURE.value
    except Exception:
        pass

    return DataProvenance.UNKNOWN_PROVENANCE.value


def assert_real_data_compliance(
    provenance: Union[str, DataProvenance],
    context: str = "Pipeline Step",
    allow_synthetic: bool = False,
) -> None:
    """Assert that the given provenance complies with real-data execution requirements.
    
    Raises:
        ValueError: If real-data mode is active and synthetic or unknown data is encountered.
    """
    val = provenance.value if isinstance(provenance, DataProvenance) else str(provenance).strip().upper()
    if not allow_synthetic:
        if val == DataProvenance.SYNTHETIC_TEST_FIXTURE.value:
            raise ValueError(
                f"[{context}] Real-data compliance failure: SYNTHETIC_TEST_FIXTURE cannot be used in real-data mode."
            )
        if val == DataProvenance.UNKNOWN_PROVENANCE.value:
            raise ValueError(
                f"[{context}] Real-data compliance failure: Input has UNKNOWN_PROVENANCE and cannot be verified as real satellite/field data."
            )
