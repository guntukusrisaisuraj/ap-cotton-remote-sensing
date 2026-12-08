# Spatial Validation Readiness Report (Andhra Pradesh)

1. **Field-ID Grouping:** Group all interior points/pixels by `field_id` so no field spans train and test.
2. **10 km Equal-Area Spatial Blocks:** Partition AP districts into `10 km` EPSG:6933 grid cells for `GroupKFold`.
3. **5 km Exclusion Buffer:** Exclude training fields within `5 km` of validation/test blocks.
4. **Strict Readiness Gate:** Do not construct train/val/test splits from unverified or synthetic records.
