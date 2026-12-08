# High-Resolution Imagery Processing Package

Reusable ingestion, spatial alignment, temporal matching, and QC modules for authorized high-resolution imagery (e.g., PlanetScope 3 m).

- `imagery_ingestion.py`: GeoTIFF & metadata validation (`metadata_schema.json`).
- `spatial_alignment.py`: Reprojection to `EPSG:6933` preserving native resolution.
- `temporal_matching.py`: Metadata matching against Sentinel-2 `W1_JUN_JUL`–`W4_DEC_JAN`.
- `imagery_quality_control.py`: Duplicate and integrity checks.
