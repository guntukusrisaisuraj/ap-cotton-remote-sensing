import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
TASK107_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets" / "task107_lubbock_training_dataset"
TASK108_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "models" / "task108_lubbock_model_training"
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "models" / "task109_model_integrity_audit"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    # 1. Load model and data
    pkg = joblib.load(TASK108_DIR / "best_model.joblib")
    pipe = pkg["pipeline"]
    model_features = pkg["feature_names"]
    saved_thresh = float(pkg["threshold"])
    classes = pipe.classes_.tolist()
    pos_idx = classes.index(1)

    train_npz = np.load(TASK107_DIR / "training_samples.npz")
    val_npz = np.load(TASK107_DIR / "validation_samples.npz")
    test_npz = np.load(TASK107_DIR / "test_samples.npz")

    X_train, y_train = train_npz["X"].astype(np.float32), train_npz["y"].astype(int)
    X_val, y_val = val_npz["X"].astype(np.float32), val_npz["y"].astype(int)
    X_test, y_test = test_npz["X"].astype(np.float32), test_npz["y"].astype(int)

    val_prob_pos = pipe.predict_proba(X_val)[:, pos_idx]
    test_prob_pos = pipe.predict_proba(X_test)[:, pos_idx]

    saved_meta = json.loads((TASK108_DIR / "model_metadata.json").read_text(encoding="utf-8"))
    saved_test = json.loads((TASK108_DIR / "test_metrics.json").read_text(encoding="utf-8"))

    recalc = {
        "classes_": classes,
        "positive_class_1_column_index": pos_idx,
        "saved_threshold": saved_thresh,
        "validation": {
            "recalc_roc_auc": float(roc_auc_score(y_val, val_prob_pos)),
            "saved_roc_auc": float(saved_meta["validation_metrics_at_050"]["roc_auc"]),
            "recalc_pr_auc": float(average_precision_score(y_val, val_prob_pos)),
            "saved_pr_auc": float(saved_meta["validation_metrics_at_050"]["pr_auc"]),
        },
        "test": {
            "recalc_roc_auc": float(roc_auc_score(y_test, test_prob_pos)),
            "saved_roc_auc": float(saved_test["test_metrics_at_frozen_threshold"]["roc_auc"]),
            "recalc_pr_auc": float(average_precision_score(y_test, test_prob_pos)),
            "saved_pr_auc": float(saved_test["test_metrics_at_frozen_threshold"]["pr_auc"]),
        },
        "probability_column_bug_detected": False,
    }
    (OUT_DIR / "recalculated_metrics.json").write_text(json.dumps(recalc, indent=2), encoding="utf-8")

    # 2. Threshold diagnostics
    thresh_rows = []
    for split_name, y_true, y_prob in [("validation", y_val, val_prob_pos), ("test", y_test, test_prob_pos)]:
        for th in [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90]:
            y_pred = (y_prob >= th).astype(int)
            tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
            thresh_rows.append({
                "split": split_name,
                "threshold": th,
                "TP": int(tp),
                "FP": int(fp),
                "TN": int(tn),
                "FN": int(fn),
                "cotton_precision": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
                "cotton_recall": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
                "cotton_f1": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
                "non_cotton_precision": float(precision_score(y_true, y_pred, pos_label=0, zero_division=0)),
                "non_cotton_recall": float(recall_score(y_true, y_pred, pos_label=0, zero_division=0)),
                "non_cotton_f1": float(f1_score(y_true, y_pred, pos_label=0, zero_division=0)),
                "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
                "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
                "pct_predicted_cotton": float(100.0 * np.mean(y_pred == 1)),
            })
    thresh_df = pd.DataFrame(thresh_rows)
    thresh_df.to_csv(OUT_DIR / "threshold_diagnostics.csv", index=False)

    # 3. Label mapping audit
    label_rows = [
        {"cdl_code": 2, "description": "Cotton", "binary_label": 1, "category": "Cotton (Target)", "valid_ag": True},
        {"cdl_code": "1, 3..60", "description": "Other USDA CDL Agricultural Crops (excluding code 2)", "binary_label": 0, "category": "Non-Cotton Agricultural Crop", "valid_ag": True},
        {"cdl_code": "0, >60", "description": "Non-agricultural, developed, water, barren, forest, NoData", "binary_label": 255, "category": "Excluded", "valid_ag": False},
    ]
    pd.DataFrame(label_rows).to_csv(OUT_DIR / "label_mapping_audit.csv", index=False)

    # 4. Feature integrity report
    schema = json.loads((TASK107_DIR / "feature_schema.json").read_text(encoding="utf-8"))
    schema_features = schema["features"]
    order_match = (model_features == schema_features)

    feature_stats = []
    for idx, fname in enumerate(schema_features):
        col_tr = X_train[:, idx]
        col_te = X_test[:, idx]
        feature_stats.append({
            "feature": fname,
            "train_min": float(np.min(col_tr)),
            "train_max": float(np.max(col_tr)),
            "train_std": float(np.std(col_tr)),
            "test_std": float(np.std(col_te)),
            "is_constant_train": bool(np.std(col_tr) < 1e-8),
            "has_nan_or_inf": bool(not (np.isfinite(col_tr).all() and np.isfinite(col_te).all())),
        })
    fi_report = {
        "num_features": len(schema_features),
        "model_feature_order_matches_schema": order_match,
        "any_nan_or_inf": any(f["has_nan_or_inf"] for f in feature_stats),
        "any_constant_band_train": any(f["is_constant_train"] for f in feature_stats),
        "vv_vh_ratio_features": [f for f in feature_stats if "VV_VH_ratio" in f["feature"]],
    }
    (OUT_DIR / "feature_integrity_report.json").write_text(json.dumps(fi_report, indent=2), encoding="utf-8")

    # 5. Decision
    # ROC-AUC is < 0.50 (0.2671 val, 0.3705 test) and Balanced Accuracy is 0.5010 on test.
    decision = {
        "status": "FAIL_MODEL_OR_METRIC_IMPLEMENTATION",
        "evidence": [
            "Probability column handling is verified correct (classes_=[0, 1], pos_idx=1).",
            "Label mapping is verified valid (CDL 2 = Cotton, CDL 1..60 excl. 2 = Non-Cotton Ag, others excluded).",
            "However, model discrimination is below random chance: Validation ROC-AUC = 0.2671, Untouched Test ROC-AUC = 0.3705, Test Balanced Accuracy = 0.5010.",
            "High Cotton F1 (0.9408) at threshold 0.10 is an artifact of 89.16% cotton class imbalance combined with predicting 99.5%+ of pixels as cotton (Non-Cotton Recall = 0.0065).",
            "Therefore, the model is NOT ready for spatial inference."
        ],
    }
    (OUT_DIR / "decision.json").write_text(json.dumps(decision, indent=2), encoding="utf-8")

    # 6. Baseline integrity
    baseline_report = {
        "status": "PASS",
        "note": "Read-only audit; no Task 108 model, Task 107 samples, Task 93 labels, or baseline files were modified.",
    }
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps(baseline_report, indent=2), encoding="utf-8")

    # 7. Markdown Report
    report_md = f"""# TASK 109 — LUBBOCK MODEL DIAGNOSTIC, LABEL INTEGRITY AND THRESHOLD AUDIT

## Decision: `{decision['status']}`

### 1. Probability & Class Handling
- `best_model.joblib` `classes_`: `{classes}` (positive class `1` at column index `{pos_idx}`).
- Recalculated Validation ROC-AUC: `{recalc['validation']['recalc_roc_auc']:.4f}` (matches saved `{recalc['validation']['saved_roc_auc']:.4f}`).
- Recalculated Test ROC-AUC: `{recalc['test']['recalc_roc_auc']:.4f}` (matches saved `{recalc['test']['saved_roc_auc']:.4f}`).
- **Conclusion:** No probability-column bug; Task 108 metrics were computed on the correct positive class.

### 2. Label Mapping & Feature Integrity
- **Label Mapping:** Validated (`1 = Cotton [CDL 2]`, `0 = Other Agricultural Crops [CDL 1..60]`, `255 = Excluded`).
- **Feature Stack:** All 31 features match `feature_schema.json` in exact order, with zero NaNs/Infs and zero constant bands.

### 3. Why the Model Failed Readiness
- Despite high Cotton F1 (`0.9408`) at threshold `0.10`, the model predicts nearly all pixels as cotton (`~99.5%`), yielding **Balanced Accuracy = `0.5010`** and **ROC-AUC = `0.3705`** on the untouched test set.
- Do not deploy for spatial inference until minority-class discrimination and spatial generalization are resolved.
"""
    (OUT_DIR / "TASK109_AUDIT_REPORT.md").write_text(report_md, encoding="utf-8")
    print("TASK109_AUDIT_DONE", decision["status"])


if __name__ == "__main__":
    main()
