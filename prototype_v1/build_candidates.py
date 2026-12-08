"""Build a separate candidate-point CSV from preserved review records and GPKG geometry."""
from __future__ import annotations
import argparse, csv, json, math, re, sqlite3, struct
from functools import lru_cache
from pathlib import Path

MASTER=Path(__file__).resolve().parents[1]
ROOT=MASTER.parent
EXP=ROOT/"experimental_sentinel2_detection"
GPKG=EXP/"candidate_review_v1"/"outputs"/"exports"/"candidate_review.gpkg"
REVIEW_DB=EXP/"candidate_review_v1"/"data"/"review_database"/"reviews.sqlite"
STATE=ROOT/"fast_training"/"data"/"reference_boundaries"/"andhra_pradesh_state_geoboundaries_2021.geojson"
DISTRICTS=ROOT/"fast_training"/"data"/"reference_boundaries"/"andhra_pradesh_districts_geoboundaries_2021.geojson"
FIELDS=("candidate_id","latitude","longitude","predicted_class","candidate_score","ranking","ranking_category","district","source_scene","acquisition_date","valid_observation_count","review_status","verification_status","study_area_status","source_geometry_crs","coordinate_reference_system","coordinate_transformation")

class CandidateDataError(ValueError): pass

def _decode_gpkg_polygon(blob):
    if not isinstance(blob,(bytes,bytearray)) or blob[:2]!=b"GP": raise CandidateDataError("invalid GeoPackage geometry header")
    flags=blob[3]; env=(flags>>1)&7; env_bytes={0:0,1:32,2:48,3:48,4:64}.get(env)
    if env_bytes is None: raise CandidateDataError("unsupported GeoPackage envelope")
    srs_id=struct.unpack("<i",blob[4:8])[0]
    off=8+env_bytes
    if off>=len(blob): raise CandidateDataError("truncated GeoPackage geometry")
    endian=blob[off]; order="<" if endian==1 else ">" if endian==0 else None
    if order is None: raise CandidateDataError("invalid WKB byte order")
    typ=struct.unpack(order+"I",blob[off+1:off+5])[0]
    if typ!=3: raise CandidateDataError(f"candidate geometry must be Polygon WKB, found type {typ}")
    pos=off+5; nrings=struct.unpack(order+"I",blob[pos:pos+4])[0]; pos+=4; rings=[]
    for _ in range(nrings):
        n=struct.unpack(order+"I",blob[pos:pos+4])[0];pos+=4
        if n<4 or pos+16*n>len(blob): raise CandidateDataError("invalid or truncated polygon ring")
        pts=[struct.unpack(order+"dd",blob[pos+16*i:pos+16*(i+1)]) for i in range(n)];pos+=16*n;rings.append(pts)
        if pts[0]!=pts[-1] or any(not math.isfinite(v) for p in pts for v in p): raise CandidateDataError("polygon ring is unclosed or has non-finite coordinates")
    return srs_id,rings

def _ring_moments(points):
    cross_sum=x_sum=y_sum=0.0
    for (x1,y1),(x2,y2) in zip(points,points[1:]):
        c=x1*y2-x2*y1;cross_sum+=c;x_sum+=(x1+x2)*c;y_sum+=(y1+y2)*c
    return cross_sum,x_sum,y_sum

def polygon_centroid(rings):
    cross=xsum=ysum=0.0
    for ring in rings:
        c,x,y=_ring_moments(ring);cross+=c;xsum+=x;ysum+=y
    if abs(cross)<1e-18: raise CandidateDataError("zero-area candidate geometry")
    return xsum/(3*cross),ysum/(3*cross)

def _ring_contains(ring,x,y):
    inside=False
    for (x1,y1),(x2,y2) in zip(ring,ring[1:]):
        if (y1>y)!=(y2>y) and x<(x2-x1)*(y-y1)/(y2-y1)+x1: inside=not inside
    return inside

def geometry_contains(geometry,x,y):
    if not isinstance(geometry,dict): return False
    typ=geometry.get("type"); coords=geometry.get("coordinates")
    polys=[coords] if typ=="Polygon" else coords if typ=="MultiPolygon" else []
    for rings in polys or []:
        if rings and _ring_contains(rings[0],x,y) and not any(_ring_contains(h,x,y) for h in rings[1:]): return True
    return False

@lru_cache(maxsize=1)
def _district_features():
    try: body=json.loads(DISTRICTS.read_text(encoding="utf-8"))
    except Exception: return []
    return body.get("features",[])

def _district_for(x,y):
    for feature in _district_features():
        if geometry_contains(feature.get("geometry"),x,y):
            props=feature.get("properties") or {}
            for key in ("shapeName","shapeName_1","district","DISTRICT","NAME_2","name"):
                if props.get(key): return str(props[key])
    return ""

@lru_cache(maxsize=1)
def _state_features():
    try: body=json.loads(STATE.read_text(encoding="utf-8"))
    except Exception as e: raise CandidateDataError(f"AP state boundary unavailable: {e}") from e
    return body.get("features",[])

def _in_state(x,y):
    return any(geometry_contains(f.get("geometry"),x,y) for f in _state_features())

def build_rows(gpkg=GPKG, review_db=REVIEW_DB):
    con=sqlite3.connect(f"file:{Path(gpkg).resolve().as_posix()}?mode=ro",uri=True)
    try:
        srs=con.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name='field_like_candidates'").fetchone()
        if not srs or srs[0]!=4326: raise CandidateDataError(f"candidate GeoPackage CRS is {srs[0] if srs else 'unknown'}, expected EPSG:4326")
        geom_rows=con.execute("SELECT field_id,footprint,verification_status,geom FROM field_like_candidates ORDER BY field_id").fetchall()
    finally: con.close()
    db=sqlite3.connect(f"file:{Path(review_db).resolve().as_posix()}?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    try: records={r["candidate_id"]:dict(r) for r in db.execute("SELECT * FROM candidates")}
    finally: db.close()
    if len(geom_rows)!=386 or len(records)!=386: raise CandidateDataError("expected exactly 386 existing candidates in both geometry and review registry")
    rows=[]; excluded=[]; seen=set()
    for cid,scene,verification,blob in geom_rows:
        if not cid or cid in seen or cid not in records: raise CandidateDataError("candidate geometry IDs are missing, duplicated, or do not match V1")
        seen.add(cid); srs_id,rings=_decode_gpkg_polygon(blob)
        if srs_id!=4326: raise CandidateDataError(f"geometry {cid} embeds unexpected SRS {srs_id}")
        lon,lat=polygon_centroid(rings)
        if not math.isfinite(lat) or not math.isfinite(lon) or not (-90<=lat<=90 and -180<=lon<=180): raise CandidateDataError(f"invalid centroid coordinate for {cid}")
        inside_state=_in_state(lon,lat)
        if not inside_state:
            excluded.append({"candidate_id":cid,"reason":"geometry-derived centroid falls outside the 2021 Andhra Pradesh state polygon","latitude":lat,"longitude":lon})
        rec=records[cid]; match=re.search(r"_(\d{8})T",scene or "")
        acq_date=f"{match.group(1)[:4]}-{match.group(1)[4:6]}-{match.group(1)[6:8]}" if match else ""
        rows.append({"candidate_id":cid,"latitude":f"{lat:.8f}","longitude":f"{lon:.8f}","predicted_class":"existing_candidate_object_unverified","candidate_score":rec.get("candidate_score"),"ranking":rec.get("candidate_rank"),"ranking_category":rec.get("ranking_category"),"district":_district_for(lon,lat) if inside_state else "","source_scene":scene,"acquisition_date":acq_date,"valid_observation_count":"" if rec.get("valid_observation_count") is None else rec["valid_observation_count"],"review_status":rec.get("review_status") or "Pending review","verification_status":verification or "unverified","study_area_status":"inside_state" if inside_state else "outside_state_excluded_from_AP_map","source_geometry_crs":"EPSG:4326","coordinate_reference_system":"EPSG:4326","coordinate_transformation":"Identity; source and output are EPSG:4326"})
    if len(seen)!=len(records): raise CandidateDataError("candidate geometry and review registry ID sets differ")
    return rows,excluded

def write_csv(path,rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)

def main(argv=None):
    ap=argparse.ArgumentParser();ap.add_argument("--output",type=Path,default=MASTER/"prototype_v1"/"outputs"/"PROTOTYPE_V1_CANDIDATES.csv");a=ap.parse_args(argv)
    rows,excluded=build_rows();write_csv(a.output,rows)
    validation=a.output.with_name("candidate_point_validation.json")
    with validation.open("x",encoding="utf-8") as f: json.dump({"source_candidate_count":len(rows),"csv_candidate_count":len(rows),"displayable_in_state_candidate_count":len(rows)-len(excluded),"excluded_outside_state_count":len(excluded),"excluded_candidate_ids":[r["candidate_id"] for r in excluded],"state_boundary_vintage":"2021","state_boundary_crs":"EPSG:4326","candidate_point_crs":"EPSG:4326","exclusion_reason":"geometry-derived centroid falls outside the existing Andhra Pradesh boundary; records and IDs are retained in the CSV with study_area_status and excluded from the AP map","candidate_csv":str(a.output)},f,indent=2)
    print(json.dumps({"status":"complete","source_candidate_count":len(rows),"candidate_csv_rows":len(rows),"displayable_candidate_count":len(rows)-len(excluded),"excluded_outside_state":len(excluded),"coordinate_crs":"EPSG:4326","output":str(a.output),"validation":str(validation)}))
if __name__=="__main__":main()
