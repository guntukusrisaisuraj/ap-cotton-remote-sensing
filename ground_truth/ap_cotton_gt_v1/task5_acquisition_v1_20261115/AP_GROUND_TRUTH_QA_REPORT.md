# Task 5 — Andhra Pradesh Ground-Truth Acquisition & Spatial QA Report (`AP_GROUND_TRUTH_QA_REPORT.md`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Task:** Task 5 — Ground-Truth Acquisition, Candidate Verification, and Spatial Split QA  
**Versioned Workspace:** `ground_truth/ap_cotton_gt_v1/task5_acquisition_v1_20261115/`  
**Machine-Readable QA Summary:** `quality_reports/task5_qa_and_acquisition_summary.json`  
**Execution Date (UTC):** `2026-11-15`

---

## 1. Executive Summary: Verified vs. Unverified & Candidate Counts

In strict adherence to Task 5 governance rules, **actual independently verified sample counts are reported separately from candidate and unverified counts**:

| Inventory Category | Record / Polygon Count | Storage Location | Eligible for Supervised Model Training / U-Net Training? |
| :--- | :---: | :--- | :---: |
| **1. Independently Verified AP Cotton Records (`VERIFIED_COTTON`)** | **`0`** | `verified_cotton/ap_verified_cotton_task5_v1.csv` | **NO (`0` records)** |
| **2. Independently Verified AP Non-Cotton Records (`VERIFIED_NON_COTTON`)** | **`0`** | `verified_non_cotton/ap_verified_non_cotton_task5_v1.csv` | **NO (`0` records)** |
| **3. Independently Verified Manual Field-Boundary Polygons** | **`0`** | `field_boundaries/ap_qgis_manual_field_boundaries_v1.gpkg` | **NO (`0` polygons; U-Net gate locked)** |
| **4. In-State Kadapa Spectral Candidates — `UNVERIFIED`** | **`127`** | `candidate_verification/kadapa_128_candidates_verification_table.csv` | **NO** (`Unknown / unverified`, Class `0`) |
| **5. In-State Kadapa Spectral Candidates — `REJECTED` (Spatial Dup `<30m`)** | **`1`** | `candidate_verification/kadapa_128_candidates_verification_table.csv` | **NO** (`derived_00028`, `27.84m` from `derived_00027`) |
| **6. Out-of-State Spectral Candidates — `REJECTED` (Outside AP)** | **`258`** | `../rejected_samples/rejected_and_quarantined_workspace_samples.csv` | **NO** (Failed Gate G7) |
| **7. Out-of-State Xinjiang Baseline Samples — `REJECTED` (China)** | **`2,983`** | `../rejected_samples/rejected_and_quarantined_workspace_samples.csv` | **NO** (Failed Gate G7) |
| **8. Synthetic Template Fixture Rows — `REJECTED`** | **`2`** | `../rejected_samples/rejected_and_quarantined_workspace_samples.csv` | **NO** (Failed Gate G4) |
| **9. Experimental V2 Model Output Polygons (`Kadapa=20, Nellore=29`)** | **`49`** | `V2.0_STATEWIDE_RESEARCH/geospatial/outputs/` | **NO** (`EXPERIMENTAL_MODEL_OUTPUT`) |

---

## 2. Phase 1 Audit: Task 4 Deliverables Consistency Verification

All 18 files created in Task 4 (`ground_truth/ap_cotton_gt_v1/`) were audited in read-only mode (`run_phase1_task4_consistency_audit()`):
- **File Presence & Immutability:** `18/18` Task 4 deliverables present and unmodified (SHA-256 baseline hashes recorded).
- **Schema Consistency:** All 9 canonical crop classes (`Cotton=1`, `Paddy=2`, `Maize=3`, `Chilli=4`, `Groundnut=5`, `Redgram=6`, `Other crop=7`, `Fallow=8`, `Unknown / unverified=0`) match across `AP_GROUND_TRUTH_SCHEMA.md`, `gt_v1_schema_definition.json`, and `validate_and_prepare_gt_v1.py`.
- **26-District Coverage Consistency:** `26/26` AP districts accounted for (`9 P1`, `8 P2`, `9 P3`), with `0` verified cotton, `0` verified non-cotton, and `128` in-state unverified candidates in `YSR Kadapa`.
- **Task 4 Unit Test Suite:** Executed `test_gt_v1_workflow.py` -> **`4/4` tests passed (`OK`)**.

---

## 3. Phase 3 Audit: Kadapa 128 Candidate Verification Results

- **Original IDs & Coordinates Preserved:** All `128/128` in-state candidate IDs and WGS84 coordinates preserved in `candidate_verification/kadapa_128_candidates_verification_table.csv` and `.gpkg`.
- **V2 Multi-Temporal Imagery Linkage:**
  - `76` candidates (`derived_00001`..`derived_00076`) fall directly inside the `128 × 128` `10 m` V2 pilot stack `KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif` (`EPSG:32643`) and have extracted 4-window NDVI trajectories (`W1: 2024-06-16`, `W2: 2024-08-25`, `W3: 2024-10-19+2024-11-18`, `W4: 2024-12-23`).
  - `52` candidates (`derived_00335`..`derived_00386`) fall inside YSR Kadapa on tile `T43PHS` outside the `1.28 km × 1.28 km` pilot chip.
- **Verification Outcome:** `0` `VERIFIED_COTTON`, `0` `VERIFIED_NON_COTTON`, `127` `UNVERIFIED`, `1` `REJECTED` (`derived_00028` due to `< 30 m` proximity duplicate with `derived_00027`).

---

## 4. Phase 5 & Phase 6 Verification: U-Net Gate & Hierarchical Spatial Split Engine

1. **U-Net Field-Boundary Training Gate (`rasterize_verified_annotations_for_unet`):**
   - Verified that attempting to export a U-Net training mask from an empty or unverified GeoPackage with `allow_empty_template_for_grid_check=False` raises a `ValueError` (`STRICT GOVERNANCE BLOCK`), preventing empty templates or unverified masks from ever entering U-Net training.
   - Grid alignment verification against `KADAPA_PILOT_T43PHS` (`EPSG:32643`, `128×128` at `10 m`) and `NELLORE_PILOT_T44PLA` (`EPSG:32644`, `128×128` at `10 m`) confirmed exact CRS, affine transform, and `NoData` (`255` / `-1`) alignment with `eligible_for_unet_training = False`.
2. **Hierarchical Spatial Split Engine (`HierarchicalSpatialSplitEngine`):**
   - Verified on multi-district test fixtures that:
     - **Class `0` (`Unknown / unverified`) Exclusion:** `100%` of Class `0` or unverified records are assigned `EXCLUDED_UNVERIFIED_CLASS_0` (`class_0_leaked_into_supervised = 0`).
     - **Zero Shared Field / Mandal / 10 km Block Leakage:** Samples sharing a `field_id`, `mandal`, or `spatial_block_10km_id` (`EPSG:6933`) are grouped via union-find connected components into the same split (`shared_field_leakage_count = 0`, `shared_mandal_leakage_count = 0`, `shared_10km_block_leakage_count = 0`).
     - **`1,000 m` Inter-Split Spatial Buffer:** Any samples within `1,000 m` of each other in `EPSG:6933` are grouped into the same split (`inter_split_buffer_violations_count = 0`, minimum observed inter-split distance on multi-district diagnostic fixture = `56,760.14 m`).
3. **Protected Baseline Integrity:**
   - All `113/113` protected baseline files in `deployment/protected_hashes_baseline.tsv` and all `18/18` Task 4 deliverables in `ground_truth/ap_cotton_gt_v1/` are verified untouched.
