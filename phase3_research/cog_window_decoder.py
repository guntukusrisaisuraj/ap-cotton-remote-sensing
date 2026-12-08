"""Small, offline-testable tiled GeoTIFF range decoder.

Only single-sample tiled TIFFs with classic/BigTIFF IFDs and NONE/DEFLATE
compression are accepted. Remote reads must be supplied by a metered callback.
"""
from __future__ import annotations
import math, struct, zlib
from pathlib import Path
import numpy as np


class TIFFDecodeError(RuntimeError): pass

_TYPE_SIZE={1:1,2:1,3:2,4:4,5:8,6:1,7:1,8:2,9:4,10:8,11:4,12:8,13:4,16:8,17:8,18:8}

class TiledTIFF:
 def __init__(self, read_range, *, byteorder=None, bigtiff=None):
  self.read_range=read_range
  h=read_range(0,16)
  if len(h)<8: raise TIFFDecodeError('truncated TIFF header')
  if h[:2]==b'II': self.endian='<'
  elif h[:2]==b'MM': self.endian='>'
  else: raise TIFFDecodeError('invalid TIFF byte-order marker')
  magic=struct.unpack(self.endian+'H',h[2:4])[0]
  if magic==42:
   self.big=False; self.first_ifd=struct.unpack(self.endian+'I',h[4:8])[0]
  elif magic==43:
   if len(h)<16 or struct.unpack(self.endian+'H',h[4:6])[0]!=8 or struct.unpack(self.endian+'H',h[6:8])[0]!=0: raise TIFFDecodeError('unsupported BigTIFF offset size/reserved fields')
   self.big=True; self.first_ifd=struct.unpack(self.endian+'Q',h[8:16])[0]
  else: raise TIFFDecodeError('not TIFF or BigTIFF')
  if self.first_ifd<(16 if self.big else 8):raise TIFFDecodeError('invalid first image-directory offset')
  self._parse_ifd()

 def _unpack(self,fmt,b): return struct.unpack(self.endian+fmt,b)
 def _read_int(self,offset,n,fmt):
  b=self.read_range(offset,n)
  if len(b)!=n: raise TIFFDecodeError('short TIFF metadata range')
  return self._unpack(fmt,b)[0]
 def _parse_ifd(self):
  count_size=8 if self.big else 2; entry_size=20 if self.big else 12; inline_size=8 if self.big else 4
  count=self._read_int(self.first_ifd,count_size,'Q' if self.big else 'H')
  if not 1<=count<=4096: raise TIFFDecodeError('invalid TIFF IFD entry count')
  raw=self.read_range(self.first_ifd+count_size,count*entry_size)
  if len(raw)!=count*entry_size: raise TIFFDecodeError('truncated TIFF IFD')
  self.tags={}
  for i in range(count):
   e=raw[i*entry_size:(i+1)*entry_size]
   if self.big: tag,typ,n=struct.unpack(self.endian+'HHQ',e[:12]); field=e[12:20]
   else: tag,typ,n=struct.unpack(self.endian+'HHI',e[:8]); field=e[8:12]
   if typ not in _TYPE_SIZE or n>10_000_000: raise TIFFDecodeError(f'unsupported TIFF field type/count at tag {tag}')
   size=_TYPE_SIZE[typ]*n
   if size<=inline_size: rawval=field[:size]
   else:
    off=struct.unpack(self.endian+('Q' if self.big else 'I'),field)[0]
    rawval=self.read_range(off,size)
    if len(rawval)!=size: raise TIFFDecodeError(f'truncated TIFF tag payload {tag}')
   self.tags[tag]=self._decode_values(typ,n,rawval)
  self.next_ifd=self._read_int(self.first_ifd+count_size+count*entry_size,8 if self.big else 4,'Q' if self.big else 'I')
  self._validate_tags()

 def _decode_values(self,typ,n,b):
  if typ==2:return b.rstrip(b'\0').decode('ascii','replace')
  formats={1:'B',3:'H',4:'I',6:'b',7:'B',8:'h',9:'i',11:'f',12:'d',13:'I',16:'Q',17:'q',18:'Q'}
  if typ in (5,10):
   fmt='II' if typ==5 else 'ii'; sz=8
   return [self._unpack(fmt,b[i*sz:(i+1)*sz]) for i in range(n)]
  if typ not in formats: raise TIFFDecodeError(f'unsupported TIFF field type {typ}')
  return list(self._unpack(formats[typ]*n,b))

 def _one(self,tag,default=None):
  v=self.tags.get(tag,default)
  if isinstance(v,list) and len(v)==1:return v[0]
  return v
 def _validate_tags(self):
  t=self.tags
  self.width=int(self._one(256,0)); self.height=int(self._one(257,0))
  self.bits=int(self._one(258,0)); self.compression=int(self._one(259,1)); self.photometric=int(self._one(262,1))
  self.samples=int(self._one(277,1)); self.planar=int(self._one(284,1)); self.predictor=int(self._one(317,1)); self.sampleformat=int(self._one(339,1))
  self.orientation=int(self._one(274,1))
  self.tiled=322 in t and 323 in t and 324 in t and 325 in t
  if not self.width or not self.height: raise TIFFDecodeError('missing/invalid image dimensions')
  if not self.tiled: raise TIFFDecodeError('striped TIFF is unsupported; tiled layout required')
  if self.samples!=1 or self.planar!=1 or self.photometric!=1: raise TIFFDecodeError('only single-sample black-is-zero grayscale tiled TIFFs are supported')
  if self.orientation!=1: raise TIFFDecodeError('non-top-left TIFF orientation is unsupported')
  if self.bits not in (8,16,32,64) or self.sampleformat not in (1,2,3): raise TIFFDecodeError('unsupported bits/sample format')
  if self.compression not in (1,8,32946): raise TIFFDecodeError(f'unsupported TIFF compression {self.compression}')
  if self.predictor not in (1,2) or (self.predictor==2 and (self.sampleformat==3 or self.bits==8 and self.sampleformat==2)): raise TIFFDecodeError('unsupported TIFF predictor')
  self.tile_width=int(self._one(322,0)); self.tile_height=int(self._one(323,0))
  if not 0<self.tile_width<=4096 or not 0<self.tile_height<=4096 or self.tile_width*self.tile_height*self.bits//8>64*1024*1024: raise TIFFDecodeError('tile dimensions exceed decoder safety bounds')
  self.offsets=self.tags[324]; self.bytecounts=self.tags[325]
  tiles_x=math.ceil(self.width/self.tile_width); tiles_y=math.ceil(self.height/self.tile_height)
  if self.tile_width<=0 or self.tile_height<=0 or len(self.offsets)!=tiles_x*tiles_y or len(self.bytecounts)!=len(self.offsets): raise TIFFDecodeError('invalid tile dimensions/offset/count arrays')
  for o,n in zip(self.offsets,self.bytecounts):
   if int(o)<=0 or int(n)<=0: raise TIFFDecodeError('invalid tile offset or byte count')
  self.dtype=self._dtype()
  self.crs,self.transform=self._georef()
  if self.crs is None: raise TIFFDecodeError('missing supported EPSG GeoKey')
  self.valid=True

 def _dtype(self):
  prefix='<' if self.endian=='<' else '>'
  code={1:{8:'u1',16:'u2',32:'u4',64:'u8'},2:{8:'i1',16:'i2',32:'i4',64:'i8'},3:{32:'f4',64:'f8'}}[self.sampleformat][self.bits]
  return np.dtype(code if self.bits==8 else prefix+code)
 def _georef(self):
  scale=self.tags.get(33550); tie=self.tags.get(33922)
  transform=None
  if scale and tie and len(scale)>=2 and len(tie)>=6:
   sx,sy=float(scale[0]),float(scale[1]); i,j,x,y=map(float,(tie[0],tie[1],tie[3],tie[4]))
   transform=(sx,0.0,x-i*sx,0.0,-sy,y+j*sy)
  crs=None; keys=self.tags.get(34735)
  if keys and len(keys)>=4:
   num=int(keys[3]);
   for q in range(num):
    entry=keys[4+q*4:8+q*4]
    if len(entry)<4: break
    key,loc,count,val=map(int,entry)
    if loc==0 and key in (2048,3072) and val not in (0,32767): crs=f'EPSG:{val}'
  if transform is None: raise TIFFDecodeError('missing/unsupported ModelPixelScale and ModelTiepoint georeferencing')
  return crs,transform

 def _decode_tile(self,index):
  off,n=int(self.offsets[index]),int(self.bytecounts[index]); raw=self.read_range(off,n)
  if len(raw)!=n: raise TIFFDecodeError('short tile payload')
  expected=self.tile_width*self.tile_height*self.dtype.itemsize
  if self.compression==1: data=raw
  else:
   data=None
   for window in (zlib.MAX_WBITS,-zlib.MAX_WBITS):
    try:
     dec=zlib.decompressobj(window);part=dec.decompress(raw,expected+1)
     if len(part)>expected or dec.unconsumed_tail:continue
     tail=dec.flush()
     if len(part)+len(tail)>expected or not dec.eof or dec.unused_data:continue
     data=part+tail;break
    except zlib.error:continue
   if data is None:raise TIFFDecodeError('invalid or oversized Deflate tile')
  if len(data)!=expected: raise TIFFDecodeError(f'decoded tile length {len(data)} != expected {expected}')
  tile=np.frombuffer(data,dtype=self.dtype).reshape(self.tile_height,self.tile_width).copy()
  if self.predictor==2:
   if self.sampleformat not in (1,2): raise TIFFDecodeError('horizontal predictor only supports integer samples')
   tile=np.cumsum(tile,axis=1,dtype=self.dtype)
  return tile

 def read_window(self,col_off,row_off,width=64,height=64):
  if width!=64 or height!=64:raise TIFFDecodeError('decoder returns fixed 64x64 windows only')
  if col_off<0 or row_off<0 or width<=0 or height<=0 or col_off+width>self.width or row_off+height>self.height: raise TIFFDecodeError('window falls outside image')
  out=np.zeros((height,width),dtype=self.dtype); tx0=col_off//self.tile_width; ty0=row_off//self.tile_height
  tx1=(col_off+width-1)//self.tile_width; ty1=(row_off+height-1)//self.tile_height; tiles_x=math.ceil(self.width/self.tile_width)
  for ty in range(ty0,ty1+1):
   for tx in range(tx0,tx1+1):
    tile=self._decode_tile(ty*tiles_x+tx); sx0=max(col_off,tx*self.tile_width); sy0=max(row_off,ty*self.tile_height); sx1=min(col_off+width,(tx+1)*self.tile_width); sy1=min(row_off+height,(ty+1)*self.tile_height)
    out[sy0-row_off:sy1-row_off,sx0-col_off:sx1-col_off]=tile[sy0-ty*self.tile_height:sy1-ty*self.tile_height,sx0-tx*self.tile_width:sx1-tx*self.tile_width]
  nodata=self._one(42113,None)
  if nodata is not None:
   try:nodata=float(nodata)
   except ValueError: nodata=None
  crs=self.crs
  # Convert GeoTIFF corner transform to Rasterio affine order.
  a,b,c,d,e,f=self.transform; c=c+a*col_off; f=f+e*row_off
  mask=np.zeros(out.shape,dtype=bool) if nodata is None else out==nodata
  return np.ma.array(out,mask=mask),{'width':width,'height':height,'crs':crs,'transform':[a,b,c,d,e,f],'resolution':[abs(a),abs(e)],'nodata':nodata,'valid_pixels':int((~mask).sum()),'nodata_pixels':int(mask.sum()),'nodata_percent':float(mask.mean()*100)}


def local_range_reader(path:Path):
 """Test-only/local source; remote callers must supply accounted_range."""
 p=Path(path)
 def read(offset,length):
  with p.open('rb') as f:f.seek(offset);return f.read(length)
 return read,p.stat().st_size
