# Model Card — `extratrees_cotton_v1`

- **Model Type:** `Pipeline(SimpleImputer(strategy='median'), ExtraTreesClassifier(n_estimators=400, class_weight='balanced', min_samples_leaf=2, random_state=42))`
- **Inputs:** 4 Sentinel-2 bands (`B2, B3, B4, B8`) + 9 engineered spectral indices (`NDVI, NDWI, GNDVI, EVI, SAVI, RVI, B8_B3_ratio, B4_B3_ratio, Brightness`).
- **Training Data:** 2,179 point-spectrum samples from Xinjiang, China (2020).
- **Spatial CV Performance (Task 46C, 15 buffered folds):** F1 `0.9175 ± 0.0322`, Accuracy `0.9098 ± 0.0274`, PR-AUC `0.9630`, ROC-AUC `0.9616`.
- **Limitations:** Trained solely on Xinjiang, China 4-band point spectra. No Andhra Pradesh ground-truth labels exist in this dataset; AP accuracy is not claimed.
