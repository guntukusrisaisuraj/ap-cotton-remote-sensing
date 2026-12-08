import geopandas as gpd, pathlib, json, sys
state_path = r'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\fast_training\data\reference_boundaries\andhra_pradesh_state_geoboundaries_2021.geojson'
state = gpd.read_file(state_path)
print('State CRS', state.crs)

gpkg_path = r'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs\statewide_tile_grid.gpkg'
grid = gpd.read_file(gpkg_path)
print('Grid CRS', grid.crs)
print('Number of tiles', len(grid))
# Intersection count
intersect = grid.geometry.intersection(state.unary_union)
nonempty = intersect.notnull() & (~intersect.is_empty)
print('Tiles intersecting state', int(nonempty.sum()))
