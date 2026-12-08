import sys,tempfile,threading
from pathlib import Path
from unittest import TestCase

import numpy as np
import rasterio
from rasterio.transform import from_origin

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import phase4_acquisition as acq
from cog_window_decoder import TiledTIFF,TIFFDecodeError,local_range_reader


class RangeResponse:
 def __init__(self,data,start,total,broken_after=None):
  self.data=data;self.status_code=206;self.headers={'Content-Range':f'bytes {start}-{start+len(data)-1}/{total}','Content-Length':str(len(data))};self.broken_after=broken_after;self.closed=False
 def iter_content(self,chunk_size=None):
  n=max(1,min(chunk_size or 65536,128))
  for i in range(0,len(self.data),n):
   if self.broken_after is not None and i>=self.broken_after:raise OSError('mock transfer interrupted')
   yield self.data[i:i+n]
 def close(self):self.closed=True

class FileRangeSession:
 def __init__(self,data,break_once=False,break_offset=None):self.data=data;self.calls=[];self.break_once=break_once;self.break_offset=break_offset
 def get(self,url,headers,**kw):
  self.calls.append(headers['Range']);a,b=map(int,headers['Range'].split('=')[1].split('-'));chunk=self.data[a:b+1]
  broken=self.break_once and len(chunk)>128 and (self.break_offset is None or a==self.break_offset)
  if broken:self.break_once=False
  return RangeResponse(chunk,a,len(self.data),broken_after=128 if broken and len(chunk)>128 else None)


class CogWindowDecoderTests(TestCase):
 def make_raster(self,path,compression='deflate',bigtiff='NO',predictor=2):
  h,w=130,131;data=np.arange(h*w,dtype=np.uint16).reshape(h,w);data[0:2,0:2]=0
  with rasterio.open(path,'w',driver='GTiff',height=h,width=w,count=1,dtype='uint16',crs='EPSG:32643',transform=from_origin(500000,1700000,20,20),nodata=0,tiled=True,blockxsize=64,blockysize=64,compress=compression,predictor=predictor,BIGTIFF=bigtiff) as dst:dst.write(data,1)
  return data

 def test_tiled_deflate_predictor_window_nodata_crs_transform_and_edge(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'tiled.tif';data=self.make_raster(p)
   read,size=local_range_reader(p);decoder=TiledTIFF(read)
   self.assertTrue(decoder.tiled);self.assertEqual(decoder.compression,8);self.assertEqual((decoder.width,decoder.height),(131,130))
   arr,q=decoder.read_window(0,0);self.assertEqual(arr.shape,(64,64));self.assertEqual(arr[4,4],data[4,4]);self.assertEqual(q['nodata_pixels'],4)
   edge,eq=decoder.read_window(67,66);self.assertEqual(edge.shape,(64,64));self.assertEqual(edge[63,63],data[129,130]);self.assertEqual(eq['crs'],'EPSG:32643')
   self.assertEqual(eq['transform'],[20.0,0.0,501340.0,0.0,-20.0,1698680.0])

 def test_uncompressed_and_bigtiff(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'plain.tif';data=self.make_raster(p,compression='none',predictor=1)
   decoder=TiledTIFF(local_range_reader(p)[0]);arr,_=decoder.read_window(64,64);self.assertEqual(arr[0,0],data[64,64])
   big=Path(td)/'big.tif';self.make_raster(big,compression='deflate',bigtiff='YES')
   bd=TiledTIFF(local_range_reader(big)[0]);self.assertTrue(bd.big);self.assertEqual(bd.read_window(0,0)[0].shape,(64,64))

 def test_synthetic_cog_with_overview_directories(self):
  from rasterio.shutil import copy as rio_copy
  with tempfile.TemporaryDirectory() as td:
   src=Path(td)/'base.tif';cog=Path(td)/'synthetic_cog.tif'
   values=np.arange(256*256,dtype=np.uint16).reshape(256,256)
   with rasterio.open(src,'w',driver='GTiff',height=256,width=256,count=1,dtype='uint16',crs='EPSG:32643',transform=from_origin(500000,1700000,20,20),nodata=0,tiled=True,blockxsize=64,blockysize=64) as dst:dst.write(values,1)
   rio_copy(src,cog,driver='COG',BLOCKSIZE=128,COMPRESS='DEFLATE')
   decoder=TiledTIFF(local_range_reader(cog)[0]);arr,q=decoder.read_window(64,64)
   self.assertEqual(arr[0,0],values[64,64]);self.assertTrue(decoder.next_ifd>0);self.assertEqual(q['crs'],'EPSG:32643')

 def test_unsupported_compression_and_striped_layout_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'lzw.tif';self.make_raster(p,compression='lzw',predictor=2)
   with self.assertRaisesRegex(TIFFDecodeError,'unsupported TIFF compression'):TiledTIFF(local_range_reader(p)[0])
   striped=Path(td)/'striped.tif'
   with rasterio.open(striped,'w',driver='GTiff',height=64,width=64,count=1,dtype='uint8',crs='EPSG:32643',transform=from_origin(0,64,1,1)) as d:d.write(np.ones((64,64),dtype='uint8'),1)
   with self.assertRaisesRegex(TIFFDecodeError,'striped'):TiledTIFF(local_range_reader(striped)[0])

 def test_corrupt_ifd_and_invalid_tile_offset_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'valid.tif';self.make_raster(p);raw=bytearray(p.read_bytes());read,size=local_range_reader(p)
   # A truncated metadata source fails closed.
   with self.assertRaises(TIFFDecodeError):TiledTIFF(lambda o,n:b'')
   dec=TiledTIFF(read);dec.offsets[0]=size+50
   with self.assertRaisesRegex(TIFFDecodeError,'short tile payload'):dec.read_window(0,0)

 def test_metered_range_decoder_and_resume_partial_tile(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);p=root/'fixture.tif';data=self.make_raster(p);payload=p.read_bytes();probe=TiledTIFF(local_range_reader(p)[0]);tile_start=int(probe.offsets[0]);ledger=acq.ByteLedger(root/'ledger.json',len(payload)*2)
   session=FileRangeSession(payload,break_once=True,break_offset=tile_start);cache=acq.RangeCache(root/'cache',ledger,session)
   # Break a tile response, retain the accepted bytes, then resume from its missing suffix.
   with self.assertRaises(OSError):TiledTIFF(lambda o,n:cache.read('https://allowed.example/test.tif',o,n)).read_window(0,0)
   used_after_break=ledger.accepted;self.assertGreater(used_after_break,0)
   resumed=TiledTIFF(lambda o,n:cache.read('https://allowed.example/test.tif',o,n));arr,q=resumed.read_window(0,0)
   self.assertEqual(arr.shape,(64,64));self.assertEqual(arr[10,10],data[10,10]);self.assertGreater(ledger.accepted,used_after_break)
   self.assertEqual(ledger.accepted,sum(x['bytes'] for x in json_load(ledger.path)['entries']))

 def test_corrupt_deflate_tile_and_integrated_cap_failure(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);p=root/'fixture.tif';self.make_raster(p);raw=bytearray(p.read_bytes());dec=TiledTIFF(local_range_reader(p)[0]);off=int(dec.offsets[0]);raw[off]^=0xff;bad=root/'corrupt_tile.tif';bad.write_bytes(raw)
   with self.assertRaisesRegex(TIFFDecodeError,'Deflate tile'):TiledTIFF(local_range_reader(bad)[0]).read_window(0,0)
   payload=p.read_bytes();session=FileRangeSession(payload);run=root/'capped'
   manifest={'scenes':[{'id':'capped','datetime':'2024-07-01','window':{'col_off':0,'row_off':0},'assets':{'B04':'https://allowed.example/capped.tif'}}]}
   result=acq.run(manifest,run,limit=1,byte_cap=20,session=session,sleeper=lambda _:None)
   self.assertEqual(result['assets']['capped/B04']['status'],'failed')
   ledger=json_load(run/'byte_ledger.json');self.assertLessEqual(ledger['accepted_bytes'],20)

 def test_remote_pipeline_run_uses_only_metered_range_transport(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);p=root/'source.tif';data=self.make_raster(p);payload=p.read_bytes();session=FileRangeSession(payload)
   manifest={'scenes':[{'id':'synthetic','datetime':'2024-06-01','window':{'col_off':0,'row_off':0},'assets':{'B04':'https://allowed.example/source.tif'}}]}
   result=acq.run(manifest,root/'run',limit=1,byte_cap=len(payload)*2,session=session,sleeper=lambda _:None)
   entry=result['assets']['synthetic/B04'];self.assertEqual(entry['status'],'complete');self.assertTrue(entry['qc']['crs']=='EPSG:32643')
   self.assertTrue(session.calls);self.assertTrue(all(c.startswith('bytes=') for c in session.calls));self.assertLess(result['assets']['synthetic/B04']['run_accepted_response_body_bytes'],len(payload)*2)

 def test_acquisition_run_restarts_from_interrupted_metered_tile(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);source=root/'source.tif';self.make_raster(source);payload=source.read_bytes();probe=TiledTIFF(local_range_reader(source)[0]);tile_start=int(probe.offsets[0]);out=root/'run'
   manifest={'scenes':[{'id':'resume','datetime':'2024-08-01','window':{'col_off':0,'row_off':0},'assets':{'B04':'https://allowed.example/resume.tif'}}]}
   first=acq.run(manifest,out,limit=1,byte_cap=len(payload)*2,session=FileRangeSession(payload,break_once=True,break_offset=tile_start),sleeper=lambda _:None)
   self.assertEqual(first['assets']['resume/B04']['status'],'failed');first_bytes=acq.ByteLedger(out/'byte_ledger.json',len(payload)*2).accepted
   second=acq.run(manifest,out,limit=1,byte_cap=len(payload)*2,session=FileRangeSession(payload),sleeper=lambda _:None)
   self.assertEqual(second['assets']['resume/B04']['status'],'complete');self.assertGreater(second['assets']['resume/B04']['run_accepted_response_body_bytes'],first_bytes)


def json_load(path):
 import json
 return json.loads(path.read_text(encoding='utf-8'))
