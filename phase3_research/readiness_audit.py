from __future__ import annotations
import csv, json, sqlite3
from pathlib import Path
import rasterio

BASE=Path(__file__).resolve().parent; COTTON=BASE.parents[1]; EXP=COTTON/'experimental_sentinel2_detection'; FAST=COTTON/'fast_training'
def main():
 pilot=json.loads((BASE.parent/'outputs/pilot_processing_summary.json').read_text(encoding='utf-8')); temporal=json.loads((EXP/'same_footprint_v4_20261104/metadata/run_summary.json').read_text(encoding='utf-8'))
 with sqlite3.connect(f"file:{(EXP/'ground_truth_v2_20261104/database/ground_truth_v2.sqlite').as_posix()}?mode=ro",uri=True) as c: refs=c.execute('select count(*) from reference_records').fetchone()[0]
 with (EXP/'ground_truth_v1_20261104/submission_package/acquisition_tracker.csv').open(encoding='utf-8-sig',newline='') as f: tracker=list(csv.DictReader(f))
 with (EXP/'field_level_v1_20261104/outputs/ranked_candidate_fields.csv').open(encoding='utf-8-sig',newline='') as f: candidate_count=sum(1 for _ in f)-1
 indices=[p.name for p in (EXP/'pilot_outputs/indices').glob('*.tif')]
 report={"status":"training_blocked_no_verified_ap_references","pilot":{"windows":pilot['scene_count'],"scenes":pilot['scenes'],"indices":indices,"index_count":len(indices),"valid_pixels_by_scene":{k:{x['path'].split('\\')[-1]:x['valid_pixels'] for x in v} for k,v in pilot['band_audit'].items()}},"temporal_stacks":temporal,"candidate_count":candidate_count,"ground_truth_v2_reference_count":refs,"acquisition_routes":len(tracker),"requests_submitted":sum(r.get('request_status')=='Submitted' for r in tracker),"district_geometry":{"existing_2021_features":14,"registry_target":26,"geometry_status":"blocked_pending_authoritative_26_feature_download"},"missing_for_training":["authorized AP cotton and non-cotton field polygons","research-use permission and label provenance","dated season-compatible observations","sufficient independent spatial groups in both classes","probability-based area reference sample"]}
 out=BASE/'outputs'; out.mkdir(exist_ok=True); (out/'data_readiness_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print(json.dumps({"report":str(out/'data_readiness_report.json'),"candidates":candidate_count,"references":refs,"indices":len(indices)}))
if __name__=='__main__': main()
