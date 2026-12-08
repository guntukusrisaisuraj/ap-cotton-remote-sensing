# AP Cotton Remote Sensing — Updated 98% Completion Roadmap (M01–M12)

- **Generated:** `2026-12-09T00:50+05:30`
- **Scope:** Original 12 active modules (`M01`–`M12`) only; M13 and mobile/APK remain outside the 12-module score.
- **Current Verified Baseline:** **`94.58%`** (`1,135 / 1,200` — unchanged; no scores modified by this roadmap).
- **New Target:** **`98.00%`** (`1,176 / 1,200`).
- **Remaining Improvement Required:** **`+41` module-points** (`+3.42` percentage points).

## 1. Current Verified 12-Module Scorecard

| Module | Name | Current Score | Max | Gap | Status |
|---|---|---:|---:|---:|---|
| M01 | Grid & District Foundation | 100 | 100 | 0 | `COMPLETE` |
| M02 | Statewide Acquisition Engine | 100 | 100 | 0 | `COMPLETE_VERIFIED` |
| M03 | Sentinel-2 Statewide Acquisition | 70 | 100 | 30 | `IN_PROGRESS_TASK_11819` |
| M04 | Sentinel-1 SAR Auxiliary | 90 | 100 | 10 | `SOFTWARE_READY_PILOT_ONLY` |
| M05 | 48-Feature S2 Extraction | 100 | 100 | 0 | `COMPLETE_VERIFIED` |
| M06 | Field-Boundary Ground Truth | 90 | 100 | 10 | `SOFTWARE_READY_0_VERIFIED` |
| M07 | U-Net Field-Boundary Segmentation | 90 | 100 | 10 | `TRAINING_NOT_READY` |
| M08 | Cotton Ground Truth Collection | 95 | 100 | 5 | `OPERATIONAL_0_VERIFIED` |
| M09 | Cotton Classification Pipeline | 100 | 100 | 0 | `COMPLETE_SOFTWARE_MODEL_NOT_TRAINED` |
| M10 | Field-Wise & Statewide Acreage Estimation | 100 | 100 | 0 | `COMPLETE_SOFTWARE_NOT_AVAILABLE` |
| M11 | Scientific Validation Protocol | 100 | 100 | 0 | `COMPLETE_SOFTWARE_NOT_VALIDATED` |
| M12 | Web Application | 100 | 100 | 0 | `COMPLETE_VERIFIED` |
| **TOTAL** | **12 Active Modules** | **1,135** | **1,200** | **65** | **`94.58%`** |

## 2. Module-Wise Path to 98% (`+41` of `65` Remaining Points)

| Module | Available Gain | Concrete Requirement | Acceptance Criteria & Evidence | Blocker / Dependency |
|---|---:|---|---|---|
| **M03** | **+25 to +30 pts** (`70 -> 95–100`) | Allow `task-11819` to finish naturally; run `task377_global_reconciliation_and_qa.py`; resolve remaining `1,854` `PENDING` jobs within approved manifest. | Reconciled terminal queue, full-corpus checksum/CRS/valid-pixel QA, 28-district & grid coverage CSVs. | Active `task-11819` (`RUNNING`, untouched). |
| **M06** | **+10 pts** (`90 -> 100`) | Intake genuine authorized VHR (`<= 3 m`) or GPS (`1–5 m`) field boundaries (`EXT-01`) with `provenance.json` & `human_reviewers.json`, verified by 2 independent reviewers. | `> 0` `VERIFIED` & `training_eligible=True` boundaries in `ap_field_boundary_gt_v1.gpkg`. | `EXT-01` external reference data. |
| **M08** | **+5 pts** (`95 -> 100`) | Intake genuine 2-reviewer cotton/non-cotton observations (`EXT-02`): `>= 30` `COTTON` + `>= 30` `NON_COTTON` across `>= 4` spatial blocks. | `check_training_gate()["training_enabled"] == True` on production DB. | `EXT-02` external field observations. |
| **M07** | **+10 pts** (`90 -> 100`) | Install PyTorch/CUDA post-acquisition (RTX 3050 4 GB VRAM), train U-Net/CBAM-ASPP-U-Net on genuine M06 masks, validate IoU/Dice on held-out spatial blocks. | Saved verified checkpoint + independent boundary IoU/Dice report. | Post-acquisition PyTorch/CUDA + `EXT-01`. |
| **M04** | **+10 pts** (`90 -> 100`) | Calibrated (`sigma0`/`gamma0`) statewide SAR coverage & S1/S2 alignment verification beyond pilot-only DN rasters. | Calibrated SAR QC + statewide coverage report. | External calibrated SAR data. |

## 3. Clear Distinction of Readiness States
1. **Software Completion (`94.58%` verified):** All 12 modules' software pipelines, guards, APIs, and web UI are implemented and tested (`0` critical software defects).
2. **Model Training (`MODEL_NOT_TRAINED` / `TRAINING_NOT_READY`):** Zero production models trained; strictly gated on genuine `EXT-01`/`EXT-02` ground truth.
3. **Scientific Validation (`SCIENTIFICALLY_VALIDATED=False`):** Software validation math is `100%` tested, but scientific accuracy cannot be claimed until a trained model is evaluated on genuine spatially independent reference data (`actual_cotton_acreage=NOT_AVAILABLE`).

## 4. Safeguards Preserved
- `task-11819` left untouched (`RUNNING`); `120 GB` ceiling, `15 MB` reservation, max `4` workers, and `80%` valid-pixel gate preserved.
- PyTorch/CUDA not installed during active acquisition; zero fabricated ground truth, predictions, acreage, or accuracy.
- All previous reports in `FINAL_REPORTS/` preserved.
