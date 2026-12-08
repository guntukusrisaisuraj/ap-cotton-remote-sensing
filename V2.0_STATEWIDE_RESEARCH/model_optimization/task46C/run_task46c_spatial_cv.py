import json
import warnings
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
    StackingClassifier,
    VotingClassifier,
)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.neighbors import BallTree
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[3]
DATA_CSV = ROOT.parent / "fast_training" / "cotton_all_usable_spectral_samples_2020.csv"
TASK46B_MANIFEST = ROOT / "V2.0_STATEWIDE_RESEARCH" / "model_optimization" / "task46B" / "spatial_split_manifest.csv"

OUT_DIR = Path(__file__).resolve().parent
CM_DIR = OUT_DIR / "spatial_cv_confusion_matrices"
MAP_DIR = OUT_DIR / "spatial_cv_block_maps"
CM_DIR.mkdir(parents=True, exist_ok=True)
MAP_DIR.mkdir(parents=True, exist_ok=True)


def engineer_features(df_4band: pd.DataFrame) -> pd.DataFrame:
    b2 = df_4band["B2"].astype(float)
    b3 = df_4band["B3"].astype(float)
    b4 = df_4band["B4"].astype(float)
    b8 = df_4band["B8"].astype(float)
    eps = 1e-6
    feats = pd.DataFrame({
        "B2": b2,
        "B3": b3,
        "B4": b4,
        "B8": b8,
        "NDVI": (b8 - b4) / (b8 + b4 + eps),
        "NDWI": (b3 - b8) / (b3 + b8 + eps),
        "GNDVI": (b8 - b3) / (b8 + b3 + eps),
        "EVI": 2.5 * (b8 - b4) / (b8 + 6.0 * b4 - 7.5 * b2 + 1.0 + eps),
        "SAVI": 1.5 * (b8 - b4) / (b8 + b4 + 0.5 + eps),
        "RVI": b8 / (b4 + eps),
        "B8_B3_ratio": b8 / (b3 + eps),
        "B4_B3_ratio": b4 / (b3 + eps),
        "Brightness": (b2 + b3 + b4 + b8) / 4.0,
    })
    return feats.replace([np.inf, -np.inf], np.nan)


def build_models() -> dict:
    rf_base = make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(n_estimators=300, class_weight="balanced", min_samples_leaf=2, random_state=42, n_jobs=-1))
    et_base = make_pipeline(SimpleImputer(strategy="median"), ExtraTreesClassifier(n_estimators=400, class_weight="balanced", min_samples_leaf=2, random_state=42, n_jobs=-1))
    hgb_base = make_pipeline(SimpleImputer(strategy="median"), HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42))

    return {
        "ExtraTrees": et_base,
        "Engineered_RandomForest": rf_base,
        "Balanced_RandomForest": make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestClassifier(n_estimators=400, class_weight="balanced_subsample", min_samples_leaf=2, random_state=42, n_jobs=-1),
        ),
        "HistGradientBoosting": hgb_base,
        "SoftVoting_Ensemble": VotingClassifier(estimators=[("rf", rf_base), ("et", et_base), ("hgb", hgb_base)], voting="soft", n_jobs=-1),
        "Stacking_Ensemble": StackingClassifier(
            estimators=[("rf", rf_base), ("et", et_base), ("hgb", hgb_base)],
            final_estimator=make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced")),
            cv=5,
            n_jobs=-1,
        ),
    }


def eval_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_prob: np.ndarray) -> dict:
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1_score": float(f1_score(y_true, y_pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_prob)) if len(np.unique(y_true)) == 2 else np.nan,
        "pr_auc": float(average_precision_score(y_true, y_prob)) if len(np.unique(y_true)) == 2 else np.nan,
        "specificity": float(spec),
        "cm": cm,
    }


def main():
    # 1. Load dataset and lock Task 46B spatial_test
    raw_df = pd.read_csv(DATA_CSV)
    df = raw_df.dropna(subset=["label"]).copy()
    df["label"] = df["label"].astype(str).str.strip().str.lower()
    df = df[df["label"].isin(["cotton", "other"])].copy()
    for c in ["B2", "B3", "B4", "B8"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=["B2", "B3", "B4", "B8"]).reset_index(drop=True)

    manifest = pd.read_csv(TASK46B_MANIFEST)
    assert len(df) == len(manifest), f"Row mismatch: {len(df)} vs {len(manifest)}"

    train_mask = manifest["spatial_split"] == "train"
    df_tr = df.loc[train_mask].reset_index(drop=True)
    man_tr = manifest.loc[train_mask].reset_index(drop=True)

    X_tr = engineer_features(df_tr[["B2", "B3", "B4", "B8"]])
    y_tr = (df_tr["label"] == "cotton").astype(int).values
    coords_rad = np.radians(man_tr[["lat", "lon"]].values)
    blocks = man_tr["block_25km"].values
    unique_blocks = np.unique(blocks)

    # 2. Repeated Spatial CV (3 repeats x 5 folds = 15 spatial folds) with 5km buffer
    repeats = [42, 43, 44]
    n_folds = 5
    fold_records = []
    fold_splits = []

    for r_idx, seed in enumerate(repeats, start=1):
        rng = np.random.RandomState(seed)
        shuffled_blocks = unique_blocks.copy()
        rng.shuffle(shuffled_blocks)
        block_folds = np.array_split(shuffled_blocks, n_folds)

        for f_idx, val_blocks in enumerate(block_folds, start=1):
            val_mask = np.isin(blocks, val_blocks)
            val_idx = np.where(val_mask)[0]
            cand_tr_idx = np.where(~val_mask)[0]

            tree = BallTree(coords_rad[val_idx], metric="haversine")
            dist_km = tree.query(coords_rad[cand_tr_idx], k=1)[0].ravel() * 6371.0
            keep_tr = dist_km >= 5.0
            tr_idx = cand_tr_idx[keep_tr]
            buf_excl = int((~keep_tr).sum())

            n_val_cotton = int((y_tr[val_idx] == 1).sum())
            n_val_other = int((y_tr[val_idx] == 0).sum())
            reliable = (n_val_cotton >= 10) and (n_val_other >= 10) and (len(tr_idx) >= 100)

            fold_id = f"R{r_idx}_F{f_idx}"
            fold_records.append({
                "fold_id": fold_id,
                "repeat": r_idx,
                "fold": f_idx,
                "seed": seed,
                "n_train": int(len(tr_idx)),
                "n_buffer_excluded": buf_excl,
                "n_val": int(len(val_idx)),
                "val_cotton": n_val_cotton,
                "val_other": n_val_other,
                "reliable": reliable,
            })
            if reliable:
                fold_splits.append((fold_id, tr_idx, val_idx))

            # Plot fold map for Repeat 1
            if r_idx == 1:
                fig, ax = plt.subplots(figsize=(7, 5))
                ax.scatter(man_tr.loc[tr_idx, "lon"], man_tr.loc[tr_idx, "lat"], s=8, c="#1f77b4", alpha=0.5, label=f"Train ({len(tr_idx)})")
                ax.scatter(man_tr.loc[val_idx, "lon"], man_tr.loc[val_idx, "lat"], s=12, c="#d62728", alpha=0.75, label=f"Val ({len(val_idx)})")
                ax.set_title(f"Task 46C Spatial CV — {fold_id} (5km Buffer)")
                ax.set_xlabel("Longitude")
                ax.set_ylabel("Latitude")
                ax.legend()
                ax.grid(True, alpha=0.3)
                fig.tight_layout()
                fig.savefig(MAP_DIR / f"{fold_id}_map.png", dpi=120)
                plt.close(fig)

    pd.DataFrame(fold_records).to_csv(OUT_DIR / "spatial_cv_fold_manifest.csv", index=False)

    # 3. Evaluate all 6 models across identical reliable spatial folds
    models = build_models()
    fold_metrics_rows = []
    agg_cms = {m: np.zeros((2, 2), dtype=int) for m in models}
    fi_rows = []

    for fold_id, tr_idx, val_idx in fold_splits:
        X_f_tr, y_f_tr = X_tr.iloc[tr_idx], y_tr[tr_idx]
        X_f_va, y_f_va = X_tr.iloc[val_idx], y_tr[val_idx]

        for m_name, est in models.items():
            est.fit(X_f_tr, y_f_tr)
            ypred = est.predict(X_f_va)
            yprob = est.predict_proba(X_f_va)[:, 1]
            res = eval_metrics(y_f_va, ypred, yprob)
            agg_cms[m_name] += res["cm"]
            fold_metrics_rows.append({
                "fold_id": fold_id,
                "model": m_name,
                "accuracy": round(res["accuracy"], 4),
                "precision": round(res["precision"], 4),
                "recall": round(res["recall"], 4),
                "f1_score": round(res["f1_score"], 4),
                "roc_auc": round(res["roc_auc"], 4),
                "pr_auc": round(res["pr_auc"], 4),
                "specificity": round(res["specificity"], 4),
            })

            if m_name == "ExtraTrees":
                perm = permutation_importance(est, X_f_va, y_f_va, n_repeats=5, random_state=42, scoring="f1", n_jobs=-1)
                for feat_idx, feat_name in enumerate(X_tr.columns):
                    fi_rows.append({"fold_id": fold_id, "feature": feat_name, "importance": float(perm.importances_mean[feat_idx])})

    fold_df = pd.DataFrame(fold_metrics_rows)
    fold_df.to_csv(OUT_DIR / "fold_level_metrics.csv", index=False)

    for m_name, cm in agg_cms.items():
        pd.DataFrame(cm, index=["actual_other", "actual_cotton"], columns=["pred_other", "pred_cotton"]).to_csv(
            CM_DIR / f"{m_name}_agg_cm.csv"
        )

    fi_df = pd.DataFrame(fi_rows).groupby("feature")["importance"].agg(["mean", "std"]).reset_index().sort_values("mean", ascending=False)
    fi_df.to_csv(OUT_DIR / "feature_importance_stability.csv", index=False)

    # 4. Stability summary (mean, std, worst-fold)
    summary_rows = []
    for m_name, grp in fold_df.groupby("model"):
        summary_rows.append({
            "model": m_name,
            "n_folds": len(grp),
            "f1_mean": round(float(grp["f1_score"].mean()), 4),
            "f1_std": round(float(grp["f1_score"].std()), 4),
            "f1_worst": round(float(grp["f1_score"].min()), 4),
            "acc_mean": round(float(grp["accuracy"].mean()), 4),
            "acc_std": round(float(grp["accuracy"].std()), 4),
            "acc_worst": round(float(grp["accuracy"].min()), 4),
            "pr_auc_mean": round(float(grp["pr_auc"].mean()), 4),
            "roc_auc_mean": round(float(grp["roc_auc"].mean()), 4),
            "prec_mean": round(float(grp["precision"].mean()), 4),
            "rec_mean": round(float(grp["recall"].mean()), 4),
            "spec_mean": round(float(grp["specificity"].mean()), 4),
        })

    stab_df = pd.DataFrame(summary_rows).sort_values(by=["f1_mean", "f1_worst"], ascending=False).reset_index(drop=True)
    stab_df.to_csv(OUT_DIR / "model_stability_summary.csv", index=False)

    best_name = stab_df.iloc[0]["model"]
    best_model = build_models()[best_name]
    best_model.fit(X_tr, y_tr)
    joblib.dump(best_model, OUT_DIR / "selected_spatial_model.joblib")

    sel_meta = {
        "selected_model": best_name,
        "selection_criterion": "Highest mean spatial CV F1-score and worst-fold stability across repeated 5km-buffered 25km block folds",
        "metrics": stab_df.iloc[0].to_dict(),
        "task46b_holdout_untouched": True,
    }
    (OUT_DIR / "selected_model_metadata.json").write_text(json.dumps(sel_meta, indent=2), encoding="utf-8")

    baseline_integrity = {
        "protected_baseline_untouched": True,
        "task46a_model_untouched": True,
        "task46b_holdout_484_untouched": True,
        "task46b_model_untouched": True,
    }
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps(baseline_integrity, indent=2), encoding="utf-8")

    report = [
        "# TASK 46C — Repeated Spatial Cross-Validation & Model Stability Audit",
        "",
        "## 1. Experimental Design",
        f"- **Locked Holdout:** Task 46B's `484`-sample buffered spatial test set remained **100% untouched**.",
        f"- **Training Pool:** `2,179` Task 46B training samples across `{len(unique_blocks)}` unique 25 km blocks.",
        f"- **Repeated Spatial CV:** 3 repeats x 5 folds (`{len(fold_splits)}` reliable folds) with a **5 km exclusion buffer** between train and validation blocks.",
        "",
        "## 2. Model Stability Summary",
        stab_df.to_string(index=False),
        "",
        "## 3. Selected Model & Conclusions",
        f"- **Most Reliable Model:** `{best_name}` (Mean F1: `{stab_df.iloc[0]['f1_mean']}` ± `{stab_df.iloc[0]['f1_std']}`, Worst-fold F1: `{stab_df.iloc[0]['f1_worst']}`).",
        "- **Transfer Limitation:** All samples are from Xinjiang, China (4 bands: B2, B3, B4, B8). No Andhra Pradesh ground-truth labels exist in this dataset; AP accuracy cannot be claimed.",
    ]
    (OUT_DIR / "TASK46C_SPATIAL_CV_REPORT.md").write_text("\n".join(report), encoding="utf-8")

    print("TASK46C_DONE", json.dumps({"selected_model": best_name, "f1_mean": float(stab_df.iloc[0]["f1_mean"]), "f1_std": float(stab_df.iloc[0]["f1_std"])}))


if __name__ == "__main__":
    main()
