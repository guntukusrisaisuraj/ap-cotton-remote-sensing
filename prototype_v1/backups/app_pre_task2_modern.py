"""Master demonstration dashboard integrating existing V1/V2 artifacts for AP Cotton Field Detection."""
from __future__ import annotations
import json, sqlite3, sys, hashlib, re
from pathlib import Path
import pandas as pd
import streamlit as st
import numpy as np
import rasterio
import pydeck as pdk

# Path Configuration
MASTER = Path(__file__).resolve().parents[1]
ROOT = MASTER.parent
EXP = ROOT / "experimental_sentinel2_detection"
FAST = ROOT / "fast_training"
PILOT = EXP / "pilot_outputs"
PHASE3 = MASTER / "phase3_research"
PHASE3_READINESS = PHASE3 / "outputs" / "data_readiness_report.json"
PHASE4_AUDIT = PHASE3 / "outputs" / "phase4_acquisition_audit.json"
SUMMARY = MASTER / "outputs" / "pilot_processing_summary.json"
COVERAGE = MASTER / "outputs" / "pilot_coverage.png"
V1_DB = EXP / "candidate_review_v1" / "data" / "review_database" / "reviews.sqlite"
V1_OUT = EXP / "candidate_review_v1" / "outputs"
V2_DB = EXP / "ground_truth_v2_20261104" / "database" / "ground_truth_v2.sqlite"
DISTRICT_META = FAST / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.metadata.json"
DISTRICT_GEOJSON = FAST / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.geojson"
STATE_GEOJSON = FAST / "data" / "reference_boundaries" / "andhra_pradesh_state_geoboundaries_2021.geojson"
PROTOTYPE = MASTER / "prototype_v1"
CANDIDATE_POINTS = PROTOTYPE / "outputs" / "PROTOTYPE_V1_CANDIDATES.csv"
POINT_AUDIT = PROTOTYPE / "outputs" / "candidate_point_validation.json"
RF_MODEL = FAST / "model_output" / "cotton_spectral_random_forest.joblib"

# Module imports
sys.path.insert(0, str(PROTOTYPE))
from map_helpers import selected_candidate_id, selected_feature_id
from raster_regions import build_candidate_regions, rf_class_summary, RegionDataError
from build_candidates import _in_state as builder_in_state

sys.path.insert(0, str(EXP / "candidate_review_v1" / "src"))
try:
    from review_system import update_review
except Exception:
    update_review = None

# Custom CSS for Professional GIS Intelligence Styling
CUSTOM_CSS = """
<style>
    /* Metric styling */
    [data-testid="stMetricValue"] {
        font-size: 1.8rem !important;
        font-weight: 700 !important;
        color: #38bdf8 !important;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.85rem !important;
        text-transform: uppercase !important;
        letter-spacing: 0.05em !important;
        color: #94a3b8 !important;
    }
    /* Info cards */
    .geo-card {
        background-color: #1e293b;
        border: 1px solid #334155;
        border-radius: 8px;
        padding: 16px;
        margin-bottom: 14px;
    }
    .geo-card h4 {
        margin-top: 0;
        color: #38bdf8;
        font-size: 1.1rem;
    }
    .badge {
        display: inline-block;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.75rem;
        font-weight: 600;
        text-transform: uppercase;
        margin-right: 6px;
    }
    .badge-primary { background-color: #0369a1; color: #e0f2fe; }
    .badge-success { background-color: #15803d; color: #dcfce7; }
    .badge-warning { background-color: #b45309; color: #fef3c7; }
    .badge-danger  { background-color: #b91c1c; color: #fee2e2; }
    /* Table font */
    [data-testid="stDataFrame"] {
        font-size: 0.85rem !important;
    }
</style>
"""

def display_raster(path: Path, caption: str) -> None:
    """Display single-band raster with 2-98% percentile stretch."""
    with rasterio.open(path) as src:
        arr = src.read(1, masked=True).astype("float32")
        crs = str(src.crs)
        resolution = list(src.res)
        dimensions = [src.height, src.width]
    data = np.asarray(arr.filled(np.nan), dtype="float32")
    finite = np.isfinite(data)
    if not finite.any():
        st.warning(f"{caption}: raster has no valid pixels and is not displayed as an image.")
        return
    lo, hi = np.nanpercentile(data, [2, 98])
    if hi <= lo:
        hi = lo + 1.0
    image = np.clip((data - lo) / (hi - lo) * 255, 0, 255)
    image[~finite] = 0
    st.image(image.astype("uint8"), caption=caption, width='stretch')
    st.caption(f"Grayscale stretch: 2nd percentile (dark) to 98th percentile (light); CRS {crs}; resolution {resolution} map units; grid {dimensions[1]} × {dimensions[0]}.")

def display_satellite_composite(scene: str, audit_rows: list[dict], mode: str) -> None:
    """Display 3-band composite (True Colour or False Colour Vegetation) with grid checks."""
    lookup = {Path(row.get("path", "")).stem.upper(): (ROOT / row["path"]).resolve() for row in audit_rows if row.get("path")}
    channels = ("B4", "B3", "B2") if mode == "True colour (B4/B3/B2)" else ("B8", "B4", "B3")
    if not all(band in lookup and lookup[band].is_file() for band in channels):
        st.info(f"{mode} unavailable: the required local bands are missing.")
        return
    loaded = {}
    for band in channels:
        with rasterio.open(lookup[band]) as src:
            loaded[band] = (src.read(1, masked=True).astype("float32"), src.crs, src.transform, src.shape, src.res)
    ref = loaded[channels[0]]
    if any(item[1:4] != ref[1:4] for item in loaded.values()):
        st.warning(f"{mode} skipped: source band grids differ; no silent resampling is applied.")
        return
    rgb = []
    for band in channels:
        data = np.asarray(loaded[band][0].filled(np.nan), dtype="float32")
        good = np.isfinite(data)
        if not good.any():
            st.info(f"{mode} unavailable: {band} has no valid pixels.")
            return
        low, high = np.nanpercentile(data[good], [2, 98])
        high = max(high, low + 1e-6)
        stretch = np.clip((data - low) / (high - low), 0, 1)
        stretch[~good] = 0
        rgb.append((stretch * 255).astype("uint8"))
    st.image(np.dstack(rgb), caption=f"{mode} - {scene}; display stretch only; CRS {ref[1]}; resolution {ref[4]} m", width='stretch')

def display_scl_mask(scene_rows: list[dict], scene: str) -> None:
    """Display Scene Classification Layer (SCL) quality mask with standard color mapping."""
    row = next((x for x in scene_rows if Path(x.get("path", "")).stem.upper() == "SCL"), None)
    if not row:
        st.info("SCL quality mask unavailable for this scene.")
        return
    path = (ROOT / row["path"]).resolve()
    if not path.is_file():
        st.info("SCL quality mask raster is missing locally.")
        return
    with rasterio.open(path) as src:
        arr = src.read(1, masked=True)
        values = arr.data
        invalid = np.ma.getmaskarray(arr) | (values == 0)
        if not np.any(~invalid):
            st.info(f"SCL mask for {scene} contains no valid classified pixels; nodata is not shown as an observation.")
            return
        rgb = np.zeros((*values.shape, 3), dtype="uint8")
        rgb[np.isin(values, [4, 5, 6])] = [35, 165, 80]     # Retained classes 4,5,6 (Vegetation/Soil/Water) -> Green
        rgb[values == 3] = [145, 60, 180]                    # Shadow -> Purple
        rgb[np.isin(values, [8, 9, 10])] = [235, 80, 45]     # Clouds & Cirrus -> Red
        rgb[np.isin(values, [1, 2, 7, 11])] = [235, 190, 35] # Other excluded -> Yellow
        rgb[invalid] = [35, 35, 35]                          # NoData -> Dark Gray
        st.image(rgb, caption=f"SCL mask - {scene}; green=retained classes 4/5/6, purple=shadow, red=cloud/cirrus, yellow=other excluded, dark=nodata; native grid {src.crs} {src.res} m", width='stretch')

def scl_quality(scene_rows: list[dict]) -> dict | None:
    """Calculate SCL quality statistics for a scene."""
    row = next((x for x in scene_rows if Path(x.get("path", " ")).stem.upper() == "SCL"), None)
    if not row:
        return None
    path = (ROOT / row["path"]).resolve()
    if not path.is_file():
        return None
    with rasterio.open(path) as src:
        arr = src.read(1, masked=True)
        data = np.asarray(arr.data)
        mask = np.ma.getmaskarray(arr)
        counts = {int(v): int(np.count_nonzero((data == v) & ~mask)) for v in np.unique(data)}
        total = int(data.size)
        nodata = int(np.count_nonzero(mask | (data == 0)))
        clear = int(sum(counts.get(v, 0) for v in (4, 5, 6)))
        cloud = int(sum(counts.get(v, 0) for v in (8, 9, 10)))
        shadow = counts.get(3, 0)
        return {
            "SCL_grid_crs": str(src.crs),
            "SCL_resolution": list(src.res),
            "SCL_dimensions": [src.height, src.width],
            "SCL_nodata_pixels": nodata,
            "SCL_valid_pixels": total - nodata,
            "clear_keep_class_pixels_4_5_6": clear,
            "cloud_pixels_classes_8_9_10": cloud,
            "shadow_pixels_class_3": shadow,
            "cirrus_pixels_class_10": counts.get(10, 0),
            "snow_pixels_class_11": counts.get(11, 0),
            "cloud_percent_of_window": 100 * cloud / total if total else None,
            "shadow_percent_of_window": 100 * shadow / total if total else None,
            "class_counts_json": json.dumps({str(k): v for k, v in counts.items()}, sort_keys=True),
            "mask_policy": "retain SCL 4,5,6 only; native SCL grid statistics"
        }

# Streamlit App Configuration
st.set_page_config(
    page_title="AP Cotton Field Detection — Prototype V1.0",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded"
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Load Databases and Metadata
district_meta = json.loads(DISTRICT_META.read_text(encoding="utf-8")) if DISTRICT_META.exists() else {"district_count": 0, "source": "Unavailable"}
summary = json.loads(SUMMARY.read_text(encoding="utf-8")) if SUMMARY.exists() else {}

if not V1_DB.exists() or not V2_DB.exists():
    st.error("A required review or ground truth database is missing. Check the project data paths before the demonstration.")
    st.stop()

with sqlite3.connect(f"file:{V1_DB.as_posix()}?mode=ro", uri=True) as con:
    candidates = pd.read_sql_query("SELECT * FROM candidates", con)
    reviews = pd.read_sql_query("SELECT * FROM review_history", con)

with sqlite3.connect(f"file:{V2_DB.as_posix()}?mode=ro", uri=True) as con:
    refs = pd.read_sql_query("SELECT * FROM reference_records", con)
    matches = pd.read_sql_query("SELECT * FROM matches", con)

points = pd.read_csv(CANDIDATE_POINTS) if CANDIDATE_POINTS.exists() else pd.DataFrame()
point_audit = json.loads(POINT_AUDIT.read_text(encoding="utf-8")) if POINT_AUDIT.exists() else {}
map_points = points[points["study_area_status"] == "inside_state"].copy() if "study_area_status" in points.columns else pd.DataFrame()

# Sidebar: System Status & Demonstration Checklist
with st.sidebar:
    st.markdown("### 🌱 AP Cotton AI System")
    st.markdown("**Version:** Prototype V1.0 (Demonstration)")
    st.markdown("---")
    
    st.markdown("#### 📋 College Demo Checklist")
    st.info(
        "1. **Overview & Scope**\n"
        "2. **Sentinel-2 & 7 Indices**\n"
        "3. **AP Candidate Map (128 Pts)**\n"
        "4. **Pilot 26 Regions & RF Model**\n"
        "5. **Data Quality & Exports**"
    )
    
    st.markdown("#### 🔬 Core Integrity Status")
    st.markdown(
        f"- **Statewide Points:** `{len(map_points)}` in AP (`{point_audit.get('excluded_outside_state_count', 258)}` out)\n"
        f"- **Pilot Candidates:** `26` spectral regions\n"
        f"- **RF Cotton Pixels:** `0` (Threshold 0.5)\n"
        f"- **AP References:** `0` (Blocked)\n"
        f"- **Districts:** `14` (2021 geoBoundaries)"
    )
    
    st.markdown("---")
    st.caption("Precomputed Demonstration Prototype — strictly preserves baseline data integrity, hashes and scientific limits.")

# Main Application Header
st.title("🌾 Andhra Pradesh Cotton Field Detection System — V1.0")
st.markdown(
    "**An AI-assisted geospatial intelligence prototype integrating Sentinel-2 multispectral imagery, "
    "vegetation indices, connected-component candidate extraction, and GIS spatial mapping for Andhra Pradesh, India.**"
)

# Scientific Status Banner
st.warning(
    "⚠️ **Scientific Status & Integrity Notice:**\n"
    "- **Statewide Candidates:** 128 preliminary candidate locations within the AP boundary (258 out-of-boundary points excluded). These are unverified raster centroids, not confirmed cotton parcels.\n"
    "- **Pilot Regions:** 26 connected components derived via relative within-pilot spectral screening (80th percentile), not verified agricultural acreage.\n"
    "- **Machine Learning Baseline:** 300-tree Random Forest trained on Central Asian data; produced **zero cotton-class pixels** across 4,096 valid pilot pixels at the 0.5 threshold. Uncalibrated for Andhra Pradesh.\n"
    "- **Ground Truth:** 0 authorized verified AP reference records exist; independent AP accuracy and acreage estimation are intentionally blocked."
)

# Metric Summary Bar
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Pilot Windows", summary.get("scene_count", 0), help="Sentinel-2 L2A 64x64 pilot imagery windows")
c2.metric("Temporal Stacks", summary.get("same_footprint_footprint_count", 0), help="Fixed-footprint multi-date temporal observation stacks")
c3.metric("Candidate Objects", len(candidates), help="Total candidate records in Review V1 database (128 in AP, 258 outside)")
c4.metric("V2 References", len(refs), help="Verified AP field references (currently 0; blocks supervised AP training)")
c5.metric("District Polygons", district_meta.get("district_count", 0), help="Available 2021 geoBoundaries district features")

st.caption("Prototype imagery and RF rasters are precomputed local products; the dashboard does not start live scene acquisition.")

# 11 Main Demonstration Tabs
tabs = st.tabs([
    "Pilot imagery",
    "Indices & temporal",
    "RF inference",
    "Candidates / review",
    "Ground truth V2",
    "District GIS",
    "Exports",
    "AP research readiness",
    "Prototype overview",
    "Candidate map",
    "Candidate data"
])

# TAB 1: PILOT IMAGERY
with tabs[0]:
    st.subheader("🛰️ Existing Sentinel-2 Pilot Coverage")
    st.write({
        "scenes": summary.get("scenes", []),
        "mask_rule": summary.get("mask_rule", "SCL retain classes 4, 5, 6"),
        "source": summary.get("source", "existing_pilot_outputs_only")
    })
    
    if COVERAGE.exists():
        st.image(str(COVERAGE), caption="Pilot Geographic Coverage & Spatial Context", width='stretch')
    
    scene_entries = list(summary.get("band_audit", {}).items())
    if scene_entries:
        scene_id = st.selectbox("Select existing pilot scene", [name for name, _ in scene_entries], key="pilot_scene_selector")
        scene_rows = dict(scene_entries)[scene_id]
        date_match = re.search(r"_(\d{8})T", scene_id)
        acquisition_date = f"{date_match.group(1)[:4]}-{date_match.group(1)[4:6]}-{date_match.group(1)[6:8]}" if date_match else "date unavailable"
        
        st.info(f"**Scene:** `{scene_id}` | **Acquisition Date:** `{acquisition_date}` | **Source:** Local Sentinel-2 L2A Window")
        
        col_comp, col_scl = st.columns([1, 1])
        with col_comp:
            st.markdown("##### Satellite Multispectral Composite")
            composite = st.radio(
                "Select Composite Mode",
                ["True colour (B4/B3/B2)", "False colour vegetation (B8/B4/B3)"],
                horizontal=True,
                key="satellite_composite"
            )
            display_satellite_composite(scene_id, scene_rows, composite)
        
        with col_scl:
            st.markdown("##### SCL Quality & Cloud Mask")
            st.caption("Green=Vegetation/Soil/Water (4,5,6), Purple=Shadow (3), Red=Cloud/Cirrus (8,9,10), Dark=NoData")
            display_scl_mask(scene_rows, scene_id)
    
    st.markdown("##### Scene Band Audit")
    st.dataframe(
        pd.DataFrame([
            {
                "scene": k,
                "band_files": len(v),
                "crs": v[0]["crs"] if v else None,
                "grid": f'{v[0]["cols"]}×{v[0]["rows"]}' if v else None
            } for k, v in summary.get("band_audit", {}).items()
        ]),
        width='stretch'
    )
    
    scl_rows = [{"scene": scene, **stats} for scene, rows in summary.get("band_audit", {}).items() if (stats := scl_quality(rows)) is not None]
    if scl_rows:
        st.markdown("##### Pilot SCL Cloud, Shadow and NoData Audit")
        st.dataframe(pd.DataFrame(scl_rows), width='stretch')
        st.caption("SCL statistics are on each stored SCL grid. The existing pilot processing pipeline applies the configured 4/5/6 keep mask while aligning data; grid differences are not hidden.")

# TAB 2: INDICES & TEMPORAL
with tabs[1]:
    st.subheader("📈 Spectral Indices & Temporal Feature Analysis")
    st.markdown(
        "Multispectral vegetation indices leverage Sentinel-2 reflectance bands to quantify canopy vitality, "
        "chlorophyll absorption, soil moisture, and background contrast."
    )
    
    names = sorted(p.stem for p in (PILOT / "indices").glob("*.tif"))
    if names:
        col_idx_disp, col_idx_info = st.columns([1.2, 0.8])
        with col_idx_disp:
            choice = st.selectbox("Select Spectral Index Raster", names, index=names.index("ndvi") if "ndvi" in names else 0)
            display_raster(PILOT / "indices" / f"{choice}.tif", f"Spectral Index: {choice.upper()}")
        
        with col_idx_info:
            with rasterio.open(PILOT / "indices" / f"{choice}.tif") as src:
                values = src.read(1, masked=True).compressed().astype("float64")
                st.markdown(f"#### Index Metrics: `{choice.upper()}`")
                st.json({
                    "index": choice,
                    "units": "dimensionless",
                    "crs": str(src.crs),
                    "resolution": list(src.res),
                    "valid_pixels": int(values.size),
                    "minimum": round(float(values.min()), 4) if values.size else None,
                    "maximum": round(float(values.max()), 4) if values.size else None,
                    "mean": round(float(values.mean()), 4) if values.size else None
                })
        
        comparisons = []
        for name in names:
            with rasterio.open(PILOT / "indices" / f"{name}.tif") as src:
                vals = src.read(1, masked=True).compressed().astype("float64")
                comparisons.append({
                    "index": name.upper(),
                    "valid_pixels": int(vals.size),
                    "minimum": round(float(vals.min()), 4) if vals.size else np.nan,
                    "maximum": round(float(vals.max()), 4) if vals.size else np.nan,
                    "mean": round(float(vals.mean()), 4) if vals.size else np.nan
                })
        
        st.markdown("#### Seven-Index Comparative Summary")
        comp_df = pd.DataFrame(comparisons)
        st.dataframe(comp_df, width='stretch', hide_index=True)
        
        # Streamlit bar chart with explicit columns to avoid inplace deprecation
        chart_df = comp_df[["index", "mean"]].copy()
        st.bar_chart(chart_df, x="index", y="mean")
    else:
        st.info("No pilot index rasters are available.")
    
    st.markdown("---")
    st.subheader("Temporal Trajectory Features")
    temporal = sorted(p.stem for p in (PILOT / "temporal").glob("*.tif") if p.stem.endswith(("mean", "n_valid", "trend")))
    st.caption("Existing same-footprint temporal features are preserved under `same_footprint_v4_20261104`.")
    if temporal:
        tchoice = st.selectbox("Select Temporal Feature Raster", temporal)
        display_raster(PILOT / "temporal" / f"{tchoice}.tif", tchoice)
    else:
        st.info("No pilot temporal rasters are available.")

# TAB 3: RF INFERENCE
with tabs[2]:
    st.subheader("🤖 Machine Learning Inference Baseline")
    st.markdown(
        "Precomputed local **Random Forest** classification and probability outputs from the existing pilot run. "
        "No model retraining or weight modification is performed."
    )
    
    st.info(
        "**Scientific Integrity Notice:** The preserved 300-tree Random Forest was trained on Central Asian cotton data "
        "using bands `[B2, B3, B4, B8]`. Because no verified Andhra Pradesh training references were available during model creation, "
        "its predictions are an out-of-domain baseline and do not establish validated accuracy for Andhra Pradesh."
    )
    
    if st.button("Load model metadata", key="load_model_metadata"):
        try:
            import joblib
            model = joblib.load(RF_MODEL)
            st.success(f"Loaded local model: {type(model).__name__}; features={list(getattr(model, 'feature_names_in_', []))}; classes={list(getattr(model, 'classes_', []))}.")
        except Exception as exc:
            st.error(f"Model load failed: {type(exc).__name__}: {exc}")
    
    rf_class_path = PILOT / "model" / "central_asian_model_classification.tif"
    if rf_class_path.exists():
        rf_status = rf_class_summary(rf_class_path)
        st.markdown("##### Pixel-Level RF Class Summary (Pilot Window)")
        st.json(rf_status)
        if rf_status["cotton_class_pixels"] == 0:
            st.warning(
                "🔎 **Pilot RF Inference Result:** Across all 4,096 valid pilot pixels, the model produced "
                "**zero cotton-class pixels** at the standard 0.5 probability threshold (all 4,096 pixels were classified as background/non-cotton). "
                "Max probability observed was ~0.299. Therefore, no RF-derived cotton field regions exist to display."
            )
    
    st.markdown("##### Preserved Inference Rasters")
    for p in sorted((PILOT / "model").glob("*.tif")):
        display_raster(p, p.stem)

# TAB 4: CANDIDATES / REVIEW
with tabs[3]:
    st.subheader("📝 Candidate Review V1 Workflow")
    st.markdown("Review and validation management interface linked to the Candidate Review V1 SQLite database.")
    
    cats = sorted(candidates["ranking_category"].dropna().unique())
    selected = st.multiselect("Filter by Ranking Priority", cats, default=cats)
    view = candidates[candidates.ranking_category.isin(selected)]
    st.dataframe(view, width='stretch')
    
    if len(view):
        cid = st.selectbox("Inspect Candidate Details", view.candidate_id.tolist())
        st.json(view[view.candidate_id == cid].iloc[0].to_dict())
        with st.expander("Update / Persist V1 Review Record"):
            status = st.selectbox("Review status", ["Pending review", "Cotton – field verified", "Non-cotton – field verified", "Uncertain", "Rejected candidate", "Needs further investigation"])
            source = st.text_input("Verification source")
            date = st.text_input("Verification date")
            reviewer = st.text_input("Reviewer ID")
            notes = st.text_area("Evidence / notes")
            if st.button("Save review", disabled=update_review is None):
                before = hashlib.sha256(V1_DB.read_bytes()).hexdigest()
                update_review(cid, status, source, date, reviewer, notes)
                after = hashlib.sha256(V1_DB.read_bytes()).hexdigest()
                st.success("Saved to the existing Candidate Review V1 database." if before != after else "Review saved; database hash unchanged.")
                st.rerun()
    
    st.caption(f"Existing review-history records in database: {len(reviews)}")
    for p in sorted((V1_OUT / "maps").glob("*.png")):
        st.image(str(p), caption=p.stem, width='stretch')

# TAB 5: GROUND TRUTH V2
with tabs[4]:
    st.subheader("🎯 Ground Truth V2 Status")
    st.metric("Verified AP Reference Records", len(refs))
    st.metric("Candidate-Reference Matches", len(matches))
    st.error("Evaluation is blocked: no authorized AP reference records are imported.")
    st.markdown(
        "Supervised training and independent accuracy validation for Andhra Pradesh remain strictly blocked "
        "until ground-truth field boundaries from authorized agricultural surveys or official datasets are imported."
    )
    st.dataframe(refs, width='stretch')

# TAB 6: DISTRICT GIS
with tabs[5]:
    st.subheader("🗺️ Andhra Pradesh District Boundaries")
    st.write({
        "source": district_meta.get("source"),
        "license": district_meta.get("license"),
        "crs": district_meta.get("crs"),
        "district_count": district_meta.get("district_count"),
        "boundary_year": district_meta.get("boundary_year_represented")
    })
    st.warning("The selected artifact contains 14 AP districts (2021 geoBoundaries). No authoritative 26-district geometry was available locally.")
    if DISTRICT_GEOJSON.exists():
        st.download_button("Download preserved 14-district GeoJSON", DISTRICT_GEOJSON.read_bytes(), file_name=DISTRICT_GEOJSON.name, mime="application/geo+json")

# TAB 7: EXPORTS
with tabs[6]:
    st.subheader("📦 Export Center")
    st.markdown("Download verified datasets, candidate inventories, review exports, and GIS files.")
    
    if CANDIDATE_POINTS.exists():
        st.download_button(
            "Download candidate point inventory CSV (outside-boundary rows flagged)",
            CANDIDATE_POINTS.read_bytes(),
            file_name="PROTOTYPE_V1_CANDIDATES.csv",
            mime="text/csv"
        )
    
    for p in [
        V1_OUT / "exports" / "ranked_candidate_review.csv",
        V1_OUT / "exports" / "candidate_field_metrics.csv",
        EXP / "ground_truth_v2_20261104" / "outputs" / "exports" / "candidate_inventory_v2.csv",
        V1_OUT / "exports" / "candidate_review.gpkg"
    ]:
        if p.exists():
            st.download_button(f"Download {p.name}", p.read_bytes(), file_name=p.name, key=str(p), mime="application/octet-stream")
    
    st.caption("The existing candidate-review GeoPackage contains candidate-region geometries; these do not represent verified parcel boundaries.")

# TAB 8: AP RESEARCH READINESS
with tabs[7]:
    st.subheader("🔬 AP-Specific Research Readiness")
    if PHASE3_READINESS.exists():
        readiness = json.loads(PHASE3_READINESS.read_text(encoding="utf-8"))
        st.json({
            "status": readiness["status"],
            "candidate_count": readiness["candidate_count"],
            "Ground Truth V2 references": readiness["ground_truth_v2_reference_count"],
            "submitted acquisition requests": readiness["requests_submitted"],
            "spectral indices": readiness["pilot"]["index_count"],
            "existing district polygons": readiness["district_geometry"]["existing_2021_features"]
        })
        st.error("AP supervised training and independent validation are blocked until authorized, verified cotton and non cotton field references are available.")
        st.caption("The Phase 3 package provides reference validation, feature extraction, spatial splitting, experiment, evaluation and area estimate entry points. The Central Asian model remains inference only.")
    else:
        st.info("Run phase3_research/readiness_audit.py to produce the readiness status.")
    
    if PHASE4_AUDIT.exists():
        p4 = json.loads(PHASE4_AUDIT.read_text(encoding="utf-8"))
        st.subheader("Phase 4 Data Expansion & Metered Transport")
        st.write({
            "existing manifest files": len(p4.get("existing_manifests", [])),
            "fixed-footprint temporal stacks": len(p4.get("same_footprint_processing", [])),
            "district geometry features": p4.get("district_geometry", {}).get("selected_count"),
            "26-district geometry status": p4.get("district_geometry", {}).get("geometry_status"),
            "ground-truth references": p4.get("ground_truth", {}).get("v2_records")
        })
        st.caption("No new downloads or external contacts are initiated by this dashboard. The byte ledger is strictly at zero accepted bytes.")

# TAB 9: PROTOTYPE OVERVIEW
with tabs[8]:
    st.subheader("📑 Prototype V1 Status and Scope")
    st.write({
        "imagery": "existing local pilot windows and precomputed rasters",
        "RF inference": "precomputed Central Asian model outputs",
        "candidate_registry_total": len(candidates),
        "candidate_points_inside_AP_boundary": point_audit.get("displayable_in_state_candidate_count", 0),
        "candidate_points_excluded_outside_AP_boundary": point_audit.get("excluded_outside_state_count", 0),
        "verified_AP_references": len(refs),
        "district_geometry_count": district_meta.get("district_count", 0)
    })
    st.info("Candidate points are candidate-region centroids from existing stored geometries. They are unverified and are not exact field boundaries. Relative candidate scores are not calibrated probabilities.")
    st.write("No live imagery acquisition, AP model training, independent accuracy calculation, or acreage estimation is performed by this prototype.")

# TAB 10: CANDIDATE MAP
with tabs[9]:
    st.subheader("🗺️ Geographic Candidate Map")
    st.caption(
        "Only points and candidate-region centroids inside the available 2021 Andhra Pradesh state boundary are mapped. "
        "Raster components are unverified relative spectral candidate regions, not RF cotton pixels, verified fields, or parcel boundaries."
    )
    st.metric("Validated in-state candidate points", len(map_points))
    
    if points.empty:
        st.error("Validated candidate point CSV is missing. Generate it with prototype_v1/build_candidates.py.")
    else:
        frame = map_points.copy()
        frame["candidate_score"] = pd.to_numeric(frame["candidate_score"], errors="coerce")
        
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            district_values = sorted(x for x in frame["district"].dropna().unique() if str(x).strip())
            selected_districts = st.multiselect("District filter", district_values, default=district_values, key="map_districts")
            if selected_districts:
                frame = frame[frame["district"].isin(selected_districts)]
        
        with col_f2:
            statuses = sorted(frame["review_status"].fillna("Unknown").unique())
            selected_statuses = st.multiselect("Review status", statuses, default=statuses, key="map_review_status")
            frame = frame[frame["review_status"].fillna("Unknown").isin(selected_statuses)]
        
        frame["marker_color"] = [[225, 158, 20, 220] if str(x).lower().startswith("pending") else [65, 130, 190, 220] for x in frame["review_status"]]
        
        show_regions = st.checkbox("Show connected pilot spectral candidate regions", value=True, key="show_pilot_candidate_regions")
        
        col_reg1, col_reg2 = st.columns(2)
        with col_reg1:
            min_region_area = st.select_slider(
                "Minimum candidate-region area (ha)",
                options=[0.04, 0.08, 0.2, 0.4, 1.0, 2.0, 5.0, 10.0, 20.0],
                value=0.04,
                help="The source grid is 20 m, about 0.04 ha per pixel. 0.04 ha keeps every connected component; higher values filter smaller components from the display only."
            )
        with col_reg2:
            connectivity = st.selectbox(
                "Pixel connectivity",
                [8, 4],
                index=0,
                format_func=lambda x: f"{x}-connected",
                help="8-connected groups include diagonal neighbors; 4-connected groups share an edge.",
                key="pilot_connectivity"
            )
        
        spectral_class_path = PILOT / "candidate" / "spectral_candidate_class.tif"
        spectral_score_path = PILOT / "candidate" / "spectral_temporal_score.tif"
        region_collection = {"type": "FeatureCollection", "features": [], "metadata": {}}
        
        if show_regions and spectral_class_path.exists() and spectral_score_path.exists():
            try:
                region_collection = build_candidate_regions(spectral_class_path, spectral_score_path, min_area_ha=min_region_area, connectivity=connectivity)
                for feature in region_collection["features"]:
                    props = feature["properties"]
                    if not builder_in_state(float(props["centroid_longitude"]), float(props["centroid_latitude"])):
                        feature["properties"]["study_area_status"] = "outside_state"
                    else:
                        feature["properties"]["study_area_status"] = "inside_state"
                region_collection["features"] = [f for f in region_collection["features"] if f["properties"]["study_area_status"] == "inside_state"]
                st.write({"spectral candidate-region raster": region_collection["metadata"], "regions_inside_AP_boundary": len(region_collection["features"])})
                st.caption("These components come from the existing within-pilot relative score cutoff (top 20%); they are candidate visualization only, not RF predictions or calibrated cotton probabilities.")
            except (OSError, RegionDataError, ValueError) as exc:
                st.error(f"Pilot candidate regions are unavailable: {type(exc).__name__}: {exc}")
        elif show_regions:
            st.info("The precomputed pilot spectral candidate raster or score raster is not available locally.")
        
        if show_regions and spectral_class_path.exists() and spectral_score_path.exists() and not region_collection["features"]:
            st.info("No pilot candidate-region components remain under the selected area and connectivity settings.")
        
        if frame.empty and not region_collection["features"]:
            st.info("No candidates match the selected filters.")
        else:
            state_data = json.loads(STATE_GEOJSON.read_text(encoding="utf-8")) if STATE_GEOJSON.exists() else None
            district_data = json.loads(DISTRICT_GEOJSON.read_text(encoding="utf-8")) if DISTRICT_GEOJSON.exists() else None
            
            layers = []
            if state_data:
                layers.append(pdk.Layer("GeoJsonLayer", state_data, id="ap_state_outline", stroked=True, filled=False, get_line_color=[30, 70, 100, 220], line_width_min_pixels=2, pickable=False))
            if district_data:
                layers.append(pdk.Layer("GeoJsonLayer", district_data, id="ap_district_outlines", stroked=True, filled=False, get_line_color=[110, 110, 110, 170], line_width_min_pixels=1, pickable=False))
            if region_collection["features"]:
                layers.append(pdk.Layer("GeoJsonLayer", data=region_collection, id="pilot_candidate_regions", stroked=True, filled=True, get_fill_color=[30, 170, 90, 115], get_line_color=[5, 95, 45, 240], line_width_min_pixels=2, pickable=True, auto_highlight=True))
            if not frame.empty:
                layers.append(pdk.Layer("ScatterplotLayer", data=frame.to_dict(orient="records"), id="candidate_points", get_position="[longitude, latitude]", get_fill_color="marker_color", get_radius=250, radius_min_pixels=5, radius_max_pixels=12, pickable=True, auto_highlight=True))
            
            map_mode = st.radio("Map extent", ["Pilot region detail", "Statewide candidate context"], horizontal=True, index=0 if region_collection["features"] else 1, key="candidate_map_extent")
            if map_mode == "Pilot region detail" and region_collection["features"]:
                center_lat = float(np.mean([f["properties"]["centroid_latitude"] for f in region_collection["features"]]))
                center_lon = float(np.mean([f["properties"]["centroid_longitude"] for f in region_collection["features"]]))
                zoom = 11.5
            else:
                center_lat = float(frame.latitude.mean()) if not frame.empty else 15.0
                center_lon = float(frame.longitude.mean()) if not frame.empty else 79.5
                zoom = 6.2
            
            deck = pdk.Deck(
                layers=layers,
                initial_view_state=pdk.ViewState(latitude=center_lat, longitude=center_lon, zoom=zoom, pitch=0),
                map_style=None,
                tooltip={"text": "{candidate_id}\nPixels: {pixel_count}\nApprox area: {approx_area_ha} ha\nMean relative score: {mean_relative_score}\nType: {candidate_type}"}
            )
            event = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object", key="prototype_candidate_map", height=580)
            st.markdown("Legend: 🟠 pending review · 🔵 other review status · 🟩 pilot spectral candidate regions. Drag to pan; use scroll wheel or touch controls to zoom.")
            
            options = frame["candidate_id"].tolist()
            selected_id = selected_candidate_id(event, options)
            if options:
                default = options.index(selected_id) if selected_id in options else 0
                if selected_id in options:
                    st.session_state["map_candidate_detail"] = selected_id
                chosen = st.selectbox("Stored candidate point details (also updates when a point is clicked)", options, index=default, key="map_candidate_detail")
                row = frame[frame.candidate_id == chosen].iloc[0]
                st.json({k: (None if pd.isna(v) else v) for k, v in row.drop(labels=["marker_color"], errors="ignore").to_dict().items()})
            
            region_ids = [f["properties"]["candidate_id"] for f in region_collection["features"]]
            picked_region = selected_feature_id(event, "pilot_candidate_regions", "candidate_id", region_ids)
            if region_ids:
                default_region = region_ids.index(picked_region) if picked_region in region_ids else 0
                chosen_region = st.selectbox("Pilot raster candidate-region details (also updates when a region is clicked)", region_ids, index=default_region, key="pilot_region_detail")
                st.json(next(f["properties"] for f in region_collection["features"] if f["properties"]["candidate_id"] == chosen_region))
                region_rows = [feature["properties"] for feature in region_collection["features"]]
                st.download_button("Download displayed raster candidate regions (GeoJSON)", json.dumps(region_collection).encode("utf-8"), file_name="pilot_spectral_candidate_regions.geojson", mime="application/geo+json", key="pilot_region_geojson")
                st.download_button("Download displayed raster candidate-region attributes (CSV)", pd.DataFrame(region_rows).to_csv(index=False).encode("utf-8-sig"), file_name="pilot_spectral_candidate_region_attributes.csv", mime="text/csv", key="pilot_region_csv")

# TAB 11: CANDIDATE DATA
with tabs[10]:
    st.subheader("📊 Candidate Data Explorer")
    st.markdown("Searchable registry of statewide candidate point locations.")
    
    if points.empty:
        st.info("Validated candidate point CSV is not available.")
    else:
        include_outside = st.checkbox("Include candidates outside the 2021 AP boundary (excluded from map)", value=False, key="include_outside_candidates")
        source_points = points if include_outside else map_points
        districts = sorted(x for x in source_points["district"].dropna().unique() if str(x).strip())
        district = st.selectbox("District Filter", ["All available"] + districts, key="data_district")
        table = source_points if district == "All available" else source_points[source_points.district == district]
        
        query = st.text_input("Search Candidate ID", key="candidate_search").strip().lower()
        if query:
            table = table[table.candidate_id.str.lower().str.contains(query, regex=False)]
        
        st.dataframe(table, width='stretch', hide_index=True)
        st.download_button("Download filtered candidate CSV", table.to_csv(index=False).encode("utf-8-sig"), file_name="PROTOTYPE_V1_CANDIDATES_FILTERED.csv", mime="text/csv", key="filtered_candidate_csv")
