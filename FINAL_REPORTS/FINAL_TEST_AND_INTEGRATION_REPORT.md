# FINAL TEST AND INTEGRATION REPORT

- **Generated:** `2026-12-08T23:41+05:30`

## Executed Test Suites (Actual Results Only)
| Suite / Command | Passed | Failed | Status | Notes |
|---|---:|---:|---|---|
| `python V2.0_STATEWIDE_RESEARCH/scripts/e2e_classification_pipeline_tests.py` | 6 | 0 | **PASS** | Eligibility, 10km/5km split, sufficiency gate, raster writer, canary 48+6 extraction |
| `python V2.0_STATEWIDE_RESEARCH/scripts/m06_field_boundary_readiness_audit.py` | 7 | 0 | **PASS** | `VerifiedBoundaries=0`, `TrainingEligible=False` |
| `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe V2.0_STATEWIDE_RESEARCH\scripts\m07_unet_readiness_audit.py` | 7 | 0 | **PASS** | `TRAINING_NOT_READY` |
| `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe V2.0_STATEWIDE_RESEARCH\scripts\m10_m11_verification_suite.py` | 10 | 0 | **PASS** | `Acreage=NOT_AVAILABLE`, `SCIENTIFICALLY_VALIDATED=False` |
| `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe V2.0_STATEWIDE_RESEARCH\scripts\m04_m07_m13_sprint_suite.py` | 8 | 0 | **PASS** | Lee filter, UTM->EPSG:6933 reprojection, patch & inference guards |
| `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe V2.0_STATEWIDE_RESEARCH\scripts\research_sprint_e2e_acceptance.py` | 11 | 0 | **PASS** | CBAM-ASPP-UNet 4GB VRAM fit, GLCM texture, red-edge guard |
| `ap_cotton_master_cli.run_system_health_check()` | 7 | 0 | **PASS** | All 7 cross-module checks pass |
| `cd web_app; npx tsc --noEmit` | 1 | 0 | **PASS** | `tsc_exit=0` |
| `cd web_app; npm run build` | 1 | 0 | **PASS** | `✓ built in 14.45s` |
| Live HTTP probe `http://127.0.0.1:8000/api/prototype/*` | 0 | 5 | **FAIL (BLOCKED)** | `RemoteDisconnected` due to duplicate port-8000 listeners (`PID 20264`, `PID 35780`; untouched awaiting explicit approval) |

## MISSING_EVIDENCE
- Live browser verification of the new `/api/prototype/classification/pipeline` card is pending explicit approval to terminate duplicate port-8000 listeners (`PID 20264`, `PID 35780`) and restart a single clean backend.
