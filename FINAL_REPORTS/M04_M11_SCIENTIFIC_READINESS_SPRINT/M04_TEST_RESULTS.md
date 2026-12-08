# M04 Test Results

- **Passed:** `8/8` (`0` failed)

| Test ID | Check | Status |
|---|---|---|
| `M04-01` | Valid genuine pilot SAR GeoTIFF | **PASS** |
| `M04-02` | Corrupt SAR raster rejected | **PASS** |
| `M04-03` | Missing VH polarization -> NaN & missing=1.0 | **PASS** |
| `M04-04` | Wrong CRS (EPSG:4326) rejected | **PASS** |
| `M04-05` | Wrong resolution (30m != 10m) rejected | **PASS** |
| `M04-06` | Degenerate/constant raster flagged | **PASS** |
| `M04-07` | Invalid granule metadata rejected | **PASS** |
| `M04-08` | M04->M05/M09 fusion preserves sar_auxiliary_only=True | **PASS** |
