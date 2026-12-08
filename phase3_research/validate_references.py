from __future__ import annotations
import argparse, json
from pathlib import Path
import pandas as pd
from osgeo import ogr, osr

REQUIRED = ["reference_id","field_id","district","crop_label","crop_season","crop_year","observation_date","source_name","source_record_id","label_origin","verification_method","verification_status","reviewer_id","review_date","confidence","evidence_description","license","research_use","access_restrictions"]
ALLOWED_LABELS = {"cotton","non-cotton","unknown","uncertain"}
ALLOWED_STATUS = {"expert_verified","officially_verified","crowdsourced","model_predicted","unverified","unknown"}

def validate(path: Path) -> tuple[list[dict], list[dict]]:
    ds=ogr.Open(str(path)); errors=[]; rows=[]
    if ds is None: return [], [{"error":"unreadable_vector_dataset"}]
    lyr=ds.GetLayer(0); srs=lyr.GetSpatialRef()
    if srs is None: errors.append({"error":"missing_crs"})
    else:
        srs=srs.Clone(); srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        wgs=osr.SpatialReference(); wgs.ImportFromEPSG(4326); wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        if not srs.IsSame(wgs): errors.append({"error":"crs_must_be_epsg4326","actual":srs.GetAuthorityCode(None)})
    names={lyr.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(lyr.GetLayerDefn().GetFieldCount())}
    for c in REQUIRED:
        if c not in names: errors.append({"error":"missing_column","column":c})
    seen=set(); geom_seen=set(); idx=0
    while True:
        f=lyr.GetNextFeature()
        if f is None: break
        idx+=1; row={n:f.GetField(n) if f.IsFieldSetAndNotNull(n) else None for n in names}; g=f.GetGeometryRef()
        if g is None or g.IsEmpty() or not g.IsValid(): errors.append({"error":"invalid_geometry","row":idx}); continue
        if g.GetGeometryName() not in {"POLYGON","MULTIPOLYGON"}: errors.append({"error":"geometry_not_polygon","row":idx}); continue
        if row.get("reference_id") in seen: errors.append({"error":"duplicate_reference_id","row":idx})
        seen.add(row.get("reference_id"))
        fid=row.get("field_id")
        if fid in geom_seen: errors.append({"error":"duplicate_field_id","field_id":fid})
        geom_seen.add(fid)
        label=str(row.get("crop_label") or "").strip().lower()
        status=str(row.get("verification_status") or "").strip().lower()
        origin=str(row.get("label_origin") or "").strip().lower()
        if label not in ALLOWED_LABELS: errors.append({"error":"invalid_label","row":idx})
        if status not in ALLOWED_STATUS: errors.append({"error":"invalid_verification_status","row":idx})
        if origin == "crowdsourced" and status in {"expert_verified","officially_verified"}: errors.append({"error":"crowdsourced_must_remain_separate","row":idx})
        conf=row.get("confidence")
        try:
            if conf is None or not 0 <= float(conf) <= 1: raise ValueError
        except (TypeError,ValueError): errors.append({"error":"confidence_out_of_range","row":idx})
        if label in {"cotton","non-cotton"} and status not in {"expert_verified","officially_verified"}: errors.append({"error":"supervised_label_not_verified","row":idx})
        if row.get("research_use") not in {"training_and_evaluation","evaluation_only","training_only"}: errors.append({"error":"invalid_research_use","row":idx})
        if not row.get("reviewer_id") or not row.get("evidence_description") or not row.get("license"): errors.append({"error":"missing_review_evidence_or_license","row":idx})
        rows.append(row)
    return rows,errors

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",type=Path); ap.add_argument("--out",required=True,type=Path); a=ap.parse_args(); a.out.mkdir(parents=True,exist_ok=False)
    rows,errors=validate(a.input); (a.out/"validation_report.json").write_text(json.dumps({"input":str(a.input),"records":len(rows),"errors":errors,"status":"passed" if rows and not errors else "blocked"},indent=2),encoding="utf-8")
    if rows and not errors: pd.DataFrame(rows).to_csv(a.out/"validated_references.csv",index=False)
    print(json.dumps({"records":len(rows),"errors":len(errors),"status":"passed" if rows and not errors else "blocked"}))
    return 0 if rows and not errors else 2
if __name__=="__main__": raise SystemExit(main())
