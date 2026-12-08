# TASK 46A — Fair Model Benchmark, Baseline Re-Training & Optimization

## 1. Baseline Integrity Audit
- **Leakage into 597-sample holdout?** `False` — `02_train_baseline.py` used the exact same `train_test_split(test_size=0.20, random_state=42, stratify=y)`.
- **Reproduced Accuracy:** `0.9481` (matches `evaluation_report.json`).

## 2. Fair Model Comparison (Identical 80/20 Split, Trained from Scratch)
                      model  accuracy  precision  recall  f1_score  roc_auc  pr_auc  specificity    fpr    fnr  train_time_s
       BalancedRandomForest    0.9095     0.9208  0.9208    0.9208   0.9536  0.9558       0.8945 0.1055 0.0792          2.12
        SoftVoting_Ensemble    0.9062     0.9228  0.9120    0.9174   0.9526  0.9565       0.8984 0.1016 0.0880          1.51
         RandomForest_Tuned    0.9045     0.9152  0.9179    0.9165   0.9559  0.9570       0.8867 0.1133 0.0821         34.03
          Stacking_Ensemble    0.9045     0.9226  0.9091    0.9158   0.9529  0.9565       0.8984 0.1016 0.0909         10.04
  Baseline_RF_Eng_Retrained    0.9045     0.9251  0.9062    0.9156   0.9546  0.9600       0.9023 0.0977 0.0938          1.31
                 ExtraTrees    0.9028     0.9150  0.9150    0.9150   0.9520  0.9558       0.8867 0.1133 0.0850          1.11
Baseline_RF_4band_Retrained    0.8995     0.9169  0.9062    0.9115   0.9553  0.9571       0.8906 0.1094 0.0938          1.32
       HistGradientBoosting    0.8844     0.8931  0.9062    0.8996   0.9488  0.9569       0.8555 0.1445 0.0938          1.65

## 3. Spatial Generalization Check (20-Cluster KMeans GroupShuffleSplit)
- Spatial Test Rows: `598`
- Spatial Accuracy: `0.8562` | Spatial F1: `0.8045` | Spatial PR-AUC: `0.8877`

## 4. Best Model Selected
- **Selected Model:** `BalancedRandomForest` (saved to `best_model_v2.joblib`).
- **Unavailable Optional Packages:** `xgboost`, `lightgbm`, `catboost`, `optuna`.