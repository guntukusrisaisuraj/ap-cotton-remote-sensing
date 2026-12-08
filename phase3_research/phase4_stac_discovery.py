"""Metadata-only Earth Search discovery; never retrieves STAC asset URLs."""
from __future__ import annotations
import argparse, hashlib, json, os, tempfile, re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import requests
from requests.adapters import HTTPAdapter

ENDPOINT = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-l2a"
AOI = (76.7, 12.6, 84.8, 19.2)
DATE_RANGE = ("2026-06-01T00:00:00Z", "2026-11-04T23:59:59Z")
TIMEOUT = (10, 30)
MAX_SCENES = 12
ASSET_KEYS = ("blue", "green", "red", "rededge1", "nir", "nir08", "swir16", "swir22", "scl")

class DiscoveryError(ValueError): pass

def request_payload(limit=100):
    if not isinstance(limit, int) or not 1 <= limit <= 100: raise DiscoveryError("catalogue page limit must be in [1,100]")
    return {"collections":[COLLECTION],"bbox":list(AOI),"datetime":f"{DATE_RANGE[0]}/{DATE_RANGE[1]}","query":{"eo:cloud_cover":{"lt":30}},"limit":limit}

def _date(value):
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None: raise ValueError
        return dt.astimezone(timezone.utc)
    except Exception as e: raise DiscoveryError(f"invalid STAC datetime: {value!r}") from e

def _bbox_intersects(bbox, aoi=AOI):
    if not isinstance(bbox,(list,tuple)) or len(bbox)<4 or any(isinstance(x,bool) or not isinstance(x,(int,float)) for x in bbox[:4]): raise DiscoveryError("STAC bbox must contain four numeric coordinates")
    west,south,east,north=map(float,bbox[:4])
    if not (-180<=west<=east<=180 and -90<=south<=north<=90): raise DiscoveryError("STAC bbox coordinates are invalid")
    return west <= aoi[2] and east >= aoi[0] and south <= aoi[3] and north >= aoi[1]

def _geometry_intersects(geom, aoi=AOI):
    if not isinstance(geom,dict): return False
    typ, coords=geom.get("type"),geom.get("coordinates")
    if typ=="GeometryCollection": return any(_geometry_intersects(g,aoi) for g in geom.get("geometries",[]))
    if typ not in ("Polygon","MultiPolygon") or not isinstance(coords,(list,tuple)): raise DiscoveryError("STAC Item geometry must be Polygon or MultiPolygon")
    polys=[coords] if typ=="Polygon" else coords if typ=="MultiPolygon" else []
    def in_ring(point,ring):
        x,y=point;inside=False
        for (x1,y1),(x2,y2) in zip(ring,ring[1:]):
            if (y1>y)!=(y2>y) and x<(x2-x1)*(y-y1)/(y2-y1)+x1: inside=not inside
        return inside
    def orient(a,b,c): return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def segments_cross(a,b,c,d):
        o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
        eps=1e-12
        def on(p,q,r): return min(p[0],r[0])-eps<=q[0]<=max(p[0],r[0])+eps and min(p[1],r[1])-eps<=q[1]<=max(p[1],r[1])+eps
        if o1*o2<0 and o3*o4<0:return True
        return (abs(o1)<=eps and on(a,c,b)) or (abs(o2)<=eps and on(a,d,b)) or (abs(o3)<=eps and on(c,a,d)) or (abs(o4)<=eps and on(c,b,d))
    corners=[(aoi[0],aoi[1]),(aoi[0],aoi[3]),(aoi[2],aoi[1]),(aoi[2],aoi[3])]
    rect_edges=[(corners[0],corners[2]),(corners[2],corners[3]),(corners[3],corners[1]),(corners[1],corners[0])]
    for poly in polys or []:
        if not poly: continue
        exterior=poly[0]; holes=poly[1:]
        if any(aoi[0]<=p[0]<=aoi[2] and aoi[1]<=p[1]<=aoi[3] for p in exterior): return True
        if any(in_ring(point,exterior) and not any(in_ring(point,hole) for hole in holes) for point in corners): return True
        for ring in poly:
            if any(segments_cross(a,b,c,d) for a,b in zip(ring,ring[1:]) for c,d in rect_edges): return True
    return False

def validate_response(body, date_start=DATE_RANGE[0], date_end=DATE_RANGE[1], aoi=AOI, required_assets=ASSET_KEYS):
    if not isinstance(body,dict) or body.get("type")!="FeatureCollection" or not isinstance(body.get("features"),list): raise DiscoveryError("malformed STAC FeatureCollection")
    start,end=_date(date_start),_date(date_end); found=[]; seen=set()
    for item in body["features"]:
        if not isinstance(item,dict) or item.get("type")!="Feature" or item.get("collection")!=COLLECTION: raise DiscoveryError("invalid feature or unexpected collection")
        sid=item.get("id"); props=item.get("properties") or {}; dt=props.get("datetime"); stamp=_date(dt) if isinstance(dt,str) else None
        if not isinstance(sid,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}",sid) or sid in seen: raise DiscoveryError("missing, unsafe or duplicate scene identifier")
        seen.add(sid)
        if stamp is None or not start<=stamp<=end: continue
        cloud=props.get("eo:cloud_cover")
        if isinstance(cloud,bool) or not isinstance(cloud,(int,float)) or not 0<=cloud<30: continue
        bbox=item.get("bbox"); geometry=item.get("geometry")
        if bbox is None and not isinstance(geometry,dict): raise DiscoveryError(f"scene {sid} has no geographic footprint")
        bbox_hit=_bbox_intersects(bbox,aoi) if bbox is not None else None
        if bbox_hit is False: continue
        intersects=_geometry_intersects(geometry,aoi) if isinstance(geometry,dict) else _bbox_intersects(bbox,aoi) if isinstance(bbox,list) else False
        if not intersects: continue
        assets=item.get("assets")
        if not isinstance(assets,dict): continue
        normalized={}
        for key in required_assets:
            alias={"blue":"B02","green":"B03","red":"B04","rededge1":"B05","nir":"B08","nir08":"B8A","swir16":"B11","swir22":"B12","scl":"SCL"}[key]
            asset=assets.get(key) or assets.get(alias)
            if not isinstance(asset,dict): break
            href=asset.get("href")
            if not isinstance(href,str) or urlparse(href).scheme!="https": break
            normalized[key]=href
        else:
            found.append({"id":sid,"datetime":dt,"cloud_cover":float(cloud),"bbox":bbox,"geometry":geometry,"assets":normalized,"stac_properties":{k:v for k,v in props.items() if k in ("platform","instruments","proj:epsg","gsd","eo:cloud_cover")}})
    return found

def select_scenes(scenes, limit=MAX_SCENES):
    if not isinstance(limit,int) or not 1<=limit<=MAX_SCENES: raise DiscoveryError(f"scene limit must be in [1,{MAX_SCENES}]")
    unique={}
    for s in scenes:
        sid=s.get("id")
        if not sid or sid in unique: raise DiscoveryError("scene list contains missing or duplicate IDs")
        unique[sid]=s
    return sorted(unique.values(),key=lambda s:(s["cloud_cover"],s["datetime"],s["id"]))[:limit]

def discover(session=None, limit=MAX_SCENES):
    session=session or requests.Session()
    if hasattr(session,"mount"): session.mount("https://",HTTPAdapter(max_retries=0))
    try:
        response=session.post(ENDPOINT,json=request_payload(),headers={"Accept":"application/geo+json","Content-Type":"application/json"},timeout=TIMEOUT,verify=True,allow_redirects=False)
        try:
            if response.status_code!=200: raise DiscoveryError(f"STAC returned HTTP {response.status_code}")
            body=response.json()
            scenes=select_scenes(validate_response(body),limit)
            return {"schema":"phase4_stac_discovery_manifest_v1","endpoint":ENDPOINT,"collection":COLLECTION,"query":request_payload(),"scenes":scenes,"selected_scene_count":len(scenes),"manifest_sha256":hashlib.sha256(json.dumps(scenes,sort_keys=True).encode()).hexdigest()}
        finally: response.close()
    except requests.RequestException as e: raise DiscoveryError(f"STAC request failed: {type(e).__name__}: {e}") from e
    finally:
        if hasattr(session,"close"): session.close()

def save_manifest(path, manifest):
    path=Path(path)
    if path.exists(): raise DiscoveryError(f"manifest exists; refusing overwrite: {path}")
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name,suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(manifest,f,indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load_manifest(path, limit=MAX_SCENES):
    if not isinstance(limit,int) or not 1<=limit<=MAX_SCENES: raise DiscoveryError(f"scene limit must be in [1,{MAX_SCENES}]")
    try: obj=json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as e: raise DiscoveryError(f"manifest unreadable: {e}") from e
    if obj.get("schema")!="phase4_stac_discovery_manifest_v1" or obj.get("endpoint")!=ENDPOINT or obj.get("collection")!=COLLECTION or obj.get("query")!=request_payload(): raise DiscoveryError("manifest schema/endpoint/query identity invalid")
    scenes=select_scenes(obj.get("scenes",[]),MAX_SCENES)
    if len(scenes)!=obj.get("selected_scene_count"): raise DiscoveryError("manifest scene count mismatch")
    if hashlib.sha256(json.dumps(scenes,sort_keys=True).encode()).hexdigest()!=obj.get("manifest_sha256"): raise DiscoveryError("manifest checksum mismatch")
    _validate_saved_scenes(scenes)
    return obj

def _validate_saved_scenes(scenes):
    features=[]
    for scene in scenes:
        props=dict(scene.get("stac_properties") or {})
        props.update(datetime=scene.get("datetime"),**{"eo:cloud_cover":scene.get("cloud_cover")})
        assets={key:{"href":href} for key,href in (scene.get("assets") or {}).items()}
        features.append({"type":"Feature","id":scene.get("id"),"collection":COLLECTION,"bbox":scene.get("bbox"),"geometry":scene.get("geometry"),"properties":props,"assets":assets})
    valid=validate_response({"type":"FeatureCollection","features":features})
    if [x["id"] for x in valid]!=[x.get("id") for x in scenes]: raise DiscoveryError("manifest contains an invalid or out-of-query scene")
    for scene in scenes:
        window=scene.get("window")
        if window is not None and (not isinstance(window,dict) or not all(isinstance(window.get(k),int) and window[k]>=0 for k in ("col_off","row_off"))): raise DiscoveryError("manifest contains invalid source pixel window")
    return scenes

def validate_manifest(manifest, limit=MAX_SCENES):
    if not isinstance(limit,int) or not 1<=limit<=MAX_SCENES: raise DiscoveryError(f"scene limit must be in [1,{MAX_SCENES}]")
    if not isinstance(manifest,dict) or manifest.get("schema")!="phase4_stac_discovery_manifest_v1" or manifest.get("endpoint")!=ENDPOINT or manifest.get("collection")!=COLLECTION or manifest.get("query")!=request_payload(): raise DiscoveryError("manifest schema, endpoint, collection or query identity invalid")
    scenes=select_scenes(manifest.get("scenes",[]),MAX_SCENES)
    if len(scenes)!=manifest.get("selected_scene_count") or len(scenes)>MAX_SCENES: raise DiscoveryError("manifest scene count invalid or exceeds cap")
    if hashlib.sha256(json.dumps(scenes,sort_keys=True).encode()).hexdigest()!=manifest.get("manifest_sha256"): raise DiscoveryError("manifest checksum mismatch")
    _validate_saved_scenes(scenes)
    return manifest

def attach_windows(manifest, windows):
    """Bind externally validated integer source windows to the metadata manifest."""
    scenes=manifest.get("scenes") if isinstance(manifest,dict) else None
    if manifest.get("schema")!="phase4_stac_discovery_manifest_v1" or not isinstance(scenes,list): raise DiscoveryError("invalid discovery manifest")
    if set(windows)!=set(s["id"] for s in scenes): raise DiscoveryError("window map must name every manifest scene exactly once")
    updated=[]
    for scene in scenes:
        win=windows[scene["id"]]
        if not isinstance(win,dict) or not all(isinstance(win.get(k),int) and win[k]>=0 for k in ("col_off","row_off")): raise DiscoveryError(f"invalid source window for {scene['id']}")
        row=dict(scene); row["window"]={"col_off":win["col_off"],"row_off":win["row_off"]}; updated.append(row)
    out=dict(manifest); out["scenes"]=updated; out["manifest_sha256"]=hashlib.sha256(json.dumps(updated,sort_keys=True).encode()).hexdigest()
    return out

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--output",required=True,type=Path); ap.add_argument("--resume-manifest",type=Path); ap.add_argument("--windows-json",type=Path,help="local JSON mapping every scene ID to integer col_off/row_off"); ap.add_argument("--limit",type=int,default=MAX_SCENES); a=ap.parse_args(argv)
    try:
        manifest=load_manifest(a.resume_manifest,a.limit) if a.resume_manifest else discover(limit=a.limit)
        if a.windows_json:
            windows=json.loads(a.windows_json.read_text(encoding="utf-8")); manifest=attach_windows(manifest,windows)
        if not a.resume_manifest or a.windows_json: save_manifest(a.output,manifest)
        print(json.dumps({"status":"validated","scene_count":manifest["selected_scene_count"],"source_windows_attached":all("window" in s for s in manifest["scenes"]),"manifest":str(a.output if not a.resume_manifest or a.windows_json else a.resume_manifest)})); return 0
    except Exception as e: print(json.dumps({"status":"failed","error":str(e)})); return 2
if __name__=="__main__": raise SystemExit(main())
