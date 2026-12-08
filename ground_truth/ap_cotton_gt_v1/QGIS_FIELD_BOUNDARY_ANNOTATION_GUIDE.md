# QGIS Field-Boundary Annotation & 10m Rasterization Guide (`ap_cotton_gt_v1`)

**Project:** AP Cotton Detection and Acreage Estimation Using Multi-Temporal Sentinel-2 Remote Sensing  
**Standardized GeoPackage Template:** `ground_truth/ap_cotton_gt_v1/field_boundaries/ap_field_boundaries_template_v1.gpkg`  
**10m V2 Rasterization Engine:** `ground_truth/ap_cotton_gt_v1/validate_and_prepare_gt_v1.py` (`rasterize_field_boundaries_to_v2_10m_mask`)

---

## 1. Purpose & Governance Separation

Accurate agricultural parcel boundaries are required to:
1. Train object-based / boundary-aware segmentation models (e.g., U-Net / Mask R-CNN parcel boundary heads) without boundary bleeding across adjacent smallholder fields.
2. Aggregate pixel-level multi-temporal predictions into clean field-level polygons for hectare calculation (`area_m2 / 10000.0`).

### Strict Separation of Field Boundaries from Crop Labels
- **Field-Boundary Delineation (`field_boundaries/`):** Captures the physical geometry of agricultural parcels (earthen bunds, hedgerows, field roads, canal margins). A boundary can be accurately digitized in QGIS from sub-meter basemaps + multi-temporal Sentinel-2 composites **even when the specific crop grown inside the parcel is unknown**.
- **Crop-Type Classification (`verified_cotton/` & `verified_non_cotton/`):** Requires physical in-field verification, *e-Panta* registry proof, or DES CCE / ANGRAU agronomic records.
- **Default Rule:** Every manually digitized polygon in `ap_field_boundaries_template_v1.gpkg` defaults to `crop_label_status = 'Unknown / unverified'` and `linked_sample_id = 'NONE'` unless explicitly linked to a QA-passed verified sample.

---

## 2. Step-by-Step QGIS Setup & Layer Loading

### Step 1: Open QGIS 3.x and Set Project CRS
1. Launch **QGIS** (`QGIS 3.44` or compatible LTR).
2. Load the target V2 10m 74-band multi-temporal stack to anchor the project CRS to the native UTM zone:
   - **YSR Kadapa Pilot (`EPSG:32643` — WGS 84 / UTM zone 43N):**  
     `geospatial/outputs/multitemporal_v2_20261115/pilot_locations/KADAPA_PILOT_T43PHS/KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif`
   - **SPSR Nellore Pilot (`EPSG:32644` — WGS 84 / UTM zone 44N):**  
     `geospatial/outputs/multitemporal_v2_20261115/pilot_locations/NELLORE_PILOT_T44PLA/NELLORE_PILOT_T44PLA_multitemporal_10m_stack.tif`

### Step 2: Configure Multi-Temporal False-Color & Phenology Rendering
To see parcel boundaries clearly across the Kharif season, duplicate the V2 stack layer three times in the QGIS Layers panel and configure:
1. **Layer A — `W3` Peak Flowering False-Color Infrared (Oct–Nov):**
   - Red = **Band 39 (`W3_B8` NIR)**, Green = **Band 35 (`W3_B4` Red)**, Blue = **Band 34 (`W3_B3` Green)**.
   - *Interpretation:* Active irrigated/rainfed crops (Cotton, Chilli, Redgram) appear bright crimson; harvested early Kharif crops (Groundnut, Maize) and field bunds appear cyan/grey.
2. **Layer B — Multi-Window NDVI Phenology Composite (`W1` / `W3` / `W4`):**
   - Red = **Band 64 (`W4_NDVI` Dec–Jan)**, Green = **Band 48 (`W3_NDVI` Oct–Nov)**, Blue = **Band 16 (`W1_NDVI` Jun–Jul)**.
   - *Interpretation:* Parcel boundaries between fields planted on different dates stand out sharply as color transitions.
3. **Layer C — Sub-Meter High-Resolution Basemap (XYZ Tile Reference):**
   - Add **ESRI World Imagery** or **Google Satellite** XYZ layer beneath the Sentinel-2 stack (with Sentinel-2 opacity at `45%`) to trace permanent earthen bunds (`medlu` / `gattu`) at sub-meter precision while verifying that no seasonal field subdivision occurred in Kharif 2024.

### Step 3: Load the Standardized Field-Boundary GeoPackage
1. In QGIS: **Layer -> Add Layer -> Add Vector Layer** -> select:  
   `ground_truth/ap_cotton_gt_v1/field_boundaries/ap_field_boundaries_template_v1.gpkg` (layer: `ap_field_boundaries_v1`).
2. Enable **Project -> Snapping Options**:
   - Mode: **All Layers** / **Vertex and Segment**
   - Tolerance: **`3.0 metres`**
   - Enable **Topological Editing** and **Avoid Overlap on Active Layer** so adjacent parcels share exact boundary edges without slivers or overlaps.

---

## 3. Digitization Rules & Topology Standards

1. **Trace Inner Cropped Footprint (Exclude Trees & Roads):**
   - Trace the inner toe of the earthen field bund (`gattu`), excluding roadside trees, farm ponds, threshing floors, and permanent rock outcrops inside the field.
2. **Minimum Parcel Area (`>= 100 m²`):**
   - Since one Sentinel-2 10m pixel is `100 m²` (`0.01 ha`), do not digitize micro-gardens smaller than `100 m²` (`0.01 ha`). QA Gate G2 rejects any polygon with projected area `< 100.0 m²`.
3. **Strict Polygon Validity (Zero Self-Intersections):**
   - Do not create figure-8 loops, self-touching rings, or unclosed rings. Run **Vector -> Geometry Tools -> Check Validity** (Method: GEOS) before saving edits.
4. **Mandatory Attribute Population:**
   - `field_id`: `AP_FLD_<DIST>_<NNNNNN>` (e.g., `AP_FLD_KADAPA_000001`)
   - `field_id_int`: Sequential integer (`1, 2, 3, ...`)
   - `district_26`: e.g., `YSR Kadapa` or `SPSR Nellore`
   - `mandal`: Official mandal name
   - `annotation_source`: `MANUAL_QGIS_DIGITIZATION`
   - `annotation_date`: `YYYY-MM-DD`
   - `digitizer_id`: Analyst initials/ID
   - `reference_imagery`: e.g., `KADAPA_PILOT_T43PHS_V2_10m + ESRI_World_Imagery`
   - `sentinel2_tile_id`: `T43PHS` or `T44PLA`
   - `boundary_quality_tier`: `VERIFIED_MANUAL_DIGITIZATION`
   - `crop_label_status`: `Unknown / unverified` (unless paired with a verified field sample ID in `linked_sample_id`)

---

## 4. Converting Digitized Polygons into 10m V2 GeoTIFF Masks

Once polygons are saved in the GeoPackage, convert them into pixel-aligned `10 m` GeoTIFF masks matching the exact CRS, affine transform, and `128×128` (or tile-level) grid of the V2 74-band Sentinel-2 stack:

```python
from pathlib import Path
from validate_and_prepare_gt_v1 import rasterize_field_boundaries_to_v2_10m_mask

info = rasterize_field_boundaries_to_v2_10m_mask(
    reference_v2_stack_tif=Path(
        r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\geospatial\outputs\multitemporal_v2_20261115\pilot_locations\KADAPA_PILOT_T43PHS\KADAPA_PILOT_T43PHS_multitemporal_10m_stack.tif"
    ),
    output_binary_mask_tif=Path(
        r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\ground_truth\ap_cotton_gt_v1\field_boundaries\KADAPA_PILOT_T43PHS_verified_field_boundary_mask_10m.tif"
    ),
    output_instance_id_tif=Path(
        r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\ground_truth\ap_cotton_gt_v1\field_boundaries\KADAPA_PILOT_T43PHS_verified_field_instance_id_10m.tif"
    ),
    field_boundaries_gpkg=Path(
        r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\ground_truth\ap_cotton_gt_v1\field_boundaries\ap_field_boundaries_template_v1.gpkg"
    ),
    verified_only=True,
)
print(info)
```

### Output Raster Specifications
1. **`*_verified_field_boundary_mask_10m.tif` (`uint8`):**
   - `1` = Pixel centre falls inside a verified delineated agricultural field boundary (`all_touched=False`).
   - `0` = Unmapped / background / inter-field bund edge.
   - `255` = `NoData` (matches `NaN` pixels in the V2 74-band stack).
2. **`*_verified_field_instance_id_10m.tif` (`int32`):**
   - `>= 1` = Unique `field_id_int` of the delineated parcel.
   - `0` = Unmapped / background.
   - `-1` = `NoData`.
