# Task 38 Spatial Split Strategy

- **Strategy**: Grid-cell-level (`10 km × 10 km` `EPSG:6933`) spatial block split.
- **Train**: `AP_GRID_10K_R075_C073` + additional verified cells.
- **Validation/Test**: `AP_GRID_10K_R041_C038` + held-out cells (zero patch overlap across splits).
