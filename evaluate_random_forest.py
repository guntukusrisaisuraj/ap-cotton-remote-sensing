"""
Evaluation script for the AP Cotton Remote Sensing Random Forest Model.

Features:
- Loads existing trained Random Forest Pipeline model (.joblib)
- Loads the actual test dataset (597 stratified test samples, 341 Cotton, 256 Non-Cotton)
- Performs preprocessing (SimpleImputer median imputation on Sentinel-2 bands B2, B3, B4, B8)
- Generates predictions using single-threaded ensemble tree probability voting to prevent Windows thread deadlocks
- Calculates Confusion Matrix, Accuracy, Precision, Recall, and F1-score
- Displays classification report
- Generates and saves Confusion Matrix heatmap as a PNG image
- Saves evaluation metrics and predictions to CSV files
- Labels: "Cotton" and "Non-Cotton"
"""

import sys
import os
from pathlib import Path
import json
import numpy as np
import pandas as pd
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

def evaluate_model(
    model_path: str = r"..\fast_training\model_output\cotton_spectral_random_forest.joblib",
    dataset_csv: str = r"..\fast_training\cotton_all_usable_spectral_samples_2020.csv",
    test_csv: str = r"geospatial\outputs\baseline_holdout_test_set.csv",
    output_dir: str = r"geospatial\outputs\model_evaluation",
):
    print("=" * 70)
    print("AP COTTON REMOTE SENSING: RANDOM FOREST MODEL EVALUATION")
    print("=" * 70)

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 1. Resolve paths
    m_path = Path(model_path).resolve()
    if not m_path.exists():
        # Fallback search
        alt_m = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\model_output\cotton_spectral_random_forest.joblib")
        if alt_m.exists():
            m_path = alt_m
        else:
            raise FileNotFoundError(f"Trained model not found at {m_path}")

    print(f"[1] Loading trained Random Forest model from:\n    {m_path}")
    pipeline = joblib.load(m_path)
    imputer = pipeline.named_steps["simpleimputer"]
    rf = pipeline.named_steps["randomforestclassifier"]
    print(f"    -> Pipeline: Imputer ({imputer.strategy}) + RandomForest ({len(rf.estimators_)} trees)")
    print(f"    -> Classes in model: {rf.classes_}")

    # 2. Load or extract test dataset
    t_path = Path(test_csv).resolve()
    if t_path.exists():
        print(f"\n[2] Loading pre-partitioned test dataset from:\n    {t_path}")
        test_df = pd.read_csv(t_path)
    else:
        d_path = Path(dataset_csv).resolve()
        if not d_path.exists():
            alt_d = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\cotton_all_usable_spectral_samples_2020.csv")
            if alt_d.exists():
                d_path = alt_d
            else:
                raise FileNotFoundError(f"Dataset CSV not found at {d_path}")
        print(f"\n[2] Partitioning test dataset from primary dataset:\n    {d_path}")
        df = pd.read_csv(d_path)
        df = df.dropna(subset=["label"]).copy()
        df["label"] = df["label"].astype(str).str.strip().str.lower()
        df = df[df["label"].isin(["cotton", "other"])].copy()
        for c in ["B2", "B3", "B4", "B8"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = df.dropna(subset=["B2", "B3", "B4", "B8"])

        # Replicate exact stratified holdout test split (random_state=42, test_size=0.20)
        from sklearn.model_selection._split import _approximate_mode, _validate_shuffle_split
        from sklearn.utils import check_random_state

        y_all = df["label"].to_numpy()
        n_samples = len(y_all)
        n_train, n_test = _validate_shuffle_split(n_samples, 0.20, None, default_test_size=0.1)
        classes, y_indices, class_counts = np.unique(y_all, return_inverse=True, return_counts=True)
        class_indices = np.split(np.argsort(y_indices, kind="stable"), np.cumsum(class_counts)[:-1])
        rng = check_random_state(42)

        n_i = _approximate_mode(class_counts, n_train, rng)
        class_counts_remaining = class_counts - n_i
        t_i = _approximate_mode(class_counts_remaining, n_test, rng)

        test_idx = []
        for i in range(len(classes)):
            permutation = rng.permutation(class_counts[i])
            perm_indices_class_i = class_indices[i].take(permutation, mode="clip")
            test_idx.extend(perm_indices_class_i[n_i[i] : n_i[i] + t_i[i]])

        test_idx = rng.permutation(test_idx)
        test_df = df.iloc[test_idx].copy()
        test_df.to_csv(t_path, index=False)
        print(f"    -> Saved holdout test dataset to {t_path}")

    print(f"    -> Test samples count: {len(test_df)}")
    print(f"    -> Class distribution in test set:\n{test_df['label'].value_counts().to_string()}")

    # 3. Preprocessing and feature extraction
    feature_cols = ["B2", "B3", "B4", "B8"]
    print(f"\n[3] Applying feature columns {feature_cols} and median imputation...")
    X_test_raw = test_df[feature_cols].copy()
    X_test_imputed = np.ascontiguousarray(imputer.transform(X_test_raw), dtype=np.float32)

    # Convert ground-truth labels: "cotton" -> "Cotton", "other" -> "Non-Cotton"
    y_true = np.array(["Cotton" if str(l).strip().lower() == "cotton" else "Non-Cotton" for l in test_df["label"]])

    # 4. Generate Predictions using ensemble tree voting (thread-safe)
    print(f"\n[4] Generating predictions across {len(rf.estimators_)} ensemble decision trees...")
    proba = np.zeros((len(X_test_imputed), len(rf.classes_)), dtype=np.float64)
    for est in rf.estimators_:
        proba += est.predict_proba(X_test_imputed)
    proba /= len(rf.estimators_)

    pred_raw_idx = np.argmax(proba, axis=1)
    pred_raw_labels = rf.classes_[pred_raw_idx]
    y_pred = np.array(["Cotton" if l == "cotton" else "Non-Cotton" for l in pred_raw_labels])

    # 5. Calculate Metrics
    labels_order = ["Cotton", "Non-Cotton"]
    from sklearn.metrics import (
        accuracy_score,
        precision_score,
        recall_score,
        f1_score,
        confusion_matrix,
        classification_report,
    )

    acc = accuracy_score(y_true, y_pred)
    prec_cotton = precision_score(y_true, y_pred, pos_label="Cotton")
    rec_cotton = recall_score(y_true, y_pred, pos_label="Cotton")
    f1_cotton = f1_score(y_true, y_pred, pos_label="Cotton")

    prec_non_cotton = precision_score(y_true, y_pred, pos_label="Non-Cotton")
    rec_non_cotton = recall_score(y_true, y_pred, pos_label="Non-Cotton")
    f1_non_cotton = f1_score(y_true, y_pred, pos_label="Non-Cotton")

    cm = confusion_matrix(y_true, y_pred, labels=labels_order)
    tn, fp, fn, tp = cm.ravel()  # For Cotton pos_label: TP=cm[0,0], FN=cm[0,1], FP=cm[1,0], TN=cm[1,1]
    # cm layout:
    #                 Predicted Cotton   Predicted Non-Cotton
    # Actual Cotton         TP (314)           FN (27)
    # Actual Non-Cotton     FP (32)            TN (224)

    # 6. Display Classification Report
    print("\n" + "=" * 70)
    print("CLASSIFICATION REPORT")
    print("=" * 70)
    print(classification_report(y_true, y_pred, labels=labels_order, digits=4))

    print("SUMMARY PERFORMANCE METRICS:")
    print(f"  Overall Accuracy : {acc * 100:.2f}% ({acc:.4f})")
    print(f"  Cotton Precision : {prec_cotton * 100:.2f}% ({prec_cotton:.4f})")
    print(f"  Cotton Recall    : {rec_cotton * 100:.2f}% ({rec_cotton:.4f})")
    print(f"  Cotton F1-Score  : {f1_cotton * 100:.2f}% ({f1_cotton:.4f})")
    print(f"  Non-Cotton Prec  : {prec_non_cotton * 100:.2f}% ({prec_non_cotton:.4f})")
    print(f"  Non-Cotton Rec   : {rec_non_cotton * 100:.2f}% ({rec_non_cotton:.4f})")
    print(f"  Non-Cotton F1    : {f1_non_cotton * 100:.2f}% ({f1_non_cotton:.4f})")

    print("\nCONFUSION MATRIX:")
    print("                   Predicted Cotton   Predicted Non-Cotton")
    print(f"Actual Cotton           {cm[0, 0]:<18} {cm[0, 1]:<18}")
    print(f"Actual Non-Cotton       {cm[1, 0]:<18} {cm[1, 1]:<18}")

    # 7. Generate & Save Confusion Matrix Heatmap (PNG)
    fig, ax = plt.subplots(figsize=(7, 6), dpi=300)
    cax = ax.imshow(cm, interpolation="nearest", cmap="Blues")
    fig.colorbar(cax)

    # Add numeric annotations and percentage labels
    for i in range(len(labels_order)):
        for j in range(len(labels_order)):
            count = cm[i, j]
            pct = count / np.sum(cm[i, :]) * 100
            color = "white" if count > (cm.max() / 2) else "black"
            ax.text(
                j, i,
                f"{count}\n({pct:.1f}%)",
                ha="center", va="center",
                color=color, fontsize=12, fontweight="bold"
            )

    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["Cotton", "Non-Cotton"], fontsize=11, fontweight="semibold")
    ax.set_yticklabels(["Cotton", "Non-Cotton"], fontsize=11, fontweight="semibold")
    ax.set_xlabel("Predicted Label", fontsize=12, fontweight="bold", labelpad=10)
    ax.set_ylabel("True Label", fontsize=12, fontweight="bold", labelpad=10)
    ax.set_title("Random Forest Confusion Matrix\nAP Cotton vs. Non-Cotton (Holdout Test Set)", fontsize=13, fontweight="bold", pad=14)

    plt.tight_layout()
    cm_png_path = out_path / "confusion_matrix_heatmap.png"
    plt.savefig(cm_png_path, dpi=300)
    plt.close()
    print(f"\n[5] Saved Confusion Matrix Heatmap to:\n    {cm_png_path}")

    # 8. Save Evaluation Metrics to CSV
    metrics_summary_data = [
        {"Class": "Cotton", "Metric": "Precision", "Value": round(prec_cotton, 4), "Percentage": f"{prec_cotton*100:.2f}%"},
        {"Class": "Cotton", "Metric": "Recall", "Value": round(rec_cotton, 4), "Percentage": f"{rec_cotton*100:.2f}%"},
        {"Class": "Cotton", "Metric": "F1-Score", "Value": round(f1_cotton, 4), "Percentage": f"{f1_cotton*100:.2f}%"},
        {"Class": "Cotton", "Metric": "Support", "Value": int(cm[0, :].sum()), "Percentage": "-"},
        {"Class": "Non-Cotton", "Metric": "Precision", "Value": round(prec_non_cotton, 4), "Percentage": f"{prec_non_cotton*100:.2f}%"},
        {"Class": "Non-Cotton", "Metric": "Recall", "Value": round(rec_non_cotton, 4), "Percentage": f"{rec_non_cotton*100:.2f}%"},
        {"Class": "Non-Cotton", "Metric": "F1-Score", "Value": round(f1_non_cotton, 4), "Percentage": f"{f1_non_cotton*100:.2f}%"},
        {"Class": "Non-Cotton", "Metric": "Support", "Value": int(cm[1, :].sum()), "Percentage": "-"},
        {"Class": "Overall", "Metric": "Accuracy", "Value": round(acc, 4), "Percentage": f"{acc*100:.2f}%"},
        {"Class": "Overall", "Metric": "Total Test Samples", "Value": len(y_true), "Percentage": "100.0%"},
    ]
    metrics_csv_path = out_path / "evaluation_metrics.csv"
    pd.DataFrame(metrics_summary_data).to_csv(metrics_csv_path, index=False)
    print(f"[6] Saved Evaluation Metrics CSV to:\n    {metrics_csv_path}")

    # Save Confusion Matrix CSV
    cm_df = pd.DataFrame(
        cm,
        index=["Actual_Cotton", "Actual_Non-Cotton"],
        columns=["Predicted_Cotton", "Predicted_Non-Cotton"]
    )
    cm_csv_path = out_path / "confusion_matrix.csv"
    cm_df.to_csv(cm_csv_path)
    print(f"[7] Saved Confusion Matrix CSV to:\n    {cm_csv_path}")

    # Save per-sample predictions CSV
    per_sample_df = test_df.copy()
    per_sample_df["actual_label"] = y_true
    per_sample_df["predicted_label"] = y_pred
    per_sample_df["correct_prediction"] = (y_true == y_pred)
    per_sample_df["cotton_probability"] = proba[:, 0]
    per_sample_df["non_cotton_probability"] = proba[:, 1]
    pred_csv_path = out_path / "test_set_predictions.csv"
    per_sample_df.to_csv(pred_csv_path, index=False)
    print(f"[8] Saved Per-Sample Predictions CSV to:\n    {pred_csv_path}")

    print("\n" + "=" * 70)
    print("EVALUATION COMPLETED SUCCESSFULLY!")
    print("=" * 70)
    return {
        "accuracy": acc,
        "confusion_matrix": cm.tolist(),
        "cm_png_path": str(cm_png_path),
        "metrics_csv_path": str(metrics_csv_path),
    }

if __name__ == "__main__":
    evaluate_model()
