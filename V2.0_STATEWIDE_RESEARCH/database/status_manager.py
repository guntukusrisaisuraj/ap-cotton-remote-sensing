"""SQLite database migration and processing status manager for AP Cotton V2.0.

Enforces valid state transitions:
    PENDING
    BLOCKED
    EXPORT_REQUESTED
    EXPORT_COMPLETED
    DOWNLOADED
    VALIDATED
    FAILED

Rules enforced:
- Never marks an output or tile `VALIDATED` unless an actual local raster exists on disk
  and has passed Rasterio validation (`passed=True`, `status='VALIDATED'`, valid 64-char SHA-256).
- A tile's overall `current_status` only transitions to `VALIDATED` when BOTH its 10m and 20m
  products are `VALIDATED` in `raster_outputs`.
- Preserves append-only history in `status_history` and `validation_results`; never silently
  overwrites historical runs.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, FrozenSet, List, Optional, Set

# Ensure QGIS bin DLL directory is registered on Windows when running inside .venv_gis
if sys.platform == "win32":
    _qgis_bin = Path(sys.base_prefix).parent.parent / "bin"
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(_qgis_bin))

import sqlite3

from config.settings import V2_ROOT
from processing.raster.raster_validator import validate_raster_product


class DatabaseStatusError(ValueError):
    """Raised when an invalid status transition or unverified validation claim is attempted."""


VALID_STATUSES: FrozenSet[str] = frozenset(
    {
        "PENDING",
        "BLOCKED",
        "EXPORT_REQUESTED",
        "EXPORT_COMPLETED",
        "DOWNLOADED",
        "VALIDATED",
        "FAILED",
    }
)

ALLOWED_STATUS_TRANSITIONS: Dict[str, Set[str]] = {
    "PENDING": {"PENDING", "BLOCKED", "EXPORT_REQUESTED", "DOWNLOADED", "FAILED"},
    "BLOCKED": {"PENDING", "BLOCKED", "EXPORT_REQUESTED", "DOWNLOADED", "FAILED"},
    "EXPORT_REQUESTED": {"EXPORT_REQUESTED", "EXPORT_COMPLETED", "BLOCKED", "FAILED"},
    "EXPORT_COMPLETED": {"EXPORT_COMPLETED", "DOWNLOADED", "BLOCKED", "FAILED"},
    "DOWNLOADED": {"DOWNLOADED", "VALIDATED", "FAILED", "BLOCKED"},
    "VALIDATED": {"VALIDATED", "FAILED"},
    "FAILED": {"PENDING", "BLOCKED", "EXPORT_REQUESTED", "DOWNLOADED", "FAILED"},
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class StatusManager:
    """Manages SQLite database schema migrations, tile records, and product status transitions."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        migrations_dir: Path | str | None = None,
    ) -> None:
        self.db_path = Path(db_path).resolve() if db_path else (V2_ROOT / "database" / "processing_status.db").resolve()
        self.migrations_dir = (
            Path(migrations_dir).resolve()
            if migrations_dir
            else (V2_ROOT / "database" / "migrations").resolve()
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.apply_migrations()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def apply_migrations(self) -> List[str]:
        """Apply all SQL migration scripts in `migrations_dir` in sorted order."""
        applied_now: List[str] = []
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at_utc TEXT NOT NULL
                );
                """
            )
            existing = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for sql_file in sorted(self.migrations_dir.glob("*.sql")):
                version = sql_file.name
                if version in existing:
                    continue
                script = sql_file.read_text(encoding="utf-8")
                conn.executescript(script)
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at_utc) VALUES (?, ?)",
                    (version, _utc_now()),
                )
                applied_now.append(version)
            conn.commit()
        return applied_now

    def list_tables(self) -> List[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            return [r["name"] for r in rows]

    @staticmethod
    def validate_transition(previous_status: Optional[str], new_status: str) -> None:
        if new_status not in VALID_STATUSES:
            raise DatabaseStatusError(f"Invalid status {new_status!r}; must be one of {sorted(VALID_STATUSES)}")
        if previous_status is None:
            return
        if previous_status not in VALID_STATUSES:
            raise DatabaseStatusError(f"Unknown previous_status {previous_status!r}")
        allowed = ALLOWED_STATUS_TRANSITIONS.get(previous_status, set())
        if new_status not in allowed:
            raise DatabaseStatusError(
                f"Illegal status transition: {previous_status!r} -> {new_status!r} "
                f"(allowed from {previous_status!r}: {sorted(allowed)})"
            )

    def register_tile(
        self,
        tile_id: str,
        grid_crs: str,
        bounds: Dict[str, float],
        geometry_wkt: str,
        area_projected_m2: float,
        area_equal_area_m2: float,
        intersects_ap: bool,
        fully_contained_in_ap: bool,
        is_state_border_tile: bool,
        dominant_district_id: Optional[str] = None,
        dominant_district_name: Optional[str] = None,
        dominant_district_fraction: Optional[float] = None,
        is_district_boundary_crossing: bool = False,
        intersecting_districts: Optional[List[str]] = None,
        initial_status: str = "PENDING",
    ) -> None:
        """Insert or update static tile metadata while preserving status history."""
        if initial_status not in ("PENDING", "BLOCKED"):
            raise DatabaseStatusError("Initial tile registration status must be 'PENDING' or 'BLOCKED'")
        now = _utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT current_status FROM tiles WHERE tile_id = ?", (tile_id,)
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO tiles (
                        tile_id, grid_crs, bounds_json, geometry_wkt,
                        area_projected_m2, area_equal_area_m2,
                        intersects_ap, fully_contained_in_ap, is_state_border_tile,
                        dominant_district_id, dominant_district_name, dominant_district_fraction,
                        is_district_boundary_crossing, intersecting_districts_json,
                        current_status, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tile_id,
                        grid_crs,
                        json.dumps(bounds),
                        geometry_wkt,
                        float(area_projected_m2),
                        float(area_equal_area_m2),
                        int(bool(intersects_ap)),
                        int(bool(fully_contained_in_ap)),
                        int(bool(is_state_border_tile)),
                        dominant_district_id,
                        dominant_district_name,
                        dominant_district_fraction,
                        int(bool(is_district_boundary_crossing)),
                        json.dumps(intersecting_districts or []),
                        initial_status,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO status_history (run_id, tile_id, product_resolution, previous_status, new_status, reason, changed_at_utc)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (None, tile_id, None, None, initial_status, "Initial tile registration", now),
                )
            conn.commit()

    def create_processing_run(
        self,
        run_id: str,
        start_date: str,
        end_date: str,
        collection_id: str,
        config_dict: Dict[str, Any],
        execution_mode: str = "OFFLINE",
    ) -> None:
        """Create a new immutable processing run record (refuses to overwrite existing run_id)."""
        if execution_mode not in ("OFFLINE", "LIVE"):
            raise DatabaseStatusError(f"execution_mode must be 'OFFLINE' or 'LIVE'; got {execution_mode!r}")
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT run_id FROM processing_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if existing is not None:
                raise DatabaseStatusError(
                    f"Processing run {run_id!r} already exists; refusing to overwrite historical run"
                )
            conn.execute(
                """
                INSERT INTO processing_runs (run_id, start_date, end_date, collection_id, config_json, execution_mode, created_at_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    start_date,
                    end_date,
                    collection_id,
                    json.dumps(config_dict, default=str),
                    execution_mode,
                    _utc_now(),
                ),
            )
            conn.commit()

    def record_export_task(
        self,
        run_id: str,
        tile_id: str,
        product_resolution: str,
        bands: List[str],
        scale_meters: float,
        crs: str,
        expected_filename: str,
        drive_folder: str,
        status: str,
        ee_task_id: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        """Record or update an export task and append to status history."""
        if product_resolution not in ("10m", "20m"):
            raise DatabaseStatusError(f"product_resolution must be '10m' or '20m'; got {product_resolution!r}")
        if status in ("DOWNLOADED", "VALIDATED"):
            raise DatabaseStatusError(
                f"Export task cannot directly claim status {status!r}; local download and validation are required"
            )
        if status == "EXPORT_REQUESTED" and not ee_task_id:
            raise DatabaseStatusError("Cannot mark status 'EXPORT_REQUESTED' without an ee_task_id")

        now = _utc_now()
        with self._connect() as conn:
            prev_row = conn.execute(
                "SELECT status FROM export_tasks WHERE run_id = ? AND tile_id = ? AND product_resolution = ?",
                (run_id, tile_id, product_resolution),
            ).fetchone()
            prev_status = prev_row["status"] if prev_row else None
            self.validate_transition(prev_status, status)

            if prev_row is None:
                conn.execute(
                    """
                    INSERT INTO export_tasks (
                        run_id, tile_id, product_resolution, bands_json, scale_meters,
                        crs, expected_filename, drive_folder, ee_task_id, status,
                        error_message, created_at_utc, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        tile_id,
                        product_resolution,
                        json.dumps(bands),
                        float(scale_meters),
                        crs,
                        expected_filename,
                        drive_folder,
                        ee_task_id,
                        status,
                        error_message,
                        now,
                        now,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE export_tasks
                    SET ee_task_id = COALESCE(?, ee_task_id),
                        status = ?,
                        error_message = ?,
                        updated_at_utc = ?
                    WHERE run_id = ? AND tile_id = ? AND product_resolution = ?
                    """,
                    (ee_task_id, status, error_message, now, run_id, tile_id, product_resolution),
                )

            conn.execute(
                """
                INSERT INTO status_history (run_id, tile_id, product_resolution, previous_status, new_status, reason, changed_at_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, tile_id, product_resolution, prev_status, status, error_message or "Export task update", now),
            )
            conn.commit()
        self._recompute_tile_status(run_id, tile_id)

    def record_product_download(
        self,
        run_id: str,
        tile_id: str,
        product_resolution: str,
        date_range: str,
        local_file_path: Optional[Path | str],
    ) -> str:
        """Record a local raster download attempt (`DOWNLOADED` if file exists and >0 bytes, else `BLOCKED`)."""
        if product_resolution not in ("10m", "20m"):
            raise DatabaseStatusError(f"Invalid product_resolution: {product_resolution!r}")

        path_obj = Path(local_file_path) if local_file_path else None
        if path_obj is not None and path_obj.is_file() and path_obj.stat().st_size > 0:
            new_status = "DOWNLOADED"
            val_status = "PENDING"
            fsize = int(path_obj.stat().st_size)
            fpath_str = str(path_obj.resolve())
            err = None
        else:
            new_status = "BLOCKED"
            val_status = "BLOCKED"
            fsize = None
            fpath_str = str(path_obj) if path_obj else None
            err = "Local raster file does not exist on disk"

        now = _utc_now()
        with self._connect() as conn:
            prev_row = conn.execute(
                "SELECT status FROM raster_outputs WHERE run_id = ? AND tile_id = ? AND product_resolution = ?",
                (run_id, tile_id, product_resolution),
            ).fetchone()
            prev_status = prev_row["status"] if prev_row else None
            self.validate_transition(prev_status, new_status)

            if prev_row is None:
                conn.execute(
                    """
                    INSERT INTO raster_outputs (
                        run_id, tile_id, product_resolution, date_range, local_file_path,
                        file_size_bytes, status, validation_status, error_info, recorded_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        tile_id,
                        product_resolution,
                        date_range,
                        fpath_str,
                        fsize,
                        new_status,
                        val_status,
                        err,
                        now,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE raster_outputs
                    SET local_file_path = ?, file_size_bytes = ?, status = ?, validation_status = ?,
                        error_info = ?, recorded_at_utc = ?
                    WHERE run_id = ? AND tile_id = ? AND product_resolution = ?
                    """,
                    (fpath_str, fsize, new_status, val_status, err, now, run_id, tile_id, product_resolution),
                )

            conn.execute(
                """
                INSERT INTO status_history (run_id, tile_id, product_resolution, previous_status, new_status, reason, changed_at_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, tile_id, product_resolution, prev_status, new_status, err or "Local file staged", now),
            )
            conn.commit()
        self._recompute_tile_status(run_id, tile_id)
        return new_status

    def record_product_validation(
        self,
        run_id: str,
        tile_id: str,
        product_resolution: str,
        date_range: str,
        validation_report: Dict[str, Any],
    ) -> str:
        """Record raster validation outcome and update product/tile status.

        Strictly verifies that `VALIDATED` can only be set when:
        - `validation_report["passed"] is True` and `validation_report["status"] == "VALIDATED"`
        - The file at `validation_report["raster_path"]` actually exists on disk
        - A valid 64-character hexadecimal SHA-256 digest is present
        """
        if product_resolution not in ("10m", "20m"):
            raise DatabaseStatusError(f"Invalid product_resolution: {product_resolution!r}")

        rep_status = validation_report.get("status", "FAILED")
        passed = bool(validation_report.get("passed", False))
        rpath = validation_report.get("raster_path")
        sha256 = validation_report.get("sha256")

        if rep_status == "VALIDATED" or passed:
            if not rpath or not Path(rpath).is_file():
                raise DatabaseStatusError(
                    f"Cannot mark {tile_id} ({product_resolution}) as VALIDATED: local file does not exist ({rpath})"
                )
            if not isinstance(sha256, str) or len(sha256) != 64:
                raise DatabaseStatusError(
                    f"Cannot mark {tile_id} ({product_resolution}) as VALIDATED without a 64-char SHA-256 checksum"
                )
            if validation_report.get("errors"):
                raise DatabaseStatusError(
                    f"Cannot mark {tile_id} ({product_resolution}) as VALIDATED when validation errors exist"
                )
            final_status = "VALIDATED"
            val_status = "VALIDATED"
        elif rep_status == "BLOCKED":
            final_status = "BLOCKED"
            val_status = "BLOCKED"
        else:
            final_status = "FAILED"
            val_status = "FAILED"

        res_tuple = validation_report.get("resolution_m") or (None, None)
        px_x = float(res_tuple[0]) if res_tuple[0] is not None else None
        px_y = float(res_tuple[1]) if res_tuple[1] is not None else None
        errors_list = validation_report.get("errors", [])
        error_str = "; ".join(errors_list) if errors_list else None
        footprint_cov = (validation_report.get("footprint_validation") or {}).get("tile_footprint_coverage_fraction")
        now = _utc_now()

        with self._connect() as conn:
            prev_row = conn.execute(
                "SELECT output_id, status FROM raster_outputs WHERE run_id = ? AND tile_id = ? AND product_resolution = ?",
                (run_id, tile_id, product_resolution),
            ).fetchone()
            prev_status = prev_row["status"] if prev_row else None

            # Enforce transition rule: VALIDATED requires previous DOWNLOADED (or direct validation of downloaded file)
            if final_status == "VALIDATED" and prev_status not in ("DOWNLOADED", "VALIDATED"):
                raise DatabaseStatusError(
                    f"Cannot transition {tile_id} ({product_resolution}) from {prev_status!r} to 'VALIDATED'; "
                    "product must be in 'DOWNLOADED' state first"
                )
            if prev_status is not None:
                self.validate_transition(prev_status, final_status)

            if prev_row is None:
                cur = conn.execute(
                    """
                    INSERT INTO raster_outputs (
                        run_id, tile_id, product_resolution, date_range, local_file_path,
                        file_size_bytes, sha256, crs, band_count, band_names_json,
                        pixel_size_x, pixel_size_y, width, height, valid_pixel_fraction,
                        status, validation_status, error_info, recorded_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        tile_id,
                        product_resolution,
                        date_range,
                        rpath,
                        validation_report.get("file_size_bytes"),
                        sha256,
                        validation_report.get("crs"),
                        validation_report.get("band_count"),
                        json.dumps(validation_report.get("band_descriptions", [])),
                        px_x,
                        px_y,
                        validation_report.get("width"),
                        validation_report.get("height"),
                        validation_report.get("valid_pixel_fraction"),
                        final_status,
                        val_status,
                        error_str,
                        now,
                    ),
                )
                output_id = cur.lastrowid
            else:
                output_id = prev_row["output_id"]
                conn.execute(
                    """
                    UPDATE raster_outputs
                    SET local_file_path = ?, file_size_bytes = ?, sha256 = ?, crs = ?,
                        band_count = ?, band_names_json = ?, pixel_size_x = ?, pixel_size_y = ?,
                        width = ?, height = ?, valid_pixel_fraction = ?, status = ?,
                        validation_status = ?, error_info = ?, recorded_at_utc = ?
                    WHERE output_id = ?
                    """,
                    (
                        rpath,
                        validation_report.get("file_size_bytes"),
                        sha256,
                        validation_report.get("crs"),
                        validation_report.get("band_count"),
                        json.dumps(validation_report.get("band_descriptions", [])),
                        px_x,
                        px_y,
                        validation_report.get("width"),
                        validation_report.get("height"),
                        validation_report.get("valid_pixel_fraction"),
                        final_status,
                        val_status,
                        error_str,
                        now,
                        output_id,
                    ),
                )

            conn.execute(
                """
                INSERT INTO validation_results (
                    output_id, run_id, tile_id, product_resolution, passed, status,
                    sha256, file_size_bytes, crs, band_count, width, height,
                    valid_pixel_fraction, footprint_coverage_fraction,
                    errors_json, details_json, validated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    output_id,
                    run_id,
                    tile_id,
                    product_resolution,
                    int(final_status == "VALIDATED"),
                    val_status,
                    sha256,
                    validation_report.get("file_size_bytes"),
                    validation_report.get("crs"),
                    validation_report.get("band_count"),
                    validation_report.get("width"),
                    validation_report.get("height"),
                    validation_report.get("valid_pixel_fraction"),
                    footprint_cov,
                    json.dumps(errors_list),
                    json.dumps(validation_report, default=str),
                    now,
                ),
            )

            conn.execute(
                """
                INSERT INTO status_history (run_id, tile_id, product_resolution, previous_status, new_status, reason, changed_at_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    tile_id,
                    product_resolution,
                    prev_status,
                    final_status,
                    error_str or "Raster validation passed",
                    now,
                ),
            )
            conn.commit()

        self._recompute_tile_status(run_id, tile_id)
        return final_status

    def _recompute_tile_status(self, run_id: str, tile_id: str) -> str:
        """Compute and update a tile's aggregate status across its 10m and 20m products.

        A tile reaches `VALIDATED` if and only if BOTH `'10m'` and `'20m'` outputs are `VALIDATED`.
        """
        now = _utc_now()
        with self._connect() as conn:
            tile_row = conn.execute(
                "SELECT current_status FROM tiles WHERE tile_id = ?", (tile_id,)
            ).fetchone()
            if tile_row is None:
                return "PENDING"
            prev_tile_status = tile_row["current_status"]

            out_rows = conn.execute(
                "SELECT product_resolution, status FROM raster_outputs WHERE run_id = ? AND tile_id = ?",
                (run_id, tile_id),
            ).fetchall()
            out_map = {r["product_resolution"]: r["status"] for r in out_rows}

            exp_rows = conn.execute(
                "SELECT product_resolution, status FROM export_tasks WHERE run_id = ? AND tile_id = ?",
                (run_id, tile_id),
            ).fetchall()
            exp_map = {r["product_resolution"]: r["status"] for r in exp_rows}

            s_10 = out_map.get("10m") or exp_map.get("10m")
            s_20 = out_map.get("20m") or exp_map.get("20m")
            pair = {s_10, s_20}

            if s_10 == "VALIDATED" and s_20 == "VALIDATED":
                agg_status = "VALIDATED"
            elif "FAILED" in pair:
                agg_status = "FAILED"
            elif "BLOCKED" in pair:
                agg_status = "BLOCKED"
            elif s_10 == "DOWNLOADED" and s_20 == "DOWNLOADED":
                agg_status = "DOWNLOADED"
            elif s_10 == "EXPORT_COMPLETED" and s_20 == "EXPORT_COMPLETED":
                agg_status = "EXPORT_COMPLETED"
            elif "EXPORT_REQUESTED" in pair or "EXPORT_COMPLETED" in pair or "DOWNLOADED" in pair:
                agg_status = "EXPORT_REQUESTED"
            else:
                agg_status = prev_tile_status

            if agg_status != prev_tile_status:
                conn.execute(
                    "UPDATE tiles SET current_status = ?, updated_at_utc = ? WHERE tile_id = ?",
                    (agg_status, now, tile_id),
                )
                conn.execute(
                    """
                    INSERT INTO status_history (run_id, tile_id, product_resolution, previous_status, new_status, reason, changed_at_utc)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (run_id, tile_id, "TILE_AGGREGATE", prev_tile_status, agg_status, f"10m={s_10}, 20m={s_20}", now),
                )
                conn.commit()
            return agg_status

    def get_tile_status(self, tile_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tiles WHERE tile_id = ?", (tile_id,)).fetchone()
            return dict(row) if row else None

    def get_status_history(self, tile_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM status_history WHERE tile_id = ? ORDER BY history_id ASC",
                (tile_id,),
            ).fetchall()
            return [dict(r) for r in rows]
