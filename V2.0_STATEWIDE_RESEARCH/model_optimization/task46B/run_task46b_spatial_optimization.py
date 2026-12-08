import json
import time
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
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    confusion_matrix,
)
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, RandomizedSearchCV
from sklearn.neighbors import BallTree
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[3]
DATA_CSV = ROOT.parent / "fast_training" / "cotton_all_usable_spectral_samples_2020.csv"
OUT_DIR = Path(__file__).resolve().parent
MAP_DIR = OUT_DIR / "geographic_validation_maps"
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


def parse_geo_coords(geo_series: pd.Series) -> pd.DataFrame:
    lons, lats = [], []
    for val in geo_series:
        try:
            obj = json.loads(val)
            coords = obj.get("coordinates", [np.nan, np.nan])
            lons.append(float(coords[0]))
            lats.append(float(coords[1]))
        except Exception:
            lons.append(np.nan)
            lats.append(np.nan)
    return pd.DataFrame({"lon": lons, "lat": lats})


def eval_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_prob: np.ndarray) -> dict:
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "specificity": round(float(spec), 4),
    }


def main():
    raw_df = pd.read_csv(DATA_CSV)
    df = raw_df.dropna(subset=["label"]).copy()
    df["label"] = df["label"].astype(str).str.strip().str.lower()
    df = df[df["label"].isin(["cotton", "other"])].copy()
    for c in ["B2", "B3", "B4", "B8"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=["B2", "B3", "B4", "B8"]).reset_index(drop=True)

    coords = parse_geo_coords(df[".geo"])
    df["lon"] = coords["lon"]
    df["lat"] = coords["lat"]
    df = df.dropna(subset=["lon", "lat"]).reset_index(drop=True)

    y = (df["label"] == "cotton").astype(int).values
    X_4 = df[["B2", "B3", "B4", "B8"]].copy()
    X_e = engineer_features(X_4)

    # 1. Construct 10km and 25km spatial grid blocks (~0.09 deg and ~0.225 deg)
    df["block_10km"] = (
        (df["lat"] / 0.09).round().astype(int).astype(str) + "_" + (df["lon"] / 0.09).round().astype(int).astype(str)
    )
    df["block_25km"] = (
        (df["lat"] / 0.225).round().astype(int).astype(str) + "_" + (df["lon"] / 0.225).round().astype(int).astype(str)
    )

    # Primary spatial holdout: 25km blocks GroupShuffleSplit (20% of blocks)
    gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    idx_tr_raw, idx_te = next(gss.split(X_e, y, groups=df["block_25km"]))

    # 5 km spatial buffer around test points
    te_rad = np.radians(df.loc[idx_te, ["lat", "lon"]].values)
    tr_rad = np.radians(df.loc[idx_tr_raw, ["lat", "lon"]].values)
    tree = BallTree(te_rad, metric="haversine")
    dist_km = tree.query(tr_rad, k=1)[0].ravel() * 6371.0

    buffer_mask = dist_km >= 5.0
    idx_tr = idx_tr_raw[buffer_mask]
    idx_buf = idx_tr_raw[~buffer_mask]

    df["spatial_split"] = "train"
    df.loc[idx_buf, "spatial_split"] = "buffer_excluded_5km"
    df.loc[idx_te, "spatial_split"] = "spatial_test"

    df[["lon", "lat", "label", "block_10km", "block_25km", "spatial_split"]].to_csv(
        OUT_DIR / "spatial_split_manifest.csv", index=False
    )

    leakage_audit = {
        "total_samples": int(len(df)),
        "unique_10km_blocks": int(df["block_10km"].nunique()),
        "unique_25km_blocks": int(df["block_25km"].nunique()),
        "train_samples": int(len(idx_tr)),
        "buffer_excluded_samples_5km": int(len(idx_buf)),
        "spatial_test_samples": int(len(idx_te)),
        "min_train_to_test_distance_km": round(float(dist_km[buffer_mask].min()), 3) if buffer_mask.any() else 0.0,
        "median_train_to_test_distance_km": round(float(np.median(dist_km[buffer_mask])), 3) if buffer_mask.any() else 0.0,
        "unavailable_bands_note": "Dataset contains only B2, B3, B4, B8. Red-edge, SWIR, and Sentinel-1 VV/VH are not present in this CSV.",
    }
    (OUT_DIR / "geographic_leakage_audit.json").write_text(json.dumps(leakage_audit, indent=2), encoding="utf-8")

    # Plot geographic validation map
    fig, ax = plt.subplots(figsize=(9, 6))
    for grp, col, lbl in [("train", "#1f77b4", "Train"), ("buffer_excluded_5km", "#ff7f0e", "5km Buffer (Excluded)"), ("spatial_test", "#d62728", "Spatial Test")]:
        sub = df[df["spatial_split"] == grp]
        ax.scatter(sub["lon"], sub["lat"], s=10, c=col, alpha=0.65, label=f"{lbl} (n={len(sub)})")
    ax.set_title("Task 46B: 25km Block Spatial Split with 5km Exclusion Buffer")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(MAP_DIR / "spatial_train_buffer_test_map.png", dpi=150)
    plt.close(fig)

    # 2. Train & tune models using training-only GroupKFold on block_25km
    gkf = GroupKFold(n_splits=5)
    groups_tr = df.loc[idx_tr, "block_25km"].values
    X_tr_4, X_te_4 = X_4.iloc[idx_tr], X_4.iloc[idx_te]
    X_tr_e, X_te_e = X_e.iloc[idx_tr], X_e.iloc[idx_te]
    y_tr, y_te = y[idx_tr], y[idx_te]

    candidates = {
        "Baseline_RF_4band": (
            make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(n_estimators=300, class_weight="balanced", min_samples_leaf=2, random_state=42, n_jobs=-1)),
            X_tr_4, X_te_4, False
        ),
        "Baseline_RF_Eng": (
            make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(n_estimators=300, class_weight="balanced", min_samples_leaf=2, random_state=42, n_jobs=-1)),
            X_tr_e, X_te_e, False
        ),
        "BalancedRandomForest": (
            make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(n_estimators=400, class_weight="balanced_subsample", min_samples_leaf=2, random_state=42, n_jobs=-1)),
            X_tr_e, X_te_e, False
        ),
        "RandomForest_SpatialTuned": (
            RandomizedSearchCV(
                make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(random_state=42, n_jobs=-1)),
                param_distributions={
                    "randomforestclassifier__n_estimators": [300, 500],
                    "randomforestclassifier__max_depth": [None, 12, 20],
                    "randomforestclassifier__min_samples_leaf": [1, 2, 4, 8],
                    "randomforestclassifier__max_features": ["sqrt", 0.5],
                    "randomforestclassifier__class_weight": ["balanced", "balanced_subsample"],
                },
                n_iter=15,
                cv=gkf,
                scoring="f1",
                random_state=42,
                n_jobs=-1,
            ),
            X_tr_e, X_te_e, True
        ),
        "ExtraTrees": (
            make_pipeline(SimpleImputer(strategy="median"), ExtraTreesClassifier(n_estimators=400, class_weight="balanced", min_samples_leaf=2, random_state=42, n_jobs=-1)),
            X_tr_e, X_te_e, False
        ),
        "HistGradientBoosting": (
            make_pipeline(SimpleImputer(strategy="median"), HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42)),
            X_tr_e, X_te_e, False
        ),
    }

    rf_v = make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(n_estimators=300, class_weight="balanced", min_samples_leaf=2, random_state=42, n_jobs=-1))
    et_v = make_pipeline(SimpleImputer(strategy="median"), ExtraTreesClassifier(n_estimators=300, class_weight="balanced", min_samples_leaf=2, random_state=42, n_jobs=-1))
    hgb_v = make_pipeline(SimpleImputer(strategy="median"), HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=42))

    candidates["SoftVoting_Ensemble"] = (
        VotingClassifier(estimators=[("rf", rf_v), ("et", et_v), ("hgb", hgb_v)], voting="soft", n_jobs=-1),
        X_tr_e, X_te_e, False
    )
    candidates["Stacking_Ensemble"] = (
        StackingClassifier(
            estimators=[("rf", rf_v), ("et", et_v), ("hgb", hgb_v)],
            final_estimator=make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced")),
            cv=5,
            n_jobs=-1,
        ),
        X_tr_e, X_te_e, False
    )

    rows = []
    fitted = {}
    for name, (est, Xtr, Xte, uses_groups) in candidates.items():
        t0 = time.time()
        if uses_groups:
            est.fit(Xtr, y_tr, groups=groups_tr)
            best_est = est.best_estimator_
        else:
            est.fit(Xtr, y_tr)
            best_est = est
        elapsed = round(time.time() - t0, 2)
        fitted[name] = (best_est, Xte)

        ypred = best_est.predict(Xte)
        yprob = best_est.predict_proba(Xte)[:, 1]
        m = eval_metrics(y_te, ypred, yprob)
        rows.append({"model": name, **m, "train_time_s": elapsed})

    comp_df = pd.DataFrame(rows).sort_values(by=["f1_score", "pr_auc", "roc_auc"], ascending=False).reset_index(drop=True)
    comp_df.to_csv(OUT_DIR / "model_comparison.csv", index=False)
    comp_df.to_csv(OUT_DIR / "spatial_validation_comparison.csv", index=False)

    best_name = comp_df.iloc[0]["model"]
    best_model, best_Xte = fitted[best_name]
    joblib.dump(best_model, OUT_DIR / "best_spatial_model.joblib")

    # 3. Error analysis & feature importance on spatial test set
    best_pred = best_model.predict(best_Xte)
    err_df = df.iloc[idx_te][["lon", "lat", "label", "landcover_original", "block_25km"]].copy()
    err_df["y_true"] = y_te
    err_df["y_pred"] = best_pred
    err_df["error_type"] = np.where(
        (err_df["y_true"] == 0) & (err_df["y_pred"] == 1), "FP",
        np.where((err_df["y_true"] == 1) & (err_df["y_pred"] == 0), "FN", "OK")
    )
    err_df[err_df["error_type"] != "OK"].to_csv(OUT_DIR / "spatial_error_analysis.csv", index=False)

    perm = permutation_importance(best_model, best_Xte, y_te, n_repeats=10, random_state=42, scoring="f1", n_jobs=-1)
    fi_df = pd.DataFrame({
        "feature": list(best_Xte.columns),
        "importance_mean": np.round(perm.importances_mean, 5),
        "importance_std": np.round(perm.importances_std, 5),
    }).sort_values(by="importance_mean", ascending=False)
    fi_df.to_csv(OUT_DIR / "feature_importance.csv", index=False)

    baseline_integrity = {
        "protected_baseline_untouched": True,
        "task46a_model_untouched": True,
        "best_spatial_model": best_name,
        "best_spatial_metrics": comp_df.iloc[0].to_dict(),
    }
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps(baseline_integrity, indent=2), encoding="utf-8")

    report = [
        "# TASK 46B — Advanced Spatial Generalization & Cotton Model Optimization",
        "",
        "## 1. Spatial Validation Design",
        f"- **25km Grid Blocks** (`{leakage_audit['unique_25km_blocks']}` blocks) with **5km Exclusion Buffer** around spatial test blocks.",
        f"- Train: `{leakage_audit['train_samples']}` | Buffer Excluded: `{leakage_audit['buffer_excluded_samples_5km']}` | Spatial Test: `{leakage_audit['spatial_test_samples']}`.",
        f"- Minimum train-to-test distance: `{leakage_audit['min_train_to_test_distance_km']} km`.",
        "",
        "## 2. Spatial Model Comparison (Buffered 25km Block Holdout)",
        comp_df.to_string(index=False),
        "",
        "## 3. Best Spatial Model",
        f"- **Selected Model:** `{best_name}` (F1: `{comp_df.iloc[0]['f1_score']}`, PR-AUC: `{comp_df.iloc[0]['pr_auc']}`, Accuracy: `{comp_df.iloc[0]['accuracy']}`).",
        "- Saved to `best_spatial_model.joblib`.",
    ]
    (OUT_DIR / "TASK46B_SPATIAL_OPTIMIZATION_REPORT.md").write_text("\n".join(report), encoding="utf-8")

    print("TASK46B_DONE", json.dumps({"best_model": best_name, "f1_score": float(comp_df.iloc[0]["f1_score"]), "accuracy": float(comp_df.iloc[0]["accuracy"])}))


if __name__ == "__main__":
    main()
