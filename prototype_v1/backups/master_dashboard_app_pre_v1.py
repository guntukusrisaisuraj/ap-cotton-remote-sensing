"""Master demonstration dashboard integrating existing V1/V2 artifacts."""
from __future__ import annotations
import json, sqlite3, sys, hashlib
from pathlib import Path
import pandas as pd
import streamlit as st
import numpy as np
import rasterio

MASTER = Path(__file__).resolve().parents[1]; ROOT = MASTER.parent; EXP = ROOT / "experimental_sentinel2_detection"; FAST = ROOT / "fast_training"; PILOT = EXP / "pilot_outputs"
PHASE3 = MASTER / "phase3_research"; PHASE3_READINESS = PHASE3 / "outputs" / "data_readiness_report.json"
PHASE4_AUDIT = PHASE3 / "outputs" / "phase4_acquisition_audit.json"
SUMMARY = MASTER / "outputs" / "pilot_processing_summary.json"; COVERAGE = MASTER / "outputs" / "pilot_coverage.png"
V1_DB = EXP / "candidate_review_v1" / "data" / "review_database" / "reviews.sqlite"; V1_OUT = EXP / "candidate_review_v1" / "outputs"; V2_DB = EXP / "ground_truth_v2_20261104" / "database" / "ground_truth_v2.sqlite"
DISTRICT_META = FAST / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.metadata.json"; DISTRICT_GEOJSON = FAST / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.geojson"
sys.path.insert(0, str(EXP / "candidate_review_v1" / "src"))
try:
    from review_system import update_review
except Exception:
    update_review = None

def display_raster(path: Path, caption: str) -> None:
    with rasterio.open(path) as src:
        arr = src.read(1, masked=True).astype("float32")
    data = np.asarray(arr.filled(np.nan), dtype="float32")
    finite = np.isfinite(data)
    if finite.any():
        lo, hi = np.nanpercentile(data, [2, 98])
        if hi <= lo: hi = lo + 1.0
        image = np.clip((data - lo) / (hi - lo) * 255, 0, 255)
        image[~finite] = 0
    else:
        image = np.zeros(data.shape, dtype="float32")
    st.image(image.astype("uint8"), caption=caption, use_container_width=True)

st.set_page_config(page_title="AP Cotton Master Demonstration", layout="wide")
st.title("Andhra Pradesh Cotton — Phase 2 Demonstration")
st.caption("Integrated view over existing pilot imagery, V1 candidate review, V2 ground-truth workflow and preserved model outputs.")
district_meta = json.loads(DISTRICT_META.read_text(encoding="utf-8")) if DISTRICT_META.exists() else {"district_count":0,"source":"Unavailable"}; summary = json.loads(SUMMARY.read_text(encoding="utf-8")) if SUMMARY.exists() else {}
if not V1_DB.exists() or not V2_DB.exists():
    st.error("A required review or ground truth database is missing. Check the project data paths before the demonstration.")
    st.stop()
with sqlite3.connect(f"file:{V1_DB.as_posix()}?mode=ro", uri=True) as con:
    candidates = pd.read_sql_query("SELECT * FROM candidates", con); reviews = pd.read_sql_query("SELECT * FROM review_history", con)
with sqlite3.connect(f"file:{V2_DB.as_posix()}?mode=ro", uri=True) as con:
    refs = pd.read_sql_query("SELECT * FROM reference_records", con); matches = pd.read_sql_query("SELECT * FROM matches", con)
st.warning("Scientific warning: the existing RF is an out-of-domain Central Asian baseline; candidate objects are raster-derived and AP ground truth is empty.")
c1,c2,c3,c4,c5 = st.columns(5); c1.metric("Pilot windows", summary.get("scene_count",0)); c2.metric("Same-footprint stacks", summary.get("same_footprint_footprint_count",0)); c3.metric("Candidate objects",len(candidates)); c4.metric("V2 references",len(refs)); c5.metric("District polygons",district_meta.get("district_count",0))
tabs = st.tabs(["Pilot imagery","Indices & temporal","RF inference","Candidates / review","Ground truth V2","District GIS","Exports","AP research readiness"])
with tabs[0]:
    st.subheader("Existing Sentinel-2 pilot coverage"); st.write({"scenes":summary.get("scenes",[]),"mask_rule":summary.get("mask_rule"),"source":summary.get("source")})
    if COVERAGE.exists(): st.image(str(COVERAGE), use_container_width=True)
    st.dataframe(pd.DataFrame([{"scene":k,"band_files":len(v),"crs":v[0]["crs"] if v else None,"grid":f'{v[0]["cols"]}×{v[0]["rows"]}' if v else None} for k,v in summary.get("band_audit",{}).items()]), use_container_width=True)
with tabs[1]:
    names=sorted(p.stem for p in (PILOT/"indices").glob("*.tif"));
    if names:
        choice=st.selectbox("Spectral index",names,index=names.index("ndvi") if "ndvi" in names else 0); display_raster(PILOT/"indices"/f"{choice}.tif", choice)
    else: st.info("No pilot index rasters are available.")
    temporal=sorted(p.stem for p in (PILOT/"temporal").glob("*.tif") if p.stem.endswith(("mean","n_valid","trend")))
    st.write("Existing same-footprint temporal features are preserved under `same_footprint_v4_20261104`.")
    if temporal:
        tchoice=st.selectbox("Temporal feature",temporal); display_raster(PILOT/"temporal"/f"{tchoice}.tif", tchoice)
    else: st.info("No pilot temporal rasters are available.")
with tabs[2]:
    st.subheader("Existing RF inference"); st.write("B2/B3/B4/B8 inference outputs from the existing pilot run; no retraining is performed.")
    for p in sorted((PILOT/"model").glob("*.tif")): display_raster(p, p.stem)
with tabs[3]:
    cats=sorted(candidates["ranking_category"].dropna().unique()); selected=st.multiselect("Priority",cats,default=cats); view=candidates[candidates.ranking_category.isin(selected)]; st.dataframe(view,use_container_width=True)
    if len(view):
        cid=st.selectbox("Candidate details",view.candidate_id.tolist()); st.json(view[view.candidate_id==cid].iloc[0].to_dict())
        with st.expander("Persist V1 review"):
            status=st.selectbox("Review status",["Pending review","Cotton – field verified","Non-cotton – field verified","Uncertain","Rejected candidate","Needs further investigation"]); source=st.text_input("Verification source"); date=st.text_input("Verification date"); reviewer=st.text_input("Reviewer ID"); notes=st.text_area("Evidence / notes")
            if st.button("Save review",disabled=update_review is None):
                before=hashlib.sha256(V1_DB.read_bytes()).hexdigest()
                update_review(cid,status,source,date,reviewer,notes)
                after=hashlib.sha256(V1_DB.read_bytes()).hexdigest()
                st.success("Saved to the existing Candidate Review V1 database." if before != after else "Review saved; database hash unchanged.")
                st.rerun()
    st.write(f"Existing review-history records: {len(reviews)}")
    for p in sorted((V1_OUT/"maps").glob("*.png")): st.image(str(p),caption=p.stem,use_container_width=True)
with tabs[4]:
    st.metric("Verified AP reference records",len(refs)); st.metric("Candidate-reference matches",len(matches)); st.error("Evaluation is blocked: no authorized AP reference records are imported."); st.dataframe(refs,use_container_width=True)
with tabs[5]:
    st.subheader("District boundary coverage"); st.write({"source":district_meta.get("source"),"license":district_meta.get("license"),"crs":district_meta.get("crs"),"district_count":district_meta.get("district_count"),"boundary_year":district_meta.get("boundary_year_represented")}); st.warning("The selected artifact contains 14 AP districts. No 26-district geometry was available.")
    if DISTRICT_GEOJSON.exists(): st.download_button("Download preserved 14-district GeoJSON",DISTRICT_GEOJSON.read_bytes(),file_name=DISTRICT_GEOJSON.name,mime="application/geo+json")
with tabs[6]:
    for p in [V1_OUT/"exports"/"ranked_candidate_review.csv",V1_OUT/"exports"/"candidate_field_metrics.csv",EXP/"ground_truth_v2_20261104"/"outputs"/"exports"/"candidate_inventory_v2.csv",V1_OUT/"exports"/"candidate_review.gpkg"]:
        if p.exists(): st.download_button(f"Download {p.name}",p.read_bytes(),file_name=p.name,key=str(p),mime="application/octet-stream")
with tabs[7]:
    st.subheader("AP specific model readiness")
    if PHASE3_READINESS.exists():
        readiness=json.loads(PHASE3_READINESS.read_text(encoding="utf-8")); st.json({"status":readiness["status"],"candidate_count":readiness["candidate_count"],"Ground Truth V2 references":readiness["ground_truth_v2_reference_count"],"submitted acquisition requests":readiness["requests_submitted"],"spectral indices":readiness["pilot"]["index_count"],"existing district polygons":readiness["district_geometry"]["existing_2021_features"]})
        st.error("AP supervised training and independent validation are blocked until authorized, verified cotton and non cotton field references are available.")
        st.caption("The Phase 3 package provides reference validation, feature extraction, spatial splitting, experiment, evaluation and area estimate entry points. The Central Asian model remains inference only.")
    else: st.info("Run phase3_research/readiness_audit.py to produce the readiness status.")
    if PHASE4_AUDIT.exists():
        p4=json.loads(PHASE4_AUDIT.read_text(encoding="utf-8")); st.subheader("Phase 4 data expansion")
        st.write({"existing manifest files":len(p4.get("existing_manifests",[])),"fixed-footprint temporal stacks":len(p4.get("same_footprint_processing",[])),"district geometry features":p4.get("district_geometry",{}).get("selected_count"),"26-district geometry status":p4.get("district_geometry",{}).get("geometry_status"),"ground-truth references":p4.get("ground_truth",{}).get("v2_records")})
        st.caption("No new downloads or contacts are initiated by this dashboard.")
