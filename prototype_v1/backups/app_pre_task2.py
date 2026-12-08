"""Master demonstration dashboard integrating existing V1/V2 artifacts."""
from __future__ import annotations
import json, sqlite3, sys, hashlib
import re
from pathlib import Path
import pandas as pd
import streamlit as st
import numpy as np
import rasterio
import pydeck as pdk

MASTER = Path(__file__).resolve().parents[1]; ROOT = MASTER.parent; EXP = ROOT / "experimental_sentinel2_detection"; FAST = ROOT / "fast_training"; PILOT = EXP / "pilot_outputs"
PHASE3 = MASTER / "phase3_research"; PHASE3_READINESS = PHASE3 / "outputs" / "data_readiness_report.json"
PHASE4_AUDIT = PHASE3 / "outputs" / "phase4_acquisition_audit.json"
SUMMARY = MASTER / "outputs" / "pilot_processing_summary.json"; COVERAGE = MASTER / "outputs" / "pilot_coverage.png"
V1_DB = EXP / "candidate_review_v1" / "data" / "review_database" / "reviews.sqlite"; V1_OUT = EXP / "candidate_review_v1" / "outputs"; V2_DB = EXP / "ground_truth_v2_20261104" / "database" / "ground_truth_v2.sqlite"
DISTRICT_META = FAST / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.metadata.json"; DISTRICT_GEOJSON = FAST / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.geojson"
STATE_GEOJSON = FAST / "data" / "reference_boundaries" / "andhra_pradesh_state_geoboundaries_2021.geojson"
PROTOTYPE = MASTER / "prototype_v1"; CANDIDATE_POINTS = PROTOTYPE / "outputs" / "PROTOTYPE_V1_CANDIDATES.csv"; POINT_AUDIT = PROTOTYPE / "outputs" / "candidate_point_validation.json"
RF_MODEL = FAST / "model_output" / "cotton_spectral_random_forest.joblib"
sys.path.insert(0,str(PROTOTYPE))
from map_helpers import selected_candidate_id, selected_feature_id
from raster_regions import build_candidate_regions, rf_class_summary, RegionDataError
from build_candidates import _in_state as builder_in_state
sys.path.insert(0, str(EXP / "candidate_review_v1" / "src"))
try:
    from review_system import update_review
except Exception:
    update_review = None

def display_raster(path: Path, caption: str) -> None:
    with rasterio.open(path) as src:
        arr = src.read(1, masked=True).astype("float32")
        crs=str(src.crs); resolution=list(src.res); dimensions=[src.height,src.width]
    data = np.asarray(arr.filled(np.nan), dtype="float32")
    finite = np.isfinite(data)
    if not finite.any():
        st.warning(f"{caption}: raster has no valid pixels and is not displayed as an image.")
        return
    lo, hi = np.nanpercentile(data, [2, 98])
    if hi <= lo: hi = lo + 1.0
    image = np.clip((data - lo) / (hi - lo) * 255, 0, 255)
    image[~finite] = 0
    st.image(image.astype("uint8"), caption=caption, width='stretch')
    st.caption(f"Grayscale stretch: 2nd percentile (dark) to 98th percentile (light); CRS {crs}; resolution {resolution} map units; grid {dimensions[1]} × {dimensions[0]}.")

def display_rgb(scene: str, audit_rows: list[dict]) -> None:
    bands = {}
    for row in audit_rows:
        band = Path(row.get("path", "")).stem.upper()
        if band in {"B2", "B3", "B4"}:
            bands[band] = (ROOT / row["path"]).resolve()
    if not {"B2", "B3", "B4"}.issubset(bands):
        st.info(f"RGB quicklook unavailable for {scene}: B2/B3/B4 are not all present.")
        return
    loaded = {}
    for band, path in bands.items():
        if not path.is_file():
            st.info(f"RGB quicklook unavailable: missing local {band} raster.")
            return
        with rasterio.open(path) as src:
            loaded[band] = (src.read(1, masked=True).astype("float32"), src.crs, src.transform, src.shape)
    reference = loaded["B2"]
    if any(value[1:] != reference[1:] for value in loaded.values()):
        st.warning("RGB quicklook skipped: B2/B3/B4 grids differ; the dashboard does not resample them.")
        return
    rgb = []
    for band in ("B4", "B3", "B2"):
        arr = loaded[band][0]
        data = np.asarray(arr.filled(np.nan), dtype="float32")
        valid = np.isfinite(data)
        if not valid.any():
            rgb.append(np.zeros(data.shape, dtype="uint8")); continue
        lo, hi = np.nanpercentile(data, [2, 98]); hi = max(hi, lo + 1e-6)
        scaled = np.clip((data-lo)/(hi-lo), 0, 1); scaled[~valid] = 0
        rgb.append((scaled*255).astype("uint8"))
    st.image(np.dstack(rgb), caption=f"Existing local Sentinel-2 RGB quicklook — {scene}; display stretch only", width='stretch')

def display_satellite_composite(scene: str, audit_rows: list[dict], mode: str) -> None:
    lookup={Path(row.get("path","")).stem.upper():(ROOT/row["path"]).resolve() for row in audit_rows if row.get("path")}
    channels=("B4","B3","B2") if mode=="True colour (B4/B3/B2)" else ("B8","B4","B3")
    if not all(band in lookup and lookup[band].is_file() for band in channels):
        st.info(f"{mode} unavailable: the required local bands are missing."); return
    loaded={}
    for band in channels:
        with rasterio.open(lookup[band]) as src:
            loaded[band]=(src.read(1,masked=True).astype("float32"),src.crs,src.transform,src.shape,src.res)
    ref=loaded[channels[0]]
    if any(item[1:4]!=ref[1:4] for item in loaded.values()):
        st.warning(f"{mode} skipped: source band grids differ; no silent resampling is applied."); return
    rgb=[]
    for band in channels:
        data=np.asarray(loaded[band][0].filled(np.nan),dtype="float32"); good=np.isfinite(data)
        if not good.any(): st.info(f"{mode} unavailable: {band} has no valid pixels."); return
        low,high=np.nanpercentile(data[good],[2,98]); high=max(high,low+1e-6)
        stretch=np.clip((data-low)/(high-low),0,1); stretch[~good]=0
        rgb.append((stretch*255).astype("uint8"))
    st.image(np.dstack(rgb),caption=f"{mode} - {scene}; display stretch only; CRS {ref[1]}; resolution {ref[4]} m",width="stretch")

def display_scl_mask(scene_rows: list[dict], scene: str) -> None:
    row=next((x for x in scene_rows if Path(x.get("path","")).stem.upper()=="SCL"),None)
    if not row: st.info("SCL quality mask unavailable for this scene."); return
    path=(ROOT/row["path"]).resolve()
    if not path.is_file(): st.info("SCL quality mask raster is missing locally."); return
    with rasterio.open(path) as src:
        arr=src.read(1,masked=True); values=arr.data; invalid=np.ma.getmaskarray(arr)|(values==0)
        if not np.any(~invalid):
            st.info(f"SCL mask for {scene} contains no valid classified pixels; nodata is not shown as an observation.")
            return
        rgb=np.zeros((*values.shape,3),dtype="uint8")
        rgb[np.isin(values,[4,5,6])]=[35,165,80]
        rgb[values==3]=[145,60,180]
        rgb[np.isin(values,[8,9,10])]=[235,80,45]
        rgb[np.isin(values,[1,2,7,11])]=[235,190,35]
        rgb[invalid]=[35,35,35]
        st.image(rgb,caption=f"SCL mask - {scene}; green=retained classes 4/5/6, purple=shadow, red=cloud/cirrus, yellow=other excluded, dark=nodata; native grid {src.crs} {src.res} m",width="stretch")

def scl_quality(scene_rows: list[dict]) -> dict | None:
    row=next((x for x in scene_rows if Path(x.get("path"," ")).stem.upper()=="SCL"),None)
    if not row: return None
    path=(ROOT/row["path"]).resolve()
    if not path.is_file(): return None
    with rasterio.open(path) as src:
        arr=src.read(1,masked=True); data=np.asarray(arr.data); mask=np.ma.getmaskarray(arr)
        counts={int(v):int(np.count_nonzero((data==v)&~mask)) for v in np.unique(data)}
        total=int(data.size); nodata=int(np.count_nonzero(mask|(data==0)))
        clear=int(sum(counts.get(v,0) for v in (4,5,6))); cloud=int(sum(counts.get(v,0) for v in (8,9,10))); shadow=counts.get(3,0)
        return {"SCL_grid_crs":str(src.crs),"SCL_resolution":list(src.res),"SCL_dimensions":[src.height,src.width],"SCL_nodata_pixels":nodata,"SCL_valid_pixels":total-nodata,"clear_keep_class_pixels_4_5_6":clear,"cloud_pixels_classes_8_9_10":cloud,"shadow_pixels_class_3":shadow,"cirrus_pixels_class_10":counts.get(10,0),"snow_pixels_class_11":counts.get(11,0),"cloud_percent_of_window":100*cloud/total if total else None,"shadow_percent_of_window":100*shadow/total if total else None,"class_counts_json":json.dumps({str(k):v for k,v in counts.items()},sort_keys=True),"mask_policy":"retain SCL 4,5,6 only; native SCL grid statistics"}

st.set_page_config(page_title="AP Cotton Detection Prototype V1.0", layout="wide")
st.title("Andhra Pradesh Cotton Field Detection — Prototype V1.0")
st.caption("Integrated view over existing pilot imagery, candidate locations, Candidate Review V1, Ground-Truth V2 and preserved model outputs.")
district_meta = json.loads(DISTRICT_META.read_text(encoding="utf-8")) if DISTRICT_META.exists() else {"district_count":0,"source":"Unavailable"}; summary = json.loads(SUMMARY.read_text(encoding="utf-8")) if SUMMARY.exists() else {}
if not V1_DB.exists() or not V2_DB.exists():
    st.error("A required review or ground truth database is missing. Check the project data paths before the demonstration.")
    st.stop()
with sqlite3.connect(f"file:{V1_DB.as_posix()}?mode=ro", uri=True) as con:
    candidates = pd.read_sql_query("SELECT * FROM candidates", con); reviews = pd.read_sql_query("SELECT * FROM review_history", con)
with sqlite3.connect(f"file:{V2_DB.as_posix()}?mode=ro", uri=True) as con:
    refs = pd.read_sql_query("SELECT * FROM reference_records", con); matches = pd.read_sql_query("SELECT * FROM matches", con)
points = pd.read_csv(CANDIDATE_POINTS) if CANDIDATE_POINTS.exists() else pd.DataFrame()
point_audit = json.loads(POINT_AUDIT.read_text(encoding="utf-8")) if POINT_AUDIT.exists() else {}
map_points = points[points["study_area_status"]=="inside_state"].copy() if "study_area_status" in points.columns else pd.DataFrame()
st.warning("Scientific status: the existing RF is a Central Asian-trained baseline. Candidate points are unverified raster-derived candidate-region centroids, not verified cotton fields or parcel boundaries. AP reference count is zero.")
c1,c2,c3,c4,c5 = st.columns(5); c1.metric("Pilot windows", summary.get("scene_count",0)); c2.metric("Same-footprint stacks", summary.get("same_footprint_footprint_count",0)); c3.metric("Candidate objects",len(candidates)); c4.metric("V2 references",len(refs)); c5.metric("District polygons",district_meta.get("district_count",0))
st.caption("Prototype imagery and RF rasters are precomputed local products; the dashboard does not start scene acquisition.")
tabs = st.tabs(["Pilot imagery","Indices & temporal","RF inference","Candidates / review","Ground truth V2","District GIS","Exports","AP research readiness","Prototype overview","Candidate map","Candidate data"])
with tabs[0]:
    st.subheader("Existing Sentinel-2 pilot coverage"); st.write({"scenes":summary.get("scenes",[]),"mask_rule":summary.get("mask_rule"),"source":summary.get("source")})
    if COVERAGE.exists(): st.image(str(COVERAGE), width='stretch')
    scene_entries=list(summary.get("band_audit",{}).items())
    if scene_entries:
        scene_id=st.selectbox("Select existing pilot scene",[name for name,_ in scene_entries],key="pilot_scene_selector")
        scene_rows=dict(scene_entries)[scene_id]
        date_match=re.search(r"_(\d{8})T",scene_id);acquisition_date=f"{date_match.group(1)[:4]}-{date_match.group(1)[4:6]}-{date_match.group(1)[6:8]}" if date_match else "date unavailable"
        st.write({"scene_identifier":scene_id,"acquisition_date":acquisition_date,"source":"existing local pilot window"})
        composite=st.radio("Satellite composite",["True colour (B4/B3/B2)","False colour vegetation (B8/B4/B3)"],horizontal=True,key="satellite_composite")
        display_satellite_composite(scene_id,scene_rows,composite)
        display_scl_mask(scene_rows,scene_id)
    st.dataframe(pd.DataFrame([{"scene":k,"band_files":len(v),"crs":v[0]["crs"] if v else None,"grid":f'{v[0]["cols"]}×{v[0]["rows"]}' if v else None} for k,v in summary.get("band_audit",{}).items()]), width='stretch')
    scl_rows=[{"scene":scene,**stats} for scene,rows in summary.get("band_audit",{}).items() if (stats:=scl_quality(rows)) is not None]
    if scl_rows:
        st.subheader("Pilot SCL cloud, shadow and nodata audit")
        st.dataframe(pd.DataFrame(scl_rows),width="stretch")
        st.caption("SCL statistics are on each stored SCL grid. The existing pilot processing pipeline applies the configured 4/5/6 keep mask while aligning data; grid differences are not hidden here.")
with tabs[1]:
    names=sorted(p.stem for p in (PILOT/"indices").glob("*.tif"));
    if names:
        choice=st.selectbox("Spectral index",names,index=names.index("ndvi") if "ndvi" in names else 0); display_raster(PILOT/"indices"/f"{choice}.tif", choice)
        with rasterio.open(PILOT/"indices"/f"{choice}.tif") as src:
            values=src.read(1,masked=True).compressed().astype("float64")
            st.write({"index":choice,"units":"dimensionless","crs":str(src.crs),"resolution":list(src.res),"valid_pixels":int(values.size),"minimum":float(values.min()) if values.size else None,"maximum":float(values.max()) if values.size else None,"mean":float(values.mean()) if values.size else None})
        comparisons=[]
        for name in names:
            with rasterio.open(PILOT/"indices"/f"{name}.tif") as src:
                vals=src.read(1,masked=True).compressed().astype("float64")
                comparisons.append({"index":name,"valid_pixels":int(vals.size),"minimum":float(vals.min()) if vals.size else np.nan,"maximum":float(vals.max()) if vals.size else np.nan,"mean":float(vals.mean()) if vals.size else np.nan})
        st.subheader("Seven-index comparison")
        st.dataframe(pd.DataFrame(comparisons),width="stretch",hide_index=True)
        st.bar_chart(pd.DataFrame(comparisons).set_index("index")[["mean"]])
    else: st.info("No pilot index rasters are available.")
    temporal=sorted(p.stem for p in (PILOT/"temporal").glob("*.tif") if p.stem.endswith(("mean","n_valid","trend")))
    st.write("Existing same-footprint temporal features are preserved under `same_footprint_v4_20261104`.")
    if temporal:
        tchoice=st.selectbox("Temporal feature",temporal); display_raster(PILOT/"temporal"/f"{tchoice}.tif", tchoice)
    else: st.info("No pilot temporal rasters are available.")
with tabs[2]:
    st.subheader("Existing RF inference"); st.write("Precomputed local B2/B3/B4/B8 inference outputs from the existing pilot run; no retraining is performed.")
    st.caption("The preserved 300-tree Random Forest uses B2/B3/B4/B8 with median imputation. Its Central Asian training origin means AP predictions are preliminary and unvalidated.")
    st.caption("The probability raster comes from predict_proba and is uncalibrated for AP. Candidate Review V1 persistence scores are separate relative-ranking values, not RF probabilities.")
    if st.button("Load model metadata",key="load_model_metadata"):
        try:
            import joblib
            model=joblib.load(RF_MODEL)
            st.success(f"Loaded local model: {type(model).__name__}; features={list(getattr(model,'feature_names_in_',[]))}; classes={list(getattr(model,'classes_',[]))}.")
        except Exception as exc: st.error(f"Model load failed: {type(exc).__name__}: {exc}")
    rf_class_path=PILOT/"model"/"central_asian_model_classification.tif"
    if rf_class_path.exists():
        rf_status=rf_class_summary(rf_class_path)
        st.write({"pixel-level RF class summary":rf_status})
        if rf_status["cotton_class_pixels"]==0:
            st.info("This pilot RF classification contains zero cotton-class pixels. It therefore has no RF-derived cotton regions to draw. The probability raster below is a separate uncalibrated surface.")
    for p in sorted((PILOT/"model").glob("*.tif")): display_raster(p, p.stem)
with tabs[3]:
    cats=sorted(candidates["ranking_category"].dropna().unique()); selected=st.multiselect("Priority",cats,default=cats); view=candidates[candidates.ranking_category.isin(selected)]; st.dataframe(view,width='stretch')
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
    for p in sorted((V1_OUT/"maps").glob("*.png")): st.image(str(p),caption=p.stem,width='stretch')
with tabs[4]:
    st.metric("Verified AP reference records",len(refs)); st.metric("Candidate-reference matches",len(matches)); st.error("Evaluation is blocked: no authorized AP reference records are imported."); st.dataframe(refs,width='stretch')
with tabs[5]:
    st.subheader("District boundary coverage"); st.write({"source":district_meta.get("source"),"license":district_meta.get("license"),"crs":district_meta.get("crs"),"district_count":district_meta.get("district_count"),"boundary_year":district_meta.get("boundary_year_represented")}); st.warning("The selected artifact contains 14 AP districts. No 26-district geometry was available.")
    if DISTRICT_GEOJSON.exists(): st.download_button("Download preserved 14-district GeoJSON",DISTRICT_GEOJSON.read_bytes(),file_name=DISTRICT_GEOJSON.name,mime="application/geo+json")
with tabs[6]:
    if CANDIDATE_POINTS.exists(): st.download_button("Download candidate point inventory CSV (outside-boundary rows flagged)",CANDIDATE_POINTS.read_bytes(),file_name="PROTOTYPE_V1_CANDIDATES.csv",mime="text/csv")
    for p in [V1_OUT/"exports"/"ranked_candidate_review.csv",V1_OUT/"exports"/"candidate_field_metrics.csv",EXP/"ground_truth_v2_20261104"/"outputs"/"exports"/"candidate_inventory_v2.csv",V1_OUT/"exports"/"candidate_review.gpkg"]:
        if p.exists(): st.download_button(f"Download {p.name}",p.read_bytes(),file_name=p.name,key=str(p),mime="application/octet-stream")
    st.caption("The existing candidate-review GeoPackage contains candidate-region geometries; these do not represent verified parcel boundaries.")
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
with tabs[8]:
    st.subheader("Prototype V1 status and scope")
    st.write({"imagery":"existing local pilot windows and precomputed rasters","RF inference":"precomputed Central Asian model outputs","candidate_registry_total":len(candidates),"candidate_points_inside_AP_boundary":point_audit.get("displayable_in_state_candidate_count",0),"candidate_points_excluded_outside_AP_boundary":point_audit.get("excluded_outside_state_count",0),"verified_AP_references":len(refs),"district_geometry_count":district_meta.get("district_count",0)})
    st.info("Candidate points are candidate-region centroids from existing stored geometries. They are unverified and are not exact field boundaries. Relative candidate scores are not calibrated probabilities.")
    st.write("No live imagery acquisition, AP model training, independent accuracy calculation, or acreage estimation is performed by this prototype.")
with tabs[9]:
    st.subheader("Geographic candidate map")
    st.caption("Only points and candidate-region centroids inside the available 2021 Andhra Pradesh state boundary are mapped. Raster components are unverified relative spectral candidate regions, not RF cotton pixels, verified fields, or parcel boundaries.")
    st.metric("Validated in-state candidate points",len(map_points))
    if points.empty:
        st.error("Validated candidate point CSV is missing. Generate it with prototype_v1/build_candidates.py.")
    else:
        frame=map_points.copy()
        frame["candidate_score"]=pd.to_numeric(frame["candidate_score"],errors="coerce")
        district_values=sorted(x for x in frame["district"].dropna().unique() if str(x).strip())
        selected_districts=st.multiselect("District filter",district_values,default=district_values,key="map_districts")
        if selected_districts: frame=frame[frame["district"].isin(selected_districts)]
        statuses=sorted(frame["review_status"].fillna("Unknown").unique())
        selected_statuses=st.multiselect("Review status",statuses,default=statuses,key="map_review_status")
        frame=frame[frame["review_status"].fillna("Unknown").isin(selected_statuses)]
        frame["marker_color"]=[[225,158,20,220] if str(x).lower().startswith("pending") else [65,130,190,220] for x in frame["review_status"]]
        show_regions=st.checkbox("Show connected pilot spectral candidate regions",value=True,key="show_pilot_candidate_regions")
        min_region_area=st.select_slider("Minimum candidate-region area (ha)",options=[0.04,0.08,0.2,0.4,1.0,2.0,5.0,10.0,20.0],value=0.04,help="The source grid is 20 m, about 0.04 ha per pixel. 0.04 ha keeps every connected component; higher values filter smaller components from the display only.")
        connectivity=st.selectbox("Pixel connectivity",[8,4],index=0,format_func=lambda x:f"{x}-connected",help="8-connected groups include diagonal neighbors; 4-connected groups share an edge.",key="pilot_connectivity")
        spectral_class_path=PILOT/"candidate"/"spectral_candidate_class.tif"
        spectral_score_path=PILOT/"candidate"/"spectral_temporal_score.tif"
        region_collection={"type":"FeatureCollection","features":[],"metadata":{}}
        if show_regions and spectral_class_path.exists() and spectral_score_path.exists():
            try:
                region_collection=build_candidate_regions(spectral_class_path,spectral_score_path,min_area_ha=min_region_area,connectivity=connectivity)
                for feature in region_collection["features"]:
                    props=feature["properties"]
                    if not builder_in_state(float(props["centroid_longitude"]),float(props["centroid_latitude"])):
                        feature["properties"]["study_area_status"]="outside_state"
                    else:
                        feature["properties"]["study_area_status"]="inside_state"
                region_collection["features"]=[f for f in region_collection["features"] if f["properties"]["study_area_status"]=="inside_state"]
                st.write({"spectral candidate-region raster":region_collection["metadata"],"regions_inside_AP_boundary":len(region_collection["features"])})
                st.caption("These components come from the existing within-pilot relative score cutoff (top 20%); they are candidate visualization only, not RF predictions or calibrated cotton probabilities.")
            except (OSError,RegionDataError,ValueError) as exc:
                st.error(f"Pilot candidate regions are unavailable: {type(exc).__name__}: {exc}")
        elif show_regions:
            st.info("The precomputed pilot spectral candidate raster or score raster is not available locally.")
        if show_regions and spectral_class_path.exists() and spectral_score_path.exists() and not region_collection["features"]:
            st.info("No pilot candidate-region components remain under the selected area and connectivity settings.")
        if frame.empty and not region_collection["features"]:
            st.info("No candidates match the selected filters.")
        else:
            state_data=json.loads(STATE_GEOJSON.read_text(encoding="utf-8")) if STATE_GEOJSON.exists() else None
            district_data=json.loads(DISTRICT_GEOJSON.read_text(encoding="utf-8")) if DISTRICT_GEOJSON.exists() else None
            layers=[]
            if state_data: layers.append(pdk.Layer("GeoJsonLayer",state_data,id="ap_state_outline",stroked=True,filled=False,get_line_color=[30,70,100,220],line_width_min_pixels=2,pickable=False))
            if district_data: layers.append(pdk.Layer("GeoJsonLayer",district_data,id="ap_district_outlines",stroked=True,filled=False,get_line_color=[110,110,110,170],line_width_min_pixels=1,pickable=False))
            if region_collection["features"]:
                layers.append(pdk.Layer("GeoJsonLayer",data=region_collection,id="pilot_candidate_regions",stroked=True,filled=True,get_fill_color=[30,170,90,115],get_line_color=[5,95,45,240],line_width_min_pixels=2,pickable=True,auto_highlight=True))
            if not frame.empty:
                layers.append(pdk.Layer("ScatterplotLayer",data=frame.to_dict(orient="records"),id="candidate_points",get_position="[longitude, latitude]",get_fill_color="marker_color",get_radius=250, radius_min_pixels=5, radius_max_pixels=12, pickable=True, auto_highlight=True))
            map_mode=st.radio("Map extent",["Pilot region detail","Statewide candidate context"],horizontal=True,index=0 if region_collection["features"] else 1,key="candidate_map_extent")
            if map_mode=="Pilot region detail" and region_collection["features"]:
                center_lat=float(np.mean([f["properties"]["centroid_latitude"] for f in region_collection["features"]]));center_lon=float(np.mean([f["properties"]["centroid_longitude"] for f in region_collection["features"]]));zoom=11.5
            else:
                center_lat=float(frame.latitude.mean()) if not frame.empty else 15.0;center_lon=float(frame.longitude.mean()) if not frame.empty else 79.5;zoom=6.2
            deck=pdk.Deck(layers=layers,initial_view_state=pdk.ViewState(latitude=center_lat,longitude=center_lon,zoom=zoom,pitch=0),map_style=None,tooltip={"text":"{candidate_id}\nPixels: {pixel_count}\nApprox area: {approx_area_ha} ha\nMean relative score: {mean_relative_score}\nType: {candidate_type}"})
            event=st.pydeck_chart(deck,on_select="rerun",selection_mode="single-object",key="prototype_candidate_map",height=580)
            st.markdown("Legend: 🟠 pending review · 🔵 other review status. Drag to pan; use wheel or touch controls to zoom.")
            options=frame["candidate_id"].tolist()
            selected_id=selected_candidate_id(event,options)
            if options:
                default=options.index(selected_id) if selected_id in options else 0
                if selected_id in options: st.session_state["map_candidate_detail"]=selected_id
                chosen=st.selectbox("Stored candidate point details (also updates when a point is clicked)",options,index=default,key="map_candidate_detail")
                row=frame[frame.candidate_id==chosen].iloc[0]
                st.json({k:(None if pd.isna(v) else v) for k,v in row.drop(labels=["marker_color"],errors="ignore").to_dict().items()})
            region_ids=[f["properties"]["candidate_id"] for f in region_collection["features"]]
            picked_region=selected_feature_id(event,"pilot_candidate_regions","candidate_id",region_ids)
            if region_ids:
                default_region=region_ids.index(picked_region) if picked_region in region_ids else 0
                chosen_region=st.selectbox("Pilot raster candidate-region details (also updates when a region is clicked)",region_ids,index=default_region,key="pilot_region_detail")
                st.json(next(f["properties"] for f in region_collection["features"] if f["properties"]["candidate_id"]==chosen_region))
                region_rows=[feature["properties"] for feature in region_collection["features"]]
                st.download_button("Download displayed raster candidate regions (GeoJSON)",json.dumps(region_collection).encode("utf-8"),file_name="pilot_spectral_candidate_regions.geojson",mime="application/geo+json",key="pilot_region_geojson")
                st.download_button("Download displayed raster candidate-region attributes (CSV)",pd.DataFrame(region_rows).to_csv(index=False).encode("utf-8-sig"),file_name="pilot_spectral_candidate_region_attributes.csv",mime="text/csv",key="pilot_region_csv")
with tabs[10]:
    st.subheader("Candidate data")
    if points.empty: st.info("Validated candidate point CSV is not available.")
    else:
        include_outside=st.checkbox("Include candidates outside the 2021 AP boundary (excluded from map)",value=False,key="include_outside_candidates")
        source_points=points if include_outside else map_points
        districts=sorted(x for x in source_points["district"].dropna().unique() if str(x).strip())
        district=st.selectbox("District",["All available"]+districts,key="data_district")
        table=source_points if district=="All available" else source_points[source_points.district==district]
        query=st.text_input("Search candidate ID",key="candidate_search").strip().lower()
        if query: table=table[table.candidate_id.str.lower().str.contains(query,regex=False)]
        st.dataframe(table,width='stretch',hide_index=True)
        st.download_button("Download filtered candidate CSV",table.to_csv(index=False).encode("utf-8-sig"),file_name="PROTOTYPE_V1_CANDIDATES_FILTERED.csv",mime="text/csv",key="filtered_candidate_csv")
