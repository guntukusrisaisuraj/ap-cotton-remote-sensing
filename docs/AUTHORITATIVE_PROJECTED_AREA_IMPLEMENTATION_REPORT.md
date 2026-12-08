# Authoritative Projected Geometry Area Implementation Report
**Project:** AP Cotton Detection System V2.0  
**Status:** Completed and Verified  
**Implementation Date:** 2026-11-11T08:05:00+05:30  
**Scope:** Migration to Projected Geometry Area as the Authoritative Standard for Experimental Detections  

---

## 1. Overview of Changes

Following the forensic discrepancy investigation, the authoritative calculation of experimental model detection acreage has been updated across the entire stack:
1. **Authoritative Standard:** All polygon areas are calculated from projected geometry area in square metres divided by 10,000 ($\text{area\_m2} / 10,000$).
2. **Projected CRS Application:**
   - **Kadapa scene (`S2A_T43PHS_20240616T051417_L2A`):** Projected in **`EPSG:32643`** (WGS 84 / UTM Zone 43N).
   - **Nellore scene (`S2B_T44PLA_20241105T050828_L2A`):** Projected in **`EPSG:32644`** (WGS 84 / UTM Zone 44N).
3. **Exact Values Reconciled:**
   - **YSR Kadapa:** **`2.7971 ha`** (sum of 5 disjoint polygons: $0.0799 + 0.0399 + 0.0799 + 0.0399 + 2.5575\text{ ha}$; $27,971\text{ m}^2$).
   - **Sri Potti Sriramulu Nellore:** **`46.3600 ha`** (sum of 44 disjoint polygons; $463,600\text{ m}^2$).
   - **Statewide Total:** **`49.1571 ha`** (sum of 49 disjoint polygons; $491,571\text{ m}^2$).
4. **Historical Clarification Note:**
   Both the API responses and dashboard tooltips now document:
   > *"Authoritative area is calculated from projected geometry area in square metres / 10,000 using native UTM zones (EPSG:32643 for Kadapa scene, EPSG:32644 for Nellore scene). The earlier 12.29 ha figure used an erroneous 10 m pixel-area assumption (px * 0.01 ha) instead of the authentic 20 m pixel footprint (px * 400 m2)."*
5. **Preservation of Strict Scientific Integrity:**
   - All 49 polygons remain tagged `EXPERIMENTAL_MODEL_OUTPUT` and `MODEL_NOT_VALIDATED_FOR_AP`.
   - Verified AP cotton acreage remains strictly **`0.00 ha`**.
   - Model thresholds, probability rules, and detection geometries were unmodified.
   - V1 baseline protected files: **113/113 verified (0 mismatches)**.
   - Phase 1E canonical export manifest SHA-256: **`47bce5904b723448b44cfe335a036babc6a7981315726c07d227d756e9b0e576`** (confirmed unchanged).

---

## 2. API Response Samples

### A. Statewide Summary (`GET /api/statewide/summary`)
```json
{
  "status": "success",
  "state": "Andhra Pradesh",
  "total_districts": 26,
  "districts_with_authentic_imagery": 3,
  "districts_successfully_processed": 3,
  "districts_with_experimental_detections": 2,
  "districts_pending_imagery": 23,
  "total_statewide_experimental_polygons": 49,
  "total_statewide_experimental_area_ha": 49.1571,
  "statewide_verified_cotton_area_ha": 0.0,
  "area_calculation_method": "PROJECTED_GEOMETRY_AREA_UTM_EPSG32643_EPSG32644",
  "area_historical_correction_note": "Authoritative area is calculated from projected geometry area in square metres / 10,000 using native UTM zones (EPSG:32643 for Kadapa scene, EPSG:32644 for Nellore scene). The earlier 12.29 ha figure used an erroneous 10 m pixel-area assumption (px * 0.01 ha) instead of the authentic 20 m pixel footprint (px * 400 m2).",
  "districts": [
    {
      "district": "YSR",
      "display_name": "YSR Kadapa",
      "processing_tiles_count": 193,
      "imagery_status": "AUTHENTIC_IMAGERY_AVAILABLE",
      "detection_status": "EXPERIMENTAL_MODEL_OUTPUT_GENERATED",
      "source_scenes": ["S2A_T43PHS_20240616T051417_L2A"],
      "observation_dates": ["2024-06-16", "2024-09-19", "2024-10-29", "2024-11-28", "2024-12-23"],
      "valid_land_pixels": 4096,
      "experimental_polygons_count": 5,
      "experimental_detected_area_ha": 2.7971,
      "area_crs": "EPSG:32643",
      "model_validation": "MODEL_NOT_VALIDATED_FOR_AP"
    },
    {
      "district": "Sri Potti Sriramulu Nellore",
      "display_name": "Sri Potti Sriramulu Nellore",
      "processing_tiles_count": 168,
      "imagery_status": "AUTHENTIC_IMAGERY_AVAILABLE",
      "detection_status": "EXPERIMENTAL_MODEL_OUTPUT_GENERATED",
      "source_scenes": ["S2B_T44PLA_20241105T050828_L2A"],
      "observation_dates": ["2024-06-23", "2024-09-16", "2024-10-26", "2024-11-05"],
      "valid_land_pixels": 4096,
      "experimental_polygons_count": 44,
      "experimental_detected_area_ha": 46.36,
      "area_crs": "EPSG:32644",
      "model_validation": "MODEL_NOT_VALIDATED_FOR_AP"
    }
  ]
}
```

### B. Detection API (`POST /api/detect` with `district="YSR"`)
```json
{
  "status": "completed",
  "district": "YSR",
  "summary": {
    "total_detected_fields": 107,
    "candidate_polygons_count": 76,
    "pilot_spectral_regions_count": 26,
    "experimental_pilot_count": 0,
    "experimental_model_output_count": 5,
    "total_detected_area_ha": 75.52,
    "candidate_polygons_area_ha": 39.96,
    "pilot_spectral_area_ha": 32.76,
    "experimental_model_output_area_ha": 2.7971,
    "area_calculation_method": "PROJECTED_GEOMETRY_AREA_UTM"
  },
  "geojson": {
    "type": "FeatureCollection",
    "features": [
      {
        "type": "Feature",
        "id": "EXP_S2A_T43PHS_0001",
        "properties": {
          "field_id": "EXP_S2A_T43PHS_0001",
          "name": "Experimental Model Output (YSR Kadapa) #1",
          "layer_type": "experimental_model_output",
          "provenance": "EXPERIMENTAL_MODEL_OUTPUT",
          "model_validation": "MODEL_NOT_VALIDATED_FOR_AP",
          "warning": "NOT VALIDATED FOR ANDHRA PRADESH",
          "area_ha": 0.0799,
          "area_m2": 799.0,
          "area_crs": "EPSG:32643",
          "positive_pixel_count": 70,
          "scene_positive_area_ha": 2.7971
        }
      }
    ]
  }
}
```
