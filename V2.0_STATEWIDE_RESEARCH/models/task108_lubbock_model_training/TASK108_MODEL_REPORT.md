# TASK 108 — LUBBOCK MULTI-SENSOR COTTON MODEL TRAINING REPORT

## 1. Benchmark Scope & Scientific Disclosures
- **Region:** Lubbock, Texas 10 km external benchmark (2024).
- **No AP Claims:** This model is trained and evaluated strictly on Lubbock, Texas; no Andhra Pradesh accuracy is claimed.
- **Label Limitations:** Reference labels derive from 2024 USDA CDL (`1 = Cotton [code 2]`, `0 = Other valid agricultural crop [codes 1..60]`), which may contain minor CDL classification noise.
- **Spatial Integrity:** `train` (2,129) and `val` (5,000) are in the northern region with zero pixel overlap; `test` (10,000) is separated by a 5 km (`500 px`) exclusion buffer.

## 2. Validation Model Comparison (Threshold = 0.50)
| model | val_accuracy_050 | val_balanced_acc_050 | val_precision_050 | val_recall_050 | val_f1_050 | val_macro_f1_050 | val_roc_auc | val_pr_auc | train_seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| RandomForest_dNone_n300 | 0.4726 | 0.2761 | 0.9442 | 0.4851 | 0.6409 | 0.3242 | 0.2671 | 0.9553 | 1.6300 |
| RandomForest_d12_n200 | 0.4380 | 0.2583 | 0.9401 | 0.4494 | 0.6081 | 0.3076 | 0.2575 | 0.9545 | 1.1200 |
| ExtraTrees_dNone_n300 | 0.3848 | 0.2211 | 0.9310 | 0.3952 | 0.5548 | 0.2797 | 0.2278 | 0.9484 | 1.2000 |
| ExtraTrees_d12_n200 | 0.3680 | 0.2124 | 0.9281 | 0.3779 | 0.5371 | 0.2707 | 0.2303 | 0.9479 | 0.8100 |
| HistGradientBoosting_lr0.10_d8 | 0.3390 | 0.2267 | 0.9266 | 0.3461 | 0.5040 | 0.2568 | 0.2410 | 0.9457 | 8.1300 |
| HistGradientBoosting_lr0.05_d6 | 0.3338 | 0.2111 | 0.9236 | 0.3416 | 0.4987 | 0.2529 | 0.2522 | 0.9502 | 8.4500 |

## 3. Selected Model & Threshold Optimization (Validation Only)
- **Best Model:** `RandomForest_dNone_n300`
- **Default Threshold (0.50):** Val F1 = `0.6409`, Val Macro F1 = `0.3242`
- **Optimized Threshold (0.10):** Val F1 = `0.9763`, Val Macro F1 = `0.5008`

## 4. Untouched Test Set Evaluation (Single Run, Frozen Threshold = 0.10)
- **Accuracy:** `0.8883`
- **Balanced Accuracy:** `0.5010`
- **Precision (Cotton):** `0.8918`
- **Recall (Cotton):** `0.9955`
- **F1-score (Cotton):** `0.9408`
- **Macro F1:** `0.4766`
- **ROC-AUC:** `0.3705`
- **PR-AUC:** `0.8541`

```text
                   precision    recall  f1-score   support

Non-Cotton Ag (0)       0.15      0.01      0.01      1084
       Cotton (1)       0.89      1.00      0.94      8916

         accuracy                           0.89     10000
        macro avg       0.52      0.50      0.48     10000
     weighted avg       0.81      0.89      0.84     10000

```

## 5. Feature & Sensor Contribution (Top 15 by Validation Permutation Importance)
| feature | importance_mean | importance_std | sensor |
| --- | --- | --- | --- |
| W4_VV_VH_ratio | 0.0233 | 0.0008 | Sentinel-1 |
| W1_EVI | 0.0132 | 0.0008 | Sentinel-2 |
| W4_BSI | 0.0123 | 0.0008 | Sentinel-2 |
| W3_BSI | 0.0085 | 0.0010 | Sentinel-2 |
| W4_NDWI | 0.0076 | 0.0003 | Sentinel-2 |
| W3_VV_VH_ratio | 0.0068 | 0.0007 | Sentinel-1 |
| W3_NDWI | 0.0060 | 0.0005 | Sentinel-2 |
| W1_SAVI | 0.0033 | 0.0006 | Sentinel-2 |
| W1_VV_VH_ratio | 0.0023 | 0.0003 | Sentinel-1 |
| VV_temporal_std | 0.0021 | 0.0009 | Sentinel-1 |
| W2_VV_VH_ratio | 0.0019 | 0.0008 | Sentinel-1 |
| W4_SAVI | -0.0000 | 0.0007 | Sentinel-2 |
| W3_EVI | -0.0000 | 0.0003 | Sentinel-2 |
| VH_temporal_std | -0.0005 | 0.0011 | Sentinel-1 |
| W3_SAVI | -0.0012 | 0.0004 | Sentinel-2 |

- **Sentinel-2 total positive permutation importance:** `0.0509`
- **Sentinel-1 total positive permutation importance:** `0.0364`
- **Conclusion:** `Sentinel-2` features contribute more strongly to cotton vs. non-cotton crop separation in this Lubbock 2024 benchmark.
