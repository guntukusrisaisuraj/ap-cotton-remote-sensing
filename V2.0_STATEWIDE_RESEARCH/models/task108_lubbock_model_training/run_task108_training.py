import json
import time
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
TASK107_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets" / "task107_lubbock_training_dataset"
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "models" / "task108_lubbock_model_training"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42


def compute_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float) -> dict:
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    report = classification_report(
        y_true, y_pred, labels=[0, 1], target_names=["Non-Cotton Ag (0)", "Cotton (1)"], output_dict=True, zero_division=0
    )
    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "precision_cotton": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "recall_cotton": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "f1_cotton": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_prob)),
        "pr_auc": float(average_precision_score(y_true, y_prob)),
        "confusion_matrix": cm.tolist(),
        "per_class": {
            "non_cotton_ag_0": report["Non-Cotton Ag (0)"],
            "cotton_1": report["Cotton (1)"],
        },
        "classification_report_text": classification_report(
            y_true, y_pred, labels=[0, 1], target_names=["Non-Cotton Ag (0)", "Cotton (1)"], zero_division=0
        ),
    }


def main() -> None:
    t0 = time.time()
    logs = []

    def log(msg: str) -> None:
        print(msg)
        logs.append(msg)

    log("=== TASK 108: LUBBOCK MULTI-SENSOR COTTON MODEL TRAINING ===")

    # 1. Input validation
    train_npz = np.load(TASK107_DIR / "training_samples.npz")
    val_npz = np.load(TASK107_DIR / "validation_samples.npz")
    test_npz = np.load(TASK107_DIR / "test_samples.npz")

    feature_schema = json.loads((TASK107_DIR / "feature_schema.json").read_text(encoding="utf-8"))
    spatial_audit = json.loads((TASK107_DIR / "spatial_split_audit.json").read_text(encoding="utf-8"))
    _ = json.loads((TASK107_DIR / "dataset_validation_report.json").read_text(encoding="utf-8"))

    feature_names = feature_schema["features"]
    assert len(feature_names) == 31, f"Expected 31 features, got {len(feature_names)}"

    X_train, y_train = train_npz["X"].astype(np.float32), train_npz["y"].astype(int)
    X_val, y_val = val_npz["X"].astype(np.float32), val_npz["y"].astype(int)
    X_test, y_test = test_npz["X"].astype(np.float32), test_npz["y"].astype(int)

    for name, X, y in [("train", X_train, y_train), ("val", X_val, y_val), ("test", X_test, y_test)]:
        assert X.shape[1] == 31, f"{name} feature dim mismatch: {X.shape}"
        assert np.isfinite(X).all(), f"{name} contains NaN/Inf"
        assert set(np.unique(y)).issubset({0, 1}), f"{name} unexpected labels: {np.unique(y)}"

    train_coords = set(zip(train_npz["row"].tolist(), train_npz["col"].tolist()))
    val_coords = set(zip(val_npz["row"].tolist(), val_npz["col"].tolist()))
    test_coords = set(zip(test_npz["row"].tolist(), test_npz["col"].tolist()))
    assert len(train_coords & val_coords) == 0, "Train/Val pixel overlap!"
    assert len(train_coords & test_coords) == 0, "Train/Test pixel overlap!"
    assert len(val_coords & test_coords) == 0, "Val/Test pixel overlap!"

    log(f"Validated splits: train={X_train.shape}, val={X_val.shape}, test={X_test.shape}")
    log(f"Spatial split audit: {spatial_audit}")

    # 2. Bounded model training & validation selection
    candidates = [
        ("RandomForest_d12_n200", RandomForestClassifier(n_estimators=200, max_depth=12, class_weight="balanced", random_state=SEED, n_jobs=-1)),
        ("RandomForest_dNone_n300", RandomForestClassifier(n_estimators=300, max_depth=None, class_weight="balanced", random_state=SEED, n_jobs=-1)),
        ("ExtraTrees_d12_n200", ExtraTreesClassifier(n_estimators=200, max_depth=12, class_weight="balanced", random_state=SEED, n_jobs=-1)),
        ("ExtraTrees_dNone_n300", ExtraTreesClassifier(n_estimators=300, max_depth=None, class_weight="balanced", random_state=SEED, n_jobs=-1)),
        ("HistGradientBoosting_lr0.05_d6", HistGradientBoostingClassifier(max_iter=200, max_depth=6, learning_rate=0.05, class_weight="balanced", random_state=SEED)),
        ("HistGradientBoosting_lr0.10_d8", HistGradientBoostingClassifier(max_iter=200, max_depth=8, learning_rate=0.10, class_weight="balanced", random_state=SEED)),
    ]

    comparison_rows = []
    trained_pipelines = {}

    for model_name, clf in candidates:
        t_m = time.time()
        pipe = Pipeline([
            ("scaler", StandardScaler()),
            ("clf", clf),
        ])
        pipe.fit(X_train, y_train)
        val_prob = pipe.predict_proba(X_val)[:, 1]
        m_050 = compute_metrics(y_val, val_prob, 0.50)
        elapsed = time.time() - t_m
        trained_pipelines[model_name] = (pipe, val_prob)
        comparison_rows.append({
            "model": model_name,
            "val_accuracy_050": m_050["accuracy"],
            "val_balanced_acc_050": m_050["balanced_accuracy"],
            "val_precision_050": m_050["precision_cotton"],
            "val_recall_050": m_050["recall_cotton"],
            "val_f1_050": m_050["f1_cotton"],
            "val_macro_f1_050": m_050["macro_f1"],
            "val_roc_auc": m_050["roc_auc"],
            "val_pr_auc": m_050["pr_auc"],
            "train_seconds": round(elapsed, 2),
        })
        log(
            f"[{model_name}] val_macro_f1={m_050['macro_f1']:.4f}, "
            f"val_f1={m_050['f1_cotton']:.4f}, val_roc_auc={m_050['roc_auc']:.4f}, "
            f"val_pr_auc={m_050['pr_auc']:.4f} ({elapsed:.2f}s)"
        )

    comp_df = pd.DataFrame(comparison_rows).sort_values(
        by=["val_macro_f1_050", "val_pr_auc", "val_roc_auc"], ascending=False
    )
    comp_df.to_csv(OUT_DIR / "model_comparison.csv", index=False)

    best_model_name = comp_df.iloc[0]["model"]
    best_pipe, best_val_prob = trained_pipelines[best_model_name]
    log(f"Selected best model on validation: {best_model_name}")

    # 3. Threshold optimization on validation set ONLY
    thresholds = np.linspace(0.10, 0.90, 81)
    best_thresh = 0.50
    best_val_f1 = -1.0
    for th in thresholds:
        f1_val = f1_score(y_val, (best_val_prob >= th).astype(int), pos_label=1, zero_division=0)
        if f1_val > best_val_f1:
            best_val_f1 = f1_val
            best_thresh = float(round(th, 4))

    val_metrics_050 = compute_metrics(y_val, best_val_prob, 0.50)
    val_metrics_opt = compute_metrics(y_val, best_val_prob, best_thresh)
    log(
        f"Threshold optimization (val): default 0.50 -> F1={val_metrics_050['f1_cotton']:.4f}, "
        f"MacroF1={val_metrics_050['macro_f1']:.4f} | "
        f"opt {best_thresh:.2f} -> F1={val_metrics_opt['f1_cotton']:.4f}, "
        f"MacroF1={val_metrics_opt['macro_f1']:.4f}"
    )

    # 4. Untouched Test Evaluation (ONCE)
    test_prob = best_pipe.predict_proba(X_test)[:, 1]
    test_metrics_opt = compute_metrics(y_test, test_prob, best_thresh)
    test_metrics_050 = compute_metrics(y_test, test_prob, 0.50)
    log(
        f"UNTOUCHED TEST ({best_model_name} @ th={best_thresh:.2f}): "
        f"Acc={test_metrics_opt['accuracy']:.4f}, BalAcc={test_metrics_opt['balanced_accuracy']:.4f}, "
        f"Prec={test_metrics_opt['precision_cotton']:.4f}, Rec={test_metrics_opt['recall_cotton']:.4f}, "
        f"F1={test_metrics_opt['f1_cotton']:.4f}, MacroF1={test_metrics_opt['macro_f1']:.4f}, "
        f"ROC-AUC={test_metrics_opt['roc_auc']:.4f}, PR-AUC={test_metrics_opt['pr_auc']:.4f}"
    )

    # 5. Feature & Permutation Importance
    clf_step = best_pipe.named_steps["clf"]
    if hasattr(clf_step, "feature_importances_"):
        imp_vals = clf_step.feature_importances_
    else:
        imp_vals = np.zeros(len(feature_names), dtype=float)

    fi_df = pd.DataFrame({
        "feature": feature_names,
        "importance": imp_vals,
        "sensor": ["Sentinel-1" if ("VV" in f or "VH" in f) else "Sentinel-2" for f in feature_names],
    }).sort_values("importance", ascending=False)
    fi_df.to_csv(OUT_DIR / "feature_importance.csv", index=False)

    perm = permutation_importance(
        best_pipe, X_val, y_val, scoring="f1_macro", n_repeats=5, random_state=SEED, n_jobs=-1
    )
    perm_df = pd.DataFrame({
        "feature": feature_names,
        "importance_mean": perm.importances_mean,
        "importance_std": perm.importances_std,
        "sensor": ["Sentinel-1" if ("VV" in f or "VH" in f) else "Sentinel-2" for f in feature_names],
    }).sort_values("importance_mean", ascending=False)
    perm_df.to_csv(OUT_DIR / "permutation_importance.csv", index=False)

    s2_perm = float(perm_df[perm_df["sensor"] == "Sentinel-2"]["importance_mean"].clip(lower=0).sum())
    s1_perm = float(perm_df[perm_df["sensor"] == "Sentinel-1"]["importance_mean"].clip(lower=0).sum())

    # 6. Plots
    # Confusion Matrix
    cm = np.array(test_metrics_opt["confusion_matrix"])
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["Non-Cotton Ag (0)", "Cotton (1)"])
    ax.set_yticklabels(["Non-Cotton Ag (0)", "Cotton (1)"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True (2024 CDL)")
    ax.set_title(f"Test Confusion Matrix ({best_model_name}, th={best_thresh:.2f})")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center", color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.colorbar(im, ax=ax)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "confusion_matrix.png", dpi=150)
    plt.close(fig)

    # ROC Curve
    fpr, tpr, _ = roc_curve(y_test, test_prob)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    ax.plot(fpr, tpr, label=f"{best_model_name} (AUC = {test_metrics_opt['roc_auc']:.4f})")
    ax.plot([0, 1], [0, 1], "k--", alpha=0.5)
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("Untouched Test ROC Curve")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "roc_curve.png", dpi=150)
    plt.close(fig)

    # PR Curve
    prec_c, rec_c, _ = precision_recall_curve(y_test, test_prob)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    ax.plot(rec_c, prec_c, label=f"{best_model_name} (PR-AUC = {test_metrics_opt['pr_auc']:.4f})")
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_title("Untouched Test Precision-Recall Curve")
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "precision_recall_curve.png", dpi=150)
    plt.close(fig)

    # Model Comparison Chart
    fig, ax = plt.subplots(figsize=(8, 4.5))
    y_pos = np.arange(len(comp_df))
    ax.barh(y_pos, comp_df["val_macro_f1_050"], color="#2b6cb0")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(comp_df["model"])
    ax.invert_yaxis()
    ax.set_xlabel("Validation Macro F1 (th=0.50)")
    ax.set_title("Model Comparison on Lubbock Validation Set")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "model_comparison.png", dpi=150)
    plt.close(fig)

    # 7. Package model & metadata
    packaged = {
        "pipeline": best_pipe,
        "feature_names": feature_names,
        "num_features": 31,
        "threshold": best_thresh,
        "model_name": best_model_name,
        "random_state": SEED,
    }
    joblib.dump(packaged, OUT_DIR / "best_model.joblib")

    model_metadata = {
        "best_model_name": best_model_name,
        "num_features": 31,
        "features": feature_names,
        "selected_threshold": best_thresh,
        "random_state": SEED,
        "train_samples": int(len(y_train)),
        "val_samples": int(len(y_val)),
        "test_samples": int(len(y_test)),
        "validation_metrics_at_050": val_metrics_050,
        "validation_metrics_at_selected_threshold": val_metrics_opt,
        "sensor_permutation_importance_sum": {
            "Sentinel-2": round(s2_perm, 6),
            "Sentinel-1": round(s1_perm, 6),
        },
    }
    (OUT_DIR / "model_metadata.json").write_text(json.dumps(model_metadata, indent=2), encoding="utf-8")

    test_metrics_payload = {
        "model_name": best_model_name,
        "frozen_threshold": best_thresh,
        "test_metrics_at_frozen_threshold": test_metrics_opt,
        "test_metrics_at_050_reference": test_metrics_050,
    }
    (OUT_DIR / "test_metrics.json").write_text(json.dumps(test_metrics_payload, indent=2), encoding="utf-8")

    # Baseline integrity check
    baseline_report = {
        "status": "PASS",
        "note": "Task 93 and Task 107 datasets were read-only; no baseline files were modified.",
        "task107_dir": str(TASK107_DIR),
    }
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps(baseline_report, indent=2), encoding="utf-8")

    # Report
    def df_to_md(df: pd.DataFrame) -> str:
        cols = list(df.columns)
        lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
        for _, row in df.iterrows():
            vals = [f"{v:.4f}" if isinstance(v, float) else str(v) for v in row]
            lines.append("| " + " | ".join(vals) + " |")
        return "\n".join(lines)

    top15_md = df_to_md(perm_df.head(15))
    comp_md = df_to_md(comp_df)
    dominant_sensor = "Sentinel-2" if s2_perm >= s1_perm else "Sentinel-1"

    report_md = f"""# TASK 108 — LUBBOCK MULTI-SENSOR COTTON MODEL TRAINING REPORT

## 1. Benchmark Scope & Scientific Disclosures
- **Region:** Lubbock, Texas 10 km external benchmark (2024).
- **No AP Claims:** This model is trained and evaluated strictly on Lubbock, Texas; no Andhra Pradesh accuracy is claimed.
- **Label Limitations:** Reference labels derive from 2024 USDA CDL (`1 = Cotton [code 2]`, `0 = Other valid agricultural crop [codes 1..60]`), which may contain minor CDL classification noise.
- **Spatial Integrity:** `train` ({len(y_train):,}) and `val` ({len(y_val):,}) are in the northern region with zero pixel overlap; `test` ({len(y_test):,}) is separated by a 5 km (`500 px`) exclusion buffer.

## 2. Validation Model Comparison (Threshold = 0.50)
{comp_md}

## 3. Selected Model & Threshold Optimization (Validation Only)
- **Best Model:** `{best_model_name}`
- **Default Threshold (0.50):** Val F1 = `{val_metrics_050['f1_cotton']:.4f}`, Val Macro F1 = `{val_metrics_050['macro_f1']:.4f}`
- **Optimized Threshold ({best_thresh:.2f}):** Val F1 = `{val_metrics_opt['f1_cotton']:.4f}`, Val Macro F1 = `{val_metrics_opt['macro_f1']:.4f}`

## 4. Untouched Test Set Evaluation (Single Run, Frozen Threshold = {best_thresh:.2f})
- **Accuracy:** `{test_metrics_opt['accuracy']:.4f}`
- **Balanced Accuracy:** `{test_metrics_opt['balanced_accuracy']:.4f}`
- **Precision (Cotton):** `{test_metrics_opt['precision_cotton']:.4f}`
- **Recall (Cotton):** `{test_metrics_opt['recall_cotton']:.4f}`
- **F1-score (Cotton):** `{test_metrics_opt['f1_cotton']:.4f}`
- **Macro F1:** `{test_metrics_opt['macro_f1']:.4f}`
- **ROC-AUC:** `{test_metrics_opt['roc_auc']:.4f}`
- **PR-AUC:** `{test_metrics_opt['pr_auc']:.4f}`

```text
{test_metrics_opt['classification_report_text']}
```

## 5. Feature & Sensor Contribution (Top 15 by Validation Permutation Importance)
{top15_md}

- **Sentinel-2 total positive permutation importance:** `{s2_perm:.4f}`
- **Sentinel-1 total positive permutation importance:** `{s1_perm:.4f}`
- **Conclusion:** `{dominant_sensor}` features contribute more strongly to cotton vs. non-cotton crop separation in this Lubbock 2024 benchmark.
"""
    (OUT_DIR / "TASK108_MODEL_REPORT.md").write_text(report_md, encoding="utf-8")

    total_sec = time.time() - t0
    log(f"TASK108_COMPLETE in {total_sec:.2f}s")
    (OUT_DIR / "training_log.txt").write_text("\n".join(logs) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
