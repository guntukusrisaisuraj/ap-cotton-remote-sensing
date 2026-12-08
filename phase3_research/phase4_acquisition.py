"""Range transport and byte ledger for the Phase 4 capped acquisition."""
from __future__ import annotations
import argparse,hashlib,json,os,tempfile,time,threading,re
from pathlib import Path
from typing import Callable
import numpy as np
import rasterio
from rasterio.windows import Window
import requests
from cog_window_decoder import TiledTIFF, TIFFDecodeError
from phase4_scene_processing import SceneProcessingError, apply_scl_mask, calculate_indices, model_input, predict_masked_rf, persist_products, persist_rf_outputs
from phase4_stac_discovery import DiscoveryError, validate_manifest

ASSETS=('blue','green','red','rededge1','nir','nir08','swir16','swir22','scl')
DEFAULT_LIMIT=12; DEFAULT_CAP=2*1024**3; WINDOW_SIZE=64; CHUNK_SIZE=64*1024
class AcquisitionError(RuntimeError): pass
_LEDGER_LOCKS={}; _LEDGER_LOCKS_GUARD=threading.Lock()

def read_ledger(path:Path,expected_limit:int|None=None)->dict:
 path=Path(path)
 if not path.is_file():raise AcquisitionError(f'byte ledger missing: {path}')
 try:state=json.loads(path.read_text(encoding='utf-8'))
 except Exception as e:raise AcquisitionError(f'byte ledger unreadable or corrupt: {e}') from e
 if not isinstance(state,dict) or state.get('schema')!='phase4_byte_ledger_v1':raise AcquisitionError('byte ledger schema corrupt or unsupported')
 limit=state.get('limit');accepted=state.get('accepted_bytes');entries=state.get('entries')
 if not isinstance(limit,int) or not 0<limit<=DEFAULT_CAP or (expected_limit is not None and limit!=expected_limit):raise AcquisitionError('byte ledger limit is invalid or differs from this run')
 if not isinstance(accepted,int) or accepted<0 or accepted>limit or not isinstance(entries,list):raise AcquisitionError('byte ledger count or entries are invalid')
 total=0
 for row in entries:
  if not isinstance(row,dict) or not isinstance(row.get('bytes'),int) or row['bytes']<=0 or not isinstance(row.get('request_id'),str):raise AcquisitionError('byte ledger entry is malformed')
  total+=row['bytes']
 if total!=accepted:raise AcquisitionError(f'byte ledger total mismatch: entries={total}, accepted_bytes={accepted}')
 return state

class ByteLedger:
 """Crash-safe serialized ledger of accepted HTTP response-body bytes."""
 def __init__(self,path:Path,limit:int):
  if not 0<int(limit)<=DEFAULT_CAP: raise AcquisitionError(f'ledger limit must be in (0,{DEFAULT_CAP}]')
  self.path=Path(path); self.limit=int(limit); self._transaction_held=False
  with _LEDGER_LOCKS_GUARD:self.lock=_LEDGER_LOCKS.setdefault(str(self.path.resolve()),threading.RLock())
  self.path.parent.mkdir(parents=True,exist_ok=True)
  with self.lock:
   if self.path.exists():
    state=read_ledger(self.path,self.limit);self.accepted=state['accepted_bytes'];self.entries=state['entries']
   else: self.accepted=0; self.entries=[]; self._save()
 def _save(self):
  payload={'schema':'phase4_byte_ledger_v1','limit':self.limit,'accepted_bytes':self.accepted,'entries':self.entries}
  tmp=self.path.with_suffix(self.path.suffix+'.tmp')
  with tmp.open('w',encoding='utf-8') as f:
   json.dump(payload,f); f.flush(); os.fsync(f.fileno())
  os.replace(tmp,self.path)
 def begin_transaction(self):
  with self.lock:
   state=read_ledger(self.path,self.limit)
   self.accepted=int(state['accepted_bytes']); self.entries=state['entries']; self._transaction_held=True
   return True
 def accept(self,n:int,request_id:str):
  n=int(n)
  if n<0: raise AcquisitionError('negative response chunk length')
  with self.lock:
   state=read_ledger(self.path,self.limit)
   self.accepted=int(state['accepted_bytes']); self.entries=state['entries']
   if self.accepted+n>self.limit: raise AcquisitionError(f'byte limit exceeded: {n} bytes refused, {self.limit-self.accepted} remain')
   self.accepted+=n
   for row in reversed(self.entries):
    if row['request_id']==request_id:row['bytes']+=n;row['accepted_at']=time.time();break
   else:self.entries.append({'request_id':request_id,'bytes':n,'accepted_at':time.time()})
   self._save()

def _validate_url(url:str)->None:
 from urllib.parse import urlparse
 if urlparse(url).scheme.lower()!='https': raise AcquisitionError('only HTTPS asset URLs are permitted')

def _validate_retry_policy(session,url:str)->None:
 if hasattr(session,'get_adapter'):
  retry=session.get_adapter(url).max_retries
  if any(getattr(retry,key,0) not in (0,None) for key in ('total','connect','read','redirect','status')):
   raise AcquisitionError('HTTP adapter retries must be disabled; retries are issued explicitly through the ledger')

_TRANSFER_LOCK=threading.RLock()
def accounted_range(url:str,start:int,end:int,ledger:ByteLedger,session=requests,request_id:str='range',connect_timeout:float=10,read_timeout:float=45,redirect_hosts:set[str]|None=None):
 with _TRANSFER_LOCK:
  ledger.begin_transaction()
  try:
   if end-start+1>ledger.limit-ledger.accepted: raise AcquisitionError(f'request exceeds remaining byte budget ({ledger.limit-ledger.accepted} bytes remain)')
   yield from _accounted_range_locked(url,start,end,ledger,session,request_id,connect_timeout,read_timeout,redirect_hosts)
  finally:
   ledger._transaction_held=False

def _accounted_range_locked(url:str,start:int,end:int,ledger:ByteLedger,session,request_id:str,connect_timeout:float,read_timeout:float,redirect_hosts:set[str]|None):
 """Yield validated range bytes; every yielded body byte is durably debited first."""
 from urllib.parse import urlparse
 _validate_url(url)
 _validate_retry_policy(session,url)
 if start<0 or end<start: raise AcquisitionError('invalid requested byte range')
 response=session.get(url,headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'},stream=True,timeout=(connect_timeout,read_timeout),allow_redirects=False)
 try:
  if response.status_code in (301,302,303,307,308):
   location=response.headers.get('Location'); response.close()
   if not location: raise AcquisitionError('redirect missing Location')
   from urllib.parse import urljoin
   redirected=urljoin(url,location); _validate_url(redirected)
   if urlparse(redirected).hostname!=urlparse(url).hostname and (redirect_hosts is None or urlparse(redirected).hostname not in redirect_hosts): raise AcquisitionError('cross-host redirect not allowlisted')
   response=session.get(redirected,headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'},stream=True,timeout=(connect_timeout,read_timeout),allow_redirects=False)
   if response.status_code!=206: raise AcquisitionError(f'expected HTTP 206 after redirect, received {response.status_code}')
  elif response.status_code!=206: raise AcquisitionError(f'expected HTTP 206, received {response.status_code}; refusing full-object response')
  cr=response.headers.get('Content-Range','')
  match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',cr)
  if not match: raise AcquisitionError(f'malformed Content-Range: {cr!r}')
  got_start,got_end,total=map(int,match.groups())
  if got_start!=start or got_end!=end or total<=got_end: raise AcquisitionError('Content-Range differs from requested range or total size')
  length=response.headers.get('Content-Length')
  if length is not None and int(length)!=end-start+1: raise AcquisitionError('Content-Length inconsistent with requested range')
  received=0
  for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
   if not chunk: continue
   ledger.accept(len(chunk),request_id); received+=len(chunk)
   if received>end-start+1: raise AcquisitionError('response body exceeds requested range')
   yield chunk
  if received!=end-start+1: raise AcquisitionError(f'interrupted range response: received {received} of {end-start+1} bytes')
 finally: response.close()

def sha256(path:Path)->str:
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()

def load_existing_rf():
 import joblib
 model_path=Path(__file__).resolve().parents[2]/'fast_training'/'model_output'/'cotton_spectral_random_forest.joblib'
 if not model_path.is_file():raise AcquisitionError(f'existing RF model is missing: {model_path}')
 return joblib.load(model_path),sha256(model_path),model_path

def atomic_json(path:Path,obj:dict)->None:
 path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix(path.suffix+'.tmp')
 with tmp.open('w',encoding='utf-8') as f:
  f.write(json.dumps(obj,indent=2));f.flush();os.fsync(f.fileno())
 os.replace(tmp,path)

class RangeCache:
 """Persistent exact-range cache with append-only partial files for restart."""
 def __init__(self,root:Path,ledger:ByteLedger,session=requests):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.ledger=ledger;self.session=session
 def read(self,url:str,offset:int,length:int)->bytes:
  if offset<0 or length<=0:raise AcquisitionError('invalid cached range request')
  key=hashlib.sha256(f'{url}\n{offset}\n{length}'.encode()).hexdigest(); done=self.root/f'{key}.range'; part=self.root/f'{key}.part'; checkpoint=self.root/f'{key}.part.json'; marker=self.root/f'{key}.sha256'
  if done.exists():
   data=done.read_bytes()
   if len(data)==length and marker.exists() and marker.read_text(encoding='ascii').strip()==hashlib.sha256(data).hexdigest():return data
   done.unlink();marker.unlink(missing_ok=True)
  size=part.stat().st_size if part.exists() else 0
  if size>length:part.unlink();size=0
  saved=[]
  if checkpoint.exists() and part.exists():
   try:
    state=json.loads(checkpoint.read_text(encoding='utf-8'));saved=state['chunks'];committed=sum(int(x['length']) for x in saved)
    raw=part.read_bytes()
    if committed>len(raw) or committed>length:raise ValueError('partial range checkpoint exceeds file')
    cursor=0
    for item in saved:
     n=int(item['length']);chunk=raw[cursor:cursor+n]
     if len(chunk)!=n or hashlib.sha256(chunk).hexdigest()!=item['sha256']:raise ValueError('partial range checksum mismatch')
     cursor+=n
    if len(raw)!=committed:
     with part.open('r+b') as f:f.truncate(committed);f.flush();os.fsync(f.fileno())
    size=committed
   except Exception:
    part.unlink(missing_ok=True);checkpoint.unlink(missing_ok=True);size=0;saved=[]
  elif part.exists():part.unlink();size=0
  with part.open('ab') as f:
   while size<length:
    start=offset+size; end=offset+length-1
    for chunk in accounted_range(url,start,end,self.ledger,self.session,request_id=key):
     f.write(chunk);f.flush();os.fsync(f.fileno());size+=len(chunk)
     saved.append({'length':len(chunk),'sha256':hashlib.sha256(chunk).hexdigest()});atomic_json(checkpoint,{'schema':'metered_range_partial_v1','chunks':saved})
  if size!=length:raise AcquisitionError('cached range length differs from requested length')
  digest=sha256(part);os.replace(part,done);tmp=marker.with_suffix('.sha256.tmp')
  with tmp.open('w',encoding='ascii') as f:f.write(digest);f.flush();os.fsync(f.fileno())
  os.replace(tmp,marker);checkpoint.unlink(missing_ok=True);return done.read_bytes()

def probe_range(url:str,session=requests)->dict:
 raise AcquisitionError('unledgered probe_range is disabled; use accounted_range with a persistent ByteLedger')

def verify_cog(url:str,probe:dict)->dict:
 if not Path(url).is_file(): raise AcquisitionError('GDAL metadata inspection is restricted to existing local files')
 try:
  with rasterio.open(url) as src:
    tags=src.tags(ns='IMAGE_STRUCTURE'); layout=tags.get('LAYOUT','').upper(); overviews=src.overviews(1); tiled=bool(src.profile.get('tiled',False))
    if not (layout=='COG' or (tiled and bool(overviews))): raise AcquisitionError('source TIFF lacks COG layout or tiled-overview compatibility')
    return {'width':src.width,'height':src.height,'crs':str(src.crs) if src.crs else None,'resolution':list(src.res),'nodata':src.nodata,'dtype':src.dtypes[0],'tiled':tiled,'overviews':overviews,'cog_layout':layout or ('tiled_overviews_compatible' if tiled and overviews else 'unknown'),'source_bytes':probe['total_bytes']}
 except AcquisitionError: raise
 except Exception as e: raise AcquisitionError(f'COG verification failed: {e}') from e

def footprint_window(scene:dict,info:dict,size:int=WINDOW_SIZE)->Window:
 # Explicit integer pixel offsets supplied by a reproducible selector are preferred.
 w=scene.get('window')
 if not isinstance(w,dict) or not {'col_off','row_off'}.issubset(w): raise AcquisitionError('scene requires a preselected source pixel window (col_off,row_off)')
 col=int(w['col_off']); row=int(w['row_off'])
 if col<0 or row<0 or col+size>info['width'] or row+size>info['height']: raise AcquisitionError('selected window falls outside source raster')
 return Window(col,row,size,size)

def read_window(url:str,window:Window,expected:dict)->tuple[np.ndarray,dict]:
 if not Path(url).is_file(): raise AcquisitionError('Rasterio window reads are restricted to existing local files')
 with rasterio.open(url) as src:
  arr=src.read(1,window=window,masked=True)
  transform=src.window_transform(window)
  meta={'crs':str(src.crs) if src.crs else None,'transform':list(transform)[:6],'resolution':list(src.res),'nodata':src.nodata,'width':int(window.width),'height':int(window.height),'dtype':src.dtypes[0]}
 if arr.shape!=(int(window.height),int(window.width)): raise AcquisitionError('window output dimensions differ from requested dimensions')
 valid=int(np.count_nonzero(~np.ma.getmaskarray(arr))); total=arr.size; nodata=total-valid
 if expected.get('crs') and meta['crs']!=expected['crs']: raise AcquisitionError('CRS changed between COG inspection and window read')
 meta.update(valid_pixels=valid,nodata_pixels=nodata,nodata_percent=100*nodata/total if total else None)
 return arr,meta

def load_state(out:Path,manifest:dict,limit:int,byte_cap:int)->dict:
 p=out/'acquisition_manifest.json'
 if p.exists():
  state=json.loads(p.read_text(encoding='utf-8'))
  if state.get('schema')!='phase4_metered_window_acquisition_v1':raise AcquisitionError('existing acquisition state lacks the metered-run schema; refusing unsafe resume')
  if state.get('byte_cap')!=byte_cap or state.get('scene_limit')!=limit: raise AcquisitionError('resume parameters differ from saved acquisition run')
  if state.get('source_manifest_sha256')!=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(): raise AcquisitionError('resume manifest differs from saved run')
  return state
 out.mkdir(parents=True,exist_ok=True)
 return {'schema':'phase4_metered_window_acquisition_v1','scene_limit':limit,'byte_cap':byte_cap,'source_manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),'assets':{}}

def run(manifest:dict,out:Path,limit:int=DEFAULT_LIMIT,byte_cap:int=DEFAULT_CAP,session=requests,sleeper:Callable[[float],None]=time.sleep)->dict:
 if not 1<=limit<=DEFAULT_LIMIT:raise AcquisitionError(f'scene limit must be in [1,{DEFAULT_LIMIT}]')
 if not 0<byte_cap<=DEFAULT_CAP:raise AcquisitionError(f'byte cap must be in (0,{DEFAULT_CAP}]')
 if not isinstance(manifest,dict) or not isinstance(manifest.get('scenes'),list):raise AcquisitionError('manifest must contain a scenes list')
 if manifest.get('schema')=='phase4_stac_discovery_manifest_v1':
  try: validate_manifest(manifest,limit)
  except DiscoveryError as e: raise AcquisitionError(f'invalid saved STAC manifest: {e}') from e
  if len(manifest.get('scenes',[]))>DEFAULT_LIMIT:raise AcquisitionError('validated STAC manifest exceeds the 12-scene maximum')
  for sc in manifest.get('scenes',[])[:limit]:
   if not isinstance(sc.get('window'),dict) or not {'col_off','row_off'}.issubset(sc['window']):raise AcquisitionError('STAC manifest requires a separately validated source pixel window for every selected scene')
 out=Path(out);state=load_state(out,manifest,limit,byte_cap);state_path=out/'acquisition_manifest.json'
 ledger_path=out/'byte_ledger.json'
 if not ledger_path.exists() and (state.get('assets') or ((out/'scenes').exists() and any((out/'scenes').rglob('*.tif')))):
  raise AcquisitionError('existing run assets have no byte ledger; refusing to treat unmetered prior bytes as zero')
 ledger=ByteLedger(ledger_path,byte_cap);ranges=RangeCache(out/'range_cache',ledger,session)
 selected=manifest.get('scenes',[])[:limit]
 state['selected_scene_count']=len(selected)
 state['selected_scene_ids']=[str(s.get('id') or s.get('scene_id') or '') for s in selected]
 state['run_accepted_response_body_bytes']=ledger.accepted
 atomic_json(state_path,state)
 for scene in selected:
  sid=scene.get('id') or scene.get('scene_id')
  if not sid:raise AcquisitionError('scene missing identifier')
  for asset_id,url in (scene.get('assets') or {}).items():
   key=f'{sid}/{asset_id}';entry=state.setdefault('assets',{}).setdefault(key,{'scene_id':sid,'acquisition_date':scene.get('datetime'),'asset_id':asset_id,'url':url,'attempts':0,'status':'pending'})
   target=out/'scenes'/str(sid)/f'{asset_id}.tif'
   if entry.get('status')=='complete' and target.exists() and sha256(target)==entry.get('sha256'):continue
   if target.exists():raise AcquisitionError(f'output exists without a valid metered completion marker; preserving it: {target}')
   entry['attempts']=int(entry.get('attempts',0))+1;entry['status']='decoding';atomic_json(state_path,state)
   try:
    decoder=TiledTIFF(lambda off,n,u=url:ranges.read(u,off,n))
    win=footprint_window(scene,{'width':decoder.width,'height':decoder.height})
    arr,qc=decoder.read_window(int(win.col_off),int(win.row_off),int(win.width),int(win.height))
    target.parent.mkdir(parents=True,exist_ok=True);temp=target.with_suffix(target.suffix+'.tmp')
    profile={'driver':'GTiff','height':qc['height'],'width':qc['width'],'count':1,'dtype':arr.dtype.name,'crs':qc['crs'],'transform':rasterio.Affine(*qc['transform']),'nodata':qc['nodata'],'compress':'deflate','tiled':True,'blockxsize':64,'blockysize':64}
    with rasterio.open(temp,'w',**profile) as dst:dst.write(np.asarray(arr.filled(qc['nodata'] if qc['nodata'] is not None else 0)),1)
    with rasterio.open(temp) as check:
     if check.shape!=(WINDOW_SIZE,WINDOW_SIZE) or str(check.crs)!=qc['crs']:raise AcquisitionError('written window failed local output validation')
    os.replace(temp,target);cloud_shadow=None
    if asset_id.lower() in ('scl','s2_scl'):
     raw=np.asarray(arr.filled(-1));valid=raw>=0;cloud=np.isin(raw,[8,9,10]);shadow=raw==3
     cloud_shadow={'cloud_pixels':int(cloud.sum()),'shadow_pixels':int(shadow.sum()),'valid_scl_pixels':int(valid.sum()),'cloud_percent_of_valid':float(cloud.sum()/valid.sum()*100) if valid.any() else None,'shadow_percent_of_valid':float(shadow.sum()/valid.sum()*100) if valid.any() else None}
    entry.update(status='complete',processing_status='metered_tiles_decoded_and_window_written',source_window={'col_off':int(win.col_off),'row_off':int(win.row_off),'width':int(win.width),'height':int(win.height)},output_dimensions=[qc['height'],qc['width']],qc=qc,cloud_shadow_statistics=cloud_shadow,sha256=sha256(target),output_path=str(target.relative_to(out)),run_accepted_response_body_bytes=ledger.accepted,error=None)
   except Exception as e:
    entry.update(status='failed',error=str(e),run_accepted_response_body_bytes=ledger.accepted)
    if isinstance(e,TIFFDecodeError):entry['processing_status']='rejected_unsupported_or_corrupt_tiff'
    sleeper(min(2**min(entry['attempts']-1,4),16))
   state['run_accepted_response_body_bytes']=ledger.accepted
   atomic_json(state_path,state)
 state['run_accepted_response_body_bytes']=ledger.accepted
 atomic_json(state_path,state)
 # Process each complete scene only after every expected input asset is local and metered.
 for sid in state.get('selected_scene_ids',[]):
  rows={k.split('/',1)[1]:v for k,v in state.get('assets',{}).items() if k.startswith(str(sid)+'/') and v.get('status')=='complete'}
  scene=next((x for x in selected if str(x.get('id') or x.get('scene_id'))==str(sid)),None)
  expected=set((scene or {}).get('assets',{}))
  if not scene or not expected or not expected.issubset(rows): continue
  state.setdefault('scene_processing',{})
  rec=state['scene_processing'].setdefault(str(sid),{'status':'pending'})
  if rec.get('status')=='complete':
   outputs=rec.get('derived_outputs',{})
   if outputs and all((out/v['path']).is_file() and sha256(out/v['path'])==v.get('sha256') for v in outputs.values()): continue
   raise AcquisitionError(f'completed derived scene outputs failed resume integrity check: {sid}')
  scene_root=out/'scenes'/str(sid)
  try:
   arrays={}; grids={}; nodata={}; scl_data=None; scl_grid=None; output_profile=None
   for aid in expected:
    path=out/'scenes'/str(sid)/f'{aid}.tif'
    with rasterio.open(path) as src:
     arr=src.read(1,masked=True); grid={'crs':str(src.crs) if src.crs else None,'transform':tuple(src.transform)[:6],'width':src.width,'height':src.height}
     if output_profile is None: output_profile=src.profile.copy()
     if aid.lower() in ('scl','s2_scl'):scl_data,scl_grid=arr,grid
     else:arrays[aid.lower()]=arr;grids[aid.lower()]=grid;nodata[aid.lower()]=src.nodata
   if scl_data is None: raise SceneProcessingError('complete scene lacks SCL')
   masked,qc=apply_scl_mask(scl_data,arrays,scl_grid,grids,nodata)
   idx=calculate_indices(masked)
   all_features={**masked,**idx}
   matrix,valid=model_input(masked,idx)
   model,model_digest,model_path=load_existing_rf()
   rf_labels,rf_probability,rf_valid_count=predict_masked_rf(model,masked)
   derived=out/'derived'/str(sid)
   paths=persist_products(derived,masked,idx,output_profile,(matrix,valid))
   rf_paths=persist_rf_outputs(derived,rf_labels,rf_probability,output_profile,model_digest)
   paths.update({f'rf_{k}':v for k,v in rf_paths.items()})
   rec.update(status='complete',processing_status='scl_masked_bands_indices_and_existing_rf_inference_prepared',valid_pixels=int(valid.sum()),masked_pixel_count=int(valid.size-valid.sum()),per_band_statistics=qc,indices={name:{'valid_pixels':int(np.count_nonzero(~np.ma.getmaskarray(value)))} for name,value in idx.items()},model_input_shape=list(matrix.shape),rf_valid_pixel_count=rf_valid_count,rf_model_path=str(model_path),rf_model_sha256=model_digest,rf_probability_semantics='uncalibrated Central Asian model predict_proba; not AP validation',grid=scl_grid,derived_outputs={k:{'path':str(v.relative_to(out)),'sha256':sha256(v)} for k,v in paths.items()})
  except Exception as e:
   rec.update(status='failed',error=str(e))
  atomic_json(state_path,state)
 return state

def build_cli_summary(state:dict,ledger_path:Path)->dict:
 if not isinstance(state,dict) or state.get('schema')!='phase4_metered_window_acquisition_v1':raise AcquisitionError('acquisition state schema is missing or unsupported')
 if not isinstance(state.get('byte_cap'),int) or not 0<state['byte_cap']<=DEFAULT_CAP:raise AcquisitionError('acquisition byte cap is missing or invalid')
 ledger=read_ledger(ledger_path,expected_limit=state['byte_cap'])
 if 'run_accepted_response_body_bytes' not in state:raise AcquisitionError('run accounting snapshot is missing')
 reported=state['run_accepted_response_body_bytes']
 if not isinstance(reported,int) or reported!=ledger['accepted_bytes']:
  raise AcquisitionError(f'run/ledger byte mismatch: state={reported!r}, ledger={ledger["accepted_bytes"]}')
 assets=state.get('assets')
 if not isinstance(assets,dict):raise AcquisitionError('acquisition asset state is missing or malformed')
 selected=state.get('selected_scene_ids')
 count=state.get('selected_scene_count')
 if not isinstance(selected,list) or not isinstance(count,int) or count!=len(selected):raise AcquisitionError('selected scene count is missing or inconsistent')
 completed_scene_ids={str(e.get('scene_id')) for e in assets.values() if e.get('status')=='complete'}
 complete_scenes=len(completed_scene_ids.intersection(selected))
 complete_assets=sum(e.get('status')=='complete' for e in assets.values())
 failed_assets=sum(e.get('status')=='failed' for e in assets.values())
 ceiling_hit=any('byte budget' in str(e.get('error','')).lower() or 'byte limit' in str(e.get('error','')).lower() for e in assets.values())
 return {'status':'incomplete' if failed_assets else 'complete','selected_scene_count':count,'scenes_with_completed_assets':complete_scenes,'asset_count':len(assets),'complete_asset_count':complete_assets,'failed_asset_count':failed_assets,'byte_limit_reached':ceiling_hit,'run_accepted_response_body_bytes':ledger['accepted_bytes'],'byte_limit':ledger['limit']}

def main(argv=None)->int:
 ap=argparse.ArgumentParser();ap.add_argument('--manifest',required=True,type=Path);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--limit',type=int,default=DEFAULT_LIMIT);ap.add_argument('--byte-cap',type=int,default=DEFAULT_CAP);a=ap.parse_args(argv)
 try:
  manifest=json.loads(a.manifest.read_text(encoding='utf-8'))
  state=run(manifest,a.out,a.limit,a.byte_cap)
  summary=build_cli_summary(state,a.out/'byte_ledger.json')
  print(json.dumps(summary))
  return 0 if summary['status']=='complete' else 2
 except Exception as e:
  print(json.dumps({'status':'failed','error':str(e)}))
  return 2
if __name__=='__main__':raise SystemExit(main())
