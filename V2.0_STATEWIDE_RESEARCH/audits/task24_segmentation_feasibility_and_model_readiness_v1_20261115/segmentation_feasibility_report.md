# Field-Boundary Segmentation Feasibility Report

- **Final Status**: `BLOCKED_INSUFFICIENT_REFERENCE_DATA`
- **Reason**: `0` manually accepted reference polygons in `AP_GRID_10K_R075_C073`, and the `549` Zenodo 7315090 polygons are pre-2022 historical records.
- **Spatial Split Strategy**: Strict grid-cell-level (`10 km × 10 km` `EPSG:6933`) spatial block split to prevent spatial autocorrelation leakage.
