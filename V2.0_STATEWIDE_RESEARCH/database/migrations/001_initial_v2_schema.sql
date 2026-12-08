-- AP Cotton Detection System V2.0 - SQLite Database Schema
-- Migration: 001_initial_v2_schema.sql
-- Enforces explicit processing states, separate 10m and 20m product tracking,
-- validation provenance, and append-only historical audit trails.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS administrative_units (
    admin_id TEXT PRIMARY KEY,
    admin_name TEXT NOT NULL,
    admin_level TEXT NOT NULL CHECK (admin_level IN ('STATE', 'DISTRICT', 'MANDAL', 'VILLAGE')),
    parent_admin_id TEXT,
    crs TEXT NOT NULL,
    area_equal_area_m2 REAL NOT NULL CHECK (area_equal_area_m2 > 0),
    bbox_json TEXT NOT NULL,
    source_file TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dataset_catalogue (
    dataset_id TEXT PRIMARY KEY,
    dataset_name TEXT NOT NULL,
    category TEXT NOT NULL,
    local_path TEXT NOT NULL,
    format TEXT NOT NULL,
    crs TEXT,
    feature_or_band_count INTEGER,
    sha256 TEXT,
    status TEXT NOT NULL CHECK (status IN ('VERIFIED', 'BLOCKED', 'UNAVAILABLE')),
    notes TEXT,
    recorded_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tiles (
    tile_id TEXT PRIMARY KEY,
    grid_crs TEXT NOT NULL,
    bounds_json TEXT NOT NULL,
    geometry_wkt TEXT NOT NULL,
    area_projected_m2 REAL NOT NULL CHECK (area_projected_m2 > 0),
    area_equal_area_m2 REAL NOT NULL CHECK (area_equal_area_m2 > 0),
    intersects_ap INTEGER NOT NULL CHECK (intersects_ap IN (0, 1)),
    fully_contained_in_ap INTEGER NOT NULL CHECK (fully_contained_in_ap IN (0, 1)),
    is_state_border_tile INTEGER NOT NULL CHECK (is_state_border_tile IN (0, 1)),
    dominant_district_id TEXT,
    dominant_district_name TEXT,
    dominant_district_fraction REAL,
    is_district_boundary_crossing INTEGER NOT NULL CHECK (is_district_boundary_crossing IN (0, 1)),
    intersecting_districts_json TEXT,
    current_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
        current_status IN (
            'PENDING',
            'BLOCKED',
            'EXPORT_REQUESTED',
            'EXPORT_COMPLETED',
            'DOWNLOADED',
            'VALIDATED',
            'FAILED'
        )
    ),
    updated_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS processing_runs (
    run_id TEXT PRIMARY KEY,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    collection_id TEXT NOT NULL,
    config_json TEXT NOT NULL,
    execution_mode TEXT NOT NULL CHECK (execution_mode IN ('OFFLINE', 'LIVE')),
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS satellite_scenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES processing_runs(run_id),
    tile_id TEXT NOT NULL REFERENCES tiles(tile_id),
    scene_id TEXT NOT NULL,
    acquisition_date TEXT,
    cloud_cover_pct REAL,
    scl_available INTEGER NOT NULL CHECK (scl_available IN (0, 1)),
    qa60_available INTEGER NOT NULL CHECK (qa60_available IN (0, 1)),
    qa60_applied INTEGER NOT NULL CHECK (qa60_applied IN (0, 1)),
    recorded_at_utc TEXT NOT NULL,
    UNIQUE(run_id, tile_id, scene_id)
);

CREATE TABLE IF NOT EXISTS export_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES processing_runs(run_id),
    tile_id TEXT NOT NULL REFERENCES tiles(tile_id),
    product_resolution TEXT NOT NULL CHECK (product_resolution IN ('10m', '20m')),
    bands_json TEXT NOT NULL,
    scale_meters REAL NOT NULL CHECK (scale_meters IN (10.0, 20.0)),
    crs TEXT NOT NULL,
    expected_filename TEXT NOT NULL,
    drive_folder TEXT NOT NULL,
    ee_task_id TEXT,
    status TEXT NOT NULL CHECK (
        status IN (
            'PENDING',
            'BLOCKED',
            'EXPORT_REQUESTED',
            'EXPORT_COMPLETED',
            'DOWNLOADED',
            'VALIDATED',
            'FAILED'
        )
    ),
    error_message TEXT,
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    UNIQUE(run_id, tile_id, product_resolution)
);

CREATE TABLE IF NOT EXISTS raster_outputs (
    output_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES processing_runs(run_id),
    tile_id TEXT NOT NULL REFERENCES tiles(tile_id),
    product_resolution TEXT NOT NULL CHECK (product_resolution IN ('10m', '20m')),
    date_range TEXT NOT NULL,
    local_file_path TEXT,
    file_size_bytes INTEGER,
    sha256 TEXT,
    crs TEXT,
    band_count INTEGER,
    band_names_json TEXT,
    pixel_size_x REAL,
    pixel_size_y REAL,
    width INTEGER,
    height INTEGER,
    valid_pixel_fraction REAL,
    status TEXT NOT NULL CHECK (
        status IN (
            'PENDING',
            'BLOCKED',
            'EXPORT_REQUESTED',
            'EXPORT_COMPLETED',
            'DOWNLOADED',
            'VALIDATED',
            'FAILED'
        )
    ),
    validation_status TEXT NOT NULL CHECK (
        validation_status IN ('PENDING', 'BLOCKED', 'VALIDATED', 'FAILED')
    ),
    error_info TEXT,
    recorded_at_utc TEXT NOT NULL,
    UNIQUE(run_id, tile_id, product_resolution)
);

CREATE TABLE IF NOT EXISTS validation_results (
    validation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    output_id INTEGER REFERENCES raster_outputs(output_id),
    run_id TEXT NOT NULL REFERENCES processing_runs(run_id),
    tile_id TEXT NOT NULL REFERENCES tiles(tile_id),
    product_resolution TEXT NOT NULL CHECK (product_resolution IN ('10m', '20m')),
    passed INTEGER NOT NULL CHECK (passed IN (0, 1)),
    status TEXT NOT NULL CHECK (status IN ('BLOCKED', 'VALIDATED', 'FAILED')),
    sha256 TEXT,
    file_size_bytes INTEGER,
    crs TEXT,
    band_count INTEGER,
    width INTEGER,
    height INTEGER,
    valid_pixel_fraction REAL,
    footprint_coverage_fraction REAL,
    errors_json TEXT NOT NULL,
    details_json TEXT NOT NULL,
    validated_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS status_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    tile_id TEXT NOT NULL REFERENCES tiles(tile_id),
    product_resolution TEXT,
    previous_status TEXT,
    new_status TEXT NOT NULL,
    reason TEXT,
    changed_at_utc TEXT NOT NULL
);
