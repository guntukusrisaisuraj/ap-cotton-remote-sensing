# TASK 111 — LUBBOCK SPATIAL DATASET RECONSTRUCTION REPORT

## Final Decision: `PARTIAL_INSUFFICIENT_SPATIAL_OR_CLASS_COVERAGE`

- **Spatial Split:** Northern region (`rows 0..499`) split into West (`cols 0..249`, `train`) and East (`cols 750..999`, `val`) with a **5.0 km (`500 px`)** exclusion buffer.
- **Southern Test Set:** Completely untouched (`rows >= 1000`).
- **Training Samples (Balanced):** Cotton = `1`, Non-Cotton Ag = `1`
- **Validation Samples (Natural Prevalence):** Cotton = `4772`, Non-Cotton Ag = `228`
