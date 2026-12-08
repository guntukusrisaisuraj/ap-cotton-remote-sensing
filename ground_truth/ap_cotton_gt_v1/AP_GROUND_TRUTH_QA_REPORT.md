# Andhra Pradesh Ground-Truth Quality Assurance & Validation Report (`ap_cotton_gt_v1`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**QA Version:** `ap_cotton_gt_v1` (Task 4 — Pre-Training Ground-Truth Validation)  
**Validation Script:** `ground_truth/ap_cotton_gt_v1/validate_and_prepare_gt_v1.py`  
**Machine-Readable Results:**
- `ground_truth/ap_cotton_gt_v1/quality_reports/gt_v1_validation_summary.json`
- `ground_truth/ap_cotton_gt_v1/quality_reports/gt_v1_nine_gate_audit_results.csv`
- `ground_truth/ap_cotton_gt_v1/rejected_samples/rejected_and_quarantined_workspace_samples.csv`

---

## 1. Executive Summary of Ground-Truth QA Audit

Before any model training or statewide Google Earth Engine export is permitted, all existing sample and polygon files in the repository were subjected to the automated **9-Gate Ground-Truth Quality Assurance Engine** (`GroundTruthQAValidator`).

### Key Forensic Findings
1. **Verified AP Cotton Samples Accepted (`verified_cotton/`):** **`0`**
2. **Verified AP Non-Cotton Samples Accepted (`verified_non_cotton/`):** **`0`**
3. **Verified AP Field-Boundary Polygons Accepted (`field_boundaries/`):** **`0`**
4. **Total Existing Workspace Records Audited & Quarantined/Rejected:** **`3,371` records** across three legacy/template datasets:
   - **`cotton_samples.geojson` (`2,983` records):** **100% Rejected (`2,983 / 2,983`)**. Located in Aksu / Alaer, Xinjiang, China (`lat 40.30°N–41.72°N, lon 79.31°E–84.06°E`). Failed Gate G7 (`OUTSIDE_ANDHRA_PRADESH`), Gate G4 (`UNVERIFIED_CANDIDATE`), Gate G5 (`MISSING_PROVENANCE`), and Gate G9 (`UNMATCHED_IMAGERY`).
   - **`PROTOTYPE_V1_CANDIDATES.csv` (`386` records):** **100% Quarantined/Rejected from Verified Training (`386 / 386`)**.
     - `128` records lie inside Andhra Pradesh (`YSR Kadapa`, scene `S2A_T43PHS_20240616T051417_L2A`) and are automated spectral candidates with zero ground verification. They are assigned canonical class `Unknown / unverified` (`0`) and quarantined in `raw_sources/in_state_unverified_spectral_candidates_128.csv`.
     - `258` records fall outside the Andhra Pradesh state boundary and are rejected into `rejected_samples/`.
   - **`ap_cotton_ground_truth_template.geojson` (`2` records):** **100% Rejected (`2 / 2`)**. Synthetic schema illustration rows (`AP_GT_SAMPLE_000001`, `AP_GT_SAMPLE_000002` in Kurnool/Kallur) flagged by Gate G4 (`SYNTHETIC_TEMPLATE_FIXTURE`).

---

## 2. The 9 Mandatory Ground-Truth Quality Assurance Gates

Every candidate record must pass all 9 gates in `validate_and_prepare_gt_v1.py` (`qa_status == "PASS_VERIFIED"`) before promotion to `verified_cotton/` or `verified_non_cotton/`:

| Gate ID | Quality Check Name | Rule & Technical Implementation | Action on Failure |
| :---: | :--- | :--- | :--- |
| **G1** | **Missing Coordinates or Geometry** | Geometry must be non-null, non-empty, and within valid WGS84 bounds (`-180..180`, `-90..90`). | Reject to `rejected_samples/` |
| **G2** | **Invalid Polygon Topology & Area** | Polygons/MultiPolygons must pass `shapely` GEOS validity (`geom.is_valid`, no self-intersections/bowties) and have projected equal-area `EPSG:6933` area `>= 100.0 m²` (`>= 1` Sentinel-2 10m pixel). | Reject to `rejected_samples/` |
| **G3** | **Duplicate Samples (ID & Spatial Proximity)** | Checks for duplicate `sample_id`/`field_id` AND builds an `EPSG:6933` `cKDTree` to flag any intra-season point pair closer than `30.0 m` (`3` Sentinel-2 10m pixels). | Reject duplicate to `rejected_samples/` |
| **G4** | **Unknown, Unsupported, or Unverified Crop Labels** | `crop_class` must belong to the 9 canonical classes. Records with `crop_class == 'Unknown / unverified'` or `verification_status` not in `{VERIFIED_FIELD_SURVEY, VERIFIED_GOVT_REGISTRY, VERIFIED_RESEARCH_STATION}` are blocked from entering verified training sets. | Quarantine in `raw_sources/` or `rejected_samples/` |
| **G5** | **Missing Dates & Source Provenance** | Requires non-empty `sowing_or_observation_date`, `agricultural_year`, `label_source`, and `verification_method`. | Reject / Quarantine |
| **G6** | **Incorrect or Missing CRS** | Dataset must declare a valid geographic or projected CRS parseable by `pyproj.CRS`. | Reject dataset |
| **G7** | **Samples Outside Andhra Pradesh** | Point/polygon must intersect the authoritative Andhra Pradesh state boundary (`andhra_pradesh_state_geoboundaries_2021.geojson`). | Reject to `rejected_samples/` |
| **G8** | **Spatial Overlap & Train/Val/Test Split Leakage** | Enforces: (a) no shared `spatial_block_10km_id` (`10 km × 10 km` `EPSG:6933` block) across `TRAIN`/`VAL`/`TEST`, (b) no shared `mandal` across splits, and (c) a mandatory `1,000 m` (`1 km`) inter-split spatial buffer verified via `cKDTree`. | Reject / Reassign split |
| **G9** | **Unmatched Seasonal Imagery Window** | Sample must lie inside the 1,872-tile AP statewide grid and have a valid observation date within the Kharif cotton cycle (`June–January`, windows `W1..W4`). | Reject / Quarantine |

---

## 3. Audit Results Table Across Workspace Datasets & Stress Tests

| Dataset Audited | Total Records | Passed Verified (`PASS_VERIFIED`) | Rejected / Quarantined | G1 (Geom) | G2 (Poly) | G3 (Dup `<30m`) | G4 (Class/Unver) | G5 (Date/Source) | G6 (CRS) | G7 (Outside AP) | G8 (Split Leak) | G9 (Imagery Match) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `cotton_samples_xinjiang_2983` | `2,983` | **`0`** | `2,983` | `0` | `0` | `1` | `2,983` | `2,983` | `0` | `2,983` | `0` | `2,983` |
| `prototype_v1_candidates_386` | `386` | **`0`** | `386` | `0` | `0` | `20` | `386` | `386` | `0` | `258` | `0` | `258` |
| `ap_ground_truth_template_2` | `2` | **`0`** | `2` | `0` | `0` | `0` | `2` | `0` | `0` | `0` | `0` | `0` |
| `diagnostic_9_gate_stress_test` | `7` | **`0`** | `7` | `1` | `1` | `2` | `1` | `1` | `7` | `1` | `3` | `3` |

---

## 4. Verification of 10m V2 Multi-Temporal Mask Alignment

The rasterization engine (`rasterize_field_boundaries_to_v2_10m_mask`) was verified against both QA-passed V2 74-band 10m pilot stacks:

1. **YSR Kadapa Pilot (`KADAPA_PILOT_T43PHS`):**
   - Reference Stack: `KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`
   - Output Binary Mask: `field_boundaries/KADAPA_PILOT_T43PHS_verified_field_boundary_mask_10m.tif`
   - Output Instance ID Mask: `field_boundaries/KADAPA_PILOT_T43PHS_verified_field_instance_id_10m.tif`
   - Alignment: `EPSG:32643`, `128 × 128` pixels, `10.0 m × 10.0 m` resolution, `0` verified polygons burned (`16,384` unmapped pixels, `0` false positive verified pixels).
2. **SPSR Nellore Pilot (`NELLORE_PILOT_T44PLA`):**
   - Reference Stack: `NELLORE_PILOT_T44PLA_multitemporal_10m_stack.tif`
   - Output Binary Mask: `field_boundaries/NELLORE_PILOT_T44PLA_verified_field_boundary_mask_10m.tif`
   - Output Instance ID Mask: `field_boundaries/NELLORE_PILOT_T44PLA_verified_field_instance_id_10m.tif`
   - Alignment: `EPSG:32644`, `128 × 128` pixels, `10.0 m × 10.0 m` resolution, `0` verified polygons burned (`16,384` unmapped pixels, `0` false positive verified pixels).
