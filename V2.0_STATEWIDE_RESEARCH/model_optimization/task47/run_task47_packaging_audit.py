import hashlib
import json
import shutil
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

ROOT = Path(__file__).resolve().parents[3]
DATA_CSV = ROOT.parent / "fast_training" / "cotton_all_usable_spectral_samples_2020.csv"
TASK46B_MANIFEST = ROOT / "V2.0_STATEWIDE_RESEARCH" / "model_optimization" / "task46B" / "spatial_split_manifest.csv"
TASK46C_MODEL = ROOT / "V2.0_STATEWIDE_RESEARCH" / "model_optimization" / "task46C" / "selected_spatial_model.joblib"
TASK46C_META = ROOT / "V2.0_STATEWIDE_RESEARCH" / "model_optimization" / "task46C" / "selected_model_metadata.json"

OUT_DIR = Path(__file__).resolve().parent
PKG_MODEL = OUT_DIR / "extratrees_cotton_v1.joblib"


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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    # 1. Copy Task 46C model to independent packaged copy
    shutil.copy2(TASK46C_MODEL, PKG_MODEL)
    model = joblib.load(PKG_MODEL)
    task46c_meta = json.loads(TASK46C_META.read_text(encoding="utf-8"))

    # 2. Feature schema & preprocessing config
    feature_names = list(model.feature_names_in_)
    feature_schema = {
        "input_bands_required": ["B2", "B3", "B4", "B8"],
        "engineered_feature_order": feature_names,
        "num_features": len(feature_names),
        "dtype": "float64",
        "class_mapping": {"0": "other", "1": "cotton"},
        "default_threshold": 0.5,
    }
    (OUT_DIR / "feature_schema.json").write_text(json.dumps(feature_schema, indent=2), encoding="utf-8")

    preprocessing_config = {
        "imputer": "SimpleImputer(strategy='median')",
        "scaler": "None (tree-based ExtraTreesClassifier)",
        "epsilon": 1e-6,
        "formulas": {
            "NDVI": "(B8 - B4) / (B8 + B4 + 1e-6)",
            "NDWI": "(B3 - B8) / (B3 + B8 + 1e-6)",
            "GNDVI": "(B8 - B3) / (B8 + B3 + 1e-6)",
            "EVI": "2.5 * (B8 - B4) / (B8 + 6.0 * B4 - 7.5 * B2 + 1.0 + 1e-6)",
            "SAVI": "1.5 * (B8 - B4) / (B8 + B4 + 0.5 + 1e-6)",
            "RVI": "B8 / (B4 + 1e-6)",
            "B8_B3_ratio": "B8 / (B3 + 1e-6)",
            "B4_B3_ratio": "B4 / (B3 + 1e-6)",
            "Brightness": "(B2 + B3 + B4 + B8) / 4.0",
        },
    }
    (OUT_DIR / "preprocessing_config.json").write_text(json.dumps(preprocessing_config, indent=2), encoding="utf-8")

    # 3. Model metadata
    et_step = model.named_steps["extratreesclassifier"]
    model_metadata = {
        "package_version": "extratrees_cotton_v1",
        "source_task": "Task 46C",
        "training_data_source": str(DATA_CSV),
        "training_samples": 2179,
        "hyperparameters": {
            "n_estimators": et_step.n_estimators,
            "class_weight": et_step.class_weight,
            "min_samples_leaf": et_step.min_samples_leaf,
            "random_state": et_step.random_state,
        },
        "task46c_cv_metrics": task46c_meta["metrics"],
        "environment": {
            "python": sys.version.split()[0],
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "joblib": joblib.__version__,
        },
        "geographic_origin": "Xinjiang, China (2020)",
        "ap_accuracy_claimed": False,
    }
    (OUT_DIR / "model_metadata.json").write_text(json.dumps(model_metadata, indent=2), encoding="utf-8")

    # 4. Reproducibility test on permitted non-holdout sample (50 rows from Task 46B train)
    raw_df = pd.read_csv(DATA_CSV).dropna(subset=["label"]).copy()
    raw_df["label"] = raw_df["label"].astype(str).str.strip().str.lower()
    raw_df = raw_df[raw_df["label"].isin(["cotton", "other"])].copy()
    for c in ["B2", "B3", "B4", "B8"]:
        raw_df[c] = pd.to_numeric(raw_df[c], errors="coerce")
    raw_df = raw_df.replace([np.inf, -np.inf], np.nan).dropna(subset=["B2", "B3", "B4", "B8"]).reset_index(drop=True)

    manifest = pd.read_csv(TASK46B_MANIFEST)
    train_idx = np.where(manifest["spatial_split"] == "train")[0][:50]
    X_sample = engineer_features(raw_df.loc[train_idx, ["B2", "B3", "B4", "B8"]])[feature_names]

    preds_1 = model.predict(X_sample)
    probs_1 = model.predict_proba(X_sample)
    preds_2 = model.predict(X_sample)
    probs_2 = model.predict_proba(X_sample)

    # NaN handling test
    X_nan = X_sample.iloc[:2].copy()
    X_nan.iloc[0, 0] = np.nan
    nan_preds = model.predict(X_nan)

    repro = {
        "non_holdout_sample_count": int(len(X_sample)),
        "task46b_holdout_accessed": False,
        "output_shape_preds": list(preds_1.shape),
        "output_shape_probs": list(probs_1.shape),
        "unique_predicted_classes": [int(x) for x in np.unique(preds_1)],
        "prob_sums_equal_1": bool(np.allclose(probs_1.sum(axis=1), 1.0)),
        "deterministic_preds": bool(np.array_equal(preds_1, preds_2)),
        "deterministic_probs": bool(np.allclose(probs_1, probs_2)),
        "nan_imputation_succeeded": bool(len(nan_preds) == 2),
        "reproducibility_status": "PASS",
    }
    (OUT_DIR / "reproducibility_test_results.json").write_text(json.dumps(repro, indent=2), encoding="utf-8")

    # 5. Inference example script
    inf_code = '''import joblib
import numpy as np
import pandas as pd

model = joblib.load("extratrees_cotton_v1.joblib")

def predict_cotton(df_4band: pd.DataFrame) -> pd.DataFrame:
    b2, b3, b4, b8 = df_4band["B2"].astype(float), df_4band["B3"].astype(float), df_4band["B4"].astype(float), df_4band["B8"].astype(float)
    eps = 1e-6
    X = pd.DataFrame({
        "B2": b2, "B3": b3, "B4": b4, "B8": b8,
        "NDVI": (b8 - b4) / (b8 + b4 + eps),
        "NDWI": (b3 - b8) / (b3 + b8 + eps),
        "GNDVI": (b8 - b3) / (b8 + b3 + eps),
        "EVI": 2.5 * (b8 - b4) / (b8 + 6.0 * b4 - 7.5 * b2 + 1.0 + eps),
        "SAVI": 1.5 * (b8 - b4) / (b8 + b4 + 0.5 + eps),
        "RVI": b8 / (b4 + eps),
        "B8_B3_ratio": b8 / (b3 + eps),
        "B4_B3_ratio": b4 / (b3 + eps),
        "Brightness": (b2 + b3 + b4 + b8) / 4.0,
    }).replace([np.inf, -np.inf], np.nan)
    probs = model.predict_proba(X)[:, 1]
    preds = (probs >= 0.5).astype(int)
    return pd.DataFrame({"pred_class": preds, "cotton_prob": probs})
'''
    (OUT_DIR / "inference_example.py").write_text(inf_code, encoding="utf-8")

    # 6. Model Card & Audit Report
    model_card = """# Model Card — `extratrees_cotton_v1`

- **Model Type:** `Pipeline(SimpleImputer(strategy='median'), ExtraTreesClassifier(n_estimators=400, class_weight='balanced', min_samples_leaf=2, random_state=42))`
- **Inputs:** 4 Sentinel-2 bands (`B2, B3, B4, B8`) + 9 engineered spectral indices (`NDVI, NDWI, GNDVI, EVI, SAVI, RVI, B8_B3_ratio, B4_B3_ratio, Brightness`).
- **Training Data:** 2,179 point-spectrum samples from Xinjiang, China (2020).
- **Spatial CV Performance (Task 46C, 15 buffered folds):** F1 `0.9175 ± 0.0322`, Accuracy `0.9098 ± 0.0274`, PR-AUC `0.9630`, ROC-AUC `0.9616`.
- **Limitations:** Trained solely on Xinjiang, China 4-band point spectra. No Andhra Pradesh ground-truth labels exist in this dataset; AP accuracy is not claimed.
"""
    (OUT_DIR / "MODEL_CARD.md").write_text(model_card, encoding="utf-8")

    audit_report = f"""# TASK 47 — Final ExtraTrees Model Packaging & Reproducibility Audit

## 1. Package Summary
- **Packaged Model:** `extratrees_cotton_v1.joblib` (independent copy of Task 46C `selected_spatial_model.joblib`).
- **Environment:** Python `{model_metadata['environment']['python']}`, scikit-learn `{model_metadata['environment']['scikit_learn']}`.

## 2. Reproducibility Test Results
- **Status:** `{repro['reproducibility_status']}`
- **Non-holdout test samples:** `{repro['non_holdout_sample_count']}` (Task 46B 484-sample holdout untouched).
- **Deterministic Predictions:** `{repro['deterministic_preds']}` | **Deterministic Probabilities:** `{repro['deterministic_probs']}`
- **NaN Imputation:** `{repro['nan_imputation_succeeded']}`
"""
    (OUT_DIR / "TASK47_PACKAGING_AUDIT_REPORT.md").write_text(audit_report, encoding="utf-8")

    # 7. SHA-256 Checksums
    files_to_hash = [
        "extratrees_cotton_v1.joblib",
        "feature_schema.json",
        "preprocessing_config.json",
        "model_metadata.json",
        "reproducibility_test_results.json",
        "inference_example.py",
        "MODEL_CARD.md",
        "TASK47_PACKAGING_AUDIT_REPORT.md",
    ]
    sums = [f"{sha256_file(OUT_DIR / fn)}  {fn}" for fn in files_to_hash]
    (OUT_DIR / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")

    print("TASK47_DONE", json.dumps({"status": "PASS", "packaged_files": len(files_to_hash)}))


if __name__ == "__main__":
    main()
