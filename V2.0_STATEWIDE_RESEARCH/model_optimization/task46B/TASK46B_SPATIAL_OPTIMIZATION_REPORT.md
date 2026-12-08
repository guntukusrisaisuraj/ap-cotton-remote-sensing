# TASK 46B — Advanced Spatial Generalization & Cotton Model Optimization

## 1. Spatial Validation Design
- **25km Grid Blocks** (`88` blocks) with **5km Exclusion Buffer** around spatial test blocks.
- Train: `2179` | Buffer Excluded: `320` | Spatial Test: `484`.
- Minimum train-to-test distance: `5.011 km`.

## 2. Spatial Model Comparison (Buffered 25km Block Holdout)
                    model  accuracy  precision  recall  f1_score  roc_auc  pr_auc  specificity  train_time_s
               ExtraTrees    0.9070     0.9036  0.9146    0.9091   0.9506  0.9388       0.8992          1.03
          Baseline_RF_Eng    0.9029     0.9129  0.8943    0.9035   0.9511  0.9470       0.9118          1.09
        Stacking_Ensemble    0.9008     0.9057  0.8984    0.9020   0.9514  0.9415       0.9034         10.03
      SoftVoting_Ensemble    0.8988     0.8956  0.9065    0.9010   0.9513  0.9443       0.8908          1.51
     BalancedRandomForest    0.8967     0.8984  0.8984    0.8984   0.9475  0.9446       0.8950          2.35
     HistGradientBoosting    0.8946     0.8916  0.9024    0.8970   0.9457  0.9386       0.8866          1.62
RandomForest_SpatialTuned    0.8967     0.9153  0.8780    0.8963   0.9511  0.9442       0.9160         44.77
        Baseline_RF_4band    0.8905     0.9038  0.8780    0.8907   0.9478  0.9417       0.9034          1.11

## 3. Best Spatial Model
- **Selected Model:** `ExtraTrees` (F1: `0.9091`, PR-AUC: `0.9388`, Accuracy: `0.907`).
- Saved to `best_spatial_model.joblib`.