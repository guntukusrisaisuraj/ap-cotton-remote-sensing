# TASK 133 — FIELD-BOUNDARY SEGMENTATION REPORT (SEPARATE FROM COTTON CLASSIFICATION)

## Mode: `UNSUPERVISED_CANDIDATE_SEGMENTATION` (`torch` not installed; 0 verified boundary masks)

- **Input:** `ap_integrated_feature_cube.tif` (`W2_NDVI`, `W2_NDMI`, `PCA1` Sobel gradients on `EPSG:6933`, `10 m`).
- **Outputs Generated:** `boundary_probability_map.tif`, `binary_boundary_mask.tif`, `field_instance_regions.tif`, `boundary_confidence_map.tif`, `polygonized_field_boundaries.gpkg` (`154` valid field polygons, `0.25–25.0 ha`).
- **Safeguard:** Strictly unsupervised boundary delineation; no supervised segmentation accuracy claimed and no crop labels assigned.
