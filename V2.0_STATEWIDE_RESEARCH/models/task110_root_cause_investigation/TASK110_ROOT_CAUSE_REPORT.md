# TASK 110 — LUBBOCK MODEL FAILURE ROOT-CAUSE INVESTIGATION

## Final Status: `ROOT_CAUSE_IDENTIFIED`

### Summary of Findings
- **Label & Raster Alignment:** CRS, transform, and dimensions match (`1066x1075`).
- **Temporal Alignment:** W1–W4 windows align with the 2024 Lubbock cotton season.
- **Spatial Split:** `train` and `val` are both in the northern region (`rows 0..499`), separated from `test` by `5.01 km` (`501 px`).
- **Model Score Distribution:**
  - Train ROC-AUC: `0.9996` (Cotton mean `0.9615` vs Non-Cotton `0.0152`)
  - Val ROC-AUC: `0.2671` (Complement: `0.7329`)
  - Test ROC-AUC: `0.3705` (Complement: `0.6295`)
- **Root Cause:** The unregularized `RandomForest_dNone_n300` memorized local northern field signatures with only 309 non-cotton training pixels, failing to generalize across fields (`ROC-AUC < 0.50` on both val and test).
