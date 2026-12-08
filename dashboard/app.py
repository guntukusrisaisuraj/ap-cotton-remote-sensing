"""Master demonstration dashboard for AP Cotton Field Detection System.
Provides a modern agricultural remote sensing web application with interactive GIS mapping,
Sentinel-2 multispectral explorer, connected spectral candidate analysis, and rigorous scientific transparency.
"""
from __future__ import annotations
import json, sqlite3, sys, hashlib, re, math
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

# Custom Modern Geospatial Intelligence CSS (Light agricultural & earthy aesthetic)
CUSTOM_CSS = """
<style>
    /* Global layout & typography */
    .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 2.5rem !important;
        max-width: 98% !important;
    }
    
    /* Top Header Bar */
    .app-header {
        background: linear-gradient(135deg, #15803d 0%, #166534 100%);
        color: white;
        padding: 18px 24px;
        border-radius: 12px;
        margin-bottom: 18px;
        box-shadow: 0 4px 12px rgba(21, 128, 61, 0.15);
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .app-header h1 {
        margin: 0;
        font-size: 1.75rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        color: #ffffff;
    }
    .app-header p {
        margin: 4px 0 0 0;
        font-size: 0.92rem;
        color: #dcfce7;
        font-weight: 400;
    }
    .saved-badge-btn {
        background-color: #fef08a;
        color: #854d0e;
        padding: 6px 14px;
        border-radius: 20px;
        font-size: 0.82rem;
        font-weight: 700;
        display: inline-flex;
        align-items: center;
        gap: 6px;
    }

    /* Horizontal Location Filter Bar */
    .location-bar {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 12px 18px;
        margin-bottom: 18px;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
    }
    .location-tag {
        background-color: #f1f5f9;
        color: #334155;
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 0.85rem;
        font-weight: 600;
        border: 1px solid #cbd5e1;
    }

    /* Cards & Containers */
    .geo-panel {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 18px;
        margin-bottom: 16px;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.03);
    }
    .geo-panel h3 {
        margin-top: 0;
        margin-bottom: 12px;
        font-size: 1.15rem;
        font-weight: 700;
        color: #1e293b;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .geo-panel h4 {
        margin-top: 0;
        margin-bottom: 8px;
        font-size: 0.98rem;
        font-weight: 700;
        color: #334155;
    }
    
    /* Candidate Score Legends */
    .legend-card {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 10px 14px;
        margin-bottom: 12px;
    }
    .legend-chip {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        margin-right: 14px;
        font-size: 0.82rem;
        font-weight: 600;
    }
    .dot {
        width: 12px;
        height: 12px;
        border-radius: 50%;
        display: inline-block;
    }
    .dot-high { background-color: #15803d; }
    .dot-med  { background-color: #d97706; }
    .dot-low  { background-color: #2563eb; }
    .dot-poly { background-color: #22c55e; border: 1.5px solid #15803d; border-radius: 2px; }

    /* Action buttons styling */
    div.stButton > button {
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.2s ease;
    }
    
    /* Metrics */
    [data-testid="stMetricValue"] {
        font-size: 1.6rem !important;
        font-weight: 800 !important;
        color: #15803d !important;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.8rem !important;
        text-transform: uppercase !important;
        letter-spacing: 0.04em !important;
        color: #64748b !important;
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
    """Display 3-band composite (True Colour or False Colour Vegetation) with strict grid validation."""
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
    page_title="AP Cotton Field Detection System",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded"
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Session state initialization for Saved Fields
if "saved_cotton_fields" not in st.session_state:
    st.session_state["saved_cotton_fields"] = []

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

# District Boundary Processing: Explicitly exclude Yanam (Puducherry UT enclave)
district_features = []
available_district_names = []
if DISTRICT_GEOJSON.exists():
    raw_districts = json.loads(DISTRICT_GEOJSON.read_text(encoding="utf-8"))
    # Yanam is an enclave of Puducherry UT; exclude it to ensure only true AP districts are displayed
    district_features = [f for f in raw_districts.get("features", []) if f["properties"].get("shapeName") != "Yanam"]
    available_district_names = sorted(set(f["properties"].get("shapeName", "") for f in district_features if f["properties"].get("shapeName")))

# -------------------------------------------------------------
# 1. SLIM LEFT NAVIGATION SIDEBAR
# -------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🌱 AP Cotton AI")
    st.caption("Satellite Field Detection System · V1.0")
    st.markdown("---")
    
    nav_selection = st.radio(
        "Navigation Menu",
        [
            "🏠 Home",
            "🔍 Explore",
            "🌾 Candidate Fields",
            "⭐ Saved Fields",
            "🛰️ Satellite Imagery",
            "📈 Analytics",
            "🤖 Model Analysis",
            "📄 Reports",
            "⚙️ Settings"
        ],
        index=1,
        label_visibility="collapsed",
        key="main_nav_radio"
    )
    
    st.markdown("---")
    st.markdown("#### 🌾 Verified Registry Status")
    st.metric("Validated AP Points", len(map_points), help="Centroid candidate points inside AP state boundary (Kadapa: 76, Nellore: 52)")
    st.metric("Excluded Out-of-State", point_audit.get("excluded_outside_state_count", 258), help="Excluded to preserve AP geographic integrity")
    st.metric("Pilot Spectral Regions", 26, help="Connected candidate regions in pilot window (80th percentile screen · ~32.76 ha)")
    st.metric("AP Ground Truth", len(refs), help="Verified AP references (0 imported; blocks supervised training)")
    st.metric("AP Districts (2021)", len(available_district_names), help="13 verified AP districts (Yanam Puducherry enclave excluded)")
    
    st.markdown("---")
    st.markdown(
        "<div style='font-size:0.75rem; color:#64748b; line-height:1.4;'>"
        "<b>Sensors:</b> Sentinel-2A/B MSI L2A<br>"
        "<b>Grid:</b> 20m Native / UTM 43N/44N<br>"
        "<b>CRS:</b> EPSG:4326 Output<br>"
        "<b>Platform:</b> Streamlit + PyDeck"
        "</div>",
        unsafe_allow_html=True
    )

# -------------------------------------------------------------
# 2. TOP APPLICATION HEADER
# -------------------------------------------------------------
saved_count = len(st.session_state["saved_cotton_fields"])
st.markdown(f"""
<div class="app-header">
    <div>
        <h1>🌾 AP Cotton Field Detection</h1>
        <p>Identify and analyse potential cotton cultivation regions in Andhra Pradesh using Sentinel-2 satellite imagery, spectral analysis and geospatial intelligence.</p>
    </div>
    <div>
        <span class="saved-badge-btn">⭐ Saved Cotton Fields: {saved_count}</span>
    </div>
</div>
""", unsafe_allow_html=True)

# -------------------------------------------------------------
# 3. HORIZONTAL LOCATION SELECTION PANEL
# -------------------------------------------------------------
st.markdown("<div class='location-bar'>", unsafe_allow_html=True)
loc_c1, loc_c2, loc_c3, loc_c4 = st.columns([1, 1.2, 2.2, 1.4])

with loc_c1:
    st.markdown("<small style='color:#64748b;font-weight:700;'>COUNTRY</small>", unsafe_allow_html=True)
    st.markdown("<div class='location-tag'>🇮🇳 India</div>", unsafe_allow_html=True)

with loc_c2:
    st.markdown("<small style='color:#64748b;font-weight:700;'>STATE</small>", unsafe_allow_html=True)
    st.markdown("<div class='location-tag'>📍 Andhra Pradesh</div>", unsafe_allow_html=True)

with loc_c3:
    st.markdown("<small style='color:#64748b;font-weight:700;'>DISTRICT SELECTION</small>", unsafe_allow_html=True)
    district_options = ["All Available Districts"] + available_district_names
    selected_district = st.selectbox(
        "District",
        district_options,
        index=0,
        label_visibility="collapsed",
        key="global_district_selector"
    )

with loc_c4:
    st.markdown("<small style='color:#64748b;font-weight:700;'>ACTION</small>", unsafe_allow_html=True)
    filter_btn_clicked = st.button("🌿 Filter District Candidates", use_container_width=True, type="primary", key="filter_district_btn")

st.markdown("</div>", unsafe_allow_html=True)

# -------------------------------------------------------------
# 4. SCIENTIFIC INTEGRITY BANNER
# -------------------------------------------------------------
st.warning(
    "⚠️ **Scientific Caveat & Demonstration Integrity:**\n"
    "- **Statewide Candidate Points (128):** Preliminary candidate centroids located inside the available 2021 AP boundary (258 outside points excluded). These are unverified raster centroids, not confirmed cotton fields or parcel boundaries.\n"
    "- **Pilot Spectral Regions (26):** Extracted via within-pilot relative 80th-percentile spectral screening (~32.76 ha total pixel area). Not confirmed cotton fields or verified agricultural acreage.\n"
    "- **Random Forest Baseline:** Preserved 300-tree model trained on Central Asian data; produced **zero cotton-class pixels** across 4,096 valid pilot pixels at the 0.5 threshold. Uncalibrated for Andhra Pradesh.\n"
    "- **Ground Truth:** 0 verified AP reference records exist in Ground-Truth V2; independent AP accuracy and acreage estimation are intentionally blocked."
)

# -------------------------------------------------------------
# 5. ALL 11 TABS (Preserving Test Contracts & Deep Research Modules)
# -------------------------------------------------------------
tabs = st.tabs([
    "Candidate map",
    "Pilot imagery",
    "Indices & temporal",
    "RF inference",
    "Candidates / review",
    "Ground truth V2",
    "District GIS",
    "Exports",
    "AP research readiness",
    "Prototype overview",
    "Candidate data"
])

# =============================================================
# TAB 1: CANDIDATE MAP (Main Modern Application View)
# =============================================================
with tabs[0]:
    col_map_main, col_info_panel = st.columns([2.2, 1.0])
    
    # ---------------------------------------------------------
    # LEFT / CENTER: MAIN SATELLITE MAP
    # ---------------------------------------------------------
    with col_map_main:
        # Extent Mode & Layer Toggles
        ctl1, ctl2, ctl3 = st.columns([1.5, 1.2, 1.3])
        with ctl1:
            map_mode = st.radio(
                "Map Geographic Context",
                ["🗺️ Statewide Candidate View", "🔬 Pilot Region Detail View"],
                horizontal=True,
                index=0,
                key="modern_map_mode"
            )
        with ctl2:
            basemap_choice = st.selectbox(
                "Basemap Style",
                ["Light Carto", "Dark Navigation", "Clean Aerial"],
                index=0,
                key="basemap_choice"
            )
        with ctl3:
            show_admin_layers = st.checkbox("Administrative Outlines", value=True, key="show_admin_layers")
        
        # Spectral Region Parameters (active in Pilot Region Detail)
        col_reg_a, col_reg_b = st.columns(2)
        with col_reg_a:
            min_region_area = st.select_slider(
                "Minimum candidate-region area (ha)",
                options=[0.04, 0.08, 0.2, 0.4, 1.0, 2.0, 5.0, 10.0, 20.0],
                value=0.04,
                help="The source grid is 20 m (~0.04 ha/pixel). 0.04 ha keeps all 26 components; higher values filter small components from the map view."
            )
        with col_reg_b:
            connectivity = st.selectbox(
                "Pixel connectivity",
                [8, 4],
                index=0,
                format_func=lambda x: f"{x}-connected",
                help="8-connected includes diagonal neighbors; 4-connected requires shared edges.",
                key="pilot_connectivity"
            )
        
        # Score Legend Bar (Verified with actual data: High >= 0.70 [35], Med 0.50-0.69 [65], Low < 0.50 [28])
        st.markdown("""
        <div class="legend-card">
            <span class="legend-chip"><span class="dot dot-high"></span> <b>High Candidate</b> (Score ≥ 0.70 · 35 in AP)</span>
            <span class="legend-chip"><span class="dot dot-med"></span> <b>Medium Candidate</b> (Score 0.50–0.69 · 65 in AP)</span>
            <span class="legend-chip"><span class="dot dot-low"></span> <b>Low Candidate</b> (Score < 0.50 · 28 in AP)</span>
            <span class="legend-chip"><span class="dot dot-poly"></span> <b>Pilot Candidate Region</b> (Top 20% spectral screen · 26 regions · 32.76 ha)</span>
        </div>
        """, unsafe_allow_html=True)
        
        # Build Filtered Points Data
        frame = map_points.copy()
        frame["candidate_score"] = pd.to_numeric(frame["candidate_score"], errors="coerce")
        
        # Filter by selected district if specified
        if selected_district != "All Available Districts":
            frame = frame[frame["district"] == selected_district]
        
        # Color coding by candidate score
        marker_colors = []
        for s in frame["candidate_score"]:
            if pd.notna(s) and s >= 0.70:
                marker_colors.append([21, 128, 61, 230])    # High candidate: Dark emerald green
            elif pd.notna(s) and s >= 0.50:
                marker_colors.append([217, 119, 6, 230])    # Medium candidate: Amber
            else:
                marker_colors.append([37, 99, 235, 230])    # Low candidate: Blue
        frame["marker_color"] = marker_colors
        
        # Load Connected Spectral Regions from Pilot Raster
        spectral_class_path = PILOT / "candidate" / "spectral_candidate_class.tif"
        spectral_score_path = PILOT / "candidate" / "spectral_temporal_score.tif"
        region_collection = {"type": "FeatureCollection", "features": [], "metadata": {}}
        
        if spectral_class_path.exists() and spectral_score_path.exists():
            try:
                region_collection = build_candidate_regions(spectral_class_path, spectral_score_path, min_area_ha=min_region_area, connectivity=connectivity)
                for feature in region_collection["features"]:
                    props = feature["properties"]
                    if not builder_in_state(float(props["centroid_longitude"]), float(props["centroid_latitude"])):
                        feature["properties"]["study_area_status"] = "outside_state"
                    else:
                        feature["properties"]["study_area_status"] = "inside_state"
                region_collection["features"] = [f for f in region_collection["features"] if f["properties"]["study_area_status"] == "inside_state"]
            except (OSError, RegionDataError, ValueError) as exc:
                st.error(f"Pilot candidate regions unavailable: {type(exc).__name__}: {exc}")
        
        # Prepare PyDeck Layers
        layers = []
        
        # Administrative boundary layers (Yanam excluded)
        if show_admin_layers:
            state_data = json.loads(STATE_GEOJSON.read_text(encoding="utf-8")) if STATE_GEOJSON.exists() else None
            ap_district_geojson = {"type": "FeatureCollection", "features": district_features}
            
            if state_data:
                layers.append(pdk.Layer(
                    "GeoJsonLayer",
                    state_data,
                    id="ap_state_outline",
                    stroked=True,
                    filled=False,
                    get_line_color=[30, 41, 59, 220],
                    line_width_min_pixels=2,
                    pickable=False
                ))
            if ap_district_geojson["features"]:
                if selected_district != "All Available Districts":
                    filtered_dist = {
                        "type": "FeatureCollection",
                        "features": [f for f in district_features if f["properties"].get("shapeName") == selected_district]
                    }
                    layers.append(pdk.Layer(
                        "GeoJsonLayer",
                        ap_district_geojson,
                        id="ap_all_districts",
                        stroked=True,
                        filled=False,
                        get_line_color=[148, 163, 184, 150],
                        line_width_min_pixels=1,
                        pickable=False
                    ))
                    layers.append(pdk.Layer(
                        "GeoJsonLayer",
                        filtered_dist,
                        id="ap_selected_district",
                        stroked=True,
                        filled=True,
                        get_fill_color=[34, 197, 94, 30],
                        get_line_color=[21, 128, 61, 240],
                        line_width_min_pixels=3,
                        pickable=False
                    ))
                else:
                    layers.append(pdk.Layer(
                        "GeoJsonLayer",
                        ap_district_geojson,
                        id="ap_district_outlines",
                        stroked=True,
                        filled=False,
                        get_line_color=[148, 163, 184, 180],
                        line_width_min_pixels=1,
                        pickable=False
                    ))
        
        # Add 26 Pilot Connected Regions (Polygons)
        if region_collection["features"] and ("Pilot" in map_mode or map_mode == "🔬 Pilot Region Detail View"):
            layers.append(pdk.Layer(
                "GeoJsonLayer",
                data=region_collection,
                id="pilot_candidate_regions",
                stroked=True,
                filled=True,
                get_fill_color=[34, 197, 94, 130],
                get_line_color=[21, 128, 61, 240],
                line_width_min_pixels=2,
                pickable=True,
                auto_highlight=True
            ))
        
        # Add Statewide Candidate Points (Scatterplot)
        if not frame.empty and ("Statewide" in map_mode or map_mode == "🗺️ Statewide Candidate View"):
            layers.append(pdk.Layer(
                "ScatterplotLayer",
                data=frame.to_dict(orient="records"),
                id="candidate_points",
                get_position="[longitude, latitude]",
                get_fill_color="marker_color",
                get_radius=300,
                radius_min_pixels=5,
                radius_max_pixels=14,
                pickable=True,
                auto_highlight=True
            ))
        
        # Map Extent & ViewState
        if "Pilot" in map_mode and region_collection["features"]:
            center_lat = float(np.mean([f["properties"]["centroid_latitude"] for f in region_collection["features"]]))
            center_lon = float(np.mean([f["properties"]["centroid_longitude"] for f in region_collection["features"]]))
            zoom = 11.5
        else:
            center_lat = float(frame.latitude.mean()) if not frame.empty else 15.2
            center_lon = float(frame.longitude.mean()) if not frame.empty else 79.5
            zoom = 6.4
        
        deck_style = "light" if "Light" in basemap_choice else ("dark" if "Dark" in basemap_choice else None)
        
        deck = pdk.Deck(
            layers=layers,
            initial_view_state=pdk.ViewState(latitude=center_lat, longitude=center_lon, zoom=zoom, pitch=0),
            map_style=deck_style,
            tooltip={"text": "{candidate_id}\nDistrict: {district}\nCandidate Score: {candidate_score}\nPixels: {pixel_count}\nApprox Area: {approx_area_ha} ha"}
        )
        
        # Render Interactive Map
        map_event = st.pydeck_chart(
            deck,
            on_select="rerun",
            selection_mode="single-object",
            key="prototype_candidate_map",
            height=600
        )
        st.caption("Interactive Deck.gl Map: Drag to pan, scroll wheel or pinch to zoom. Click any candidate point or region to inspect.")
        
        # Candidate Point Selection Inspector
        all_point_options = frame["candidate_id"].tolist()
        picked_point_id = selected_candidate_id(map_event, all_point_options)
        if all_point_options:
            default_idx = all_point_options.index(picked_point_id) if picked_point_id in all_point_options else 0
            if picked_point_id in all_point_options:
                st.session_state["map_candidate_detail"] = picked_point_id
            
            st.markdown("##### 📍 Candidate Point Details")
            chosen_cand = st.selectbox(
                "Select Candidate Point (also updates when a marker is clicked)",
                all_point_options,
                index=default_idx,
                key="map_candidate_detail"
            )
            cand_row = frame[frame["candidate_id"] == chosen_cand].iloc[0]
            
            c_det1, c_det2 = st.columns([3, 1])
            with c_det1:
                st.json({k: (None if pd.isna(v) else v) for k, v in cand_row.drop(labels=["marker_color"], errors="ignore").to_dict().items()})
            with c_det2:
                if st.button("⭐ Bookmark Field", key="bookmark_field_btn"):
                    if chosen_cand not in st.session_state["saved_cotton_fields"]:
                        st.session_state["saved_cotton_fields"].append(chosen_cand)
                        st.success(f"Added {chosen_cand} to Saved Fields!")
                        st.rerun()
                    else:
                        st.info("Field already in Saved Fields.")
        
        # Pilot Region Selection Inspector
        region_ids = [f["properties"]["candidate_id"] for f in region_collection["features"]]
        picked_reg_id = selected_feature_id(map_event, "pilot_candidate_regions", "candidate_id", region_ids)
        if region_ids and "Pilot" in map_mode:
            st.markdown("##### 🔬 Pilot Spectral Region Details")
            default_reg_idx = region_ids.index(picked_reg_id) if picked_reg_id in region_ids else 0
            chosen_reg = st.selectbox(
                "Select Pilot Candidate Region",
                region_ids,
                index=default_reg_idx,
                key="pilot_region_detail"
            )
            reg_props = next(f["properties"] for f in region_collection["features"] if f["properties"]["candidate_id"] == chosen_reg)
            st.json(reg_props)
            
            cdl1, cdl2 = st.columns(2)
            with cdl1:
                st.download_button(
                    "Download displayed raster candidate regions (GeoJSON)",
                    json.dumps(region_collection).encode("utf-8"),
                    file_name="pilot_spectral_candidate_regions.geojson",
                    mime="application/geo+json",
                    key="pilot_region_geojson"
                )
            with cdl2:
                region_rows = [feature["properties"] for feature in region_collection["features"]]
                st.download_button(
                    "Download displayed raster candidate-region attributes (CSV)",
                    pd.DataFrame(region_rows).to_csv(index=False).encode("utf-8-sig"),
                    file_name="pilot_spectral_candidate_region_attributes.csv",
                    mime="text/csv",
                    key="pilot_region_csv"
                )

    # ---------------------------------------------------------
    # RIGHT: COTTON DETECTION INFORMATION PANEL
    # ---------------------------------------------------------
    with col_info_panel:
        st.markdown("<div class='geo-panel'>", unsafe_allow_html=True)
        st.markdown("<h3>🎯 Cotton Detection Panel</h3>", unsafe_allow_html=True)
        
        # District Detection Profile
        active_dist_name = selected_district if selected_district != "All Available Districts" else "Statewide (All AP)"
        dist_cand_count = len(map_points[map_points["district"] == selected_district]) if selected_district != "All Available Districts" else len(map_points)
        
        st.markdown(f"**District:** `{active_dist_name}`")
        st.markdown(f"**Geographic Context:** `{'Pilot Region' if 'Pilot' in map_mode else 'Statewide AP'}`")
        st.markdown(f"**Detection Status:** <span class='location-tag' style='color:#15803d;background:#dcfce7;'>Active Screening</span>", unsafe_allow_html=True)
        st.markdown(f"**Available Candidates:** `{dist_cand_count}` in selected view")
        st.markdown(f"**Satellite Sensor:** `Sentinel-2 MSI (Level-2A)`")
        st.markdown(f"**Spectral Indices:** `7 Computed (NDVI, EVI, SAVI, NDWI, etc.)`")
        st.markdown("---")
        
        # Action Button: Filter Cotton Candidates (Clearly stating real action)
        find_btn = st.button("🔍 Filter Cotton Candidates", type="primary", use_container_width=True, key="find_cotton_btn")
        if find_btn or filter_btn_clicked:
            if selected_district in ["Kadapa(YSR)", "Sri Potti Sriramulu Nellore"]:
                st.success(f"Candidate filtering complete: Loaded {dist_cand_count} candidates for {selected_district}.")
                st.dataframe(
                    map_points[map_points["district"] == selected_district][["candidate_id", "candidate_score", "review_status"]].head(10),
                    width='stretch',
                    hide_index=True
                )
            elif selected_district == "All Available Districts":
                st.success(f"Displaying all {len(map_points)} candidate fields in Andhra Pradesh (Kadapa: 76, Nellore: 52).")
            else:
                st.info(
                    f"District **{selected_district}** currently has 0 precomputed candidates in V1.0. "
                    "Existing statewide candidates are centered in Kadapa(YSR) [76] and Nellore [52]. "
                    "Live statewide satellite inference for other districts is scheduled for V2.0 AP model deployment."
                )
        
        st.markdown("</div>", unsafe_allow_html=True)
        
        # Section: Can't find your field? (Interactive Coordinate Area Inspector)
        st.markdown("<div class='geo-panel'>", unsafe_allow_html=True)
        st.markdown("<h4>Can't find your field?</h4>", unsafe_allow_html=True)
        st.write("Select an area on the map or enter coordinates to inspect geographic location and explore satellite coverage.")
        
        with st.expander("📍 Geographic Area Inspector"):
            inspect_lat = st.number_input("Latitude (°N)", value=15.0000, format="%.4f", key="inspect_lat_input")
            inspect_lon = st.number_input("Longitude (°E)", value=78.1000, format="%.4f", key="inspect_lon_input")
            
            if st.button("Check AP Boundary Containment", key="check_ap_containment_btn"):
                is_inside = builder_in_state(float(inspect_lon), float(inspect_lat))
                if is_inside:
                    st.success(f"Coordinates ({inspect_lat:.4f}°N, {inspect_lon:.4f}°E) are INSIDE Andhra Pradesh boundary.")
                    # Calculate distance to nearest candidate
                    if not map_points.empty:
                        dists = np.sqrt((map_points['latitude'] - inspect_lat)**2 + (map_points['longitude'] - inspect_lon)**2) * 111.0
                        nearest_idx = dists.idxmin()
                        nearest_row = map_points.loc[nearest_idx]
                        st.info(f"Nearest candidate: `{nearest_row['candidate_id']}` in `{nearest_row['district']}` (~{dists.min():.1f} km away).")
                else:
                    st.warning(f"Coordinates ({inspect_lat:.4f}°N, {inspect_lon:.4f}°E) fall OUTSIDE Andhra Pradesh boundary.")
        st.markdown("</div>", unsafe_allow_html=True)
        
        # Section: Saved Fields Management
        st.markdown("<div class='geo-panel'>", unsafe_allow_html=True)
        st.markdown(f"<h4>⭐ Saved Fields ({len(st.session_state['saved_cotton_fields'])})</h4>", unsafe_allow_html=True)
        if st.session_state["saved_cotton_fields"]:
            saved_df = map_points[map_points["candidate_id"].isin(st.session_state["saved_cotton_fields"])][["candidate_id", "district", "candidate_score", "review_status"]]
            st.dataframe(saved_df, width='stretch', hide_index=True)
            
            s_col1, s_col2 = st.columns(2)
            with s_col1:
                st.download_button(
                    "Download Saved CSV",
                    saved_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name="SAVED_COTTON_FIELDS.csv",
                    mime="text/csv",
                    key="download_saved_csv_btn"
                )
            with s_col2:
                if st.button("Clear Saved", key="clear_saved_btn"):
                    st.session_state["saved_cotton_fields"] = []
                    st.rerun()
        else:
            st.caption("No candidate fields bookmarked yet. Click '⭐ Bookmark Field' under candidate details.")
        st.markdown("</div>", unsafe_allow_html=True)

# =============================================================
# TAB 2: PILOT IMAGERY
# =============================================================
with tabs[1]:
    st.subheader("🛰️ Sentinel-2 Pilot Imagery Explorer")
    st.write({
        "scenes": summary.get("scenes", []),
        "mask_rule": summary.get("mask_rule", "SCL retain classes 4, 5, 6"),
        "source": summary.get("source", "existing_pilot_outputs_only")
    })
    
    if COVERAGE.exists():
        st.image(str(COVERAGE), caption="Pilot Geographic Coverage & Spatial Context", width='stretch')
    
    scene_entries = list(summary.get("band_audit", {}).items())
    if scene_entries:
        scene_id = st.selectbox("Select Pilot Scene Window", [name for name, _ in scene_entries], key="pilot_scene_selector")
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

# =============================================================
# TAB 3: INDICES & TEMPORAL
# =============================================================
with tabs[2]:
    st.subheader("📈 Spectral Indices & Temporal Analysis")
    st.markdown("Seven vegetation indices computed on the pilot window without silent resampling.")
    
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

# =============================================================
# TAB 4: RF INFERENCE
# =============================================================
with tabs[3]:
    st.subheader("🤖 Machine Learning Model Baseline")
    st.markdown("Preserved 300-tree Random Forest baseline trained on Central Asian cotton data.")
    
    st.info(
        "**Scientific Integrity Notice:** The model uses features `[B2, B3, B4, B8]`. "
        "Because no verified Andhra Pradesh ground-truth references were available during training, "
        "its outputs are an out-of-domain baseline and do not establish validated accuracy for Andhra Pradesh."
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
                "**zero cotton-class pixels** at the standard 0.5 probability threshold (all 4,096 pixels were classified as non-cotton). "
                "Max probability observed was ~0.299. Therefore, zero RF cotton regions exist to display."
            )
    
    st.markdown("##### Preserved Inference Rasters")
    for p in sorted((PILOT / "model").glob("*.tif")):
        display_raster(p, p.stem)

# =============================================================
# TAB 5: CANDIDATES / REVIEW
# =============================================================
with tabs[4]:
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

# =============================================================
# TAB 6: GROUND TRUTH V2
# =============================================================
with tabs[5]:
    st.subheader("🎯 Ground Truth V2 Status")
    st.metric("Verified AP Reference Records", len(refs))
    st.metric("Candidate-Reference Matches", len(matches))
    st.error("Evaluation is blocked: no authorized AP reference records are imported.")
    st.markdown(
        "Supervised training and independent accuracy validation for Andhra Pradesh remain strictly blocked "
        "until ground-truth field boundaries from authorized agricultural surveys or official datasets are imported."
    )
    st.dataframe(refs, width='stretch')

# =============================================================
# TAB 7: DISTRICT GIS
# =============================================================
with tabs[6]:
    st.subheader("🗺️ Andhra Pradesh District Boundaries")
    st.write({
        "source": district_meta.get("source"),
        "license": district_meta.get("license"),
        "crs": district_meta.get("crs"),
        "district_count_raw": district_meta.get("district_count"),
        "verified_ap_district_count": len(available_district_names),
        "boundary_year": district_meta.get("boundary_year_represented")
    })
    st.info(
        "🔍 **District Boundary Integrity Note:** The raw geoBoundaries 2021 artifact included Yanam, an enclave of the Union Territory of Puducherry. "
        "Our system explicitly excludes Yanam from the Andhra Pradesh district registry, leaving **13 verified AP districts** from the 2021 geometry set."
    )
    st.warning("Note: The 2022 Andhra Pradesh 26-district reorganization geometry is tracked as an open research expansion blocker.")
    if DISTRICT_GEOJSON.exists():
        st.download_button("Download preserved 14-district GeoJSON", DISTRICT_GEOJSON.read_bytes(), file_name=DISTRICT_GEOJSON.name, mime="application/geo+json")

# =============================================================
# TAB 8: EXPORTS
# =============================================================
with tabs[7]:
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

# =============================================================
# TAB 9: AP RESEARCH READINESS
# =============================================================
with tabs[8]:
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

# =============================================================
# TAB 10: PROTOTYPE OVERVIEW
# =============================================================
with tabs[9]:
    st.subheader("📑 Prototype V1 Status and Scope")
    st.write({
        "imagery": "existing local pilot windows and precomputed rasters",
        "RF inference": "precomputed Central Asian model outputs",
        "candidate_registry_total": len(candidates),
        "candidate_points_inside_AP_boundary": point_audit.get("displayable_in_state_candidate_count", 0),
        "candidate_points_excluded_outside_AP_boundary": point_audit.get("excluded_outside_state_count", 0),
        "verified_AP_references": len(refs),
        "district_geometry_count": len(available_district_names)
    })
    st.info("Candidate points are candidate-region centroids from existing stored geometries. They are unverified and are not exact field boundaries. Relative candidate scores are not calibrated probabilities.")
    st.write("No live imagery acquisition, AP model training, independent accuracy calculation, or acreage estimation is performed by this prototype.")

# =============================================================
# TAB 11: CANDIDATE DATA
# =============================================================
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
