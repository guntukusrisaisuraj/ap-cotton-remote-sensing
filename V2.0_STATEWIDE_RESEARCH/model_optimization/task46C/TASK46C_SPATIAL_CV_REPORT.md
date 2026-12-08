# TASK 46C — Repeated Spatial Cross-Validation & Model Stability Audit

## 1. Experimental Design
- **Locked Holdout:** Task 46B's `484`-sample buffered spatial test set remained **100% untouched**.
- **Training Pool:** `2,179` Task 46B training samples across `69` unique 25 km blocks.
- **Repeated Spatial CV:** 3 repeats x 5 folds (`15` reliable folds) with a **5 km exclusion buffer** between train and validation blocks.

## 2. Model Stability Summary
                  model  n_folds  f1_mean  f1_std  f1_worst  acc_mean  acc_std  acc_worst  pr_auc_mean  roc_auc_mean  prec_mean  rec_mean  spec_mean
             ExtraTrees       15   0.9175  0.0322    0.8670    0.9098   0.0274     0.8696       0.9630        0.9616     0.9138    0.9228     0.8961
      Stacking_Ensemble       15   0.9151  0.0335    0.8584    0.9078   0.0290     0.8639       0.9642        0.9618     0.9177    0.9142     0.9025
Engineered_RandomForest       15   0.9118  0.0357    0.8534    0.9041   0.0298     0.8638       0.9641        0.9612     0.9110    0.9146     0.8935
  Balanced_RandomForest       15   0.9105  0.0374    0.8511    0.9020   0.0309     0.8522       0.9637        0.9610     0.9018    0.9218     0.8811
    SoftVoting_Ensemble       15   0.9084  0.0366    0.8502    0.8996   0.0294     0.8522       0.9640        0.9615     0.8994    0.9198     0.8780
   HistGradientBoosting       15   0.9027  0.0389    0.8182    0.8931   0.0294     0.8421       0.9592        0.9567     0.8909    0.9173     0.8670

## 3. Selected Model & Conclusions
- **Most Reliable Model:** `ExtraTrees` (Mean F1: `0.9175` ± `0.0322`, Worst-fold F1: `0.867`).
- **Transfer Limitation:** All samples are from Xinjiang, China (4 bands: B2, B3, B4, B8). No Andhra Pradesh ground-truth labels exist in this dataset; AP accuracy cannot be claimed.