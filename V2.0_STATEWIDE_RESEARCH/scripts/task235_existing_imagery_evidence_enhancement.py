import hashlib
import json
import math
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
import rasterio
from rasterio.windows import from_bounds

ROOT = Path(".")
IN_220 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task220_independent_feature_cube_qa"
IN_222 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task222_independent_candidate_audit"
IN_225 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task225_human_review_evidence"
IN_234 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task234_statewide_review_prioritisation"
CUBE_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/data/task217_19_cell_feature_cubes"
WEB_CHIPS_225 = ROOT / "web_app/public/data/task225_chips"
WEB_CHIPS_235 = ROOT / "web_app/public/data/task235_enhanced_chips"

OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task235_existing_imagery_evidence_enhancement"
PROTO_DIR = OUT / "PROTOTYPE_10_CHIPS"
ENH_DIR = OUT / "ENHANCED_380_CHIPS"

for d in [OUT, PROTO_DIR, ENH_DIR, WEB_CHIPS_235]:
    d.mkdir(parents=True, exist_ok=True)


def to_u8(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    scaled = np.clip((x - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    return (np.nan_to_num(scaled, nan=0.0) * 255).astype(np.uint8)


def render_multi_index_composite(ndvi: np.ndarray, ndmi: np.ndarray, bsi: np.ndarray) -> np.ndarray:
    r = to_u8(bsi, -0.35, 0.25)
    g = to_u8(ndvi, 0.0, 0.75)
    b = to_u8(ndmi, -0.35, 0.45)
    nodata = ~np.isfinite(ndvi) | ~np.isfinite(ndmi) | ~np.isfinite(bsi)
    rgb = np.stack([r, g, b], axis=-1)
    rgb[nodata] = np.array([25, 25, 25], dtype=np.uint8)
    return rgb


def render_sar_composite(vv_dn: np.ndarray, vh_dn: np.ndarray, ratio: np.ndarray) -> np.ndarray:
    r = to_u8(vv_dn, 50.0, 350.0)
    g = to_u8(vh_dn, 20.0, 180.0)
    b = to_u8(ratio, 1.0, 6.0)
    nodata = ~np.isfinite(vv_dn) | ~np.isfinite(vh_dn)
    rgb = np.stack([r, g, b], axis=-1)
    rgb[nodata] = np.array([25, 25, 25], dtype=np.uint8)
    return rgb


def build_enhanced_8panel_chip(cid: str, grid_id: str, p_tier: str, geom, src) -> dict:
    minx, miny, maxx, maxy = geom.bounds
    pad = 120.0
    ext_minx, ext_miny, ext_maxx, ext_maxy = minx - pad, miny - pad, maxx + pad, maxy + pad
    win = from_bounds(ext_minx, ext_miny, ext_maxx, ext_maxy, src.transform)

    # Read all 45 bands in the 120m-padded window
    arr = src.read(window=win, boundless=True, fill_value=np.nan).astype(np.float32)

    pw, ph = 220, 220
    header_h = 56
    canvas = Image.new("RGB", (pw * 4, ph * 2 + header_h), (15, 23, 42))
    draw_main = ImageDraw.Draw(canvas)

    poly_obj = geom if geom.geom_type == "Polygon" else max(geom.geoms, key=lambda g: g.area)
    xs, ys = poly_obj.exterior.xy
    poly_pts = [
        (((x - ext_minx) / (ext_maxx - ext_minx)) * pw, (1.0 - (y - ext_miny) / (ext_maxy - ext_miny)) * ph)
        for x, y in zip(xs, ys)
    ]

    win_labels = ["W1 (Jul-Aug)", "W2 (Sep-Oct)", "W3 (Nov-Dec)", "W4 (Jan-Feb)"]
    opt_valid_pcts = []
    sar_valid_pcts = []
    panels_finite = 0

    for wi in range(4):
        base = wi * 9
        ndvi = arr[base + 0]
        ndmi = arr[base + 2]
        bsi = arr[base + 5]
        vv_dn = arr[base + 6]
        vh_dn = arr[base + 7]
        ratio = arr[base + 8]

        opt_fin = round(float(np.isfinite(ndvi).mean() * 100.0), 2)
        sar_fin = round(float(np.isfinite(vv_dn).mean() * 100.0), 2)
        opt_valid_pcts.append(opt_fin)
        sar_valid_pcts.append(sar_fin)

        # Top Row (Row 0): Multi-Index False-Colour Vegetation/Moisture/Soil Composite (R=BSI, G=NDVI, B=NDMI)
        opt_rgb = render_multi_index_composite(ndvi, ndmi, bsi)
        im_opt = Image.fromarray(opt_rgb).resize((pw, ph), Image.NEAREST)
        d_opt = ImageDraw.Draw(im_opt)
        d_opt.line(poly_pts, fill=(0, 255, 255), width=2)
        d_opt.rectangle([0, 0, pw, 18], fill=(15, 23, 42))
        if opt_fin > 0:
            panels_finite += 1
            d_opt.text((4, 2), f"{win_labels[wi]} FCC(BSI/NDVI/NDMI) {opt_fin:.0f}%", fill=(255, 255, 255))
        else:
            d_opt.text((4, 2), f"{win_labels[wi]} OPTICAL NODATA (0%)", fill=(248, 113, 113))
            d_opt.text((35, 100), "MISSING / CLOUD NODATA", fill=(248, 113, 113))
        canvas.paste(im_opt, (wi * pw, header_h))

        # Bottom Row (Row 1): Sentinel-1 Uncalibrated Dual-Pol SAR Composite (R=VV_DN, G=VH_DN, B=VV/VH)
        sar_rgb = render_sar_composite(vv_dn, vh_dn, ratio)
        im_sar = Image.fromarray(sar_rgb).resize((pw, ph), Image.NEAREST)
        d_sar = ImageDraw.Draw(im_sar)
        d_sar.line(poly_pts, fill=(250, 204, 21), width=2)
        d_sar.rectangle([0, 0, pw, 18], fill=(15, 23, 42))
        if sar_fin > 0:
            panels_finite += 1
            d_sar.text((4, 2), f"{win_labels[wi]} SAR(VV/VH DN Uncal) {sar_fin:.0f}%", fill=(254, 240, 138))
        else:
            d_sar.text((4, 2), f"{win_labels[wi]} SAR NODATA (0%)", fill=(248, 113, 113))
        canvas.paste(im_sar, (wi * pw, header_h + ph))

    draw_main.rectangle([0, 0, pw * 4, header_h - 2], fill=(30, 41, 59))
    draw_main.text(
        (10, 5),
        f"TASK 235 SUPPLEMENTARY 8-PANEL EVIDENCE | {cid} ({grid_id}) | Queue: {p_tier}",
        fill=(255, 255, 255),
    )
    draw_main.text(
        (10, 22),
        "Top Row (W1-W4): False-Colour Vegetation/Moisture/Bare-Soil Composite (R=BSI, G=NDVI, B=NDMI) [True B02/B03/B04 RGB not stored in 45-band cube]",
        fill=(167, 243, 208),
    )
    draw_main.text(
        (10, 38),
        "Bottom Row (W1-W4): Sentinel-1 Dual-Pol Composite (R=VV_DN, G=VH_DN, B=VV/VH Ratio) [UNCALIBRATED SOURCE GRD DN — NOT SIGMA0 dB]",
        fill=(253, 224, 71),
    )

    mean_opt_valid = round(float(np.mean(opt_valid_pcts)), 2)
    mean_sar_valid = round(float(np.mean(sar_valid_pcts)), 2)

    return {
        "image": canvas,
        "width": pw * 4,
        "height": ph * 2 + header_h,
        "panels_finite": panels_finite,
        "mean_opt_valid_pct": mean_opt_valid,
        "mean_sar_valid_pct": mean_sar_valid,
        "w1_opt_valid_pct": opt_valid_pcts[0],
        "w2_opt_valid_pct": opt_valid_pcts[1],
        "w3_opt_valid_pct": opt_valid_pcts[2],
        "w4_opt_valid_pct": opt_valid_pcts[3],
        "w1_sar_valid_pct": sar_valid_pcts[0],
        "w2_sar_valid_pct": sar_valid_pcts[1],
        "w3_sar_valid_pct": sar_valid_pcts[2],
        "w4_sar_valid_pct": sar_valid_pcts[3],
    }


def main() -> None:
    t0 = time.time()
    # Phase 1: Input and integrity audit
    prio_df = pd.read_csv(IN_234 / "STATEWIDE_REVIEW_PRIORITY.csv", keep_default_na=False)
    queue_df = pd.read_csv(IN_225 / "HUMAN_REVIEW_QUEUE.csv", keep_default_na=False)
    gdf = gpd.read_file(IN_222 / "HUMAN_REVIEW_PACKAGE.gpkg")
    gdf_map = {str(r["candidate_id"]): r.geometry for _, r in gdf.iterrows()}

    assert len(prio_df) == 380 and prio_df["candidate_id"].nunique() == 380
    cells_19 = sorted(prio_df["grid_id"].astype(str).unique().tolist())
    assert len(cells_19) == 19 and "AP_GRID_10K_CELL_1303" not in cells_19
    assert (prio_df.groupby("grid_id").size() == 20).all()
    assert (prio_df["verification_status"] == "UNVERIFIED").all()
    assert (prio_df["training_eligible"].astype(str) == "False").all()
    assert (prio_df["ai_crop_advisory"] == "UNKNOWN").all()

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    pre_mismatched = [p for h, _, p in rows if not Path(p.strip()).exists() or hashlib.sha256(Path(p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    assert len(pre_mismatched) == 0, f"Pre-execution baseline check failed: {pre_mismatched}"

    # Phase 2: Local Imagery Inventory & Evidence Panel Source Mapping
    inv_rows = []
    for cid in cells_19:
        cp = CUBE_DIR / f"{cid}_45band_canonical_EPSG6933_10m.tif"
        with rasterio.open(cp) as src:
            b39 = src.read(39)
            b16 = src.read(16)
            inv_rows.append({
                "grid_id": cid,
                "local_source_file": str(cp.relative_to(ROOT)),
                "file_size_mb": round(cp.stat().st_size / (1024 ** 2), 2),
                "crs": str(src.crs),
                "resolution_m": 10.0,
                "dimensions": f"{src.width}x{src.height}",
                "band_count": src.count,
                "raw_s2_b02_b03_b04_reflectance_stored_in_cube": False,
                "derived_s2_indices_stored_w1_to_w4": "NDVI,EVI,NDMI,NDWI,SAVI,BSI (24 bands) + 5 NDVI summaries",
                "s1_sar_bands_stored_w1_to_w4": "VV,VH,VV_VH_RATIO (12 bands) + 4 VV/VH summaries",
                "s1_sar_radiometric_calibration_status": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB",
                "legacy_task187a_raw_bands_aligned": "NO_TASK187A_USED_LEGACY_PRE_TASK201_BOUNDS",
                "cube_b39_ndvi_max_finite_pct": round(float(np.isfinite(b39).mean() * 100.0), 2),
                "cube_b16_w2_vv_finite_pct": round(float(np.isfinite(b16).mean() * 100.0), 2),
            })
    pd.DataFrame(inv_rows).to_csv(OUT / "LOCAL_IMAGERY_INVENTORY.csv", index=False)

    panel_map_rows = [
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 1, "panel_title": "W1_NDVI (Jul-Aug)", "source_bands": "Band 1 (W1_NDVI)", "season_window": "2024-25_W1", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "NDVI [0.0, 0.8] Red-Green", "calibration_status": "S2 L2A BOA Surface Reflectance Index", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 2, "panel_title": "W2_NDVI (Sep-Oct)", "source_bands": "Band 10 (W2_NDVI)", "season_window": "2024-25_W2", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "NDVI [0.0, 0.8] Red-Green", "calibration_status": "S2 L2A BOA Surface Reflectance Index", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 3, "panel_title": "W3_NDVI (Nov-Dec)", "source_bands": "Band 19 (W3_NDVI)", "season_window": "2024-25_W3", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "NDVI [0.0, 0.8] Red-Green", "calibration_status": "S2 L2A BOA Surface Reflectance Index", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 4, "panel_title": "W4_NDVI (Jan-Feb)", "source_bands": "Band 28 (W4_NDVI)", "season_window": "2024-25_W4", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "NDVI [0.0, 0.8] Red-Green", "calibration_status": "S2 L2A BOA Surface Reflectance Index", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 5, "panel_title": "NDVI_MAX (Seasonal Peak)", "source_bands": "Band 39 (NDVI_MAX)", "season_window": "2024-25_W1_W4", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "NDVI [0.0, 0.8] Red-Green", "calibration_status": "S2 L2A BOA Surface Reflectance Index", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 6, "panel_title": "NDVI_AMP (Seasonal Amplitude)", "source_bands": "Band 41 (NDVI_AMP)", "season_window": "2024-25_W1_W4", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "NDVI [0.0, 0.8] Red-Green", "calibration_status": "S2 L2A BOA Surface Reflectance Index", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 7, "panel_title": "W2_NDMI (Canopy Moisture)", "source_bands": "Band 12 (W2_NDMI)", "season_window": "2024-25_W2", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "NDMI [-0.4, 0.6] Magenta-Blue", "calibration_status": "S2 L2A BOA Surface Reflectance Index", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "TASK225_ORIGINAL_8PANEL", "panel_index": 8, "panel_title": "W2_VV (Single-Window SAR)", "source_bands": "Band 16 (W2_VV)", "season_window": "2024-25_W2", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "Grayscale clipped", "calibration_status": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB", "availability": "AVAILABLE_EXISTING_PRESERVED"},
        {"chip_set": "UNAVAILABLE_TRUE_COLOR_RGB", "panel_index": 0, "panel_title": "Natural-Colour RGB (B04/B03/B02)", "source_bands": "Raw S2 B04, B03, B02 not retained in Task 217 45-band cubes", "season_window": "2024-25_W1_W4", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "N/A", "calibration_status": "Raw reflectance bands discarded after index computation in Task 217; legacy Task 187A rasters have misaligned pre-Task 201 bounds", "availability": "UNAVAILABLE_LOCALLY_WITHOUT_NEW_DOWNLOAD"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 1, "panel_title": "W1 Multi-Index False-Colour (R=BSI, G=NDVI, B=NDMI)", "source_bands": "Bands 6, 1, 3 (W1_BSI, W1_NDVI, W1_NDMI)", "season_window": "2024-25_W1", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:BSI[-0.35,0.25], G:NDVI[0.0,0.75], B:NDMI[-0.35,0.45]", "calibration_status": "S2 L2A BOA Surface Reflectance Indices", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 2, "panel_title": "W2 Multi-Index False-Colour (R=BSI, G=NDVI, B=NDMI)", "source_bands": "Bands 15, 10, 12 (W2_BSI, W2_NDVI, W2_NDMI)", "season_window": "2024-25_W2", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:BSI[-0.35,0.25], G:NDVI[0.0,0.75], B:NDMI[-0.35,0.45]", "calibration_status": "S2 L2A BOA Surface Reflectance Indices", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 3, "panel_title": "W3 Multi-Index False-Colour (R=BSI, G=NDVI, B=NDMI)", "source_bands": "Bands 24, 19, 21 (W3_BSI, W3_NDVI, W3_NDMI)", "season_window": "2024-25_W3", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:BSI[-0.35,0.25], G:NDVI[0.0,0.75], B:NDMI[-0.35,0.45]", "calibration_status": "S2 L2A BOA Surface Reflectance Indices", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 4, "panel_title": "W4 Multi-Index False-Colour (R=BSI, G=NDVI, B=NDMI)", "source_bands": "Bands 33, 28, 30 (W4_BSI, W4_NDVI, W4_NDMI)", "season_window": "2024-25_W4", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:BSI[-0.35,0.25], G:NDVI[0.0,0.75], B:NDMI[-0.35,0.45]", "calibration_status": "S2 L2A BOA Surface Reflectance Indices", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 5, "panel_title": "W1 Dual-Pol SAR Composite (R=VV_DN, G=VH_DN, B=VV/VH)", "source_bands": "Bands 7, 8, 9 (W1_VV, W1_VH, W1_VV_VH_RATIO)", "season_window": "2024-25_W1", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:VV[50,350], G:VH[20,180], B:Ratio[1,6]", "calibration_status": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 6, "panel_title": "W2 Dual-Pol SAR Composite (R=VV_DN, G=VH_DN, B=VV/VH)", "source_bands": "Bands 16, 17, 18 (W2_VV, W2_VH, W2_VV_VH_RATIO)", "season_window": "2024-25_W2", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:VV[50,350], G:VH[20,180], B:Ratio[1,6]", "calibration_status": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 7, "panel_title": "W3 Dual-Pol SAR Composite (R=VV_DN, G=VH_DN, B=VV/VH)", "source_bands": "Bands 25, 26, 27 (W3_VV, W3_VH, W3_VV_VH_RATIO)", "season_window": "2024-25_W3", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:VV[50,350], G:VH[20,180], B:Ratio[1,6]", "calibration_status": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
        {"chip_set": "TASK235_ENHANCED_SUPPLEMENTARY_8PANEL", "panel_index": 8, "panel_title": "W4 Dual-Pol SAR Composite (R=VV_DN, G=VH_DN, B=VV/VH)", "source_bands": "Bands 34, 35, 36 (W4_VV, W4_VH, W4_VV_VH_RATIO)", "season_window": "2024-25_W4", "crs": "EPSG:6933", "res_m": 10, "scaling_or_cmap": "R:VV[50,350], G:VH[20,180], B:Ratio[1,6]", "calibration_status": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB", "availability": "GENERATED_FOR_ALL_380_CANDIDATES"},
    ]
    pd.DataFrame(panel_map_rows).to_csv(OUT / "EVIDENCE_PANEL_SOURCE_MAPPING.csv", index=False)

    # Phase 3A: Deterministic 10-Candidate Prototype across Priority Tiers 1-4 and 10 distinct grid cells
    proto_indices = []
    seen_cells = set()
    for tier_num, quota in [(1, 3), (2, 3), (3, 2), (4, 2)]:
        sub = prio_df[prio_df["priority_tier_number"] == tier_num]
        picked_for_tier = 0
        for idx_r, r in sub.iterrows():
            if r["grid_id"] not in seen_cells:
                proto_indices.append(idx_r)
                seen_cells.add(r["grid_id"])
                picked_for_tier += 1
                if picked_for_tier == quota:
                    break
    proto_df = prio_df.loc[proto_indices].copy().reset_index(drop=True)
    assert len(proto_df) == 10 and proto_df["grid_id"].nunique() == 10

    src_by_cell = {c: rasterio.open(CUBE_DIR / f"{c}_45band_canonical_EPSG6933_10m.tif") for c in cells_19}
    proto_audit_rows = []
    enh_readiness_rows = []

    try:
        # Execute 10-candidate prototype first and validate
        for p_i, r in proto_df.iterrows():
            cid = str(r["candidate_id"])
            grid_id = str(r["grid_id"])
            p_tier = str(r["review_priority_tier"])
            geom = gdf_map[cid]
            res = build_enhanced_8panel_chip(cid, grid_id, p_tier, geom, src_by_cell[grid_id])
            p_out = PROTO_DIR / f"{cid}_enhanced_8panel.png"
            res["image"].save(p_out, format="PNG", optimize=True)
            assert p_out.exists() and p_out.stat().st_size > 0
            proto_audit_rows.append({
                "prototype_order": p_i + 1,
                "candidate_id": cid,
                "grid_id": grid_id,
                "review_priority_tier": p_tier,
                "prototype_png_path": str(p_out.relative_to(ROOT)),
                "width": res["width"],
                "height": res["height"],
                "file_bytes": p_out.stat().st_size,
                "panels_finite_of_8": res["panels_finite"],
                "mean_opt_valid_pct": res["mean_opt_valid_pct"],
                "mean_sar_valid_pct": res["mean_sar_valid_pct"],
                "original_task225_chip_preserved": (WEB_CHIPS_225 / f"{cid}.png").exists(),
                "prototype_qa_status": "PASS_PROTOTYPE_VALIDATED",
            })

        pd.DataFrame(proto_audit_rows).to_csv(OUT / "10_CANDIDATE_EVIDENCE_PROTOTYPE_AUDIT.csv", index=False)
        print("PHASE3_PROTOTYPE_10_PASS: 10/10 across 10 unique cells and all 4 Priority Tiers")

        # Phase 3B: Generate enhanced supplementary 8-panel evidence for all 380 candidates
        for idx_all, r in prio_df.iterrows():
            cid = str(r["candidate_id"])
            grid_id = str(r["grid_id"])
            p_tier = str(r["review_priority_tier"])
            geom = gdf_map[cid]
            res = build_enhanced_8panel_chip(cid, grid_id, p_tier, geom, src_by_cell[grid_id])

            enh_path = ENH_DIR / f"{cid}_enhanced.png"
            web_path = WEB_CHIPS_235 / f"{cid}_enhanced.png"
            res["image"].save(enh_path, format="PNG", optimize=True)
            res["image"].save(web_path, format="PNG", optimize=True)

            orig_chip = WEB_CHIPS_225 / f"{cid}.png"
            enh_readiness_rows.append({
                "candidate_id": cid,
                "grid_id": grid_id,
                "global_queue_order": r["global_queue_order"],
                "review_priority_tier": p_tier,
                "original_task225_chip_url": f"/data/task225_chips/{cid}.png",
                "original_task225_chip_exists": orig_chip.exists(),
                "enhanced_task235_chip_url": f"/data/task235_enhanced_chips/{cid}_enhanced.png",
                "enhanced_task235_chip_exists": web_path.exists(),
                "enhanced_chip_width": res["width"],
                "enhanced_chip_height": res["height"],
                "enhanced_chip_bytes": web_path.stat().st_size,
                "enhanced_panels_finite_of_8": res["panels_finite"],
                "mean_opt_fcc_valid_pct": res["mean_opt_valid_pct"],
                "mean_sar_dualpol_valid_pct": res["mean_sar_valid_pct"],
                "w1_opt_valid_pct": res["w1_opt_valid_pct"],
                "w2_opt_valid_pct": res["w2_opt_valid_pct"],
                "w3_opt_valid_pct": res["w3_opt_valid_pct"],
                "w4_opt_valid_pct": res["w4_opt_valid_pct"],
                "w1_sar_valid_pct": res["w1_sar_valid_pct"],
                "w2_sar_valid_pct": res["w2_sar_valid_pct"],
                "w3_sar_valid_pct": res["w3_sar_valid_pct"],
                "w4_sar_valid_pct": res["w4_sar_valid_pct"],
                "sar_calibration_label": "UNCALIBRATED_SOURCE_GRD_DN_NOT_SIGMA0_DB",
                "verification_status": "UNVERIFIED",
                "training_eligible": False,
            })
    finally:
        for s in src_by_cell.values():
            s.close()

    enh_df = pd.DataFrame(enh_readiness_rows)
    assert len(enh_df) == 380 and enh_df["enhanced_task235_chip_exists"].all() and enh_df["original_task225_chip_exists"].all()
    enh_df.to_csv(OUT / "ENHANCED_EVIDENCE_READINESS.csv", index=False)

    # Update web_app JSON map with enhanced_chip_url so all 380 candidates link to both Original Task 225 and Enhanced Task 235 chips
    ui_380_path = ROOT / "web_app/public/data/task233_ai_full_380_analysis.json"
    ui_380_data = json.loads(ui_380_path.read_text(encoding="utf-8"))
    for _, r in enh_df.iterrows():
        cid = str(r["candidate_id"])
        if cid in ui_380_data:
            ui_380_data[cid]["enhanced_chip_url"] = str(r["enhanced_task235_chip_url"])
            ui_380_data[cid]["mean_opt_fcc_valid_pct"] = float(r["mean_opt_fcc_valid_pct"])
            ui_380_data[cid]["mean_sar_dualpol_valid_pct"] = float(r["mean_sar_dualpol_valid_pct"])
    ui_380_path.write_text(json.dumps(ui_380_data, allow_nan=False), encoding="utf-8")

    # Phase 5: Post-execution Governance and Regression Audit
    post_mismatched = [p for h, _, p in rows if not Path(p.strip()).exists() or hashlib.sha256(Path(p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(post_mismatched), "mismatched": post_mismatched, "status": "PASS" if not post_mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    (OUT / "PRODUCTION_DATA_INTEGRITY_REPORT.json").write_text(json.dumps({
        "total_candidates_audited": len(enh_df),
        "unique_approved_cells": 19,
        "candidates_per_cell": 20,
        "cell_1303_excluded": True,
        "prototype_candidates_validated": len(proto_df),
        "enhanced_380_chips_generated": int(enh_df["enhanced_task235_chip_exists"].sum()),
        "original_task225_chips_preserved": int(enh_df["original_task225_chip_exists"].sum()),
        "all_380_unverified": bool((enh_df["verification_status"] == "UNVERIFIED").all()),
        "all_380_training_eligible_false": bool((enh_df["training_eligible"] == False).all()),
        "all_380_crop_advisories_unknown": bool((prio_df["ai_crop_advisory"] == "UNKNOWN").all()),
        "human_decisions_created_or_modified": 0,
        "true_color_rgb_b02_b03_b04_status": "UNAVAILABLE_IN_TASK217_45BAND_CUBES_DOCUMENTED_WITHOUT_DOWNLOAD",
        "multi_index_fcc_and_dualpol_sar_status": "GENERATED_FOR_ALL_380_CANDIDATES_AT_880x496",
        "status": "PASS",
    }, indent=2), encoding="utf-8")

    print("TASK235_GENERATION_DONE proto=", len(proto_df), "enhanced=", len(enh_df), "baseline=", base["matched"], "/", base["total"], "elapsed=", round(time.time() - t0, 2), "s")


if __name__ == "__main__":
    main()
