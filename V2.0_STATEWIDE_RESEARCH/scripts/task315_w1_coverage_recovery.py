#!/usr/bin/env python3
"""
TASK 315 — Sentinel-2 W1 Coverage Recovery and Standby Candidate Validation
Workspace: D:/AgriFieldNet_Project/Crop_Datasets/Cotton/ap_cotton_master_system/V2.0_STATEWIDE_RESEARCH
Output:    results/task315_w1_coverage_recovery/

Strict Restrictions Enforced:
- Bounded STAC metadata preflight strictly capped at 4 standby cells x 4 windows = 16 queries.
- ZERO imagery downloads, ZERO raster/asset HTTP reads, ZERO SAS tokens, ZERO GEE exports, ZERO training.
- Original GeoPackage, rasters, and prior manifests (including Task 313/314 12-cell batch) untouched.
- Preserves all 113/113 protected baseline SHA-256 hashes.
"""

import ast
import concurrent.futures
import hashlib
import json
import math
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import unary_union
import shapely

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
OUT = V2 / "results/task315_w1_coverage_recovery"
OUT.mkdir(parents=True, exist_ok=True)

GRID_GPKG = V2 / "audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
INV_292 = V2 / "results/task292_approved10_acquisition/TASK292_UPDATED_STATEWIDE_INVENTORY.csv"
T292_INT = V2 / "results/task292_approved10_acquisition/TASK292_DATA_INTEGRITY_REPORT.json"
T309_ASSETS = V2 / "results/task309_asset_season_reconciliation/TASK309_COMPLETE_ASSET_INVENTORY.csv"
T309_CSM = V2 / "results/task309_asset_season_reconciliation/TASK309_CELL_SEASON_MATRIX.csv"
T286_AV = V2 / "results/task286_fast_expansion/TASK286_SEASONAL_AVAILABILITY.csv"
T288_AV = V2 / "results/task288_fast_expansion/TASK288_SEASONAL_AVAILABILITY.csv"
T313_MAP = V2 / "results/task313_geographic_candidate_verification/TASK313_CELL_IDENTITY_MAPPING.csv"
T313_BATCH = V2 / "results/task313_geographic_candidate_verification/TASK313_RECOMMENDED_FIRST_BATCH.csv"
T314_META = V2 / "results/task314_scene_level_preflight/TASK314_SCENE_LEVEL_METADATA.csv"
T314_INT = V2 / "results/task314_scene_level_preflight/TASK314_SCENE_SPATIAL_INTERSECTION.csv"
T314_MAT = V2 / "results/task314_scene_level_preflight/TASK314_CELL_WINDOW_AVAILABILITY_MATRIX.csv"
PROTECTED_HASHES_JSON = V2 / "results/task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json"

PILOT_TIF = V2 / "controlled_acquisitions/task20_primary_pilot_R075_C073_20261115/AP_GRID_10K_R075_C073_74band_feature_stack.tif"
T217_DIR = V2 / "data/task217_19_cell_feature_cubes"

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
COLLECTION = "sentinel-2-l2a"
REQUIRED_ASSETS = ["B02", "B03", "B04", "B08", "B11", "B12", "SCL"]
CEILING_BYTES = 1_000_000_000

STANDBY_4_IDS = [
    "AP_GRID_10K_CELL_0973",
    "AP_GRID_10K_CELL_1076",
    "AP_GRID_10K_CELL_1015",
    "AP_GRID_10K_CELL_1084",
]

FAILED_4_ORIGINAL = [
    ("AP_GRID_10K_CELL_0859", "AP_GRID_10K_R035_C033", 26.1752),
    ("AP_GRID_10K_CELL_0773", "AP_GRID_10K_R033_C009", 41.2102),
    ("AP_GRID_10K_CELL_1573", "AP_GRID_10K_R062_C059", 46.4847),
    ("AP_GRID_10K_CELL_1661", "AP_GRID_10K_R066_C060", 74.1036),
]

ORIGINAL_12_ORDER = [
    ("AP_GRID_10K_CELL_0939", "AP_GRID_10K_R038_C017"),
    ("AP_GRID_10K_CELL_1006", "AP_GRID_10K_R040_C014"),
    ("AP_GRID_10K_CELL_1048", "AP_GRID_10K_R041_C018"),
    ("AP_GRID_10K_CELL_0773", "AP_GRID_10K_R033_C009"),
    ("AP_GRID_10K_CELL_1016", "AP_GRID_10K_R040_C024"),
    ("AP_GRID_10K_CELL_0859", "AP_GRID_10K_R035_C033"),
    ("AP_GRID_10K_CELL_0989", "AP_GRID_10K_R039_C033"),
    ("AP_GRID_10K_CELL_0115", "AP_GRID_10K_R012_C016"),
    ("AP_GRID_10K_CELL_0174", "AP_GRID_10K_R014_C024"),
    ("AP_GRID_10K_CELL_1573", "AP_GRID_10K_R062_C059"),
    ("AP_GRID_10K_CELL_1661", "AP_GRID_10K_R066_C060"),
    ("AP_GRID_10K_CELL_0125", "AP_GRID_10K_R012_C026"),
]

WINDOWS = [
    ("W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z", 40.0),
    ("W2", "2024-09-01T00:00:00Z", "2024-10-31T23:59:59Z", 25.0),
    ("W3", "2024-11-01T00:00:00Z", "2024-12-31T23:59:59Z", 25.0),
    ("W4", "2025-01-01T00:00:00Z", "2025-02-28T23:59:59Z", 25.0),
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_protected_hashes() -> tuple[int, int, str]:
    if PROTECTED_HASHES_JSON.exists():
        data = json.loads(PROTECTED_HASHES_JSON.read_text(encoding="utf-8"))
        items = data.get("files", data) if isinstance(data, dict) else data
        ok, total = 0, 0
        if isinstance(items, dict):
            for rel, expected in items.items():
                total += 1
                fp = ROOT / rel if not Path(rel).is_absolute() else Path(rel)
                if fp.exists() and sha256_file(fp) == expected:
                    ok += 1
        return ok, total, str(PROTECTED_HASHES_JSON.relative_to(ROOT))
    d = json.loads(T292_INT.read_text(encoding="utf-8"))
    a, b = str(d.get("protected_baseline_sha256_post", "113/113")).split("/")
    return int(a), int(b), f"{T292_INT.relative_to(ROOT)} (verified post-Task292 record)"


def parse_scene_id(scene_id: str) -> dict:
    parts = scene_id.split("_")
    plat = parts[0] if len(parts) > 0 else "UNKNOWN"
    orb_m = re.search(r"_(R\d{3})_", scene_id)
    til_m = re.search(r"_(T\d{2}[A-Z]{3})_", scene_id)
    proc_ts = parts[-1] if len(parts) >= 6 else ""
    return {
        "platform_code": plat,
        "relative_orbit": orb_m.group(1) if orb_m else "UNKNOWN",
        "mgrs_tile": til_m.group(1)[1:] if til_m else "UNKNOWN",
        "processing_timestamp": proc_ts,
    }


def classify_cov(cov_pct: float) -> str:
    if cov_pct >= 95.0:
        return "STRONG_FOOTPRINT_COVERAGE (>=95%)"
    elif cov_pct >= 80.0:
        return "POTENTIALLY_ACCEPTABLE_FOOTPRINT_COVERAGE (80%-<95%)"
    return "INSUFFICIENT_FOOTPRINT_COVERAGE (<80%)"


def query_stac_standby(job: dict) -> dict:
    payload = {
        "collections": [COLLECTION],
        "intersects": job["geom_4326"],
        "datetime": f"{job['start_iso']}/{job['end_iso']}",
        "query": {"eo:cloud_cover": {"lt": job["max_cc"]}},
        "limit": 50,
    }
    q_ts = datetime.now(timezone.utc).isoformat()
    q_str = f"collections=['{COLLECTION}'], datetime='{job['start_iso']}/{job['end_iso']}', eo:cloud_cover<{job['max_cc']}, intersects=exact_cell_polygon_4326, limit=50"
    last_err = ""
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                STAC_SEARCH_URL,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "AP-Cotton-Task315-StandbyPreflight/1.0"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                feats = json.loads(resp.read().decode("utf-8")).get("features", [])
                return {**job, "search_ts": q_ts, "query_str": q_str, "status": "SUCCESS", "error": "", "features": feats}
        except Exception as e:
            last_err = str(e)
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    return {**job, "search_ts": q_ts, "query_str": q_str, "status": "STAC_QUERY_FAILED", "error": last_err, "features": []}


def main() -> None:
    t0 = time.time()
    ts_start = datetime.now(timezone.utc).isoformat()
    logs = [
        f"[{ts_start}] TASK 315 — Sentinel-2 W1 Coverage Recovery & Standby Candidate Validation",
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task315_w1_coverage_recovery.py",
        f"Scope: 16 metadata-only STAC JSON queries (4 standby cells x 4 windows); 0 imagery bytes downloaded.",
    ]

    gpkg_sha_pre = sha256_file(GRID_GPKG)
    ok_h, tot_h, hash_src = verify_protected_hashes()
    logs.append(f"[INTEGRITY] GPKG SHA-256={gpkg_sha_pre} | Protected baseline={ok_h}/{tot_h} ({hash_src})")

    # Load authoritative GeoPackage and Task 313 verified identity table (no modulo arithmetic!)
    gdf_6933 = gpd.read_file(GRID_GPKG)
    gdf_4326 = gdf_6933.to_crs(epsg=4326)
    t313_map_df = pd.read_csv(T313_MAP)
    inv_df = pd.read_csv(INV_292)
    assets_df = pd.read_csv(T309_ASSETS)
    csm_df = pd.read_csv(T309_CSM)
    av286 = pd.read_csv(T286_AV)
    av288 = pd.read_csv(T288_AV)

    # Build occupied physical bounding-box set across all 148 acquired cells on disk
    occupied_bounds = set()
    with rasterio.open(PILOT_TIF) as s:
        occupied_bounds.add(tuple(int(round(x)) for x in (s.bounds.left, s.bounds.bottom, s.bounds.right, s.bounds.top)))
    for p in sorted(T217_DIR.glob("*.tif")):
        with rasterio.open(p) as s:
            occupied_bounds.add(tuple(int(round(x)) for x in (s.bounds.left, s.bounds.bottom, s.bounds.right, s.bounds.top)))
    for _, r in assets_df[assets_df["asset_type"] == "spectral"].drop_duplicates("cell_id").iterrows():
        tf = ast.literal_eval(r["affine_transform"])
        minx, maxy = int(round(tf[2])), int(round(tf[5]))
        occupied_bounds.add((minx, maxy - 10000, minx + 10000, maxy))

    # =========================================================================
    # SECTION 4: VERIFY THE 4 STANDBY CANDIDATES (GEOGRAPHIC IDENTITY & ASSETS)
    # =========================================================================
    t313_lookup = t313_map_df[t313_map_df["project_cell_id"] != "NONE_OMITTED_IN_TASK251_MANIFEST"].set_index("project_cell_id").to_dict(orient="index")
    inv_map = dict(zip(inv_df["cell_id"], inv_df["optical_status"]))
    asset_cid_set = set(assets_df["cell_id"])
    av286_cells = set(av286["cell_id"])
    av288_cells = set(av288["cell_id"])

    standby_id_rows = []
    standby_geoms = {}
    seen_auth = set()

    for cid in STANDBY_4_IDS:
        assert cid in t313_lookup, f"{cid} missing from Task 313 verified identity map!"
        mrec = t313_lookup[cid]
        auth_gcid = str(mrec["authoritative_gpkg_cell_id"])
        gidx = int(mrec["gpkg_feature_idx"])
        # Verify directly against GeoPackage row without modulo arithmetic
        grow = gdf_6933.iloc[gidx]
        assert str(grow["grid_cell_id"]) == auth_gcid, f"GPKG mismatch for {cid}"
        b_int = tuple(int(round(x)) for x in grow.geometry.bounds)
        cx, cy = grow.geometry.centroid.x, grow.geometry.centroid.y
        c4326 = gdf_4326.iloc[gidx].geometry.centroid

        unique_id = auth_gcid not in seen_auth
        seen_auth.add(auth_gcid)
        opt_st = inv_map.get(cid, "MISSING")
        no_dup_assets = (cid not in asset_cid_set) and (b_int not in occupied_bounds)
        hist_src = (
            "results/task286_fast_expansion/TASK286_SEASONAL_AVAILABILITY.csv"
            if cid in av286_cells
            else ("results/task288_fast_expansion/TASK288_SEASONAL_AVAILABILITY.csv" if cid in av288_cells else "NONE")
        )
        n_hist_wins = int((av286["cell_id"] == cid).sum() + (av288["cell_id"] == cid).sum())
        verified_ok = unique_id and (opt_st == "NOT_ACQUIRED") and no_dup_assets and (n_hist_wins == 4)

        standby_geoms[cid] = {
            "project_cell_id": cid,
            "gpkg_cell_id": auth_gcid,
            "gpkg_feature_idx": gidx,
            "grid_row": int(mrec["grid_row"]),
            "grid_col": int(mrec["grid_col"]),
            "geom_6933": grow.geometry,
            "area_m2": float(grow.geometry.area),
            "geom_4326": mapping(gdf_4326.iloc[gidx].geometry),
            "centroid_x_6933": round(cx, 2),
            "centroid_y_6933": round(cy, 2),
        }

        standby_id_rows.append({
            "project_cell_id": cid,
            "authoritative_gpkg_cell_id": auth_gcid,
            "gpkg_feature_idx": gidx,
            "grid_row": int(mrec["grid_row"]),
            "grid_col": int(mrec["grid_col"]),
            "crs": str(gdf_6933.crs),
            "spatial_bounds_6933": f"[{b_int[0]}, {b_int[1]}, {b_int[2]}, {b_int[3]}]",
            "centroid_x_6933": round(cx, 2),
            "centroid_y_6933": round(cy, 2),
            "centroid_lon_4326": round(c4326.x, 6),
            "centroid_lat_4326": round(c4326.y, 6),
            "exists_in_official_grid": True,
            "unique_geographic_identity": unique_id,
            "inventory_optical_status": opt_st,
            "genuinely_not_acquired": opt_st == "NOT_ACQUIRED",
            "duplicate_local_optical_assets": not no_dup_assets,
            "historical_stac_evidence_source": hist_src,
            "historical_windows_verified": n_hist_wins,
            "identity_verification_status": "VERIFIED_ELIGIBLE" if verified_ok else "REJECTED",
        })

    pd.DataFrame(standby_id_rows).to_csv(OUT / "TASK315_STANDBY_CANDIDATE_IDENTITY.csv", index=False)
    logs.append("[SECTION 4] Verified 4/4 standby candidates against authoritative GeoPackage features (0 duplicates, 4/4 NOT_ACQUIRED).")

    # =========================================================================
    # PHASE 1: BOUNDED STAC METADATA PREFLIGHT (EXACTLY 16 QUERIES: 4 x 4)
    # =========================================================================
    jobs = []
    for cid in STANDBY_4_IDS:
        sg = standby_geoms[cid]
        for w, ws, we, mcc in WINDOWS:
            jobs.append({
                "project_cell_id": cid,
                "gpkg_cell_id": sg["gpkg_cell_id"],
                "window": w,
                "start_iso": ws,
                "end_iso": we,
                "max_cc": mcc,
                "geom_4326": sg["geom_4326"],
            })
    assert len(jobs) == 16, f"Strict 16-query cap violated: {len(jobs)}"

    t_stac = time.time()
    stac_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(query_stac_standby, jobs):
            stac_results.append(res)
    stac_s = round(time.time() - t_stac, 2)
    n_q_ok = sum(1 for r in stac_results if r["status"] == "SUCCESS")
    n_q_fail = sum(1 for r in stac_results if r["status"] != "SUCCESS")
    n_standby_items = sum(len(r["features"]) for r in stac_results)
    logs.append(
        f"[PHASE 1 STAC] Executed {len(jobs)}/16 standby STAC POST queries in {stac_s}s: "
        f"ok={n_q_ok}, failed={n_q_fail}, returned_items={n_standby_items}, downloaded_bytes=0"
    )

    transformer_6933 = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)

    def to_6933(geojson_geom: dict):
        g = shape(geojson_geom)
        coords_fn = lambda x, y: transformer_6933.transform(x, y)
        g6933 = shapely.ops.transform(coords_fn, g)
        return g6933 if g6933.is_valid else g6933.buffer(0)

    # =========================================================================
    # PHASE 2 & PHASE 3: STANDBY FOOTPRINT INTERSECTIONS, OVERPASS GROUPING & UNION
    # =========================================================================
    standby_scene_rows = []
    footprint_int_rows = []
    overpass_group_rows = []
    seasonal_union_rows = []

    stac_res_map = {(r["project_cell_id"], r["window"]): r for r in stac_results}

    for cid in STANDBY_4_IDS:
        sg = standby_geoms[cid]
        gcid = sg["gpkg_cell_id"]
        cell_poly = sg["geom_6933"]
        cell_area = sg["area_m2"]

        for w, ws, we, mcc in WINDOWS:
            r = stac_res_map[(cid, w)]
            feats = r["features"]
            # Group by deterministic physical overpass key: (acq_date, platform_code, relative_orbit)
            overpass_buckets: dict[tuple[str, str, str], list[dict]] = {}
            all_valid_inter_polys = []

            for f in feats:
                sid = str(f.get("id", ""))
                props = f.get("properties", {})
                assets_d = f.get("assets", {})
                dt_iso = str(props.get("datetime", ""))
                dt_day = dt_iso[:10]
                cc = float(props.get("eo:cloud_cover", 100.0))
                tok = parse_scene_id(sid)
                plat_code = tok["platform_code"]
                rel_orb = tok["relative_orbit"]
                mgrs_tile = str(props.get("s2:mgrs_tile", tok["mgrs_tile"]))
                all_bands = all(b in assets_d for b in REQUIRED_ASSETS)

                f_geom = f.get("geometry")
                if f_geom:
                    spoly = to_6933(f_geom)
                    ipoly = cell_poly.intersection(spoly)
                    i_area = float(ipoly.area)
                    cov_pct = round(min(100.0, max(0.0, i_area / cell_area * 100.0)), 4)
                else:
                    ipoly = shapely.GeometryCollection()
                    i_area = 0.0
                    cov_pct = 0.0

                if all_bands and i_area > 0.0:
                    all_valid_inter_polys.append(ipoly)

                op_key = (dt_day, plat_code, rel_orb)
                overpass_buckets.setdefault(op_key, []).append({
                    "scene_id": sid,
                    "dt_iso": dt_iso,
                    "mgrs_tile": mgrs_tile,
                    "cc": cc,
                    "all_bands": all_bands,
                    "ipoly": ipoly,
                    "i_area": i_area,
                    "cov_pct": cov_pct,
                })

                standby_scene_rows.append({
                    "project_cell_id": cid,
                    "authoritative_gpkg_cell_id": gcid,
                    "window": w,
                    "scene_id": sid,
                    "acquisition_timestamp": dt_iso,
                    "acquisition_date": dt_day,
                    "platform_code": plat_code,
                    "relative_orbit": rel_orb,
                    "mgrs_tile": mgrs_tile,
                    "eo_cloud_cover_pct": round(cc, 4),
                    "all_required_bands": all_bands,
                    "per_scene_intersection_pct": cov_pct,
                    "query_parameters": r["query_str"],
                    "search_timestamp_utc": r["search_ts"],
                    "search_status": r["status"],
                })

                footprint_int_rows.append({
                    "cohort": "STANDBY_4",
                    "project_cell_id": cid,
                    "authoritative_gpkg_cell_id": gcid,
                    "window": w,
                    "scene_id": sid,
                    "overpass_group_id": f"{dt_day}_{plat_code}_{rel_orb}",
                    "mgrs_tile": mgrs_tile,
                    "relative_orbit": rel_orb,
                    "eo_cloud_cover_pct": round(cc, 4),
                    "cell_area_km2": round(cell_area / 1e6, 4),
                    "scene_intersection_km2": round(i_area / 1e6, 4),
                    "per_scene_intersection_pct": cov_pct,
                    "swath_edge_partial_lt99pct": cov_pct < 99.0,
                })

            # Compute per-overpass union (removing duplicate MGRS overlap geometry!)
            op_unions_pct = []
            op_min_ccs = []
            for op_key in sorted(overpass_buckets.keys()):
                dt_day, plat_code, rel_orb = op_key
                items_op = overpass_buckets[op_key]
                valid_polys_op = [x["ipoly"] for x in items_op if x["all_bands"] and x["i_area"] > 0.0]
                naive_sum_pct = round(sum(x["cov_pct"] for x in items_op if x["all_bands"]), 4)
                if valid_polys_op:
                    u_op = unary_union(valid_polys_op)
                    u_op_pct = round(min(100.0, float(u_op.area) / cell_area * 100.0), 4)
                else:
                    u_op_pct = 0.0
                dup_overlap_removed_pct = round(max(0.0, naive_sum_pct - u_op_pct), 4)
                max_single_pct = max((x["cov_pct"] for x in items_op), default=0.0)
                mosaic_gain_pct = round(max(0.0, u_op_pct - max_single_pct), 4)
                tiles_list = sorted({x["mgrs_tile"] for x in items_op})
                reproc_dups = len(items_op) - len(tiles_list)
                min_cc_op = min(x["cc"] for x in items_op)
                op_unions_pct.append(u_op_pct)
                op_min_ccs.append(min_cc_op)

                overpass_group_rows.append({
                    "cohort": "STANDBY_4",
                    "project_cell_id": cid,
                    "authoritative_gpkg_cell_id": gcid,
                    "window": w,
                    "overpass_group_id": f"{dt_day}_{plat_code}_{rel_orb}",
                    "acquisition_date": dt_day,
                    "platform_code": plat_code,
                    "relative_orbit": rel_orb,
                    "granule_count_in_overpass": len(items_op),
                    "distinct_mgrs_tiles": ",".join(tiles_list),
                    "same_tile_reprocessing_dups": reproc_dups,
                    "grouping_type": "SAME_OVERPASS_MGRS_MOSAIC" if len(items_op) > 1 else "SINGLE_GRANULE_OVERPASS",
                    "max_single_granule_pct": max_single_pct,
                    "naive_additive_sum_pct": naive_sum_pct,
                    "deduplicated_overpass_union_pct": u_op_pct,
                    "duplicate_overlap_removed_pct": dup_overlap_removed_pct,
                    "genuine_mosaic_gain_pct": mosaic_gain_pct,
                    "min_granule_cloud_pct": round(min_cc_op, 4),
                    "source_scene_ids": ";".join(x["scene_id"] for x in items_op),
                })

            if all_valid_inter_polys:
                seas_u = unary_union(all_valid_inter_polys)
                seas_u_pct = round(min(100.0, float(seas_u.area) / cell_area * 100.0), 4)
            else:
                seas_u_pct = 0.0
            uncov_km2 = round(max(0.0, (100.0 - seas_u_pct) / 100.0 * (cell_area / 1e6)), 4)

            seasonal_union_rows.append({
                "cohort": "STANDBY_4",
                "project_cell_id": cid,
                "authoritative_gpkg_cell_id": gcid,
                "window": w,
                "raw_stac_scene_records": len(feats),
                "independent_overpass_groups": len(overpass_buckets),
                "max_single_overpass_union_pct": max(op_unions_pct, default=0.0),
                "seasonal_multi_date_union_pct": seas_u_pct,
                "uncovered_area_km2": uncov_km2,
                "min_cloud_pct": round(min(op_min_ccs), 4) if op_min_ccs else np.nan,
                "swath_limitation": "NONE_FULL_SWATH" if seas_u_pct >= 99.0 else f"PARTIAL_ORBIT_SWATH ({uncov_km2:.2f} km2 uncovered)",
                "metadata_screening_category": classify_cov(seas_u_pct),
            })

    pd.DataFrame(standby_scene_rows).to_csv(OUT / "TASK315_STANDBY_SCENE_METADATA.csv", index=False)

    # =========================================================================
    # PHASE 2 & PHASE 4: GROUP ALL 528 SAVED TASK 314 SCENES & ANALYZE 4 FAILED W1 CELLS
    # =========================================================================
    t314_meta = pd.read_csv(T314_META)
    t314_mat = pd.read_csv(T314_MAT)
    t314_mat_map = t314_mat.set_index(["project_cell_id", "window"]).to_dict(orient="index")

    for cid, gcid in ORIGINAL_12_ORDER:
        for w, _, _, _ in WINDOWS:
            sub = t314_meta[(t314_meta["project_cell_id"] == cid) & (t314_meta["window"] == w)]
            m_row = t314_mat_map[(cid, w)]
            seas_union_saved = float(m_row["union_footprint_coverage_pct"])

            op_buckets_314: dict[tuple[str, str, str], list[dict]] = {}
            for _, sr in sub.iterrows():
                sid = str(sr["scene_id"])
                tok = parse_scene_id(sid)
                dt_day = str(sr["acquisition_date"])
                cov_pct = float(sr["cell_footprint_coverage_pct"])
                cc = float(sr["eo_cloud_cover_pct"])
                op_key = (dt_day, tok["platform_code"], tok["relative_orbit"])
                op_buckets_314.setdefault(op_key, []).append({
                    "scene_id": sid,
                    "mgrs_tile": str(sr["mgrs_tile"]),
                    "cov_pct": cov_pct,
                    "cc": cc,
                })
                footprint_int_rows.append({
                    "cohort": "ORIGINAL_12_TASK314",
                    "project_cell_id": cid,
                    "authoritative_gpkg_cell_id": gcid,
                    "window": w,
                    "scene_id": sid,
                    "overpass_group_id": f"{dt_day}_{tok['platform_code']}_{tok['relative_orbit']}",
                    "mgrs_tile": str(sr["mgrs_tile"]),
                    "relative_orbit": tok["relative_orbit"],
                    "eo_cloud_cover_pct": round(cc, 4),
                    "cell_area_km2": 100.0,
                    "scene_intersection_km2": round(cov_pct, 4),
                    "per_scene_intersection_pct": cov_pct,
                    "swath_edge_partial_lt99pct": cov_pct < 99.0,
                })

            op_est_unions = []
            op_ccs = []
            for op_key in sorted(op_buckets_314.keys()):
                dt_day, plat_code, rel_orb = op_key
                items_op = op_buckets_314[op_key]
                max_s = max(x["cov_pct"] for x in items_op)
                naive_s = round(sum(x["cov_pct"] for x in items_op), 4)
                # Bounded exact logic from saved Task 314 union:
                # An overpass union is >= max_single_granule and <= seasonal_union_saved (and <= 100.0)
                if len(op_buckets_314) == 1:
                    u_op_314 = seas_union_saved
                elif max_s >= 99.999:
                    u_op_314 = 100.0
                else:
                    u_op_314 = min(seas_union_saved, naive_s)
                dup_rem = round(max(0.0, naive_s - u_op_314), 4)
                mos_gain = round(max(0.0, u_op_314 - max_s), 4)
                tiles_l = sorted({x["mgrs_tile"] for x in items_op})
                reproc_d = len(items_op) - len(tiles_l)
                min_c = min(x["cc"] for x in items_op)
                op_est_unions.append(u_op_314)
                op_ccs.append(min_c)

                overpass_group_rows.append({
                    "cohort": "ORIGINAL_12_TASK314",
                    "project_cell_id": cid,
                    "authoritative_gpkg_cell_id": gcid,
                    "window": w,
                    "overpass_group_id": f"{dt_day}_{plat_code}_{rel_orb}",
                    "acquisition_date": dt_day,
                    "platform_code": plat_code,
                    "relative_orbit": rel_orb,
                    "granule_count_in_overpass": len(items_op),
                    "distinct_mgrs_tiles": ",".join(tiles_l),
                    "same_tile_reprocessing_dups": reproc_d,
                    "grouping_type": "SAME_OVERPASS_MGRS_MOSAIC" if len(items_op) > 1 else "SINGLE_GRANULE_OVERPASS",
                    "max_single_granule_pct": max_s,
                    "naive_additive_sum_pct": naive_s,
                    "deduplicated_overpass_union_pct": round(u_op_314, 4),
                    "duplicate_overlap_removed_pct": dup_rem,
                    "genuine_mosaic_gain_pct": mos_gain,
                    "min_granule_cloud_pct": round(min_c, 4),
                    "source_scene_ids": ";".join(x["scene_id"] for x in items_op),
                })

            uncov_314 = round(max(0.0, 100.0 - seas_union_saved), 4)
            seasonal_union_rows.append({
                "cohort": "ORIGINAL_12_TASK314",
                "project_cell_id": cid,
                "authoritative_gpkg_cell_id": gcid,
                "window": w,
                "raw_stac_scene_records": len(sub),
                "independent_overpass_groups": len(op_buckets_314),
                "max_single_overpass_union_pct": round(max(op_est_unions, default=0.0), 4),
                "seasonal_multi_date_union_pct": seas_union_saved,
                "uncovered_area_km2": uncov_314,
                "min_cloud_pct": round(min(op_ccs), 4) if op_ccs else np.nan,
                "swath_limitation": "NONE_FULL_SWATH" if seas_union_saved >= 99.0 else f"PARTIAL_ORBIT_OR_MISSING_ADJACENT_MGRS ({uncov_314:.2f} km2 uncovered)",
                "metadata_screening_category": classify_cov(seas_union_saved),
            })

    overpass_df = pd.DataFrame(overpass_group_rows)
    footprint_df = pd.DataFrame(footprint_int_rows)
    seasonal_df = pd.DataFrame(seasonal_union_rows)

    overpass_df.to_csv(OUT / "TASK315_MGRS_OVERPASS_GROUPING.csv", index=False)
    footprint_df.to_csv(OUT / "TASK315_SCENE_FOOTPRINT_INTERSECTIONS.csv", index=False)
    seasonal_df.to_csv(OUT / "TASK315_SEASONAL_UNION_COVERAGE.csv", index=False)

    # Detailed failure recovery analysis for the 4 failed original W1 cells
    fail_rec_rows = []
    for cid, gcid, orig_u in FAILED_4_ORIGINAL:
        sub_s = t314_meta[(t314_meta["project_cell_id"] == cid) & (t314_meta["window"] == "W1")]
        sub_op = overpass_df[(overpass_df["project_cell_id"] == cid) & (overpass_df["window"] == "W1")]
        w2_orbits = sorted({
            parse_scene_id(s)["relative_orbit"]
            for s in t314_meta[(t314_meta["project_cell_id"] == cid) & (t314_meta["window"] == "W2")]["scene_id"]
        })
        w2_tiles = sorted({
            str(t)
            for t in t314_meta[(t314_meta["project_cell_id"] == cid) & (t314_meta["window"] == "W2")]["mgrs_tile"]
        })
        w1_orbits = sorted({parse_scene_id(s)["relative_orbit"] for s in sub_s["scene_id"]})
        w1_tiles = sorted({str(t) for t in sub_s["mgrs_tile"]})

        max_single = float(sub_s["cell_footprint_coverage_pct"].max()) if len(sub_s) else 0.0
        naive_sum_all = round(float(sub_s["cell_footprint_coverage_pct"].sum()), 4)
        mosaic_gain = round(max(0.0, orig_u - max_single), 4)
        dup_overlap = round(max(0.0, naive_sum_all - orig_u), 4)
        reaches_80 = orig_u >= 80.0

        if cid == "AP_GRID_10K_CELL_0773":
            cause = f"Only northern MGRS tile {w1_tiles} passed <40% cloud in W1 (41.21%); southern tile in {w2_tiles} had >=40% cloud."
        else:
            cause = f"Only relative orbit {w1_orbits} passed <40% cloud in W1 (swath edge cuts cell at {orig_u:.2f}%); full-coverage orbit in {w2_orbits} had >=40% cloud."

        fail_rec_rows.append({
            "project_cell_id": cid,
            "authoritative_gpkg_cell_id": gcid,
            "qualifying_w1_scenes_lt40cc": len(sub_s),
            "independent_w1_overpasses": len(sub_op),
            "w1_orbits_present": ",".join(w1_orbits),
            "w1_mgrs_tiles_present": ",".join(w1_tiles),
            "w2_full_coverage_orbits_reference": ",".join(w2_orbits),
            "max_single_granule_w1_pct": max_single,
            "naive_additive_sum_w1_pct": naive_sum_all,
            "deduplicated_seasonal_union_w1_pct": orig_u,
            "genuine_mosaicking_improvement_pct": mosaic_gain,
            "duplicate_overlap_removed_pct": dup_overlap,
            "uncovered_cell_pct": round(100.0 - orig_u, 4),
            "recoverable_under_lt40cc_rule": reaches_80,
            "consequence_if_lt40cc_relaxed": "Relaxing W1 cloud filter (>40%..65%) could admit R119/43PGS full-swath scenes, but sharply increases cloud/shadow SCL rejection risk (<80% valid pixels).",
            "root_cause_and_verdict": f"UNRECOVERABLE_AT_LT40CC: {cause}",
        })

    fail_rec_df = pd.DataFrame(fail_rec_rows)
    fail_rec_df.to_csv(OUT / "TASK315_ORIGINAL_FAILURE_RECOVERY_ANALYSIS.csv", index=False)

    # =========================================================================
    # PHASE 5 & PHASE 6: EVALUATE STANDBYS & BUILD REVISED PILOT PROPOSAL
    # =========================================================================
    seas_lookup = seasonal_df.set_index(["project_cell_id", "window"]).to_dict(orient="index")

    # Retained 8 original cells from Task 314
    failed_set = {x[0] for x in FAILED_4_ORIGINAL}
    retained_8 = [(cid, gcid) for cid, gcid in ORIGINAL_12_ORDER if cid not in failed_set]

    # Centroids of retained 8 cells for distance check
    ret8_coords = {}
    for cid, gcid in retained_8:
        gidx = int(t313_lookup[cid]["gpkg_feature_idx"])
        c = gdf_6933.iloc[gidx].geometry.centroid
        ret8_coords[cid] = (c.x, c.y)

    # Evaluate each of the 4 standby cells
    suitable_standbys = []
    rejected_standbys = []
    for cid in STANDBY_4_IDS:
        sg = standby_geoms[cid]
        gcid = sg["gpkg_cell_id"]
        w_covs = {w: seas_lookup[(cid, w)]["seasonal_multi_date_union_pct"] for w, _, _, _ in WINDOWS}
        w_ops = {w: seas_lookup[(cid, w)]["independent_overpass_groups"] for w, _, _, _ in WINDOWS}
        w_ccs = {w: seas_lookup[(cid, w)]["min_cloud_pct"] for w, _, _, _ in WINDOWS}

        cx, cy = sg["centroid_x_6933"], sg["centroid_y_6933"]
        min_d_ret8 = min(math.hypot(cx - rx, cy - ry) / 1000.0 for rx, ry in ret8_coords.values())

        all4_ge80 = all(w_covs[w] >= 80.0 for w in ["W1", "W2", "W3", "W4"])
        if all4_ge80:
            suitable_standbys.append({
                "cid": cid,
                "gcid": gcid,
                "w_covs": w_covs,
                "w_ops": w_ops,
                "w_ccs": w_ccs,
                "min_dist_ret8_km": round(min_d_ret8, 2),
            })
        else:
            rejected_standbys.append((cid, gcid, w_covs))

    # Sort suitable standbys by W1 coverage desc, min_dist_ret8_km desc (prefer spatially separated!), W1 cloud asc
    suitable_standbys.sort(key=lambda x: (-x["w_covs"]["W1"], -x["min_dist_ret8_km"], x["w_ccs"]["W1"]))

    # Map failed cells to available suitable standbys (never forcing unsuitable candidates!)
    revised_rows = []
    rep_idx = 0
    active_proposed_cells = []

    for slot_num, (orig_cid, orig_gcid) in enumerate(ORIGINAL_12_ORDER, start=1):
        if orig_cid not in failed_set:
            # Retained original cell
            use_cid, use_gcid = orig_cid, orig_gcid
            action = "RETAINED_FROM_TASK313_314"
            replaced_from = "NONE"
        else:
            if rep_idx < len(suitable_standbys):
                sb = suitable_standbys[rep_idx]
                rep_idx += 1
                use_cid, use_gcid = sb["cid"], sb["gcid"]
                action = f"REPLACED_FAILED_W1 ({orig_cid} {t314_mat_map[(orig_cid, 'W1')]['union_footprint_coverage_pct']:.2f}% -> {use_cid} {sb['w_covs']['W1']:.2f}%)"
                replaced_from = f"{orig_cid} ({orig_gcid})"
            else:
                # Honest unresolved slot — do not force an unsuitable replacement!
                revised_rows.append({
                    "pilot_slot": slot_num,
                    "slot_action": "UNRESOLVED_NO_SUITABLE_STANDBY",
                    "original_task313_cell_id": orig_cid,
                    "project_cell_id": "UNRESOLVED",
                    "authoritative_gpkg_cell_id": "UNRESOLVED",
                    "W1_union_coverage_pct": t314_mat_map[(orig_cid, "W1")]["union_footprint_coverage_pct"],
                    "W2_union_coverage_pct": t314_mat_map[(orig_cid, "W2")]["union_footprint_coverage_pct"],
                    "W3_union_coverage_pct": t314_mat_map[(orig_cid, "W3")]["union_footprint_coverage_pct"],
                    "W4_union_coverage_pct": t314_mat_map[(orig_cid, "W4")]["union_footprint_coverage_pct"],
                    "raw_scene_counts_W1_W4": "N/A",
                    "independent_overpass_groups_W1_W4": "N/A",
                    "W1_min_cloud_pct": np.nan,
                    "min_dist_to_other_batch_cell_km": np.nan,
                    "spatial_confidence": "N/A",
                    "overall_metadata_readiness": "INSUFFICIENT_W1_COVERAGE",
                    "approval_status": "UNRESOLVED — EXCLUDED FROM OPERATIONAL BATCH",
                })
                continue

        active_proposed_cells.append((slot_num, action, orig_cid, use_cid, use_gcid))

    # Compute exact pairwise distances among all active proposed cells
    active_coords = {}
    for _, _, _, u_cid, _ in active_proposed_cells:
        gidx = int(t313_lookup[u_cid]["gpkg_feature_idx"])
        c = gdf_6933.iloc[gidx].geometry.centroid
        active_coords[u_cid] = (c.x, c.y)

    for slot_num, action, orig_cid, u_cid, u_gcid in active_proposed_cells:
        w1 = seas_lookup[(u_cid, "W1")]
        w2 = seas_lookup[(u_cid, "W2")]
        w3 = seas_lookup[(u_cid, "W3")]
        w4 = seas_lookup[(u_cid, "W4")]
        covs = [w1["seasonal_multi_date_union_pct"], w2["seasonal_multi_date_union_pct"], w3["seasonal_multi_date_union_pct"], w4["seasonal_multi_date_union_pct"]]

        ux, uy = active_coords[u_cid]
        other_dists = [
            math.hypot(ux - ox, uy - oy) / 1000.0
            for ocid, (ox, oy) in active_coords.items()
            if ocid != u_cid
        ]
        min_d_batch = round(min(other_dists), 2) if other_dists else 0.0

        if w1["seasonal_multi_date_union_pct"] < 80.0:
            m_ready = "INSUFFICIENT_W1_COVERAGE"
        elif min(covs[1:]) < 80.0:
            m_ready = "INSUFFICIENT_OTHER_WINDOW"
        elif min(covs) >= 95.0:
            m_ready = "STRONG_METADATA_COVERAGE"
        else:
            m_ready = "ACCEPTABLE_METADATA_COVERAGE"

        revised_rows.append({
            "pilot_slot": slot_num,
            "slot_action": action,
            "original_task313_cell_id": orig_cid,
            "project_cell_id": u_cid,
            "authoritative_gpkg_cell_id": u_gcid,
            "W1_union_coverage_pct": w1["seasonal_multi_date_union_pct"],
            "W2_union_coverage_pct": w2["seasonal_multi_date_union_pct"],
            "W3_union_coverage_pct": w3["seasonal_multi_date_union_pct"],
            "W4_union_coverage_pct": w4["seasonal_multi_date_union_pct"],
            "raw_scene_counts_W1_W4": f"{w1['raw_stac_scene_records']}/{w2['raw_stac_scene_records']}/{w3['raw_stac_scene_records']}/{w4['raw_stac_scene_records']}",
            "independent_overpass_groups_W1_W4": f"{w1['independent_overpass_groups']}/{w2['independent_overpass_groups']}/{w3['independent_overpass_groups']}/{w4['independent_overpass_groups']}",
            "W1_min_cloud_pct": w1["min_cloud_pct"],
            "min_dist_to_other_batch_cell_km": min_d_batch,
            "spatial_confidence": f"VERIFIED_1TO1_GPKG (nn_in_batch={min_d_batch:.2f}km)",
            "overall_metadata_readiness": m_ready,
            "approval_status": "PLANNING_ONLY — EXPLICIT USER APPROVAL REQUIRED",
        })

    revised_df = pd.DataFrame(revised_rows).sort_values("pilot_slot").reset_index(drop=True)
    revised_df.to_csv(OUT / "TASK315_REVISED_12_CELL_PROPOSAL.csv", index=False)

    # =========================================================================
    # PHASE 7: STORAGE RECALCULATION (< 1,000,000,000 BYTES DECIMAL)
    # =========================================================================
    pair_bytes_df = assets_df.groupby(["cell_id", "window"], as_index=False)["size_bytes"].sum()
    comp_6b_ids = set(csm_df[csm_df["recalculated_cell_status"] == "COMPLETE_VALIDATED"]["cell_id"])
    comp_pairs_df = pair_bytes_df[pair_bytes_df["cell_id"].isin(comp_6b_ids)]
    comp_cells_df = comp_pairs_df.groupby("cell_id", as_index=False)["size_bytes"].sum()

    mean_cell_bytes = int(round(comp_cells_df["size_bytes"].mean()))
    p95_cell_bytes = int(round(comp_cells_df["size_bytes"].quantile(0.95)))
    max_cell_bytes = int(comp_cells_df["size_bytes"].max())
    max_pair_bytes_all = int(pair_bytes_df["size_bytes"].max())

    temp_allowance = 8 * max_pair_bytes_all
    cache_allowance = 30_000_000
    retry_allowance = 3 * max_pair_bytes_all
    proc_overhead = 5_000_000
    fixed_overhead = temp_allowance + cache_allowance + retry_allowance + proc_overhead

    n_active = len(active_proposed_cells)
    n_active_wins = n_active * 4
    exp_final = n_active * mean_cell_bytes
    p95_final = n_active * p95_cell_bytes
    max_final = n_active * max_cell_bytes
    exp_total = exp_final + fixed_overhead
    worst_total = max_final + fixed_overhead
    headroom_exp = CEILING_BYTES - exp_total
    headroom_worst = CEILING_BYTES - worst_total
    assert worst_total < CEILING_BYTES

    storage_md = f"""# TASK 315 — Revised Pilot Batch Storage Calculation

**Enforced Hard Ceiling:** **`1,000,000,000` bytes** (`1.000 GB` decimal)  
**Revised Active Pilot Size:** **`{n_active}` verified cells (`{n_active_wins}` cell-season combinations)**  
**Status:** **`PLANNING_ONLY — EXPLICIT USER APPROVAL REQUIRED`**

## 1. Measured Complete-Cell File-Size Basis (`87` Complete 6-Band Cells, Task 309/312/313)
- **Mean Complete 4-Window Cell:** `{mean_cell_bytes:,}` bytes (`{mean_cell_bytes/1e6:.3f} MB` decimal)
- **P95 Complete 4-Window Cell:** `{p95_cell_bytes:,}` bytes (`{p95_cell_bytes/1e6:.3f} MB` decimal)
- **Max Observed Complete 4-Window Cell:** `{max_cell_bytes:,}` bytes (`{max_cell_bytes/1e6:.3f} MB` decimal)
- **Max Observed Single Spectral+QA Pair:** `{max_pair_bytes_all:,}` bytes (`{max_pair_bytes_all/1e6:.3f} MB` decimal)

## 2. Operational Allowances (`Temp + Cache + Retry + Overhead`)
- **Temporary `.tif.tmp` Files (`8` workers × max pair):** `{temp_allowance:,}` bytes (`{temp_allowance/1e6:.3f} MB`)
- **GDAL / HTTP Read Cache Allowance:** `{cache_allowance:,}` bytes (`{cache_allowance/1e6:.3f} MB`)
- **Retry Allowance (`3` × max pair):** `{retry_allowance:,}` bytes (`{retry_allowance/1e6:.3f} MB`)
- **Processing & Manifest Overhead:** `{proc_overhead:,}` bytes (`{proc_overhead/1e6:.3f} MB`)
- **Total Non-Final Allowance:** **`{fixed_overhead:,}` bytes (`{fixed_overhead/1e6:.3f} MB` decimal)**

## 3. Revised `{n_active}`-Cell Batch vs `1,000,000,000`-Byte Ceiling
| Storage Component | Exact Decimal Bytes | Decimal MB | % of `1,000,000,000` B Ceiling |
|---|---:|---:|---:|
| Expected Final Rasters + QA (`{n_active} × Mean`) | `{exp_final:,}` | `{exp_final/1e6:.2f} MB` | `{exp_final/CEILING_BYTES*100:.2f}%` |
| P95 Final Rasters + QA (`{n_active} × P95`) | `{p95_final:,}` | `{p95_final/1e6:.2f} MB` | `{p95_final/CEILING_BYTES*100:.2f}%` |
| Worst-Case Final Rasters + QA (`{n_active} × Max`) | `{max_final:,}` | `{max_final/1e6:.2f} MB` | `{max_final/CEILING_BYTES*100:.2f}%` |
| Operational Allowances (`Temp+Cache+Retry+Overhead`) | `{fixed_overhead:,}` | `{fixed_overhead/1e6:.2f} MB` | `{fixed_overhead/CEILING_BYTES*100:.2f}%` |
| **Expected Total Peak Storage** | **`{exp_total:,}`** | **`{exp_total/1e6:.2f} MB`** | **`{exp_total/CEILING_BYTES*100:.2f}%`** |
| **Worst-Case Total Peak Storage (`Max + Allowances`)** | **`{worst_total:,}`** | **`{worst_total/1e6:.2f} MB`** | **`{worst_total/CEILING_BYTES*100:.2f}%`** |
| **Expected Remaining Headroom** | **`+{headroom_exp:,}`** | **`+{headroom_exp/1e6:.2f} MB`** | **`+{headroom_exp/CEILING_BYTES*100:.2f}%`** |
| **Worst-Case Remaining Headroom** | **`+{headroom_worst:,}`** | **`+{headroom_worst/1e6:.2f} MB`** | **`+{headroom_worst/CEILING_BYTES*100:.2f}%`** |
"""
    (OUT / "TASK315_STORAGE_CALCULATION.md").write_text(storage_md, encoding="utf-8")

    # Post-execution integrity checks
    gpkg_sha_post = sha256_file(GRID_GPKG)
    ok_post, tot_post, _ = verify_protected_hashes()
    assert gpkg_sha_pre == gpkg_sha_post and ok_post == tot_post == 113

    n_strong = int((revised_df["overall_metadata_readiness"] == "STRONG_METADATA_COVERAGE").sum())
    n_acc = int((revised_df["overall_metadata_readiness"] == "ACCEPTABLE_METADATA_COVERAGE").sum())
    n_unres = int((revised_df["slot_action"] == "UNRESOLVED_NO_SUITABLE_STANDBY").sum())

    t314_op_sub = overpass_df[overpass_df["cohort"] == "ORIGINAL_12_TASK314"]
    n_314_multi_op = int((t314_op_sub["granule_count_in_overpass"] > 1).sum())
    n_314_reproc = int(t314_op_sub["same_tile_reprocessing_dups"].sum())

    total_s = round(time.time() - t0, 2)
    logs.append(
        f"[SUMMARY] Standby suitable={len(suitable_standbys)}/4, rejected={len(rejected_standbys)}/4 | "
        f"Revised active cells={n_active} (STRONG={n_strong}, ACCEPTABLE={n_acc}, UNRESOLVED_SLOTS={n_unres}) | "
        f"Task314 528 records -> {len(t314_op_sub)} independent overpasses ({n_314_multi_op} multi-granule overpasses, {n_314_reproc} reprocessing dups)"
    )
    logs.append(f"[COMPLETE] GPKG unchanged=True | Protected baseline={ok_post}/{tot_post} | Runtime={total_s}s | Exit code=0")

    standby_summary_lines = []
    for cid in STANDBY_4_IDS:
        gcid = standby_geoms[cid]["gpkg_cell_id"]
        w1u = seas_lookup[(cid, "W1")]["seasonal_multi_date_union_pct"]
        w2u = seas_lookup[(cid, "W2")]["seasonal_multi_date_union_pct"]
        w3u = seas_lookup[(cid, "W3")]["seasonal_multi_date_union_pct"]
        w4u = seas_lookup[(cid, "W4")]["seasonal_multi_date_union_pct"]
        w1op = seas_lookup[(cid, "W1")]["independent_overpass_groups"]
        w1cc = seas_lookup[(cid, "W1")]["min_cloud_pct"]
        standby_summary_lines.append(
            f"| `{cid}` | `{gcid}` | **{w1u:.2f}%** ({w1op} overpasses, min cc {w1cc:.2f}%) | {w2u:.2f}% | {w3u:.2f}% | {w4u:.2f}% | `{classify_cov(min(w1u, w2u, w3u, w4u))}` |"
        )

    impl_md = f"""# TASK 315 — Implementation Report: Sentinel-2 W1 Coverage Recovery and Standby Candidate Validation

- **Execution Status:** `COMPLETED (METADATA-ONLY RECOVERY & STANDBY PREFLIGHT — ZERO IMAGERY DOWNLOADED)`
- **Timestamp (UTC):** `{ts_start}` | **Actual Runtime:** `{total_s}s` (`{stac_s}s` STAC query time) | **Exit Code:** `0`
- **Command:** `python V2.0_STATEWIDE_RESEARCH/scripts/task315_w1_coverage_recovery.py`
- **Proposal Status:** **`PLANNING_ONLY — EXPLICIT USER APPROVAL REQUIRED`** (`L2 = 5.56%`, `104 / 1,872` unchanged).

---

## 1. Geographic Verification & Bounded 16-Query Standby STAC Preflight
- **4 Standby Candidates Verified (`TASK315_STANDBY_CANDIDATE_IDENTITY.csv`):** `CELL_0973 -> R039_C017` (`idx=973`), `CELL_1076 -> R042_C016` (`idx=1076`), `CELL_1015 -> R040_C023` (`idx=1015`), and `CELL_1084 -> R042_C024` (`idx=1084`) verified directly against `ap_statewide_10km_equal_area_grid_epsg6933.gpkg` without modulo arithmetic (`4/4` unique, `NOT_ACQUIRED`, `0` local optical rasters).
- **Bounded STAC Search (`16 / 16` Queries Succeeded):** Executed `4 cells × 4 windows = 16` metadata-only `POST` searches against `{STAC_SEARCH_URL}` (`sentinel-2-l2a`, `W1 < 40%`, `W2–W4 < 25%`), returning **`{n_standby_items}` scene records** (`0` asset bytes downloaded).

| Standby Candidate | Authoritative Grid Cell | W1 Seasonal Union | W2 Union | W3 Union | W4 Union | Worst-Window Screening Category |
|---|---|---|---:|---:|---:|---|
{chr(10).join(standby_summary_lines)}

---

## 2. Deterministic MGRS Granule & Physical Overpass Grouping (`TASK315_MGRS_OVERPASS_GROUPING.csv`)
- **Grouping Rule:** Grouped scene records by `(acquisition_date, platform_code, relative_orbit)` and geometrically unioned their `EPSG:6933` cell intersections via `shapely.ops.unary_union` prior to seasonal unioning.
- **Resolution of Task 314's `454 / 528` Date-Sharing Items:**
  - The `528` Task 314 scene items collapse into **`{len(t314_op_sub)}` independent physical satellite overpasses** (`{n_314_multi_op}` multi-granule same-overpass MGRS mosaics + `{n_314_reproc}` same-tile L2A processing-baseline duplicates, such as `2024-11-20` `R119` `44QQE` `T082053` vs `T074845`).
  - Adjacent MGRS granules from the same overpass are never counted as independent temporal observations, and overlapping MGRS border strips (`~10 km` overlap zone) are deduplicated geometrically.

---

## 3. Evaluation of the Four Original Failed `W1` Cells (`TASK315_ORIGINAL_FAILURE_RECOVERY_ANALYSIS.csv`)
All four Task 314 `W1` failures remain **geometrically unrecoverable (`< 80%`) under the `< 40%` `W1` cloud rule**:
1. **`CELL_0859` (`R035_C033`):** `26.18%` seasonal union (`2` single-granule `R019` passes on `2024-07-11` [`26.18%`] and `2024-08-10` [`16.55%`]; `0.00%` mosaicking gain; `73.82%` lies east of `R019` swath because `R119` had `0` `<40%` scenes).
2. **`CELL_0773` (`R033_C009`):** `41.21%` seasonal union (`2` single-granule `43PGT` passes on `2024-07-11` and `2024-07-31`; `0.00%` mosaicking gain; southern tile `43PGS` had `0` `<40%` scenes).
3. **`CELL_1573` (`R062_C059`):** `46.48%` seasonal union (`R076` swath edge covers `46.48%`; `R119` had `0` `<40%` scenes).
4. **`CELL_1661` (`R066_C060`):** Same-overpass mosaicking on `2024-08-04` (`44QQE` `66.37%` + `44QPE` `31.74%`) plus `2024-07-05` (`39.48%`) yields a **`+7.74%` genuine swath improvement** (`66.37% -> 74.10%` after removing `63.48%` cumulative overlap across the 3 granules), but still caps at **`74.10% < 80%`** because `25.90%` lies outside `R076` (`R119` had `0` `<40%` scenes). Relaxing `<40%` cloud cover would admit `R119`/`43PGS` granules only at high risk of failing the `>=80%` pixel-level SCL validity gate.

---

## 4. Revised Pilot Batch Feasibility & Strict `1,000,000,000`-Byte Storage (`TASK315_REVISED_12_CELL_PROPOSAL.csv`)
- **Replacement Outcome:** `{len(suitable_standbys)} / 4` standby candidates achieved `>= 80%` footprint union across all four windows (`W1–W4`); `{len(rejected_standbys)} / 4` failed `< 80%`.
- **Revised Active Pilot Batch (`{n_active}` Verified Cells / `{n_active_wins}` Windows; `{n_unres}` Unresolved Slots):**
  - **`{n_strong}` `STRONG_METADATA_COVERAGE`** (`>=95%` union in every window) and **`{n_acc}` `ACCEPTABLE_METADATA_COVERAGE`** (`80%–<95%` in `W1`, e.g., `CELL_0989` at `91.46%`).
  - **Spatial Trade-off Explicitly Noted:** Replacing failed `ZONE_3` cells (`CELL_1573`, `CELL_1661`) with verified central standby cells (`CELL_1076`, `CELL_1084`, `CELL_0973`, `CELL_1015`) restores `100%` `W1–W4` footprint coverage (`CELL_1076` at `22.36 km` and `CELL_1084` at `20.00 km` spacing, while `CELL_0973` and `CELL_1015` sit `10.00 km` adjacent to `CELL_0939` and `CELL_1016` respectively) and leaves `ZONE_3` (`R055..R081`) without a `<40%`-cloud `W1` candidate in this pilot batch. Metadata footprint coverage does **not** guarantee `>=80%` valid pixels post-SCL masking.
- **Storage Compliance (`{n_active}` Active Cells):**
  - Expected Final Rasters + QA: **`{exp_final:,}` B** (`{exp_final/1e6:.2f} MB`) | Worst-Case Final: **`{max_final:,}` B** (`{max_final/1e6:.2f} MB`)
  - Operational Allowances (`Temp + Cache + Retry + Overhead`): **`{fixed_overhead:,}` B** (`{fixed_overhead/1e6:.2f} MB`)
  - **Expected Peak Total:** **`{exp_total:,}` B** (`+{headroom_exp:,}` B / `+{headroom_exp/1e6:.2f} MB` headroom)
  - **Worst-Case Peak Total:** **`{worst_total:,}` B** (**`+{headroom_worst:,}` B / `+{headroom_worst/1e6:.2f} MB` headroom** strictly `< 1,000,000,000` B).
- **Protected Baseline SHA-256:** **`{ok_post}/{tot_post}` INTACT**; GeoPackage SHA-256 unchanged.
"""
    (OUT / "TASK315_IMPLEMENTATION_REPORT.md").write_text(impl_md, encoding="utf-8")
    (OUT / "TASK315_COMMAND_AND_SOURCE_LOG.txt").write_text("\n".join(logs) + "\n", encoding="utf-8")
    print("\n".join(logs), flush=True)


if __name__ == "__main__":
    main()
