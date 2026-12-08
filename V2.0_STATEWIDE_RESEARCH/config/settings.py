"""Central configuration layer for AP Cotton Detection System V2.0.

Resolves all paths relative to the verified V2.0 root:
    D:\\AgriFieldNet_Project\\Crop_Datasets\\Cotton\\ap_cotton_master_system\\V2.0_STATEWIDE_RESEARCH

Strictly offline-safe: contains no embedded credentials, access tokens, or network calls,
and makes no hardcoded assumptions about administrative unit counts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path
from typing import Any, Dict, FrozenSet, Tuple

from pyproj import CRS


class ConfigurationError(ValueError):
    """Raised when V2.0 configuration values are invalid or unsafe."""


V2_ROOT: Path = Path(__file__).resolve().parent.parent
PROJECT_ROOT: Path = V2_ROOT.parent


# Valid Sentinel-2 L2A Scene Classification Layer (SCL) integer values (0..11)
VALID_SCL_CLASSES: FrozenSet[int] = frozenset(range(0, 12))

# Mandatory excluded SCL classes per scientific specification:
# 0: No data
# 1: Saturated or defective pixels
# 3: Cloud shadows
# 8: Cloud medium probability
# 9: Cloud high probability
# 10: Thin cirrus
# 11: Snow or ice
MANDATORY_EXCLUDED_SCL: FrozenSet[int] = frozenset({0, 1, 3, 8, 9, 10, 11})

# Mandatory retained SCL classes per scientific specification:
# 4: Vegetation
# 5: Bare soils
MANDATORY_RETAINED_SCL: FrozenSet[int] = frozenset({4, 5})


@dataclass(frozen=True)
class SCLMaskPolicy:
    """Scientifically explicit Sentinel-2 Scene Classification Layer (SCL) masking policy.

    Class treatment:
    - Excluded (mandatory): 0 (No Data), 1 (Saturated/Defective), 3 (Cloud Shadows),
      8 (Cloud Medium Prob), 9 (Cloud High Prob), 10 (Thin Cirrus), 11 (Snow/Ice).
    - Retained (mandatory): 4 (Vegetation), 5 (Bare Soils).
    - Configurable:
      - Class 6 (Water): Excluded by default (`include_water=False`) to avoid water bodies
        biasing spectral cotton composites, or retained when `include_water=True`.
      - Class 2 (Dark Area Pixels / topographic cast shadows): Excluded by default
        (`include_dark_area=False`) to prevent shadow-induced reflectance distortion,
        configurable for steep terrain sensitivity tests.
      - Class 7 (Unclassified / low-probability cloud): Excluded by default
        (`include_unclassified=False`) to prevent residual cloud contamination in
        phenological composites.
    """

    include_water: bool = False
    include_dark_area: bool = False
    include_unclassified: bool = False
    custom_excluded_classes: FrozenSet[int] = field(default_factory=lambda: MANDATORY_EXCLUDED_SCL)
    custom_retained_classes: FrozenSet[int] = field(default_factory=lambda: MANDATORY_RETAINED_SCL)

    def __post_init__(self) -> None:
        if not isinstance(self.include_water, bool):
            raise ConfigurationError("include_water must be a boolean")
        if not isinstance(self.include_dark_area, bool):
            raise ConfigurationError("include_dark_area must be a boolean")
        if not isinstance(self.include_unclassified, bool):
            raise ConfigurationError("include_unclassified must be a boolean")

        invalid_exc = set(self.custom_excluded_classes) - VALID_SCL_CLASSES
        invalid_ret = set(self.custom_retained_classes) - VALID_SCL_CLASSES
        if invalid_exc or invalid_ret:
            raise ConfigurationError(f"SCL classes must be in 0..11; invalid: {invalid_exc | invalid_ret}")

        if not MANDATORY_EXCLUDED_SCL.issubset(self.custom_excluded_classes):
            missing = sorted(MANDATORY_EXCLUDED_SCL - set(self.custom_excluded_classes))
            raise ConfigurationError(f"Mandatory excluded SCL classes cannot be removed: {missing}")

        if not MANDATORY_RETAINED_SCL.issubset(self.custom_retained_classes):
            missing = sorted(MANDATORY_RETAINED_SCL - set(self.custom_retained_classes))
            raise ConfigurationError(f"Mandatory retained SCL classes (4=vegetation, 5=bare soil) must be retained: {missing}")

        overlap = set(self.custom_excluded_classes) & set(self.custom_retained_classes)
        if overlap:
            raise ConfigurationError(f"Contradictory SCL configuration; classes in both excluded and retained: {sorted(overlap)}")

    @property
    def retained_classes(self) -> Tuple[int, ...]:
        keep = set(self.custom_retained_classes)
        if self.include_water:
            keep.add(6)
        if self.include_dark_area:
            keep.add(2)
        if self.include_unclassified:
            keep.add(7)
        return tuple(sorted(keep))

    @property
    def excluded_classes(self) -> Tuple[int, ...]:
        keep = set(self.retained_classes)
        return tuple(sorted(VALID_SCL_CLASSES - keep))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "retained_classes": list(self.retained_classes),
            "excluded_classes": list(self.excluded_classes),
            "include_water_class_6": self.include_water,
            "include_dark_area_class_2": self.include_dark_area,
            "include_unclassified_class_7": self.include_unclassified,
            "class_2_treatment": "retained" if self.include_dark_area else "excluded (dark/shadow pixels)",
            "class_6_treatment": "retained" if self.include_water else "excluded (water pixels)",
            "class_7_treatment": "retained" if self.include_unclassified else "excluded (unclassified/low-prob cloud)",
        }


@dataclass(frozen=True)
class BandGroupConfig:
    """Independent Sentinel-2 band grouping preserving native spatial resolution."""

    bands_10m: Tuple[str, ...] = ("B2", "B3", "B4", "B8")
    bands_20m: Tuple[str, ...] = ("B5", "B6", "B7", "B8A", "B11", "B12")
    resolution_10m: float = 10.0
    resolution_20m: float = 20.0

    def __post_init__(self) -> None:
        if tuple(self.bands_10m) != ("B2", "B3", "B4", "B8"):
            raise ConfigurationError(
                f"10m product bands must be exactly ('B2', 'B3', 'B4', 'B8') in order; got {self.bands_10m}"
            )
        if tuple(self.bands_20m) != ("B5", "B6", "B7", "B8A", "B11", "B12"):
            raise ConfigurationError(
                f"20m product bands must be exactly ('B5', 'B6', 'B7', 'B8A', 'B11', 'B12') in order; got {self.bands_20m}"
            )
        if float(self.resolution_10m) != 10.0:
            raise ConfigurationError(f"10m band group native resolution must be 10.0m, got {self.resolution_10m}")
        if float(self.resolution_20m) != 20.0:
            raise ConfigurationError(f"20m band group native resolution must be 20.0m, got {self.resolution_20m}")
        overlap = set(self.bands_10m) & set(self.bands_20m)
        if overlap:
            raise ConfigurationError(f"10m and 20m band groups must be disjoint; overlap: {sorted(overlap)}")

    def bands_for_product(self, product_key: str) -> Tuple[str, ...]:
        if product_key == "10m":
            return self.bands_10m
        if product_key == "20m":
            return self.bands_20m
        raise ConfigurationError(f"Unsupported product_key {product_key!r}; expected '10m' or '20m'")

    def resolution_for_product(self, product_key: str) -> float:
        if product_key == "10m":
            return self.resolution_10m
        if product_key == "20m":
            return self.resolution_20m
        raise ConfigurationError(f"Unsupported product_key {product_key!r}; expected '10m' or '20m'")


@dataclass(frozen=True)
class ProcessingConfig:
    """Central configuration for V2.0 Sentinel-2 processing, geometry, and validation."""

    v2_root: Path = V2_ROOT
    project_root: Path = PROJECT_ROOT
    collection_id: str = "COPERNICUS/S2_SR_HARMONIZED"
    start_date: str = "2024-06-01"
    end_date: str = "2024-12-31"
    max_cloud_Assessment: float = 60.0
    tile_size_meters: float = 10000.0
    grid_crs: str = "EPSG:4326"
    projected_metric_crs: str = "EPSG:32644"
    equal_area_crs: str = "EPSG:6933"
    use_qa60_if_available: bool = True
    band_groups: BandGroupConfig = field(default_factory=BandGroupConfig)
    scl_policy: SCLMaskPolicy = field(default_factory=SCLMaskPolicy)
    database_relpath: str = "database/processing_status.db"
    outputs_relpath: str = "geospatial/outputs"
    state_boundary_path: Path = field(
        default_factory=lambda: PROJECT_ROOT.parent
        / "fast_training"
        / "data"
        / "reference_boundaries"
        / "andhra_pradesh_state_geoboundaries_2021.geojson"
    )
    district_boundary_path: Path = field(
        default_factory=lambda: PROJECT_ROOT.parent
        / "fast_training"
        / "data"
        / "reference_boundaries"
        / "andhra_pradesh_districts_geoboundaries_2021.geojson"
    )

    def __post_init__(self) -> None:
        # Validate path resolution inside V2_ROOT
        v2_resolved = Path(self.v2_root).resolve()
        if not v2_resolved.exists():
            raise ConfigurationError(f"Configured v2_root does not exist: {v2_resolved}")

        # Validate dates
        try:
            d_start = date.fromisoformat(self.start_date)
            d_end = date.fromisoformat(self.end_date)
        except ValueError as exc:
            raise ConfigurationError(f"Invalid ISO date format in configuration: {exc}") from exc
        if d_end < d_start:
            raise ConfigurationError(f"end_date ({self.end_date}) must not precede start_date ({self.start_date})")

        # Validate cloud cover threshold
        if not (0.0 <= float(self.max_cloud_Assessment) <= 100.0):
            raise ConfigurationError(
                f"max_cloud_Assessment must be between 0.0 and 100.0; got {self.max_cloud_Assessment}"
            )

        # Validate tile size
        if float(self.tile_size_meters) <= 0.0:
            raise ConfigurationError(f"tile_size_meters must be positive; got {self.tile_size_meters}")

        # Validate CRS strings via PyProj
        for crs_field, crs_val in (
            ("grid_crs", self.grid_crs),
            ("projected_metric_crs", self.projected_metric_crs),
            ("equal_area_crs", self.equal_area_crs),
        ):
            try:
                parsed = CRS.from_user_input(crs_val)
            except Exception as exc:
                raise ConfigurationError(f"Invalid CRS for {crs_field} ({crs_val!r}): {exc}") from exc
            if crs_field in ("projected_metric_crs", "equal_area_crs") and parsed.is_geographic:
                raise ConfigurationError(
                    f"{crs_field} ({crs_val!r}) must be a projected metric CRS, not geographic degrees"
                )

        if not self.collection_id or not isinstance(self.collection_id, str):
            raise ConfigurationError("collection_id must be a non-empty string")

        # Ensure output & database paths stay inside v2_root
        db_full = (v2_resolved / self.database_relpath).resolve()
        out_full = (v2_resolved / self.outputs_relpath).resolve()
        if v2_resolved not in db_full.parents:
            raise ConfigurationError(f"database_relpath must resolve inside V2.0 workspace: {db_full}")
        if v2_resolved not in out_full.parents and out_full != v2_resolved:
            raise ConfigurationError(f"outputs_relpath must resolve inside V2.0 workspace: {out_full}")

    @property
    def database_path(self) -> Path:
        return (Path(self.v2_root).resolve() / self.database_relpath).resolve()

    @property
    def outputs_dir(self) -> Path:
        return (Path(self.v2_root).resolve() / self.outputs_relpath).resolve()


DEFAULT_CONFIG = ProcessingConfig()


def load_config(overrides: Dict[str, Any] | None = None, json_path: Path | str | None = None) -> ProcessingConfig:
    """Load and validate ProcessingConfig from optional JSON file and dictionary overrides."""
    params: Dict[str, Any] = {}
    if json_path is not None:
        p = Path(json_path)
        if not p.is_file():
            raise ConfigurationError(f"Configuration file not found: {p}")
        loaded = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ConfigurationError("Configuration JSON root must be an object")
        params.update(loaded)
    if overrides:
        params.update(overrides)

    # Reject any attempt to pass credentials or secret keys into configuration
    forbidden_keys = {"api_key", "secret", "token", "password", "private_key", "credentials", "client_secret"}
    found_forbidden = {k for k in params if any(f in k.lower() for f in forbidden_keys)}
    if found_forbidden:
        raise ConfigurationError(f"Credentials or secret keys are prohibited in configuration: {sorted(found_forbidden)}")

    if "scl_policy" in params and isinstance(params["scl_policy"], dict):
        params["scl_policy"] = SCLMaskPolicy(**params["scl_policy"])
    if "band_groups" in params and isinstance(params["band_groups"], dict):
        params["band_groups"] = BandGroupConfig(**params["band_groups"])

    return ProcessingConfig(**params)
