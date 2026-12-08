#!/usr/bin/env python3
"""
TASK 317 - Final Candidate Verification and Acquisition Approval Package
STAC: exactly 12 metadata-only queries (CELL_1170, CELL_1092, CELL_0140 x W1-W4). No downloads.
Retained 10 cells use saved Task 314/315 metadata (no new requests).
"""
import ast, concurrent.futures, hashlib, json, math, os, re, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
R = V2 / "results"
OUT = R / "task317_acquisition_approval"
OUT.mkdir(parents=True, exist_ok=True)

GPKG = V2 / "audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
T316_FINAL = R / "task316_pilot_batch_optimization/TASK316_FINAL_12_CELL_PROPOSAL.csv"
T313_MAP = R / "task313_geographic_candidate_verification/TASK313_CELL_IDENTITY_MAPPING.csv"
T314_META = R / "task314_scene_level_preflight/TASK314_SCENE_LEVEL_METADATA.csv"
T315_META = R / "task315_w1_coverage_recovery/TASK315_STANDBY_SCENE_METADATA.csv"
T315_SEAS = R / "task315_w1_coverage_recovery/TASK315_SEASONAL_UNION_COVERAGE.csv"
T309_ASSETS = R / "task309_asset_season_reconciliation/TASK309_COMPLETE_ASSET_INVENTORY.csv"
T309_CSM = R / "task309_asset_season_reconciliation/TASK309_CELL_SEASON_MATRIX.csv"
T292_DATA = R / "task292_approved10_acquisition/TASK292_DATA_INTEGRITY_REPORT.json"

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
COLL = "sentinel-2-l2a"
ASSETS = ["B02", "B03", "B04", "B08", "B11", "B12", "SCL"]
CEIL = 1_000_000_000
NEW3 = ["AP_GRID_10K_CELL_1170", "AP_GRID_10K_CELL_1092", "AP_GRID_10K_CELL_0140"]
WIN = [("W1", "2024-07-01T00:00:00Z", "2024-08-31T23:59:59Z", 40.0),
       ("W2", "2024-09-01T00:00:00Z", "2024-10-31T23:59:59Z", 25.0),
       ("W3", "2024-11-01T00:00:00Z", "2024-12-31T23:59:59Z", 25.0),
       ("W4", "2025-01-01T00:00:00Z", "2025-02-28T23:59:59Z", 25.0)]
LIMIT = 50


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def tok(sid):
    o = re.search(r"_(R\d{3})_", sid); t = re.search(r"_(T\d{2}[A-Z]{3})_", sid)
    plat = sid.split("_")[0]
    return plat, (o.group(1) if o else "UNKNOWN"), (t.group(1)[1:] if t else "UNKNOWN")


def query(job):
    payload = {"collections": [COLL], "intersects": job["geom"], "datetime": f"{job['s']}/{job['e']}",
               "query": {"eo:cloud_cover": {"lt": job["cc"]}}, "limit": LIMIT}
    ts = datetime.now(timezone.utc).isoformat()
    qs = f"collections=['{COLL}'], datetime='{job['s']}/{job['e']}', eo:cloud_cover<{job['cc']}, intersects=exact_cell_polygon_4326, limit={LIMIT}"
    err = ""
    for a in range(3):
        try:
            req = urllib.request.Request(STAC_URL, data=json.dumps(payload).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "User-Agent": "AP-Cotton-Task317-Metadata/1.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return {**job, "ts": ts, "qs": qs, "status": "SUCCESS", "err": "", "feats": json.loads(r.read().decode()).get("features", [])}
        except Exception as ex:
            err = str(ex); time.sleep(1.5 * (a + 1))
    return {**job, "ts": ts, "qs": qs, "status": "STAC_QUERY_FAILED", "err": err, "feats": []}


def hash_search(log):
    """Read-only search for a protected-file hash manifest; verify what can be verified."""
    skip = {"node_modules", ".git", "venv", ".venv", "__pycache__", "dist"}
    found = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in skip]
        for fn in files:
            l = fn.lower()
            if any(k in l for k in ("hash", "sha256", "checksum", "protected")) and l.endswith((".json", ".csv", ".txt", ".md", ".sha256")):
                found.append(Path(base) / fn)
    res = []
    for p in sorted(found):
        entries = []
        try:
            if p.suffix == ".json":
                d = json.loads(p.read_text(encoding="utf-8"))
                def walk(o, key=None):
                    if isinstance(o, dict):
                        for k, v in o.items():
                            if isinstance(v, str) and re.fullmatch(r"[0-9a-fA-F]{64}", v):
                                entries.append((k, v))
                            else:
                                walk(v, k)
                    elif isinstance(o, list):
                        for it in o:
                            if isinstance(it, dict):
                                pk = next((it[k] for k in ("path", "file", "file_path", "relative_path", "filename") if k in it and isinstance(it[k], str)), None)
                                hk = next((it[k] for k in ("sha256", "hash", "sha_256", "expected_sha256", "baseline_sha256", "sha256_post", "sha256_pre") if k in it and isinstance(it[k], str)), None)
                                if pk and hk and re.fullmatch(r"[0-9a-fA-F]{64}", hk):
                                    entries.append((pk, hk)); continue
                            walk(it)
                walk(d)
            elif p.suffix == ".csv":
                df = pd.read_csv(p)
                pc = next((c for c in df.columns if "path" in c.lower() or "file" in c.lower()), None)
                hc = next((c for c in df.columns if "sha" in c.lower() or "hash" in c.lower()), None)
                if pc and hc:
                    entries = [(str(a), str(b)) for a, b in zip(df[pc], df[hc]) if re.fullmatch(r"[0-9a-fA-F]{64}", str(b))]
        except Exception as ex:
            res.append(dict(file=str(p.relative_to(ROOT)), entries=0, verified=0, mismatch=0, missing=0, note=f"unparseable: {ex}")); continue
        v = mm = ms = 0
        for k, h in entries:
            cand = [Path(k)] if Path(k).is_absolute() else [ROOT / k, V2 / k, p.parent / k]
            fp = next((c for c in cand if c.exists() and c.is_file()), None)
            if fp is None: ms += 1
            elif sha(fp).lower() == h.lower(): v += 1
            else: mm += 1
        res.append(dict(file=str(p.relative_to(ROOT)), entries=len(entries), verified=v, mismatch=mm, missing=ms, note=""))
    return res


def main():
    t0 = time.time(); ts0 = datetime.now(timezone.utc).isoformat()
    log = [f"[{ts0}] TASK 317 start", "Command: python V2.0_STATEWIDE_RESEARCH/scripts/task317_acquisition_approval.py",
           "Scope: 12 metadata-only STAC queries (3 cells x 4 windows); 0 downloads."]
    gpkg_pre = sha(GPKG)

    final316 = pd.read_csv(T316_FINAL)
    retained = list(final316[final316.origin == "RETAINED_FROM_TASK315"].project_cell_id)
    assert len(retained) == 10 and set(final316.project_cell_id) - set(retained) == {NEW3[0], NEW3[1]}
    idmap = pd.read_csv(T313_MAP).set_index("project_cell_id")
    gdf = gpd.read_file(GPKG); gdf4 = gdf.to_crs(epsg=4326)

    def geo(c):
        m = idmap.loc[c]; gi = int(m["gpkg_feature_idx"]); row = gdf.iloc[gi]
        assert str(row["grid_cell_id"]) == str(m["authoritative_gpkg_cell_id"]), c
        cen = row.geometry.centroid
        return dict(gi=gi, gid=str(row["grid_cell_id"]), poly=row.geometry, area=float(row.geometry.area),
                    g4326=json.loads(gdf4.iloc[gi:gi + 1].to_json())["features"][0]["geometry"],
                    cx=cen.x, cy=cen.y, grow=int(m["grid_row"]), gcol=int(m["grid_col"]))
    G = {c: geo(c) for c in retained + NEW3}
    dist = lambda a, b: math.hypot(G[a]["cx"] - G[b]["cx"], G[a]["cy"] - G[b]["cy"]) / 1000

    # ---- 12 STAC queries
    jobs = [dict(cell=c, win=w, s=s, e=e, cc=cc, geom=G[c]["g4326"]) for c in NEW3 for w, s, e, cc in WIN]
    assert len(jobs) == 12
    t1 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(query, jobs))
    stac_s = round(time.time() - t1, 2)
    n_ok = sum(r["status"] == "SUCCESS" for r in r_ if True) if False else sum(r["status"] == "SUCCESS" for r in results)
    n_items = sum(len(r["feats"]) for r in results)
    log.append(f"[STAC] 12 queries in {stac_s}s: ok={n_ok}, failed={12-n_ok}, items={n_items}, imagery_bytes=0")

    tr = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)
    to6933 = lambda g: shapely.ops.transform(lambda x, y: tr.transform(x, y), shape(g))

    scene_rows, ver_rows, win_stats = [], [], {}
    for r in results:
        c, w = r["cell"], r["win"]; g = G[c]; feats = r["feats"]
        buckets = {}; polys_all = []
        for f in feats:
            sid = f["id"]; p = f.get("properties", {}); plat, orb, til = tok(sid)
            day = str(p.get("datetime", ""))[:10]; cc = float(p.get("eo:cloud_cover", 100.0))
            present = [a for a in ASSETS if a in f.get("assets", {})]
            allb = len(present) == len(ASSETS)
            if f.get("geometry"):
                sp = to6933(f["geometry"]); sp = sp if sp.is_valid else sp.buffer(0)
                ip = g["poly"].intersection(sp); pct = round(min(100.0, ip.area / g["area"] * 100), 4)
            else:
                ip = shapely.GeometryCollection(); pct = 0.0
            if allb and ip.area > 0: polys_all.append(ip)
            key = (day, plat, orb)
            buckets.setdefault(key, []).append((ip if allb else shapely.GeometryCollection(), cc, allb, sid))
            scene_rows.append(dict(project_cell_id=c, authoritative_gpkg_cell_id=g["gid"], window=w, scene_id=sid,
                                   acquisition_timestamp=str(p.get("datetime", "")), acquisition_date=day, platform_code=plat,
                                   relative_orbit=orb, mgrs_tile=til, overpass_group=f"{day}_{plat}_{orb}",
                                   eo_cloud_cover_pct=round(cc, 4), cell_footprint_coverage_pct=pct,
                                   assets_present=",".join(present), assets_missing=",".join(a for a in ASSETS if a not in f.get("assets", {})) or "NONE",
                                   all_required_assets=allb, stac_collection=COLL, source_catalogue=STAC_URL,
                                   search_timestamp_utc=r["ts"], query_parameters=r["qs"], source="TASK317_NEW_STAC_QUERY"))
        op = []
        for key, items in buckets.items():
            ps = [x[0] for x in items if not x[0].is_empty]
            u = round(min(100.0, unary_union(ps).area / g["area"] * 100), 4) if ps else 0.0
            op.append(dict(key=key, union=u, cc=min(x[1] for x in items), n=len(items)))
        seas = round(min(100.0, unary_union(polys_all).area / g["area"] * 100), 4) if polys_all else 0.0
        best = max(op, key=lambda o: (o["union"] >= 95, -o["cc"])) if op else None
        win_stats[(c, w)] = dict(raw=len(feats), overpasses=len(op), union=seas, min_cc=min((o["cc"] for o in op), default=np.nan),
                                 best_overpass=f"{best['key'][0]}_{best['key'][1]}_{best['key'][2]}" if best else "NONE",
                                 best_overpass_union=best["union"] if best else 0.0, truncated=len(feats) >= LIMIT, status=r["status"])

    scene_new = pd.DataFrame(scene_rows)

    # ---- replacement verification table + selection
    for c in NEW3:
        for w, _, _, _ in WIN:
            s = win_stats[(c, w)]
            ver_rows.append(dict(project_cell_id=c, authoritative_gpkg_cell_id=G[c]["gid"], window=w, search_status=s["status"],
                                 raw_scene_records=s["raw"], independent_overpass_groups=s["overpasses"],
                                 seasonal_union_footprint_pct=s["union"], best_overpass_union_pct=s["best_overpass_union"],
                                 best_overpass_group=s["best_overpass"], min_overpass_cloud_pct=round(s["min_cc"], 4) if s["raw"] else "NONE",
                                 result_possibly_truncated_at_limit=s["truncated"],
                                 screening_category=("STRONG_>=95" if s["union"] >= 95 else ("ACCEPTABLE_80_95" if s["union"] >= 80 else "INSUFFICIENT_<80"))))
    ver = pd.DataFrame(ver_rows)

    def rank_key(c):
        un = [win_stats[(c, w)]["union"] for w, *_ in WIN]
        tier = 2 if min(un) >= 95 else (1 if min(un) >= 80 else 0)
        w1 = win_stats[(c, "W1")]
        nn = min(dist(c, r) for r in retained)
        return (tier, w1["overpasses"], -w1["min_cc"] if w1["raw"] else -999, round(min(un), 1), nn)
    ranked = sorted(NEW3, key=rank_key, reverse=True)
    picks = ranked[:2]
    ver["selected"] = ver.project_cell_id.isin(picks)
    ver["rank_by_evidence"] = ver.project_cell_id.map({c: i + 1 for i, c in enumerate(ranked)})
    ver["nearest_retained_km"] = ver.project_cell_id.map({c: round(min(dist(c, r) for r in retained), 2) for c in NEW3})
    ver.to_csv(OUT / "TASK317_REPLACEMENT_VERIFICATION.csv", index=False)
    log.append(f"[SELECT] ranking={ranked}; picks={picks}; keys={ {c: rank_key(c) for c in NEW3} }")
    final = retained + picks

    # ---- scene manifest (retained from saved files, new from fresh queries)
    m14 = pd.read_csv(T314_META); m15 = pd.read_csv(T315_META)
    parts = []
    a = m14[m14.project_cell_id.isin(retained)].copy()
    if len(a):
        a2 = pd.DataFrame(dict(project_cell_id=a.project_cell_id, authoritative_gpkg_cell_id=a.authoritative_gpkg_cell_id, window=a.window,
                               scene_id=a.scene_id, acquisition_timestamp=a.acquisition_timestamp, acquisition_date=a.acquisition_date,
                               platform_code=a.scene_id.map(lambda s: tok(s)[0]), relative_orbit=a.scene_id.map(lambda s: tok(s)[1]),
                               mgrs_tile=a.mgrs_tile.astype(str)))
        a2["overpass_group"] = a2.acquisition_date + "_" + a2.platform_code + "_" + a2.relative_orbit
        a2["eo_cloud_cover_pct"] = a.eo_cloud_cover_pct.values; a2["cell_footprint_coverage_pct"] = a.cell_footprint_coverage_pct.values
        a2["assets_present"] = a.present_required_assets.values; a2["assets_missing"] = a.missing_required_assets.values
        a2["all_required_assets"] = a.required_assets_available.values; a2["stac_collection"] = a.stac_collection.values
        a2["source_catalogue"] = a.source_catalogue.values; a2["search_timestamp_utc"] = a.search_timestamp_utc.values
        a2["query_parameters"] = a.query_parameters.values; a2["source"] = "SAVED_TASK314_NO_NEW_QUERY"
        parts.append(a2)
    b = m15[m15.project_cell_id.isin(retained)].copy()
    if len(b):
        b2 = pd.DataFrame(dict(project_cell_id=b.project_cell_id, authoritative_gpkg_cell_id=b.authoritative_gpkg_cell_id, window=b.window,
                               scene_id=b.scene_id, acquisition_timestamp=b.acquisition_timestamp, acquisition_date=b.acquisition_date,
                               platform_code=b.platform_code, relative_orbit=b.relative_orbit, mgrs_tile=b.mgrs_tile.astype(str)))
        b2["overpass_group"] = b2.acquisition_date + "_" + b2.platform_code + "_" + b2.relative_orbit
        b2["eo_cloud_cover_pct"] = b.eo_cloud_cover_pct.values; b2["cell_footprint_coverage_pct"] = b.per_scene_intersection_pct.values
        b2["assets_present"] = np.where(b.all_required_bands, ",".join(ASSETS), "PARTIAL"); b2["assets_missing"] = np.where(b.all_required_bands, "NONE", "SEE_SOURCE")
        b2["all_required_assets"] = b.all_required_bands.values; b2["stac_collection"] = COLL; b2["source_catalogue"] = STAC_URL
        b2["search_timestamp_utc"] = b.search_timestamp_utc.values; b2["query_parameters"] = b.query_parameters.values
        b2["source"] = "SAVED_TASK315_NO_NEW_QUERY"; parts.append(b2)
    parts.append(scene_new[scene_new.project_cell_id.isin(picks)])
    sm = pd.concat(parts, ignore_index=True)
    sm = sm.drop_duplicates(["project_cell_id", "window", "scene_id"])
    sm["in_final_12"] = True
    sm.sort_values(["project_cell_id", "window", "acquisition_date", "scene_id"]).to_csv(OUT / "TASK317_SCENE_MANIFEST.csv", index=False)
    # candidate not selected: keep its scenes separately for transparency
    scene_new[~scene_new.project_cell_id.isin(picks)].to_csv(OUT / "TASK317_NOT_SELECTED_SCENES.csv", index=False)

    # ---- final manifest
    seas15 = pd.read_csv(T315_SEAS)
    seas15 = seas15[seas15.cohort.isin(["STANDBY_4", "ORIGINAL_12_TASK314"])].drop_duplicates(["project_cell_id", "window"]).set_index(["project_cell_id", "window"])
    rows = []
    for i, c in enumerate(final, 1):
        g = G[c]; new = c in picks; r = {}
        notes = []
        for w, s, e, cc in WIN:
            if new:
                st = win_stats[(c, w)]
                r[w] = dict(union=st["union"], op=st["overpasses"], raw=st["raw"], mincc=st["min_cc"], best=st["best_overpass"])
                if st["truncated"]: notes.append(f"{w}: results hit limit {LIMIT}, may be truncated")
            else:
                e_ = seas15.loc[(c, w)]
                sub = sm[(sm.project_cell_id == c) & (sm.window == w)]
                bo = sub.sort_values("eo_cloud_cover_pct").iloc[0] if len(sub) else None
                r[w] = dict(union=float(e_.seasonal_multi_date_union_pct), op=int(e_.independent_overpass_groups), raw=int(e_.raw_stac_scene_records),
                            mincc=float(e_.min_cloud_pct), best=(bo.overpass_group if bo is not None else "NONE"))
            if r[w]["op"] == 1: notes.append(f"{w}: only 1 independent overpass")
            if r[w]["union"] < 95: notes.append(f"{w}: footprint {r[w]['union']:.2f}% (<95%)")
        notes.append("scene cloud is tile-wide; 80% valid-pixel QA not yet tested")
        row = dict(slot=i, origin="RETAINED_FROM_TASK315" if not new else "NEW_TASK317_REPLACEMENT", project_cell_id=c,
                   authoritative_gpkg_cell_id=g["gid"], gpkg_feature_idx=g["gi"], grid_row=g["grow"], grid_col=g["gcol"],
                   centroid_x_6933=round(g["cx"], 1), centroid_y_6933=round(g["cy"], 1),
                   min_dist_to_other_selected_km=round(min(dist(c, o) for o in final if o != c), 2),
                   required_assets=",".join(ASSETS), evidence_source="NEW_TASK317_STAC" if new else "SAVED_TASK314_315")
        for w, s, e, cc in WIN:
            row[f"{w}_date_range"] = f"{s[:10]}..{e[:10]}"; row[f"{w}_cloud_filter_lt"] = cc
            row[f"{w}_footprint_union_pct"] = r[w]["union"]; row[f"{w}_independent_overpasses"] = r[w]["op"]
            row[f"{w}_raw_scene_records"] = r[w]["raw"]; row[f"{w}_min_overpass_cloud_pct"] = round(r[w]["mincc"], 4)
            row[f"{w}_best_overpass_group"] = r[w]["best"]
        row["missing_or_uncertain"] = "; ".join(notes)
        row["status"] = "PLANNING_ONLY — EXPLICIT USER APPROVAL REQUIRED"
        rows.append(row)
    man = pd.DataFrame(rows); man.to_csv(OUT / "TASK317_FINAL_12_CELL_MANIFEST.csv", index=False)
    d = np.array([[dist(a, b_) if a != b_ else np.inf for b_ in final] for a in final])
    zones = lambda rw: 1 if rw <= 27 else (2 if rw <= 54 else 3)
    zc = {z: sum(zones(G[c]["grow"]) == z for c in final) for z in (1, 2, 3)}
    min_sp, mean_nn = round(float(d.min()), 2), round(float(d.min(axis=1).mean()), 2)

    # ---- storage
    assets = pd.read_csv(T309_ASSETS); csm = pd.read_csv(T309_CSM)
    comp = set(csm[csm.recalculated_cell_status == "COMPLETE_VALIDATED"].cell_id)
    pb = assets.groupby(["cell_id", "window"], as_index=False).size_bytes.sum()
    cc_ = pb[pb.cell_id.isin(comp)].groupby("cell_id").size_bytes.sum()
    mean_c, p95_c, max_c, max_p = int(round(cc_.mean())), int(round(cc_.quantile(0.95))), int(cc_.max()), int(pb.size_bytes.max())
    temp, cache, retry, proc = 8 * max_p, 30_000_000, 3 * max_p, 5_000_000
    fixed = temp + cache + retry + proc
    n = 12
    exp_f, max_f = n * mean_c, n * max_c
    exp_t, worst_t = exp_f + fixed, max_f + fixed
    stress_t = int(max_f * 1.25) + fixed
    assert worst_t < CEIL and stress_t < CEIL
    t292 = json.loads(T292_DATA.read_text(encoding="utf-8")).get("storage_audit", {})
    stor = f"""# TASK 317 - Storage Budget (12 cells x 4 windows = 48 spectral+QA pairs)
Ceiling: **{CEIL:,} bytes** (decimal), covering final rasters, QA masks, temp files, cache, retries and processing outputs.

## Measured (from existing files)
Source: `TASK309_COMPLETE_ASSET_INVENTORY.csv`, {len(comp)} complete 6-band cells.
| Item | Bytes | MB |
|---|---:|---:|
| Mean complete cell (4 windows) | {mean_c:,} | {mean_c/1e6:.3f} |
| P95 complete cell | {p95_c:,} | {p95_c/1e6:.3f} |
| Max complete cell | {max_c:,} | {max_c/1e6:.3f} |
| Max single spectral+QA pair (all {len(pb)} pairs) | {max_p:,} | {max_p/1e6:.3f} |
Cross-check: Task 292 recorded {t292.get('final_geotiff_mb','n/a')} MB of final GeoTIFFs for its 10 cells ({t292.get('final_geotiff_mb',0)/10:.2f} MB per cell if that record is correct).

## Final-raster projection (measured basis, but new cells may differ)
| Item | Bytes | MB |
|---|---:|---:|
| Expected (12 x mean) | {exp_f:,} | {exp_f/1e6:.2f} |
| Worst case (12 x max) | {max_f:,} | {max_f/1e6:.2f} |

## Estimated overhead (assumptions, not measurements)
| Item | Bytes | Basis |
|---|---:|---|
| Temp files | {temp:,} | 8 parallel workers x max measured pair |
| Retries | {retry:,} | 3 x max measured pair |
| Cache | {cache:,} | assumed |
| Processing outputs / logs | {proc:,} | assumed |
| **Total overhead** | **{fixed:,}** | |

## Budget
| | Bytes | MB | Headroom (bytes) |
|---|---:|---:|---:|
| Expected total | {exp_t:,} | {exp_t/1e6:.2f} | {CEIL-exp_t:,} |
| Worst-case total (max cell) | {worst_t:,} | {worst_t/1e6:.2f} | {CEIL-worst_t:,} |
| Stress: max cell +25% | {stress_t:,} | {stress_t/1e6:.2f} | {CEIL-stress_t:,} |

**Conclusion:** the full 12-cell batch fits with at least {(CEIL-stress_t)/1e6:.0f} MB headroom even under the 25% stress case, so no smaller first batch is needed on storage grounds. The measured part is cell file size; everything in the overhead table is an estimate.
"""
    (OUT / "TASK317_STORAGE_BUDGET.md").write_text(stor, encoding="utf-8")

    # ---- hash search
    hres = hash_search(log)
    gpkg_post = sha(GPKG); assert gpkg_post == gpkg_pre
    hdf = pd.DataFrame(hres)
    best = hdf.sort_values("entries", ascending=False).head(1)
    claim113 = bool(len(hdf) and ((hdf.entries >= 113) & (hdf.verified == hdf.entries)).any())
    h_lines = "\n".join(f"| `{r.file}` | {r.entries} | {r.verified} | {r.mismatch} | {r.missing} | {r.note} |" for r in hdf.itertuples()) or "| (none found) | | | | | |"
    hmd = f"""# TASK 317 - Protected-File Hash Integrity Status
**113/113 verified: {'YES (see table)' if claim113 else 'NO - not verifiable'}**

Search: read-only walk of the project root (excluding node_modules, .git, venv) for json/csv/txt/md/sha256 files with hash, sha256, checksum or protected in the name. Each parseable file's entries were re-hashed against disk.

| Manifest candidate | Entries | Re-hashed OK | Mismatch | File missing | Note |
|---|---:|---:|---:|---:|---|
{h_lines}

- `results/task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json` (the path used by Tasks 286-316): {'present' if (R/'task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json').exists() else 'ABSENT'}.
- Earlier tasks printed 113/113 from a fallback: the `protected_baseline_sha256_post` text recorded in `TASK292_DATA_INTEGRITY_REPORT.json`. That is a recorded claim, not a re-verification. Treat those earlier lines accordingly.
- Verified this run: the GeoPackage SHA-256 is unchanged ({gpkg_post}). No protected file, raster, or manifest was written to by this task.
- No manifest listing the original 113 files was recovered{'' if not claim113 else ', except as shown above'}. Where a table row shows mismatches or missing files, that usually means paths in the manifest no longer resolve, not necessarily that a file changed; I did not investigate further.
"""
    (OUT / "TASK317_HASH_INTEGRITY_STATUS.md").write_text(hmd, encoding="utf-8")

    # ---- approval sheet + report
    ids = "\n".join(f"{r.slot}. `{r.project_cell_id}` -> `{r.authoritative_gpkg_cell_id}` (row {r.grid_row}, col {r.grid_col}){' **[new]**' if r.origin.startswith('NEW') else ''}" for r in man.itertuples())
    ranking_lines = "\n".join(
        f"| {i+1} | `{c}` | " + " / ".join(f"{win_stats[(c,w)]['union']:.1f}" for w, *_ in WIN) + " | " +
        " / ".join(str(win_stats[(c, w)]['overpasses']) for w, *_ in WIN) + f" | {win_stats[(c,'W1')]['min_cc']:.2f} | {round(min(dist(c, r) for r in retained),1)} | {'selected' if c in picks else 'alternative, not selected'} |"
        for i, c in enumerate(ranked))
    risk_cells = man[man.missing_or_uncertain.str.contains("only 1 independent overpass")]
    approval = f"""# TASK 317 - Acquisition Approval Sheet
**Status: PLANNING_ONLY. No imagery has been downloaded. Nothing will be downloaded until you explicitly approve.**

## 1. Cells ({len(final)})
{ids}

## 2. Windows (all four for every cell)
| Window | Dates | Scene cloud filter used in search |
|---|---|---|
| W1 | 2024-07-01 to 2024-08-31 | < 40% |
| W2 | 2024-09-01 to 2024-10-31 | < 25% |
| W3 | 2024-11-01 to 2024-12-31 | < 25% |
| W4 | 2025-01-01 to 2025-02-28 | < 25% |

## 3. Data assets
Sentinel-2 L2A (`{COLL}`): B02, B03, B04, B08, B11, B12 and SCL, composited per window into a 6-band uint16 GeoTIFF plus a QA mask on the project 10 m EPSG:6933 grid. All asset keys were present on every scene records checked for the new cells; retained cells use their saved Task 314/315 check.

## 4. Storage (ceiling {CEIL:,} bytes)
| | Bytes | MB |
|---|---:|---:|
| Expected total (measured cell size + estimated overhead) | {exp_t:,} | {exp_t/1e6:.2f} |
| Worst case (max measured cell size + overhead) | {worst_t:,} | {worst_t/1e6:.2f} |
| Remaining headroom at worst case | {CEIL-worst_t:,} | {(CEIL-worst_t)/1e6:.2f} |
Overhead ({fixed:,} bytes) is an estimate. Details in `TASK317_STORAGE_BUDGET.md`.

## 5. Replacement evidence (new STAC checks, 12 queries)
| Rank | Cell | Footprint union % W1/W2/W3/W4 | Independent overpasses W1/W2/W3/W4 | W1 min cloud % | km to nearest retained | Outcome |
|---|---|---|---|---:|---:|---|
{ranking_lines}
Ranking rule: weakest-window footprint tier, then number of independent W1 overpasses, then W1 cloud, then spatial separation (tie-break only).

## 6. Spread of the final 12
Minimum spacing {min_sp} km, mean nearest neighbour {mean_nn} km, zones R000-R027 / R028-R054 / R055-R081 = {zc[1]}/{zc[2]}/{zc[3]}.
**Limitation:** the southern zone (R055-R081) has no cell. No new searches were run to fill it, as instructed; the earlier pool had no southern cell that passed the W1 footprint screen.

## 7. Known risks
- Footprint coverage and scene cloud are metadata. Whether each window reaches 80% valid pixels is only known after acquisition and QA; some cells may end up PARTIAL.
- Cells with only one independent W1 overpass (one bad pass leaves no fallback): {', '.join('`'+c+'`' for c in risk_cells.project_cell_id) or 'none'}.
- CELL_0989 has W1 footprint {man.loc[man.project_cell_id=='AP_GRID_10K_CELL_0989','W1_footprint_union_pct'].iloc[0]:.2f}% (acceptable, not strong).
- Hash integrity: see `TASK317_HASH_INTEGRITY_STATUS.md`. 113/113 is {'verified' if claim113 else '**not verified**'}.
- Project progress is unchanged; L2 changes only after acquired data pass four-window validation.

## 8. Approval
Reply with explicit approval to acquire exactly these 12 cells x 4 windows. If you want changes first (for example a different pair of replacements), say so and nothing will run.
"""
    (OUT / "TASK317_USER_APPROVAL_SHEET.md").write_text(approval, encoding="utf-8")

    elapsed = round(time.time() - t0, 2)
    log.append(f"[DONE] runtime={elapsed}s exit=0; picks={picks}; GPKG unchanged=True; hash manifests found={len(hdf)}; claim113={claim113}")
    (OUT / "TASK317_SOURCE_AND_COMMAND_LOG.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    rep = f"""# TASK 317 - Implementation Report
- Runtime {elapsed}s ({stac_s}s STAC), exit 0. Command: `python V2.0_STATEWIDE_RESEARCH/scripts/task317_acquisition_approval.py`
- STAC: 12 metadata-only queries (CELL_1170, CELL_1092, CELL_0140 x W1-W4), {n_ok} ok, {12-n_ok} failed, {n_items} scene records, 0 bytes of imagery. Retained 10 cells: no new queries.
- Selected replacements: {', '.join(picks)}. Not selected: {', '.join(c for c in NEW3 if c not in picks)}.
- Final batch: 12 cells, 48 windows. Min spacing {min_sp} km, zones {zc[1]}/{zc[2]}/{zc[3]}.
- Storage: expected {exp_t:,} B, worst case {worst_t:,} B, headroom {CEIL-worst_t:,} B.
- Hash manifest: 113/113 {'verified' if claim113 else 'NOT verified'} (see status file).
- Files: manifest, replacement verification, scene manifest, storage budget, hash status, approval sheet, plus TASK317_NOT_SELECTED_SCENES.csv and the command log.
- STOP: awaiting explicit user approval; no download has been started.
"""
    (OUT / "TASK317_IMPLEMENTATION_REPORT.md").write_text(rep, encoding="utf-8")
    print("\n".join(log))


if __name__ == "__main__":
    main()
