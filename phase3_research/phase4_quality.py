"""Reference and raster QA primitives used before any Phase 3 dataset build."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np,pandas as pd,rasterio
from osgeo import ogr

def validate_reference_file(path:Path)->dict:
 ds=ogr.Open(str(path));
 if ds is None:return {'status':'blocked','errors':['unreadable_vector']}
 layer=ds.GetLayer(0); ids=set(); errors=[]; geom_count=0; duplicate=0; invalid=0; labels={}
 for f in layer:
  geom=f.GetGeometryRef(); geom_count+=1
  if geom is None or geom.IsEmpty() or not geom.IsValid():invalid+=1
  if f.GetFieldIndex('field_id')>=0:
   fid=f.GetField('field_id')
   if fid in ids:duplicate+=1
   ids.add(fid)
  if f.GetFieldIndex('crop_label')>=0:
   label=str(f.GetField('crop_label') or '').strip().lower();labels[label]=labels.get(label,0)+1
 if invalid:errors.append(f'invalid geometries: {invalid}')
 if duplicate:errors.append(f'duplicate field IDs: {duplicate}')
 return {'status':'passed' if geom_count and not errors else 'blocked','features':geom_count,'unique_fields':len(ids),'duplicate_fields':duplicate,'invalid_geometries':invalid,'label_counts':labels,'errors':errors}

def raster_audit(paths:list[Path])->dict:
 rows=[]; grids={}
 for p in paths:
  with rasterio.open(p) as s:
   a=s.read(1,masked=True); valid=int(np.count_nonzero(~a.mask)); total=s.width*s.height; key=(str(s.crs),s.width,s.height,tuple(s.transform))
   grids.setdefault(str(key),[]).append(p.name)
   rows.append({'file':p.name,'crs':str(s.crs),'resolution':list(s.res),'valid_pixels':valid,'nodata_percent':100*(total-valid)/total if total else None})
 return {'rasters':rows,'grid_groups':list(grids.values()),'grid_mismatch':len(grids)>1}

def audit_feature_table(path:Path)->dict:
 d=pd.read_csv(path); expected=['field_id','label','source_name','source_record_id','verification_status','observation_date','crop_season','crop_year','spatial_block_id'];missing=[x for x in expected if x not in d]
 dups=int(d.field_id.duplicated().sum()) if 'field_id' in d else None
 return {'rows':len(d),'missing_required_columns':missing,'duplicate_field_rows':dups,'missing_feature_counts':d.isna().sum().to_dict()}
