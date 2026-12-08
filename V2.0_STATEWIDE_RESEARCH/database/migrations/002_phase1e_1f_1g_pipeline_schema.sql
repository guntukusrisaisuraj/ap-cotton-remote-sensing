-- AP Cotton Detection System V2.0 - SQLite Database Schema Migration
-- Migration: 002_phase1e_1f_1g_pipeline_schema.sql
-- Adds multi-window export manifest tracking (Phase 1E), locked approval verification,
-- Earth Engine export task registry and append-only polling history (Phase 1F),
-- and local raster download & Rasterio validation tracking (Phase 1G) with explicit
-- 12-state lifecycle enforcement.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS phase1e_manifests (
    manifest_id TEXT PRIMARY KEY,
    manifest_version TEXT NOT NULL,
    manifest_path TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL CHECK (length(manifest_sha256) = 64),
    total_products INTEGER NOT NULL CHECK (total_products >= 0),
    ready_products INTEGER NOT NULL CHECK (ready_products >= 0),
    approval_status TEXT NOT NULL DEFAULT 'AWAITING_APPROVAL' CHECK (
        approval_status IN ('MANIFEST_PREPARED', 'AWAITING_APPROVAL', 'APPROVED', 'REJECTED')
    ),
    approved_by TEXT,
    approved_at_utc TEXT,
    approval_token_sha256 TEXT,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phase1_export_products (
    export_id TEXT PRIMARY KEY,
    manifest_id TEXT NOT NULL REFERENCES phase1e_manifests(manifest_id),
    manifest_sha256 TEXT NOT NULL CHECK (length(manifest_sha256) = 64),
    tile_id TEXT NOT NULL REFERENCES tiles(tile_id),
    district_name TEXT,
    tile_area_epsg6933_ha REAL NOT NULL CHECK (tile_area_epsg6933_ha > 0),
    is_partial_boundary_tile INTEGER NOT NULL CHECK (is_partial_boundary_tile IN (0, 1)),
    temporal_window TEXT NOT NULL CHECK (temporal_window IN ('WINDOW_A', 'WINDOW_B', 'FULL_WINDOW_REF')),
    start_date TEXT NOT NULL,
    end_date_inclusive TEXT NOT NULL,
    end_date_exclusive_ee TEXT NOT NULL,
    product_resolution TEXT NOT NULL CHECK (product_resolution IN ('10m', '20m')),
    bands_json TEXT NOT NULL,
    scale_meters REAL NOT NULL CHECK (scale_meters IN (10.0, 20.0)),
    crs TEXT NOT NULL,
    crs_transform_json TEXT NOT NULL,
    dimensions_str TEXT NOT NULL,
    expected_width INTEGER NOT NULL CHECK (expected_width > 0),
    expected_height INTEGER NOT NULL CHECK (expected_height > 0),
    output_filename TEXT NOT NULL UNIQUE,
    destination_type TEXT NOT NULL,
    destination_folder TEXT NOT NULL,
    suitability_classification TEXT NOT NULL CHECK (
        suitability_classification IN (
            'READY_FOR_EXPORT_PREPARATION',
            'INSUFFICIENT_OBSERVATIONS',
            'REVIEW_REQUIRED',
            'AUTHENTICATION_FAILED',
            'COLLECTION_ACCESS_FAILED',
            'GEOMETRY_ERROR',
            'FAILED'
        )
    ),
    approval_status TEXT NOT NULL DEFAULT 'AWAITING_APPROVAL' CHECK (
        approval_status IN ('MANIFEST_PREPARED', 'AWAITING_APPROVAL', 'APPROVED', 'REJECTED')
    ),
    lifecycle_state TEXT NOT NULL DEFAULT 'AWAITING_APPROVAL' CHECK (
        lifecycle_state IN (
            'MANIFEST_PREPARED',
            'AWAITING_APPROVAL',
            'APPROVED',
            'EXPORT_SUBMITTED',
            'EXPORT_RUNNING',
            'EXPORT_COMPLETED',
            'DOWNLOAD_PENDING',
            'DOWNLOADED',
            'VALIDATING',
            'VALIDATED',
            'VALIDATION_FAILED',
            'DOWNLOAD_FAILED'
        )
    ),
    ee_task_id TEXT,
    ee_task_state TEXT CHECK (
        ee_task_state IS NULL OR ee_task_state IN ('READY', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED', 'UNKNOWN')
    ),
    submission_timestamp_utc TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0 CHECK (retry_count >= 0),
    last_checked_timestamp_utc TEXT,
    local_file_path TEXT,
    local_file_size_bytes INTEGER,
    local_sha256 TEXT,
    valid_pixel_fraction_in_tile REAL,
    error_message TEXT,
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phase1f_task_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    export_id TEXT NOT NULL REFERENCES phase1_export_products(export_id),
    tile_id TEXT NOT NULL,
    temporal_window TEXT NOT NULL,
    product_resolution TEXT NOT NULL,
    ee_task_id TEXT,
    previous_lifecycle_state TEXT,
    new_lifecycle_state TEXT NOT NULL,
    ee_task_state TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    message TEXT,
    recorded_at_utc TEXT NOT NULL
);
