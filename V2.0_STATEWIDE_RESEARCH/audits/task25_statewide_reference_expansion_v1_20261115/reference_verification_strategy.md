# Reference Verification Strategy

1. Keep machine-generated screening metrics (Task 23) strictly separate from human decisions.
2. Overlay historical Zenodo 7315090 polygons on 2024–2025 PlanetScope 3 m + Sentinel-2 10 m imagery in QGIS.
3. Require explicit human `ACCEPT` / `REJECT` / `NEEDS_FIELD_VERIFICATION` before any mask generation.
