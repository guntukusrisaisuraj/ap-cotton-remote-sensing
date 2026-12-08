import pathlib, csv, json, os

# Define project root
PROJECT_ROOT = pathlib.Path(r'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system')

# File extensions to consider
EXTS = ['.gpkg', '.shp', '.geojson', '.json', '.tif', '.tiff', '.parquet', '.geoparquet']

records = []
for path in PROJECT_ROOT.rglob('*'):
    if path.suffix.lower() in EXTS:
        record = {
            'file_path': str(path),
            'format': path.suffix.lower().lstrip('.'),
            'layer': '',
            'feature_count': '',
            'crs': '',
            'geometry_type': '',
            'bbox': '',
            'attributes': '',
            'invalid_geometries': '',
            'empty_geometries': '',
            'suspected_admin_level': ''
        }
        records.append(record)

out_dir = PROJECT_ROOT / 'V2.0_STATEWIDE_RESEARCH' / 'geospatial' / 'reports'
out_dir.mkdir(parents=True, exist_ok=True)
out_file = out_dir / 'boundary_inventory.csv'
with out_file.open('w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=records[0].keys())
    writer.writeheader()
    writer.writerows(records)
print(f'Wrote {len(records)} entries to {out_file}')
