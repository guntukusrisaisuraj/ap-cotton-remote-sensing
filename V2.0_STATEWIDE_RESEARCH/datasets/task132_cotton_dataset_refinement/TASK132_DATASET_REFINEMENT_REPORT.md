# TASK 132 — COTTON DATASET QUALITY IMPROVEMENT & REFINEMENT REPORT

## Decision: `DATASET_QUALITY_IMPROVEMENT_REQUIRED`

- **Multi-Source Inventory:** Audited 7 datasets (AP `R075_C073`, Task 125 candidates, Lubbock `20×20 km`, USDA CDL 2024, Xinjiang, AgriFieldNet India, SICKLE, ESA WorldCereal 2021).
- **Radiometric Finding:** Task 114 Sentinel-2 L2A bands reflect the ESA Processing Baseline >=04.00 `+1000` DN offset (`W1_B04` 1st percentile = `0.1447`). Preserved Task 114 unchanged and logged for future v3 reprocessing.
- **256×256 Chip Grid:** Generated `58` non-overlapping `256×256` spatial chips (`stride=256`, `0` overlapping chips).
- **Safeguard:** External datasets (Lubbock, Xinjiang, SICKLE, AgriFieldNet) remain strictly isolated from AP supervised training.
