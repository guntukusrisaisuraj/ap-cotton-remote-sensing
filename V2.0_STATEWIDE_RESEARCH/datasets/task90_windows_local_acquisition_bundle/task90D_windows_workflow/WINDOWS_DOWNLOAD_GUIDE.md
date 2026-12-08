# Windows Download Guide (Task 90D)

## Option A — Interactive CroplandCROS AOI Export (Recommended, Small File)
1. Open `https://croplandcros.scinet.usda.gov/` in your Windows browser.
2. Select **2024 Cropland Data Layer (10m)**.
3. Define AOI: `West: -101.90, South: 33.50, East: -101.79, North: 33.59`.
4. Export GeoTIFF to `V2.0_STATEWIDE_RESEARCH\datasets\task90_windows_local_acquisition_bundle\usda_cdl_2024\USDA_CDL_2024_Lubbock_AOI_10m.tif`.
5. Validate: `V2.0_STATEWIDE_RESEARCH\.venv_gis\Scripts\python.exe verify_usda_cdl_raster.py ..\usda_cdl_2024\USDA_CDL_2024_Lubbock_AOI_10m.tif`

## Option B — National Archive (~9.0 GB, Disabled by Default)
Run `acquire_usda_cdl_windows.py --allow-national-download` and type `YES`.
