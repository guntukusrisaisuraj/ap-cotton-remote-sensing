# Andhra Pradesh QGIS Field-Boundary Annotation Protocol (`AP_FIELD_BOUNDARY_ANNOTATION_PROTOCOL.md`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Task:** Task 5 — Phase 5 Field-Boundary Annotation Workflow  
**Versioned Workspace:** `ground_truth/ap_cotton_gt_v1/task5_acquisition_v1_20261115/`  
**QGIS Annotation GeoPackage Layer:** `field_boundaries/ap_qgis_manual_field_boundaries_v1.gpkg` (layer: `ap_manual_field_boundaries_v1`)  
**U-Net Rasterization & Gate Function:** `rasterize_verified_annotations_for_unet()` in `task5_acquisition_and_verification_engine.py`

---

## 1. Strict Governance Rules for Field-Boundary Annotations

1. **Strict Separation of Field Boundaries and Crop Labels:**
   - Field-boundary polygons represent the **physical agricultural parcel geometry** (bounded by earthen bunds `gattu`/`medlu`, field roads, or irrigation channels).
   - Digitizing a visible field boundary in QGIS **does not** assign a crop class. Every polygon defaults to `crop_label_status = 'Unknown / unverified'` unless linked via `linked_crop_sample_id` to an independently verified field sample.
2. **Ban on Empty Templates or Unverified Masks in U-Net Training:**
   - Empty schema templates (`0` digitized polygons) and automated spectral contour masks (`49` experimental V2 polygons or `128` spectral candidate polygons) must **never** be used as ground-truth masks for U-Net training.
   - `rasterize_verified_annotations_for_unet()` enforces a hard programmatic lock: if `verified_polygons_burned == 0`, calling the rasterizer with `allow_empty_template_for_grid_check=False` (the default) raises a `ValueError` blocking U-Net mask export, and any grid-check raster is tagged `ELIGIBLE_FOR_UNET_TRAINING = FALSE`.

---

## 2. Mandatory Metadata Recorded by the Annotator for Every Polygon

In `field_boundaries/ap_qgis_manual_field_boundaries_v1.gpkg`, the human annotator must record the following required provenance fields for every digitized polygon:

| Field Name | Data Type | Mandatory Requirement & Validation Rule |
| :--- | :--- | :--- |
| **`field_id`** | `string` | Unique parcel ID (`AP_BND_<DIST>_<NNNNNN>`, e.g., `AP_BND_KADAPA_000001`). |
| **`field_id_int`** | `int32` | Unique positive integer (`1, 2, 3, ...`) burned into the 10m instance segmentation raster. |
| **`district_26` & `mandal`** | `string` | Canonical 26-district name and revenue mandal. |
| **`imagery_source`** | `string` | **MANDATORY:** Exact imagery layer(s) used to digitize the boundary (e.g., `KADAPA_PILOT_T43PHS_V2_10m_W3 + Google_Satellite_SubMeter_Basemap`). |
| **`imagery_acquisition_date`** | `string` | **MANDATORY:** Acquisition date or seasonal window of the reference imagery (`YYYY-MM-DD` or `2024-10-19..2024-11-18`). |
| **`annotation_crs`** | `string` | **MANDATORY:** Project CRS active during digitization (`EPSG:32643` for Kadapa `T43PHS`, `EPSG:32644` for Nellore `T44PLA`, or `EPSG:4326`). |
| **`annotation_confidence`** | `string` | **MANDATORY:** `HIGH` (all 4 parcel bunds sharp and unambiguous in both sub-meter basemap and S2 W3/W4 composite), `MEDIUM` (1 bund partially obscured by tree crown), or `LOW` (ambiguous bund — excluded from U-Net training). |
| **`annotation_date` & `annotator_id`** | `string` | ISO-8601 date of digitization and analyst ID. |
| **`boundary_verification_status`** | `string` | Must be `VERIFIED_MANUAL_DIGITIZATION` or `VERIFIED_CADASTRAL_SURVEY` to pass the U-Net rasterization gate. |
| **`area_m2` & `area_ha`** | `float64` | Projected parcel area in native UTM (`EPSG:32643`/`EPSG:32644`) or `EPSG:6933`. Must be `>= 100.0 m²` (`>= 0.01 ha`). |
| **`crop_label_status`** | `string` | Defaults strictly to `Unknown / unverified`. |

---

## 3. Step-by-Step QGIS Annotation Procedure

1. **Load the V2 10m Reference Stack in Native UTM Projection:**
   - For **YSR Kadapa (`T43PHS`)**: Load `geospatial/outputs/multitemporal_v2_20261115/pilot_locations/KADAPA_PILOT_T43PHS/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif` (`EPSG:32643`, `128×128` at `10 m`).
   - For **SPSR Nellore (`T44PLA`)**: Load `geospatial/outputs/multitemporal_v2_20261115/pilot_locations/NELLORE_PILOT_T44PLA/NELLORE_PILOT_T44PLA_multitemporal_10m_stack.tif` (`EPSG:32644`, `128×128` at `10 m`).
2. **Load Sub-Meter Basemap & Configure Multi-Temporal Display:**
   - Place a sub-meter satellite basemap (ESRI World Imagery / Google Satellite) underneath the V2 Sentinel-2 stack.
   - Set the V2 Sentinel-2 stack to False-Color NIR (`Band 39 W3_B8`, `Band 35 W3_B4`, `Band 34 W3_B3`) at `50%` opacity to confirm that the permanent earthen bunds visible on the sub-meter basemap match the active Kharif 2024 cropping parcel boundaries.
3. **Digitize with Topological Snapping Enabled:**
   - Open `field_boundaries/ap_qgis_manual_field_boundaries_v1.gpkg` in Edit mode.
   - Set QGIS Snapping Tolerance to `3.0 m` (Vertex and Segment) and enable **Avoid Overlap on Active Layer**.
   - Trace the inner cropped boundary of each parcel, excluding boundary trees, farm tracks, and field channels.
   - Populate all mandatory attributes (`imagery_source`, `imagery_acquisition_date`, `annotation_crs`, `annotation_confidence`, `boundary_verification_status`).
4. **Run Topology & Raster Alignment Verification:**
   - Run `rasterize_verified_annotations_for_unet()` to verify that the output `10 m` binary and instance masks match the exact CRS, affine transform, pixel dimensions (`128×128`), and `NoData` footprint of the V2 74-band stack.
