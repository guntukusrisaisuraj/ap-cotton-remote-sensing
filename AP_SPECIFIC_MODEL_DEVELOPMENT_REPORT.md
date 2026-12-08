# AP Specific Cotton Model Development Report

## Status

Infrastructure is implemented; AP specific supervised training and scientific validation are **blocked** because the Ground Truth V2 database contains zero reference records and the six acquisition routes remain unsubmitted. No model was trained and no AP accuracy or acreage metric was fabricated.

## Data readiness

The local pilot has two scene windows. Sentinel 2A T43PHS on 2024 06 16 has a valid 64 by 64 grid; the T44QMD 2024 10 04 pilot window contains 0 valid pixels after nodata/cloud masking. Seven spectral index rasters exist. Three same footprint temporal stacks contain 5, 4 and 4 selected dates. These small windows do not represent statewide coverage. The current AP district derivative is the 2021 14 feature layer; the separate registry lists 26 districts but records geometry as pending. There are 386 existing derived candidate objects, none of which are ground truth. The existing Central Asian Random Forest is preserved for inference only.

Detailed machine readable audit: `phase3_research/outputs/data_readiness_report.json`.

## Ground truth and ingestion

The new empty CSV template captures field geometry, label, season/year/date, source record, label origin, verification method/status, reviewer identity/date, confidence, evidence, license and restrictions. The GeoJSON validator requires polygon geometry, EPSG:4326, unique reference and field IDs, permitted labels/statuses, confidence in [0,1], evidence and research use. Crowdsourced and model predicted labels remain distinguishable and are ineligible for supervised training. Only expert or officially verified cotton/non cotton records may pass the training filter. The V1/V2 databases remain the system of record and are not modified by Phase 3 tooling.

## Feature and training design

The common schema records raw Sentinel 2 surface reflectance bands B2/B3/B4/B5/B8/B8A/B11/B12; indices NDVI, EVI, SAVI, Gao and McFeeters NDWI, NDRE and NDBI; and temporal summaries including means, extrema, variability, AUC, trends and valid observation count. The builder uses existing same footprint v4 rasters, zonal extraction over authorized reference polygons and acquisition dates, provenance carry through, duplicate field rejection, and temporal compatibility checks. Three valid observations are the minimum. The current pilot provides only limited index coverage; unsupported features remain missing and are reported rather than synthesized.

The separate experiment runner provides Random Forest, Extra Trees and scikit learn histogram gradient boosting; XGBoost and LightGBM are detected optionally. Training requires at least 30 verified fields per class and three spatial blocks per class. Group based train/validation/test partitions keep spatial blocks intact. The independent test set is not used for model selection. Each run writes to a new, non existing output directory.

## Evaluation and area

An independent evaluation entry point reports accuracy, class precision/recall/F1, specificity, balanced accuracy, confusion matrix, ROC AUC and PR AUC where supported. It requires frozen test fields with unique IDs. Confidence intervals, district/season metrics and IoU should be added once enough independently referenced fields and polygon matching support them. The area estimation utility refuses missing reference outcomes and requires probability sample strata; it distinguishes candidate mapped area from accuracy adjusted area. No adjusted area is currently estimable.

## Candidate scoring

Current persistence ranks are relative within the pilot. No AP labels exist to standardize weights, estimate correlations, choose thresholds or calibrate probabilities. Candidate scores remain ranking aids only; correlated indices and threshold calibration require AP field references and a locked spatial test design.

## Dashboard integration

The existing master dashboard gains an AP Research Readiness tab. It reads the generated audit JSON and displays the blocked status, reference count, candidate count, index count, submitted request count and district geometry status. The existing dashboard tabs and V1/V2 behavior remain in place.

## Tests and reproducibility

The new four software tests cover spatial block separation, available model families, area guard behavior and blocked training for insufficient data. The existing `fast_training/ap_cotton_system/tests` suite passes 14/14. V1 and V2 SQLite quick checks pass; their SHA 256 hashes were unchanged by audit/tests. Run from `Crop_Datasets/Cotton/fast_training`:

```powershell
& '.\.venv\Scripts\python.exe' '..\ap_cotton_master_system\phase3_research\readiness_audit.py'
& '.\.venv\Scripts\python.exe' -m unittest discover -s '..\ap_cotton_master_system\phase3_research\tests' -v
& '.\.venv\Scripts\python.exe' -m unittest discover -s '.\ap_cotton_system\tests' -v
& '.\.venv\Scripts\python.exe' -m streamlit run '..\ap_cotton_master_system\dashboard\app.py'
```

After authorized references arrive, validate them into a new output folder, inspect the report, build features in a separate run folder, and only run model experiments after the spatial/class support gate passes. Never use Central Asian labels or candidate rankings as AP truth.

## Remaining research work

Obtain authorized, dated, provenance complete AP cotton and non cotton field polygons across multiple spatial blocks and seasons; approve research use; validate the reference file; build and audit the feature table; freeze spatial/district/season holdouts; train separate model versions; evaluate once on untouched references; and conduct probability based area sampling before reporting adjusted area.
