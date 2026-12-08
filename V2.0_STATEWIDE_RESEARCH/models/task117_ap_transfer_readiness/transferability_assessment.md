# Lubbock-to-AP Transferability Assessment (Task 117)

- **Reusable:** Windowed COG compositing, cloud/NoData masking, spectral index formulas (NDVI, EVI, NDMI, NDWI, SAVI, BSI), and regularized `ExtraTrees` / `RandomForest` spatial-CV methodology.
- **NOT Transferable:** Learned model weights/thresholds from Lubbock (`best_model.joblib`, `th=0.30`), because AP uses `EPSG:6933`, `S1 GRD sigma0` (vs `RTC gamma0`), Kharif/Rabi monsoon phenology, and smaller fragmented fields.
- **Conclusion:** Lubbock benchmark does **not** establish AP cotton accuracy; AP-native reference labels are required.
