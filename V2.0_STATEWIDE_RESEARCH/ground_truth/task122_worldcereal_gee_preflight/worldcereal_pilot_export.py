"""Preflight-verified GEE export script for AP_GRID_10K_R075_C073 (DO NOT RUN WITHOUT APPROVAL)."""
import ee

ee.Initialize()
aoi = ee.Geometry.Rectangle([84.26068, 18.66225, 84.36433, 18.7449])
col = ee.ImageCollection("ESA/WorldCereal/2021/MODELS/v100").filterBounds(aoi)
temp_crops = col.filter(ee.Filter.eq("product", "temporarycrops")).mosaic().select("classification")

task = ee.batch.Export.image.toDrive(
    image=temp_crops.toUint8(),
    description="AP_GRID_10K_R075_C073_WorldCereal2021_tempcrops",
    folder="ap_cotton_worldcereal_pilot",
    region=aoi,
    scale=10,
    crs="EPSG:6933",
    maxPixels=1e7,
)
# task.start()  # Uncomment only when explicitly approved
