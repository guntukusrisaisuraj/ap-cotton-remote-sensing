"""Live Earth Engine backend adapter and Phase 1B pilot workflow for AP Cotton V2.0.

Enforces strict separation between:
1. Prerequisite verification (`check_pilot_prerequisites`):
   - Verifies authoritative Andhra Pradesh state and district boundaries (`andhra_pradesh_state_geoboundaries_2021.geojson`,
     `andhra_pradesh_districts_geoboundaries_2021.geojson`).
   - Checks whether a verified AP tile grid GeoPackage (`statewide_tile_grid_v2.gpkg` or `statewide_tile_grid.gpkg`)
     exists on disk with unique `tile_id` and valid polygonal geometries intersecting AP.
   - Never invents administrative boundaries or tile geometries: if the tile grid is missing,
     explicitly returns `status='BLOCKED'` and lists the exact missing file.
2. Read-only live Earth Engine probe (`LiveEarthEngineBackendAdapter.verify_connectivity_and_collection`):
   - Initializes Earth Engine (`ee.Initialize(project=...)` or default credentials) in an external
     user-authenticated PowerShell session (never inside the offline sandbox).
   - Never embeds, logs, or prints OAuth tokens or secrets.
   - Queries `COPERNICUS/S2_SR_HARMONIZED` over a verified geometry and date window, reporting
     scene counts, acquisition dates, cloud cover percentages, and band availability (SCL and QA60).
3. Pilot export preparation (`prepare_pilot_exports`):
   - Enforces `MAX_PILOT_TILES = 5` (hard cap).
   - Builds independent `10m` (`B2, B3, B4, B8` at `10.0m`) and `20m` (`B5, B6, B7, B8A, B11, B12` at `20.0m`)
     export task specifications using existing `sentinel2_pipeline` functions.
   - Does NOT submit tasks automatically.
4. User-approved export submission (`submit_approved_pilot_exports`):
   - Requires explicit `user_approved=True` (and CLI `--confirm-submit`).
   - Submits at most 5 tiles (10 tasks: 5 x 10m + 5 x 20m) and records `EXPORT_REQUESTED` in SQLite.
5. Export task monitoring (`poll_pilot_export_tasks`):
   - Queries live Earth Engine task status (`READY`, `RUNNING`, `COMPLETED`, `FAILED`, `CANCELLED`).
   - Updates `export_tasks` to `EXPORT_COMPLETED` when EE finishes, but NEVER marks a product or tile
     `DOWNLOADED` or `VALIDATED` merely because an Earth Engine task completed.
6. Local download staging and Rasterio validation (`recover_and_validate_pilot_rasters`):
   - Recovers local GeoTIFFs via `DownloadAdapter`, runs `validate_raster_product()`, computes genuine
     64-character SHA-256 checksums, and transitions a tile to `VALIDATED` only when BOTH its `10m` and `20m`
     rasters exist locally and pass all Rasterio checks.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import geopandas as gpd
from shapely.geometry.base import BaseGeometry

from config.settings import DEFAULT_CONFIG, ProcessingConfig, V2_ROOT
from database.status_manager import StatusManager
from processing.geometry.geometry_utils import (
    GeometryError,
    check_ap_boundary_containment,
    check_tile_overlaps,
    compute_tile_areas,
    compute_tile_bounds,
    load_authoritative_boundaries,
    select_dominant_district,
    shapely_to_ee_geojson,
    validate_polygon_or_multipolygon,
)
from processing.raster.download_adapter import (
    DownloadAdapter,
    OfflineLocalFixtureRecoveryAdapter,
)
from processing.raster.raster_validator import validate_tile_dual_products
from processing.satellite.sentinel2_pipeline import (
    BANDS_10M,
    BANDS_20M,
    EEBackendAdapter,
    OfflineMockEEAdapter,
    QA60_CIRRUS_CLOUD_BIT,
    QA60_OPAQUE_CLOUD_BIT,
    S2_SR_DEFAULT_FORMAT_OPTIONS,
    S2_SR_EXPORT_DTYPE,
    S2_SR_NODATA_VALUE,
    S2_SR_SCALE_FACTOR,
    S2_SR_VALID_REFLECTANCE_RANGE,
    Sentinel2ProcessingError,
    prepare_tile_processing_plan,
)


MAX_PILOT_TILES: int = 5

DEFAULT_TILE_GRID_CANDIDATE_PATHS: Tuple[Path, ...] = (
    V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg",
    V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid.gpkg",
)


class PilotWorkflowError(RuntimeError):
    """Raised when a Phase 1B pilot safeguard or prerequisite check is violated."""


def check_pilot_prerequisites(
    config: ProcessingConfig = DEFAULT_CONFIG,
    tile_grid_path: Optional[Path | str] = None,
    requested_tile_ids: Optional[Sequence[str]] = None,
    max_pilot_tiles: int = MAX_PILOT_TILES,
) -> Dict[str, Any]:
    """Verify all 5 Phase 1B pilot prerequisites without inventing boundaries or tile geometries.

    Checks:
    1. Authoritative Andhra Pradesh administrative boundary data (`state_boundary_path`, `district_boundary_path`).
    2. Verified AP boundary geometry (non-empty, topologically valid `Polygon`/`MultiPolygon`, projected metric area).
    3. Valid tile grid file intersecting AP (`tile_grid_path` or default candidate paths).
    4. Unique `tile_id` values and valid polygonal geometries for tiles.
    5. Documented pilot area (<= 5 verified AP tiles) and date window (`start_date`..`end_date`).

    Returns a dictionary with `status='READY'` if all 5 prerequisites exist and pass validation,
    or `status='BLOCKED'` with `missing_prerequisites` and `blocking_reasons` if any prerequisite is missing.
    """
    if max_pilot_tiles <= 0 or max_pilot_tiles > MAX_PILOT_TILES:
        raise PilotWorkflowError(
            f"Initial pilot is strictly capped at {MAX_PILOT_TILES} tiles; got max_pilot_tiles={max_pilot_tiles}"
        )
    if requested_tile_ids is not None and len(requested_tile_ids) > MAX_PILOT_TILES:
        raise PilotWorkflowError(
            f"Cannot request {len(requested_tile_ids)} tiles; initial pilot maximum is {MAX_PILOT_TILES} tiles"
        )

    missing_prerequisites: List[str] = []
    blocking_reasons: List[str] = []

    # 1 & 2. Check authoritative AP state and district boundaries
    boundary_res = load_authoritative_boundaries(
        state_path=config.state_boundary_path,
        district_path=config.district_boundary_path,
    )
    boundary_verified = boundary_res["status"] == "READY"
    state_area_info: Optional[Dict[str, float]] = None

    if not boundary_verified:
        for mf in boundary_res.get("missing_files", []):
            missing_prerequisites.append(f"Authoritative boundary file missing: {mf}")
        blocking_reasons.append("Authoritative Andhra Pradesh boundary GeoJSON files are missing.")
    else:
        state_gdf = boundary_res["state_gdf"]
        state_geom = state_gdf.geometry.iloc[0]
        state_area_info = compute_tile_areas(
            geom=state_geom,
            source_crs=str(state_gdf.crs),
            projected_crs=config.projected_metric_crs,
            equal_area_crs=config.equal_area_crs,
        )

    # 3 & 4. Check tile grid file existence and validity (never fabricate a grid)
    resolved_grid_path: Optional[Path] = None
    if tile_grid_path is not None:
        candidate = Path(tile_grid_path).resolve()
        if candidate.is_file():
            resolved_grid_path = candidate
        else:
            missing_prerequisites.append(f"Tile grid file not found at specified path: {candidate}")
            blocking_reasons.append(f"Specified tile grid file does not exist: {candidate}")
    else:
        for cand in DEFAULT_TILE_GRID_CANDIDATE_PATHS:
            if cand.is_file():
                resolved_grid_path = cand.resolve()
                break
        if resolved_grid_path is None:
            checked_str = ", ".join(str(p) for p in DEFAULT_TILE_GRID_CANDIDATE_PATHS)
            missing_prerequisites.append(
                f"Statewide AP tile grid GeoPackage missing (checked: {checked_str})"
            )
            blocking_reasons.append(
                "No verified Andhra Pradesh tile grid GeoPackage exists in V2.0_STATEWIDE_RESEARCH/geospatial/outputs/. "
                "Per project rules, tile geometries must not be invented or fabricated."
            )

    grid_summary: Dict[str, Any] = {
        "tile_grid_exists": resolved_grid_path is not None,
        "tile_grid_path": str(resolved_grid_path) if resolved_grid_path else None,
        "total_tiles": 0,
        "ap_intersecting_tiles": 0,
        "unique_tile_ids": False,
        "selected_pilot_tile_ids": [],
        "selected_pilot_tiles": [],
    }

    if resolved_grid_path is not None and boundary_verified:
        try:
            import pyogrio

            available_layers = [str(row[0]) for row in pyogrio.list_layers(resolved_grid_path)]
            read_kwargs: Dict[str, Any] = {}
            if "statewide_tiles" in available_layers:
                read_kwargs["layer"] = "statewide_tiles"
            grid_gdf = gpd.read_file(resolved_grid_path, **read_kwargs)
            if grid_gdf.crs is None:
                blocking_reasons.append(f"Tile grid {resolved_grid_path} has no CRS defined.")
            elif "tile_id" not in grid_gdf.columns:
                blocking_reasons.append(f"Tile grid {resolved_grid_path} is missing required 'tile_id' column.")
            elif len(grid_gdf) == 0:
                blocking_reasons.append(f"Tile grid {resolved_grid_path} contains 0 tiles.")
            else:
                grid_summary["total_tiles"] = len(grid_gdf)
                unique_ids = grid_gdf["tile_id"].astype(str).nunique() == len(grid_gdf)
                grid_summary["unique_tile_ids"] = bool(unique_ids)
                if not unique_ids:
                    blocking_reasons.append(f"Tile grid {resolved_grid_path} contains duplicate tile_id values.")

                # Validate geometries and filter to AP-intersecting tiles using prepared spatial predicates
                state_gdf = boundary_res["state_gdf"]
                districts_gdf = boundary_res["districts_gdf"]
                eq_crs = config.equal_area_crs
                state_eq_geom = state_gdf.to_crs(eq_crs).union_all()
                import shapely

                shapely.prepare(state_eq_geom)
                grid_eq = grid_gdf if str(grid_gdf.crs) == eq_crs else grid_gdf.to_crs(eq_crs)

                # Filter candidate rows if requested_tile_ids is specified
                if requested_tile_ids is not None:
                    req_set = {str(x) for x in requested_tile_ids}
                    candidate_mask = grid_gdf["tile_id"].astype(str).isin(req_set)
                    sub_gdf = grid_gdf[candidate_mask].copy()
                    sub_eq = grid_eq[candidate_mask].copy()
                else:
                    sub_gdf = grid_gdf
                    sub_eq = grid_eq

                eq_geoms_arr = sub_eq.geometry.to_numpy()
                intersects_flags = shapely.intersects(state_eq_geom, eq_geoms_arr)
                hit_positions = [int(i) for i, flag in enumerate(intersects_flags) if flag]

                ap_tile_ids_all: List[str] = []
                for pos in hit_positions:
                    row_orig = sub_gdf.iloc[pos]
                    tid = str(row_orig["tile_id"])
                    _ = validate_polygon_or_multipolygon(row_orig.geometry, f"tile_{tid}")
                    ap_tile_ids_all.append(tid)

                grid_summary["ap_intersecting_tiles"] = len(ap_tile_ids_all)
                if len(ap_tile_ids_all) == 0:
                    blocking_reasons.append("Zero tiles in the tile grid intersect the verified Andhra Pradesh boundary.")
                else:
                    if requested_tile_ids is not None:
                        found_ids = set(ap_tile_ids_all)
                        missing_ids = [tid for tid in requested_tile_ids if tid not in found_ids]
                        if missing_ids:
                            blocking_reasons.append(
                                f"Requested pilot tile IDs not found or do not intersect AP: {missing_ids}"
                            )
                    # Deterministic selection of at most max_pilot_tiles (<= 5) sorted by tile_id
                    pos_by_tid = {
                        str(sub_gdf.iloc[pos]["tile_id"]): pos for pos in hit_positions
                    }
                    selected_tids = sorted(pos_by_tid.keys())[: min(max_pilot_tiles, MAX_PILOT_TILES)]
                    selected_records: List[Dict[str, Any]] = []
                    t_crs = str(grid_gdf.crs)
                    for tid in selected_tids:
                        pos = pos_by_tid[tid]
                        row_orig = sub_gdf.iloc[pos]
                        geom = validate_polygon_or_multipolygon(row_orig.geometry, f"tile_{tid}")
                        containment = check_ap_boundary_containment(
                            tile_geom=geom,
                            state_geom_or_gdf=state_gdf,
                            tile_crs=t_crs,
                            equal_area_crs=config.equal_area_crs,
                        )
                        dom = select_dominant_district(
                            tile_geom=geom,
                            districts_gdf=districts_gdf,
                            tile_crs=t_crs,
                            equal_area_crs=config.equal_area_crs,
                        )
                        areas = compute_tile_areas(
                            geom=geom,
                            source_crs=t_crs,
                            projected_crs=config.projected_metric_crs,
                            equal_area_crs=config.equal_area_crs,
                        )
                        bounds = compute_tile_bounds(geom, t_crs)
                        has_precomputed_flags = (
                            "fully_contained_in_ap" in row_orig.index
                            and "is_partial_boundary_tile" in row_orig.index
                        )
                        fully_in_ap = (
                            bool(row_orig["fully_contained_in_ap"])
                            if has_precomputed_flags
                            else bool(containment["fully_contained_in_state"])
                        )
                        is_border_tile = (
                            bool(row_orig["is_partial_boundary_tile"])
                            if has_precomputed_flags
                            else bool(containment["is_state_border_tile"])
                        )
                        selected_records.append(
                            {
                                "tile_id": tid,
                                "crs": t_crs,
                                "bounds": bounds,
                                "geometry_wkt": geom.wkt,
                                "area_projected_m2": areas["area_projected_m2"],
                                "area_equal_area_m2": areas["area_equal_area_m2"],
                                "intersects_ap": containment["intersects_state"],
                                "fully_contained_in_ap": fully_in_ap,
                                "is_state_border_tile": is_border_tile,
                                "dominant_district_id": dom["dominant_district_id"],
                                "dominant_district_name": dom["dominant_district_name"],
                                "dominant_district_fraction": dom["dominant_fraction"],
                                "is_district_boundary_crossing": dom["is_boundary_crossing_districts"],
                                "intersecting_districts": dom["intersecting_district_names"],
                            }
                        )
                    grid_summary["selected_pilot_tile_ids"] = [r["tile_id"] for r in selected_records]
                    grid_summary["selected_pilot_tiles"] = selected_records
        except Exception as exc:
            blocking_reasons.append(f"Failed to read or validate tile grid {resolved_grid_path}: {exc}")

    # 5. Documented date window and collection
    date_window_info = {
        "collection_id": config.collection_id,
        "start_date": config.start_date,
        "end_date": config.end_date,
        "max_cloud_pct": float(config.max_cloud_Assessment),
        "max_pilot_tiles_allowed": MAX_PILOT_TILES,
        "products": {
            "10m": {"bands": list(BANDS_10M), "resolution_m": 10.0, "crs": config.projected_metric_crs},
            "20m": {"bands": list(BANDS_20M), "resolution_m": 20.0, "crs": config.projected_metric_crs},
        },
        "scl_policy": config.scl_policy.to_dict(),
    }

    is_ready = (
        boundary_verified
        and resolved_grid_path is not None
        and len(blocking_reasons) == 0
        and len(grid_summary["selected_pilot_tiles"]) > 0
        and len(grid_summary["selected_pilot_tiles"]) <= MAX_PILOT_TILES
    )

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": "READY" if is_ready else "BLOCKED",
        "ready_for_pilot_preparation": is_ready,
        "missing_prerequisites": missing_prerequisites,
        "blocking_reasons": blocking_reasons,
        "boundaries": {
            "status": boundary_res["status"],
            "state_boundary_path": str(config.state_boundary_path),
            "district_boundary_path": str(config.district_boundary_path),
            "state_feature_count": boundary_res.get("state_feature_count", 0),
            "district_feature_count": boundary_res.get("district_feature_count", 0),
            "state_crs": boundary_res.get("state_crs"),
            "district_crs": boundary_res.get("district_crs"),
            "state_area": state_area_info,
        },
        "tile_grid": grid_summary,
        "pilot_design": date_window_info,
    }


class LiveEarthEngineBackendAdapter(EEBackendAdapter):
    """Live Earth Engine Python API adapter for external user-authenticated PowerShell sessions.

    Safety rules:
    - Refuses to initialize inside the offline sandbox unless `allow_live_network=True` is explicitly
      passed by the external CLI runner.
    - Never embeds or prints credentials, private keys, or OAuth tokens.
    - Never submits export tasks unless `allow_export_submission=True` is explicitly enabled.
    """

    def __init__(
        self,
        cloud_project: Optional[str] = None,
        allow_live_network: bool = False,
        allow_export_submission: bool = False,
    ) -> None:
        self.cloud_project = cloud_project or os.environ.get("EE_CLOUD_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.allow_live_network = bool(allow_live_network)
        self.allow_export_submission = bool(allow_export_submission)
        self._ee: Any = None
        self._initialized: bool = False

    def is_live(self) -> bool:
        return self._initialized

    def initialize(self) -> Dict[str, Any]:
        """Initialize the Earth Engine Python API in an authenticated external session."""
        if not self.allow_live_network:
            return {
                "initialized": False,
                "status": "BLOCKED",
                "reason": (
                    "Live network access is disabled by default. Run from an external user-authenticated "
                    "Windows PowerShell session with --enable-live-ee."
                ),
            }
        try:
            import ee  # Imported lazily only when live execution is requested

            if self.cloud_project:
                ee.Initialize(project=self.cloud_project)
            else:
                ee.Initialize()

            api_probe = ee.Number(1).getInfo()
            if api_probe != 1:
                raise PilotWorkflowError(f"Unexpected ee.Number(1).getInfo() response: {api_probe!r}")

            self._ee = ee
            self._initialized = True
            return {
                "initialized": True,
                "status": "READY",
                "cloud_project": self.cloud_project or "(default credentials project)",
                "api_probe_result": api_probe,
            }
        except Exception as exc:
            self._initialized = False
            return {
                "initialized": False,
                "status": "BLOCKED",
                "cloud_project": self.cloud_project,
                "reason": f"Earth Engine initialization failed: {exc}",
            }

    def _require_initialized(self) -> Any:
        if not self._initialized or self._ee is None:
            init_res = self.initialize()
            if not init_res.get("initialized"):
                raise PilotWorkflowError(init_res.get("reason", "Earth Engine is not initialized"))
        return self._ee

    def inspect_collection(self, filter_spec: Dict[str, Any]) -> Dict[str, Any]:
        """Query live `COPERNICUS/S2_SR_HARMONIZED` metadata for a tile geometry and date window."""
        ee = self._require_initialized()
        ee_geom = ee.Geometry(filter_spec["ee_geometry_geojson"])
        collection_id = filter_spec["collection_id"]
        start_date = filter_spec["start_date"]
        end_date = filter_spec["end_date"]
        max_cloud_prop = filter_spec.get("max_cloud_property", "CLOUDY_PIXEL_PERCENTAGE")
        max_cloud_val = float(filter_spec.get("max_cloud_value", 60.0))

        col = (
            ee.ImageCollection(collection_id)
            .filterBounds(ee_geom)
            .filterDate(start_date, end_date)
            .filter(ee.Filter.lte(max_cloud_prop, max_cloud_val))
        )

        scene_count = int(col.size().getInfo())
        if scene_count == 0:
            return {
                "execution_mode": "LIVE_EE",
                "collection_id": collection_id,
                "scene_count": 0,
                "scene_ids": [],
                "acquisition_dates": [],
                "cloud_cover_percentages": [],
                "scl_available": False,
                "qa60_available": False,
                "available_bands": [],
            }

        scene_index_list = col.aggregate_array("system:index").getInfo() or []
        cloud_pct_list = col.aggregate_array(max_cloud_prop).getInfo() or []
        first_bands = col.first().bandNames().getInfo() or []

        # Extract YYYY-MM-DD dates from system:index or system:time_start
        acq_dates: List[str] = []
        for s_id in scene_index_list:
            s_str = str(s_id)
            if len(s_str) >= 8 and s_str[:8].isdigit():
                acq_dates.append(f"{s_str[:4]}-{s_str[4:6]}-{s_str[6:8]}")

        return {
            "execution_mode": "LIVE_EE",
            "collection_id": collection_id,
            "scene_count": scene_count,
            "scene_ids": [str(x) for x in scene_index_list],
            "acquisition_dates": sorted(set(acq_dates)),
            "cloud_cover_percentages": [round(float(c), 2) for c in cloud_pct_list if c is not None],
            "scl_available": "SCL" in first_bands,
            "qa60_available": "QA60" in first_bands,
            "available_bands": [str(b) for b in first_bands],
        }

    def _build_masked_composite_image(
        self,
        export_config: Dict[str, Any],
        filter_spec: Dict[str, Any],
    ) -> Any:
        """Construct the server-side `ee.Image` median composite with SCL and optional QA60 masking,
        explicitly normalized once to `[0, 1]` surface reflectance (`multiply(0.0001)`), cast to
        `float32` (`.toFloat()`), and clipped to the true tile polygon (`clip(ee_geom)`).

        IMPORTANT:
        - Scene-level cloud/SCL and QA60 masks are applied via `.updateMask(combined_mask)` BEFORE `.median()`,
          and `.unmask()` is NEVER called before `.median()` or on the composite image, preventing NoData
          sentinel values from biasing the median or expanding the valid image footprint outside the clipped
          Andhra Pradesh tile geometry (e.g. partial border tile `AP_TILE_R0001_C0015`).
        - Surface reflectance normalization (`multiply(0.0001)`) is applied ONCE on the temporal median
          composite (`col.median().multiply(0.0001).toFloat().clip(ee_geom)`).
        """
        ee = self._require_initialized()
        ee_geom = ee.Geometry(export_config["region_geojson_epsg4326"])
        retained_classes: List[int] = [int(c) for c in export_config["scl_retained_classes"]]
        apply_qa60: bool = bool(export_config.get("qa60_applied", False))
        target_bands: List[str] = [str(b) for b in export_config["bands"]]

        scale_factor = float(export_config.get("reflectance_scale_factor", S2_SR_SCALE_FACTOR))
        if abs(scale_factor - S2_SR_SCALE_FACTOR) > 1e-12:
            raise PilotWorkflowError(
                f"Invalid reflectance_scale_factor={scale_factor}; Sentinel-2 SR requires {S2_SR_SCALE_FACTOR}"
            )
        export_dtype = str(export_config.get("data_type", S2_SR_EXPORT_DTYPE))
        if export_dtype != S2_SR_EXPORT_DTYPE:
            raise PilotWorkflowError(
                f"Invalid export data_type={export_dtype!r}; expected {S2_SR_EXPORT_DTYPE!r}"
            )

        def _mask_scene(img: Any) -> Any:
            scl = img.select("SCL")
            scl_mask = scl.remap(retained_classes, [1] * len(retained_classes), 0).eq(1)
            combined_mask = scl_mask
            if apply_qa60:
                qa60 = img.select("QA60")
                opaque_mask = qa60.bitwiseAnd(1 << QA60_OPAQUE_CLOUD_BIT).eq(0)
                cirrus_mask = qa60.bitwiseAnd(1 << QA60_CIRRUS_CLOUD_BIT).eq(0)
                combined_mask = combined_mask.And(opaque_mask).And(cirrus_mask)
            return img.select(target_bands).updateMask(combined_mask)

        col = (
            ee.ImageCollection(filter_spec["collection_id"])
            .filterBounds(ee_geom)
            .filterDate(filter_spec["start_date"], filter_spec["end_date"])
            .filter(
                ee.Filter.lte(
                    filter_spec.get("max_cloud_property", "CLOUDY_PIXEL_PERCENTAGE"),
                    float(filter_spec.get("max_cloud_value", 60.0)),
                )
            )
            .map(_mask_scene)
        )
        return (
            col.median()
            .multiply(scale_factor)
            .toFloat()
            .clip(ee_geom)
        )

    def submit_export_task(self, export_config: Dict[str, Any]) -> Dict[str, Any]:
        """Stage or submit an Earth Engine export task.

        If `self.allow_export_submission` is False (preparation mode), returns `status='BLOCKED'`
        and `task_submitted_live=False` without starting any task on Earth Engine.
        """
        if not self.allow_export_submission:
            return {
                "execution_mode": "LIVE_PREPARE_ONLY" if self._initialized else "OFFLINE_PREPARE_ONLY",
                "task_submitted_live": False,
                "task_id": None,
                "status": "BLOCKED",
                "reason": (
                    "Export prepared for review only; live submission requires explicit user confirmation "
                    "(--confirm-submit)."
                ),
                "export_config": export_config,
            }

        ee = self._require_initialized()
        filter_spec = export_config.get("_filter_spec")
        if not filter_spec:
            raise PilotWorkflowError("export_config is missing '_filter_spec' required to build live EE image")

        export_dtype = str(export_config.get("data_type", S2_SR_EXPORT_DTYPE))
        if export_dtype != S2_SR_EXPORT_DTYPE:
            raise PilotWorkflowError(
                f"Export configuration data_type must be {S2_SR_EXPORT_DTYPE!r}, got {export_dtype!r}"
            )
        nodata_val = float(export_config.get("nodata_value", S2_SR_NODATA_VALUE))
        if nodata_val != S2_SR_NODATA_VALUE:
            raise PilotWorkflowError(
                f"Export configuration nodata_value must be {S2_SR_NODATA_VALUE}, got {nodata_val}"
            )
        scale_factor = float(export_config.get("reflectance_scale_factor", S2_SR_SCALE_FACTOR))
        if abs(scale_factor - S2_SR_SCALE_FACTOR) > 1e-12:
            raise PilotWorkflowError(
                f"Export configuration reflectance_scale_factor must be {S2_SR_SCALE_FACTOR}, got {scale_factor}"
            )

        raw_fmt_opts = dict(export_config.get("format_options") or {})
        format_options: Dict[str, Any] = {
            "cloudOptimized": bool(raw_fmt_opts.get("cloudOptimized", True)),
            "noData": float(raw_fmt_opts.get("noData", nodata_val)),
        }
        if format_options["noData"] != S2_SR_NODATA_VALUE:
            raise PilotWorkflowError(
                f"formatOptions.noData ({format_options['noData']}) must equal {S2_SR_NODATA_VALUE}"
            )

        composite_img = self._build_masked_composite_image(export_config, filter_spec)
        ee_region = ee.Geometry(export_config["region_geojson_epsg4326"])

        export_kwargs: Dict[str, Any] = {
            "image": composite_img,
            "description": export_config["description"],
            "folder": export_config["drive_folder"],
            "fileNamePrefix": export_config["file_name_prefix"],
            "crs": export_config["crs"],
            "maxPixels": int(export_config.get("max_pixels", int(1e9))),
            "fileFormat": export_config.get("file_format", "GeoTIFF"),
            "formatOptions": format_options,
        }
        if export_config.get("crs_transform") and export_config.get("dimensions"):
            export_kwargs["crsTransform"] = [float(x) for x in export_config["crs_transform"]]
            export_kwargs["dimensions"] = str(export_config["dimensions"])
        else:
            export_kwargs["region"] = ee_region
            export_kwargs["scale"] = float(export_config["scale_meters"])

        task = ee.batch.Export.image.toDrive(**export_kwargs)
        task.start()
        status_info = task.status()
        task_id = str(status_info.get("id") or getattr(task, "id", ""))
        if not task_id:
            raise PilotWorkflowError("Earth Engine task.start() did not return a valid task ID")

        return {
            "execution_mode": "LIVE_EE",
            "task_submitted_live": True,
            "task_id": task_id,
            "ee_state": status_info.get("state", "READY"),
            "status": "EXPORT_REQUESTED",
            "reason": f"Submitted to Earth Engine Drive export queue (task_id={task_id})",
            "export_config": export_config,
        }

    def poll_tasks_by_id(self, task_ids: Sequence[str]) -> Dict[str, Dict[str, Any]]:
        """Query live status of submitted Earth Engine export tasks by task ID."""
        ee = self._require_initialized()
        wanted = {str(t) for t in task_ids if t}
        results: Dict[str, Dict[str, Any]] = {}
        if not wanted:
            return results

        for task in ee.batch.Task.list():
            st = task.status()
            tid = str(st.get("id") or "")
            if tid in wanted:
                results[tid] = {
                    "task_id": tid,
                    "ee_state": str(st.get("state", "UNKNOWN")),
                    "description": st.get("description"),
                    "error_message": st.get("error_message"),
                    "destination_uris": st.get("destination_uris", []),
                }
        return results


def prepare_pilot_exports(
    config: ProcessingConfig,
    adapter: EEBackendAdapter,
    status_manager: StatusManager,
    run_id: str,
    tile_grid_path: Optional[Path | str] = None,
    requested_tile_ids: Optional[Sequence[str]] = None,
    max_pilot_tiles: int = MAX_PILOT_TILES,
    drive_folder: str = "AP_Cotton_V2_Sentinel2_Pilot",
) -> Dict[str, Any]:
    """Prepare (but do NOT submit) at most 5 verified AP tiles for the Phase 1B pilot.

    If prerequisites (e.g., the verified AP tile grid GeoPackage) are missing, immediately
    returns `status='BLOCKED'` without inventing any tiles or submitting any exports.
    """
    if max_pilot_tiles <= 0 or max_pilot_tiles > MAX_PILOT_TILES:
        raise PilotWorkflowError(f"max_pilot_tiles must be between 1 and {MAX_PILOT_TILES}; got {max_pilot_tiles}")

    prereq = check_pilot_prerequisites(
        config=config,
        tile_grid_path=tile_grid_path,
        requested_tile_ids=requested_tile_ids,
        max_pilot_tiles=max_pilot_tiles,
    )
    if prereq["status"] != "READY":
        return {
            "status": "BLOCKED",
            "run_id": run_id,
            "Prerequisites": prereq,
            "prepared_tile_count": 0,
            "tile_plans": [],
            "blocking_reasons": prereq["blocking_reasons"],
        }

    selected_tiles = prereq["tile_grid"]["selected_pilot_tiles"]
    if len(selected_tiles) > MAX_PILOT_TILES:
        raise PilotWorkflowError(f"Refusing to prepare {len(selected_tiles)} tiles; max is {MAX_PILOT_TILES}")

    from shapely import wkt as shapely_wkt

    exec_mode = "LIVE" if adapter.is_live() else "OFFLINE"
    status_manager.create_processing_run(
        run_id=run_id,
        start_date=config.start_date,
        end_date=config.end_date,
        collection_id=config.collection_id,
        config_dict={
            "collection_id": config.collection_id,
            "start_date": config.start_date,
            "end_date": config.end_date,
            "max_cloud_pct": config.max_cloud_Assessment,
            "scl_policy": config.scl_policy.to_dict(),
            "pilot_tile_ids": [t["tile_id"] for t in selected_tiles],
            "drive_folder": drive_folder,
        },
        execution_mode=exec_mode,
    )

    tile_plans: List[Dict[str, Any]] = []
    for t_rec in selected_tiles:
        tid = t_rec["tile_id"]
        geom = shapely_wkt.loads(t_rec["geometry_wkt"])
        status_manager.register_tile(
            tile_id=tid,
            grid_crs=t_rec["crs"],
            bounds=t_rec["bounds"],
            geometry_wkt=t_rec["geometry_wkt"],
            area_projected_m2=t_rec["area_projected_m2"],
            area_equal_area_m2=t_rec["area_equal_area_m2"],
            intersects_ap=t_rec["intersects_ap"],
            fully_contained_in_ap=t_rec["fully_contained_in_ap"],
            is_state_border_tile=t_rec["is_state_border_tile"],
            dominant_district_id=t_rec["dominant_district_id"],
            dominant_district_name=t_rec["dominant_district_name"],
            dominant_district_fraction=t_rec["dominant_district_fraction"],
            is_district_boundary_crossing=t_rec["is_district_boundary_crossing"],
            intersecting_districts=t_rec["intersecting_districts"],
            initial_status="PENDING",
        )

        # Ensure adapter does not submit during preparation
        prev_submit_flag = getattr(adapter, "allow_export_submission", False)
        if hasattr(adapter, "allow_export_submission"):
            setattr(adapter, "allow_export_submission", False)
        try:
            plan = prepare_tile_processing_plan(
                tile_id=tid,
                tile_geom=geom,
                config=config,
                adapter=adapter,
                tile_crs=t_rec["crs"],
            )
        finally:
            if hasattr(adapter, "allow_export_submission"):
                setattr(adapter, "allow_export_submission", prev_submit_flag)

        for prod_key, prod_meta in plan.get("products", {}).items():
            status_manager.record_export_task(
                run_id=run_id,
                tile_id=tid,
                product_resolution=prod_key,
                bands=prod_meta["bands"],
                scale_meters=prod_meta["native_resolution_m"],
                crs=prod_meta["crs"],
                expected_filename=prod_meta["expected_filename"],
                drive_folder=prod_meta["drive_folder"],
                status="BLOCKED",
                ee_task_id=None,
                error_message="Prepared for user review; awaiting explicit user submission approval.",
            )
        tile_plans.append(plan)

    return {
        "status": "PREPARED_AWAITING_USER_SUBMISSION",
        "run_id": run_id,
        "prepared_tile_count": len(tile_plans),
        "max_pilot_tiles_enforced": MAX_PILOT_TILES,
        "tile_plans": tile_plans,
        "Prerequisites": prereq,
    }


def submit_approved_pilot_exports(
    prepared_manifest: Dict[str, Any],
    live_adapter: LiveEarthEngineBackendAdapter,
    status_manager: StatusManager,
    user_approved: bool = False,
) -> Dict[str, Any]:
    """Submit prepared pilot export tasks ONLY after explicit user confirmation (`user_approved=True`)."""
    if not user_approved:
        raise PilotWorkflowError(
            "Refusing to submit Earth Engine export tasks without explicit user approval (user_approved=True)."
        )
    if prepared_manifest.get("status") != "PREPARED_AWAITING_USER_SUBMISSION":
        raise PilotWorkflowError(
            f"Manifest is not in 'PREPARED_AWAITING_USER_SUBMISSION' state (got {prepared_manifest.get('status')!r})"
        )

    tile_plans = prepared_manifest.get("tile_plans", [])
    if len(tile_plans) == 0:
        raise PilotWorkflowError("No prepared tile plans found in manifest.")
    if len(tile_plans) > MAX_PILOT_TILES:
        raise PilotWorkflowError(
            f"Safety cap violation: manifest contains {len(tile_plans)} tiles (maximum allowed is {MAX_PILOT_TILES})."
        )

    if not live_adapter.is_live():
        raise PilotWorkflowError("LiveEarthEngineBackendAdapter must be initialized in a live session before submitting.")

    run_id = prepared_manifest["run_id"]
    live_adapter.allow_export_submission = True
    submitted_records: List[Dict[str, Any]] = []

    from processing.satellite.sentinel2_pipeline import build_export_task_configs
    from shapely import wkt as shapely_wkt

    prereq_tiles = {
        t["tile_id"]: t for t in prepared_manifest["Prerequisites"]["tile_grid"]["selected_pilot_tiles"]
    }

    for plan in tile_plans:
        tid = plan["tile_id"]
        t_rec = prereq_tiles[tid]
        geom = shapely_wkt.loads(t_rec["geometry_wkt"])
        exp_configs = build_export_task_configs(
            tile_id=tid,
            tile_geom=geom,
            composite_spec=plan["composite_spec"],
            config=DEFAULT_CONFIG,
            tile_crs=t_rec["crs"],
        )
        for prod_key in ("10m", "20m"):
            cfg = exp_configs[prod_key]
            cfg["_filter_spec"] = plan["filter_spec"]
            sub_res = live_adapter.submit_export_task(cfg)
            task_id = sub_res.get("task_id")
            status_manager.record_export_task(
                run_id=run_id,
                tile_id=tid,
                product_resolution=prod_key,
                bands=cfg["bands"],
                scale_meters=cfg["scale_meters"],
                crs=cfg["crs"],
                expected_filename=cfg["expected_filename"],
                drive_folder=cfg["drive_folder"],
                status="EXPORT_REQUESTED",
                ee_task_id=task_id,
                error_message=None,
            )
            submitted_records.append(
                {
                    "tile_id": tid,
                    "product_resolution": prod_key,
                    "expected_filename": cfg["expected_filename"],
                    "ee_task_id": task_id,
                    "status": "EXPORT_REQUESTED",
                }
            )

    return {
        "status": "EXPORT_REQUESTED",
        "run_id": run_id,
        "submitted_task_count": len(submitted_records),
        "submitted_tasks": submitted_records,
    }


def update_export_task_statuses_from_ee(
    run_id: str,
    live_adapter: LiveEarthEngineBackendAdapter,
    status_manager: StatusManager,
) -> Dict[str, Any]:
    """Poll Earth Engine task statuses and update `export_tasks` in SQLite.

    Safeguard:
    Even when an Earth Engine task reaches `COMPLETED` on Google servers, this function ONLY
    transitions the task to `EXPORT_COMPLETED`. It NEVER marks a product or tile `DOWNLOADED`
    or `VALIDATED`.
    """
    with status_manager._connect() as conn:
        rows = conn.execute(
            "SELECT tile_id, product_resolution, bands_json, scale_meters, crs, expected_filename, drive_folder, ee_task_id, status "
            "FROM export_tasks WHERE run_id = ?",
            (run_id,),
        ).fetchall()

    task_map = {str(r["ee_task_id"]): dict(r) for r in rows if r["ee_task_id"]}
    live_statuses = live_adapter.poll_tasks_by_id(list(task_map.keys()))
    updated: List[Dict[str, Any]] = []

    for ee_tid, row in task_map.items():
        info = live_statuses.get(ee_tid)
        if not info:
            continue
        ee_state = info["ee_state"]
        if ee_state == "COMPLETED":
            new_db_status = "EXPORT_COMPLETED"
            err_msg = None
        elif ee_state in ("FAILED", "CANCELLED", "CANCEL_REQUESTED"):
            new_db_status = "FAILED"
            err_msg = info.get("error_message") or f"EE task state: {ee_state}"
        else:
            new_db_status = "EXPORT_REQUESTED"
            err_msg = f"EE task state: {ee_state}"

        if new_db_status != row["status"]:
            status_manager.record_export_task(
                run_id=run_id,
                tile_id=row["tile_id"],
                product_resolution=row["product_resolution"],
                bands=json.loads(row["bands_json"]),
                scale_meters=float(row["scale_meters"]),
                crs=row["crs"],
                expected_filename=row["expected_filename"],
                drive_folder=row["drive_folder"],
                status=new_db_status,
                ee_task_id=ee_tid,
                error_message=err_msg,
            )
        updated.append(
            {
                "tile_id": row["tile_id"],
                "product_resolution": row["product_resolution"],
                "ee_task_id": ee_tid,
                "ee_state": ee_state,
                "db_status": new_db_status,
            }
        )

    return {
        "run_id": run_id,
        "polled_task_count": len(updated),
        "tasks": updated,
    }


def recover_and_validate_pilot_tile(
    run_id: str,
    tile_id: str,
    tile_geom: BaseGeometry,
    tile_crs: str,
    expected_10m_filename: str,
    expected_20m_filename: str,
    date_range: str,
    download_adapter: DownloadAdapter,
    status_manager: StatusManager,
    outputs_dir: Path | str,
    expected_raster_crs: str = "EPSG:32644",
) -> Dict[str, Any]:
    """Recover, validate, and record both 10m and 20m products for a pilot tile.

    Safeguards enforced:
    - Refuses to overwrite existing validated raster files in `outputs_dir`.
    - Marks a product `DOWNLOADED` only if the local file exists and has > 0 bytes.
    - Marks a product `VALIDATED` only if `validate_raster_product()` passes all Rasterio checks
      and returns a 64-character SHA-256 checksum.
    - The tile aggregate status in `tiles` reaches `VALIDATED` if and only if BOTH `10m` and `20m`
      products are `VALIDATED`.
    """
    out_dir = Path(outputs_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    results: Dict[str, Any] = {}
    for prod_key, exp_fname in (("10m", expected_10m_filename), ("20m", expected_20m_filename)):
        target_file = out_dir / exp_fname
        if target_file.is_file() and target_file.stat().st_size > 0:
            # Never overwrite an existing downloaded raster file; check if already VALIDATED in DB
            with status_manager._connect() as conn:
                existing_out = conn.execute(
                    "SELECT status FROM raster_outputs WHERE run_id = ? AND tile_id = ? AND product_resolution = ?",
                    (run_id, tile_id, prod_key),
                ).fetchone()
            existing_status = existing_out["status"] if existing_out else None
            if existing_status != "VALIDATED":
                status_manager.record_product_download(
                    run_id=run_id,
                    tile_id=tile_id,
                    product_resolution=prod_key,
                    date_range=date_range,
                    local_file_path=target_file,
                )
            from processing.raster.raster_validator import validate_raster_product

            val_rep = validate_raster_product(
                raster_path=target_file,
                product_key=prod_key,
                tile_geom=tile_geom,
                tile_crs=tile_crs,
                expected_crs=expected_raster_crs,
            )
            final_prod_status = status_manager.record_product_validation(
                run_id=run_id,
                tile_id=tile_id,
                product_resolution=prod_key,
                date_range=date_range,
                validation_report=val_rep,
            )
            results[prod_key] = {
                "product_key": prod_key,
                "status": final_prod_status,
                "local_path": str(target_file),
                "sha256": val_rep.get("sha256"),
                "validation": val_rep,
            }
        else:
            rec = download_adapter.recover_product(
                tile_id=tile_id,
                product_key=prod_key,
                expected_filename=exp_fname,
                destination_dir=out_dir,
                tile_geom=tile_geom,
                tile_crs=tile_crs,
                expected_crs=expected_raster_crs,
            )
            if rec["download_status"] == "DOWNLOADED" and rec.get("local_path"):
                status_manager.record_product_download(
                    run_id=run_id,
                    tile_id=tile_id,
                    product_resolution=prod_key,
                    date_range=date_range,
                    local_file_path=rec["local_path"],
                )
                final_prod_status = status_manager.record_product_validation(
                    run_id=run_id,
                    tile_id=tile_id,
                    product_resolution=prod_key,
                    date_range=date_range,
                    validation_report=rec["validation"],
                )
            elif rec["validation"] is not None:
                # Staged file failed validation before final move
                status_manager.record_product_validation(
                    run_id=run_id,
                    tile_id=tile_id,
                    product_resolution=prod_key,
                    date_range=date_range,
                    validation_report=rec["validation"],
                )
                final_prod_status = "FAILED"
            else:
                status_manager.record_product_download(
                    run_id=run_id,
                    tile_id=tile_id,
                    product_resolution=prod_key,
                    date_range=date_range,
                    local_file_path=None,
                )
                final_prod_status = "BLOCKED"
            results[prod_key] = {
                "product_key": prod_key,
                "status": final_prod_status,
                "local_path": rec.get("local_path"),
                "sha256": rec.get("sha256"),
                "validation": rec.get("validation"),
                "error": rec.get("error"),
            }

    tile_row = status_manager.get_tile_status(tile_id)
    tile_status = tile_row["current_status"] if tile_row else "BLOCKED"
    return {
        "run_id": run_id,
        "tile_id": tile_id,
        "tile_status": tile_status,
        "both_products_validated": tile_status == "VALIDATED",
        "products": results,
    }
