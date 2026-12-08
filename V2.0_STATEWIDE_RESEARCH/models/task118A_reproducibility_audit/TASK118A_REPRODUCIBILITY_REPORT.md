# TASK 118A — TASK 118 REPRODUCIBILITY & INTEGRITY AUDIT

## Final Decision: `PASS_TASK118_REPRODUCIBLE`

- **Execution Audit:** Only one actual execution (`task-7836`, `valid_px = 995,957`) ran and wrote to disk; the `999,687` figure came from an earlier rejected turn and never wrote any file.
- **45-Band GeoTIFF Validation:** `1000×1000`, `EPSG:6933`, `10 m`, exact transform alignment with the 94-band AP stack, zero constant bands.
- **PCA + KMeans Reproducibility:** Re-running `PCA(5, seed=42)` + `KMeans(6, seed=42)` matched `exploratory_cluster_map.tif` on disk with `100%` pixel-for-pixel agreement (`exact_cluster_match_with_disk = True`).
