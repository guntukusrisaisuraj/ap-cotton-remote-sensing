# Processing Implementation Audit

- `COPERNICUS/S1_GRD` in GEE is already border-noise, thermal-noise, radiometrically calibrated, and terrain-corrected (sigma0 dB).
- `sentinel1_feature_builder.py` and `sentinel1_s2_fusion.py` correctly separate `VV_VH_RATIO_LINEAR` from `VV_MINUS_VH_DB` and preserve NoData (`-9999.0`).
