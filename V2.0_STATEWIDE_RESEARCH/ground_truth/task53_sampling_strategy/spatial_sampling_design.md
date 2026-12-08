# Spatial Sampling Design

- **Grouping:** `field_id` + `10km` EPSG:6933 spatial blocks.
- **Exclusion Buffer:** >=5 km between training and spatial test blocks.
- **Sparse Districts:** Merge adjacent 10km blocks into regional strata rather than leaking fields.
