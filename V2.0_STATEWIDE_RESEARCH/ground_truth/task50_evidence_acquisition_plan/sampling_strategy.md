# Sampling Strategy & Spatial Leakage Prevention

- Sample cotton, competing crops (paddy, maize, chilli, groundnut, redgram), and fallow across multiple field sizes and growth stages.
- Distribute samples spatially across the 10km grid cell; group by `field_id` and `10km` block with a `5km` buffer for future train/val/test splits.
