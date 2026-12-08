# FINAL MODULE-WISE EVIDENCE (M01–M12)

- **Authoritative Overall Score:** `SUM(M01..M12) / 12 = 985 / 12 = 82.08%` (M13 Android permanently excluded).

| Module | Prev % | Final % | Key Files | Executed Tests & Results | Evidence Location | Remaining Work |
|---|---:|---:|---|---|---|---|
| **M01** | 100% | 100% | `ap_statewide_10km_equal_area_grid_epsg6933.gpkg` | Intact (`28` districts, `1,722` cells) | `V2.0_STATEWIDE_RESEARCH/data/grid/` | None |
| **M02** | 95% | 95% | `scripts/task359_statewide_engine.py` | Master CLI `7/7 PASS` | `scripts/ap_cotton_master_cli.py` | Post-retry global QA |
| **M03** | 60% | 60% | `scripts/task377_post_run_bounded_retry.py` | `E2E-06 PASS` (`3,439` validated) | `data/task375_wave1_acquisition/task375_wave1_queue.sqlite` | Finish `task-11819`, `1,854` pending, global QA |
| **M04** | 70% | 70% | `cotton_classifier/sar_features.py` | `M04 3/3 PASS` | `data/sprint_m04_m07_m13/M04_SAR_TEST_RESULTS.csv` | Statewide calibrated SAR |
| **M05** | 95% | 95% | `cotton_classifier/features.py`, `multisource_fusion.py` | `12-mod verify PASS`, `E2E canary 48+6 PASS` | `data/e2e_classification_challenge/E2E_CLASSIFICATION_PIPELINE_REPORT.json` | Statewide extraction after M03 |
| **M06** | 55% | 55% | `scripts/m06_field_boundary_readiness_audit.py` | `M06 7/7 PASS` | `data/m06_field_boundary_readiness/M06_TEST_RESULTS.csv` | Genuine VHR/GPS boundaries (`0` verified) |
| **M07** | 80% | 80% | `unet_field_boundary/model.py`, `cbam_aspp_unet.py`, `dataset.py`, `eval_and_infer.py` | `M07 7/7` + `3/3 PASS` | `data/m07_unet_readiness/M07_TEST_RESULTS.csv` | Genuine masks + post-acq PyTorch/CUDA |
| **M08** | 85% | 85% | `scripts/task390_cotton_gt_store.py`, `multisource_fusion.py` | `E2E-01/05` + `5/5 exclusion PASS` | `data/e2e_classification_challenge/E2E_CLASSIFICATION_TEST_RESULTS.csv` | Genuine 2-reviewer cotton labels (`0` verified) |
| **M09** | 75% | 85% | `cotton_classifier/e2e_pipeline.py`, `pipeline.py` | `E2E 6/6 PASS` | `data/e2e_classification_challenge/E2E_CLASSIFICATION_TEST_RESULTS.csv` | Genuine labels & model training |
| **M10** | 85% | 85% | `acreage_estimation/estimator.py` | `M10 5/5 PASS` | `data/m10_m11_readiness/M10_M11_TEST_RESULTS.csv` | Trained M09 model (`NOT_AVAILABLE`) |
| **M11** | 85% | 85% | `scientific_validation/validator.py` | `M11 5/5` + `E2E-02 PASS` | `data/m10_m11_readiness/M10_M11_TEST_RESULTS.csv` | Independent eval set (`SCIENTIFICALLY_VALIDATED=False`) |
| **M12** | 90% | 90% | `scripts/ap_cotton_prototype_api.py`, `web_app/src/components/PrototypeDashboardPage.tsx` | `tsc` exit `0`, `vite build` `14.45s` **PASS** | `web_app/dist/index.html` | Authorized port-8000 cleanup (`PID 20264`/`35780`) |
