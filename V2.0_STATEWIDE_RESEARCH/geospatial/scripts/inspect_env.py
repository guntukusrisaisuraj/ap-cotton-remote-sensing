import sys
try:
    import geopandas as gpd
    print('geopandas version', gpd.__version__)
except Exception as e:
    print('Import error:', e)
