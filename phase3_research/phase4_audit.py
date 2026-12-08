"""Read-only Phase 4 inventory over existing acquisition and ground-truth artifacts."""
from __future__ import annotations
import csv,json,sqlite3,hashlib
from pathlib import Path
import rasterio
BASE=Path(__file__).resolve().parent; COTTON=BASE.parents[1]; EXP=COTTON/'experimental_sentinel2_detection'; FAST=COTTON/'fast_training'; MASTER=BASE.parent

def read_json(p): return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None
def main():
 manifests=[]
 for p in [EXP/'source_metadata/pilot_scene_manifest.json',EXP/'expansion_v2_20261104/metadata/pilot_scene_manifest.json',EXP/'expansion_v3_20261104/metadata/pilot_scene_manifest.json']:
  d=read_json(p)
  if d: manifests.append({'path':str(p.relative_to(COTTON)),'scene_count':len(d.get('scenes',[])),'scenes':[{'id':x.get('id') or x.get('scene_id'),'datetime':x.get('datetime'),'cloud_cover':x.get('cloud_cover'),'bbox':x.get('bbox')} for x in d.get('scenes',[])]})
 proc=[]
 for p in sorted((EXP/'same_footprint_v4_20261104/metadata').glob('*_processing.json')):
  d=read_json(p); dates=[]
  for x in d.get('date_summaries',[]): dates.append({'scene':x.get('scene'),'date':str(x.get('scene',''))[7:15],'status':x.get('status'),'clear_pixels':x.get('clear_pixels'),'total_pixels':x.get('total_pixels')})
  proc.append({'footprint':d.get('footprint_scene'),'dates':d.get('dates',[]),'date_count':d.get('date_count'),'date_quality':dates})
 tracker_path=EXP/'ground_truth_v1_20261104/submission_package/acquisition_tracker.csv'
 with tracker_path.open(encoding='utf-8-sig',newline='') as f: tracker=list(csv.DictReader(f))
 with sqlite3.connect(f"file:{(EXP/'ground_truth_v2_20261104/database/ground_truth_v2.sqlite').as_posix()}?mode=ro",uri=True) as c:
  c.execute('pragma query_only=on'); refs=c.execute('select count(*) from reference_records').fetchone()[0]; datasets=c.execute('select count(*) from datasets').fetchone()[0]
 meta=read_json(FAST/'data/reference_boundaries/andhra_pradesh_districts_geoboundaries_2021.metadata.json') or {}
 registry=read_json(EXP/'metadata/ap_26_district_registry.json') or {}
 summary=read_json(EXP/'source_metadata/pilot_processing_summary.json') or {}
 payload={'audit_status':'complete','existing_manifests':manifests,'pilot_processing':summary,'same_footprint_processing':proc,'district_geometry':{'selected_count':meta.get('district_count',0),'vintage':meta.get('boundary_year_represented'),'source':meta.get('source'),'license':meta.get('license'),'crs':meta.get('crs'),'registry_target':registry.get('district_count'),'geometry_status':registry.get('boundary_geometry_status')},'ground_truth':{'tracker':tracker,'reference_template':str((MASTER/'phase3_research/templates/ap_reference_import_template.csv').relative_to(COTTON)),'v2_records':refs,'v2_datasets':datasets},'priorities':['repeat observations on fixed selected footprints across June-December','avoid October pilot no-data footprint unless source window quality is independently verified','authorized AP field references with season/date/verification/license','authoritative 26-district geometry with license/provenance']}
 out=BASE/'outputs';out.mkdir(exist_ok=True); (out/'phase4_acquisition_audit.json').write_text(json.dumps(payload,indent=2),encoding='utf-8'); print(json.dumps({'manifests':len(manifests),'same_footprint_stacks':len(proc),'references':refs,'district_features':meta.get('district_count')}))
if __name__=='__main__':main()
