"""Query Copernicus Data Space STAC API using requests (no pystac_client required)."""
import requests
STAC_URL = 'https://stac.dataspace.copernicus.eu/v1/search'
AOI_BBOX = [-101.90, 33.50, -101.79, 33.59]
def search(collection, dt_range):
    r = requests.post(STAC_URL, json={'collections': [collection], 'bbox': AOI_BBOX, 'datetime': dt_range, 'limit': 50}, timeout=30)
    r.raise_for_status()
    return r.json().get('features', [])
