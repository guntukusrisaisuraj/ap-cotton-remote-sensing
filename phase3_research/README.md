# Phase 3 AP cotton research infrastructure

This isolated package consumes authorized AP references and existing Sentinel-2 assets. It never modifies the V1/V2 stores, historical model, candidate IDs, dashboard, or rasters. Run commands from `fast_training` with its project virtual environment.

## Readiness and templates

`python readiness_audit.py` writes a data readiness report and logs under this package. `templates/ap_reference_import_template.csv` is an empty schema template. References can be staged as GeoJSON (geometry in WGS84) with full provenance columns. `validate_references.py INPUT.geojson --out outputs/<run-id>` validates and normalizes only to a new output directory.

## Dataset builder and modeling

`build_training_dataset.py --references VALIDATED.geojson --out outputs/<run-id>` extracts field zonal features from same-footprint v4 rasters, joins only verified cotton/non-cotton labels, and refuses duplicate field/date samples or missing provenance. It reports readiness; no supervised training is run unless its explicit acceptance checks pass. Training and evaluation commands are documented in the phase 3 report and will remain blocked until sufficient independent AP reference groups exist.

The approved common feature schema is in `config/feature_schema.json`. Optional gradient boosters are detected at runtime. No scores from the Central Asian RF are used as AP labels or validation.
