# Task 34 Sentinel-1 + Sentinel-2 Feature Architecture

- Preserves all `74` Sentinel-2 bands.
- Appends `4` SAR features per window (`VV_DB`, `VH_DB`, `VV_VH_RATIO_LINEAR`, `VV_MINUS_VH_DB`) aligned to `EPSG:6933` `10 m`.
