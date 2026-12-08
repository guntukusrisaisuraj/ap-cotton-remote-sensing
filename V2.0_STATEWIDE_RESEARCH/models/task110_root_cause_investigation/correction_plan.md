# Correction Plan (Task 110)

1. **Spatial Cross-Validation:** Replace the single north/south split with spatially blocked K-fold CV (e.g., 4x4 spatial blocks with 1–2 km buffers) so both train and validation span diverse fields.
2. **Balanced Sampling:** Subsample or stratify cotton vs. non-cotton agricultural pixels equally (1:1 or 2:1) during training and validation so minority-class boundaries are learned cleanly.
3. **Regularized Models & Calibration:** Constrain tree depth (`max_depth=4..8`, `min_samples_leaf=20..50`) to prevent memorizing local northern field signatures.
