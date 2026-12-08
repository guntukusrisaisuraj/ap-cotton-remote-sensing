# TASK 109 — LUBBOCK MODEL DIAGNOSTIC, LABEL INTEGRITY AND THRESHOLD AUDIT

## Decision: `FAIL_MODEL_OR_METRIC_IMPLEMENTATION`

### 1. Probability & Class Handling
- `best_model.joblib` `classes_`: `[0, 1]` (positive class `1` at column index `1`).
- Recalculated Validation ROC-AUC: `0.2671` (matches saved `0.2671`).
- Recalculated Test ROC-AUC: `0.3705` (matches saved `0.3705`).
- **Conclusion:** No probability-column bug; Task 108 metrics were computed on the correct positive class.

### 2. Label Mapping & Feature Integrity
- **Label Mapping:** Validated (`1 = Cotton [CDL 2]`, `0 = Other Agricultural Crops [CDL 1..60]`, `255 = Excluded`).
- **Feature Stack:** All 31 features match `feature_schema.json` in exact order, with zero NaNs/Infs and zero constant bands.

### 3. Why the Model Failed Readiness
- Despite high Cotton F1 (`0.9408`) at threshold `0.10`, the model predicts nearly all pixels as cotton (`~99.5%`), yielding **Balanced Accuracy = `0.5010`** and **ROC-AUC = `0.3705`** on the untouched test set.
- Do not deploy for spatial inference until minority-class discrimination and spatial generalization are resolved.
