from __future__ import annotations
import argparse,json,datetime
from pathlib import Path
import numpy as np,pandas as pd,rasterio
from rasterio.mask import mask
from osgeo import ogr,osr

BASE=Path(__file__).resolve().parent; EXP=BASE.parents[1]/'experimental_sentinel2_detection'; V4=EXP/'same_footprint_v4_20261104'; MIN_OBS=3
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--references',required=True,type=Path); ap.add_argument('--out',required=True,type=Path); a=ap.parse_args(); a.out.mkdir(parents=True,exist_ok=False)
 ds=ogr.Open(str(a.references)); layer=ds.GetLayer(0); rows=[]; failures=[]
 while True:
  f=layer.GetNextFeature()
  if f is None: break
  label=str(f.GetField('crop_label')).lower(); status=str(f.GetField('verification_status')).lower(); origin=str(f.GetField('label_origin')).lower()
  if label not in {'cotton','non-cotton'} or status not in {'expert_verified','officially_verified'} or origin in {'crowdsourced','model_predicted'}: continue
  field_id=str(f.GetField('field_id')); obs=str(f.GetField('observation_date')); geom=f.GetGeometryRef().Clone(); geom.AssignSpatialReference(layer.GetSpatialRef())
  # A reference is eligible only if an existing temporal footprint contains the acquisition-date year/season observation.
  for meta in sorted((V4/'metadata').glob('*_processing.json')):
   info=__import__('json').loads(meta.read_text(encoding='utf-8')); dates=info.get('dates',[])
   if not dates or not obs or obs[:4] not in {d[:4] for d in dates}: continue
   rasters=list((V4/'outputs'/info['footprint_scene']).glob('temporal/ndvi_mean.tif'))
   if not rasters: continue
   try:
    with rasterio.open(rasters[0]) as src:
     srs=osr.SpatialReference(); srs.ImportFromWkt(src.crs.to_wkt()); srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); g=geom.Clone(); g.TransformTo(srs); gj=__import__('json').loads(g.ExportToJson()); arr,trans=mask(src,[gj],crop=False,filled=False); values=arr[0]; good=values.compressed()
    if len(good)==0: continue
    rows.append({"field_id":field_id,"label":label,"district":f.GetField('district'),"crop_season":f.GetField('crop_season'),"crop_year":f.GetField('crop_year'),"observation_date":obs,"source_name":f.GetField('source_name'),"source_record_id":f.GetField('source_record_id'),"verification_status":status,"verification_method":f.GetField('verification_method'),"reviewer_id":f.GetField('reviewer_id'),"confidence":f.GetField('confidence'),"license":f.GetField('license'),"research_use":f.GetField('research_use'),"image_dates":";".join(dates),"spatial_block_id":info['footprint_scene'],"temporal_observation_count":len(dates),"NDVI_mean":float(np.mean(good)),"feature_source":"existing same-footprint v4 NDVI temporal raster"})
   except Exception as e: failures.append({"field_id":field_id,"footprint":meta.stem,"error":str(e)})
 df=pd.DataFrame(rows)
 if len(df) and df.field_id.duplicated().any(): failures.append({"error":"duplicate field samples emitted"}); df=pd.DataFrame()
 counts=df.label.value_counts().to_dict() if len(df) else {}; enough_blocks=bool(len(df) and df.groupby('label').spatial_block_id.nunique().min()>=3); sufficient=len(counts)==2 and min(counts.values())>=30 and enough_blocks
 if len(df): df.to_csv(a.out/'field_features.csv',index=False)
 report={"status":"ready_for_spatial_experiment" if sufficient else "blocked_insufficient_verified_ap_references","rows":len(df),"unique_fields":int(df.field_id.nunique()) if len(df) else 0,"class_counts":counts,"spatial_blocks_by_class":df.groupby('label').spatial_block_id.nunique().to_dict() if len(df) else {},"feature_missing_counts":df.isna().sum().to_dict() if len(df) else {},"failures":failures,"spatial_split":"not assigned: needs >=3 independent blocks per class; holdout split is created by model runner","minimum_valid_observations":MIN_OBS,"note":"Only verified, provenance-complete field references are eligible. No label inference or Central Asian model scores are used."}
 (a.out/'dataset_readiness.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print(json.dumps({"status":report['status'],"rows":report['rows'],"class_counts":counts}))
if __name__=='__main__': main()
