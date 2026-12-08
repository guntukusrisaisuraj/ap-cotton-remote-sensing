#!/usr/bin/env python3
"""
TASK 316 - Final 12-Cell Pilot Optimization: Spatial Diversity and W1 Resilience
Local-evidence-only. No STAC, no downloads, no GEE, no SAR, no training.
"""
import ast, hashlib, json, math, time
from datetime import datetime, timezone
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
R = V2 / "results"
OUT = R / "task316_pilot_batch_optimization"
OUT.mkdir(parents=True, exist_ok=True)

GPKG = V2 / "audits/task11_independent_boundary_and_grid_preparation_v1_20261115/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
INV = R / "task292_approved10_acquisition/TASK292_UPDATED_STATEWIDE_INVENTORY.csv"
T292_INT = R / "task292_approved10_acquisition/TASK292_DATA_INTEGRITY_REPORT.json"
PROT = R / "task241_geometry_revalidation/PROTECTED_BASELINE_HASHES.json"
T309_ASSETS = R / "task309_asset_season_reconciliation/TASK309_COMPLETE_ASSET_INVENTORY.csv"
T309_CSM = R / "task309_asset_season_reconciliation/TASK309_CELL_SEASON_MATRIX.csv"
T312_REP = R / "task312_first_batch_readiness_audit/TASK312_REPLACEMENT_CANDIDATES.csv"
T313_MAP = R / "task313_geographic_candidate_verification/TASK313_CELL_IDENTITY_MAPPING.csv"
T313_BATCH = R / "task313_geographic_candidate_verification/TASK313_RECOMMENDED_FIRST_BATCH.csv"
T315_PROP = R / "task315_w1_coverage_recovery/TASK315_REVISED_12_CELL_PROPOSAL.csv"
T315_SEAS = R / "task315_w1_coverage_recovery/TASK315_SEASONAL_UNION_COVERAGE.csv"
T286_AV = R / "task286_fast_expansion/TASK286_SEASONAL_AVAILABILITY.csv"
T288_AV = R / "task288_fast_expansion/TASK288_SEASONAL_AVAILABILITY.csv"
PILOT_TIF = V2 / "controlled_acquisitions/task20_primary_pilot_R075_C073_20261115/AP_GRID_10K_R075_C073_74band_feature_stack.tif"
T217_DIR = V2 / "data/task217_19_cell_feature_cubes"

CEIL = 1_000_000_000
REMOVE = ["AP_GRID_10K_CELL_0973", "AP_GRID_10K_CELL_1015"]
USER_LIST = ["0939", "1006", "1048", "0773", "1016", "0859", "0989", "0115", "0174", "0125"]
ADJ_KM = 14.2          # adjacent or diagonal 10 km neighbours
GATE_KM = 35.0         # radius for signature-based W1 inference
SPACING_CAP_KM = 60.0
ZONE_TARGET = 4        # 12 cells / 3 zones
W = {"spatial": 25, "zone": 20, "w1_avail": 10, "w1_cloud": 15, "w2w4": 10, "evidence": 10, "identity": 10}
WINS = ["W1", "W2", "W3", "W4"]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def zone(row):
    return "Z1_R000_R027" if row <= 27 else ("Z2_R028_R054" if row <= 54 else "Z3_R055_R081")


def main():
    t0 = time.time()
    ts = datetime.now(timezone.utc).isoformat()
    log = [f"[{ts}] TASK 316 start",
           "Command: python V2.0_STATEWIDE_RESEARCH/scripts/task316_pilot_batch_optimization.py",
           "Scope: local files only; 0 STAC requests, 0 downloads."]

    gpkg_pre = sha(GPKG)
    hashes_manifest_present = PROT.exists()
    recorded = json.loads(T292_INT.read_text(encoding="utf-8")).get("protected_baseline_sha256_post", "UNKNOWN")
    log.append(f"[INTEGRITY] GPKG sha256={gpkg_pre}; PROTECTED_BASELINE_HASHES.json present={hashes_manifest_present}; "
               f"Task292 recorded protected hashes={recorded} (re-hash only possible if manifest present)")

    # ---- load inputs
    gdf = gpd.read_file(GPKG)
    pool = pd.read_csv(T312_REP)
    idmap = pd.read_csv(T313_MAP)
    idmap = idmap[idmap.project_cell_id != "NONE_OMITTED_IN_TASK251_MANIFEST"].set_index("project_cell_id")
    inv = dict(zip(*pd.read_csv(INV)[["cell_id", "optical_status"]].T.values))
    prop15 = pd.read_csv(T315_PROP)
    seas = pd.read_csv(T315_SEAS)
    av = pd.concat([pd.read_csv(T286_AV).assign(src="TASK286_SEASONAL_AVAILABILITY.csv"),
                    pd.read_csv(T288_AV).assign(src="TASK288_SEASONAL_AVAILABILITY.csv")])
    av_key = av.drop_duplicates(["cell_id", "window"]).set_index(["cell_id", "window"])
    exact = seas.drop_duplicates(["project_cell_id", "window"]).set_index(["project_cell_id", "window"])

    # occupied bounds on disk
    occ = set()
    def b(bnd): return tuple(int(round(x)) for x in bnd)
    with rasterio.open(PILOT_TIF) as s: occ.add(b(s.bounds))
    for p in T217_DIR.glob("*.tif"):
        with rasterio.open(p) as s: occ.add(b(s.bounds))
    assets = pd.read_csv(T309_ASSETS)
    for _, r in assets[assets.asset_type == "spectral"].drop_duplicates("cell_id").iterrows():
        tf = ast.literal_eval(r["affine_transform"]); mx, my = int(round(tf[2])), int(round(tf[5]))
        occ.add((mx, my - 10000, mx + 10000, my))

    # ---- geometry per cell (feature index from Task 313 mapping, verified against grid_cell_id; no modulo)
    def geo(cid):
        m = idmap.loc[cid]; gi = int(m["gpkg_feature_idx"]); row = gdf.iloc[gi]
        ok = str(row["grid_cell_id"]) == str(m["authoritative_gpkg_cell_id"])
        c = row.geometry.centroid
        return dict(gi=gi, gid=str(row["grid_cell_id"]), ok=ok, cx=c.x, cy=c.y, bounds=b(row.geometry.bounds),
                    grow=int(m["grid_row"]), gcol=int(m["grid_col"]))
    G = {cid: geo(cid) for cid in pool.cell_id}
    for cid in prop15.project_cell_id:
        if cid not in G: G[cid] = geo(cid)
    dist = lambda a, c: math.hypot(G[a]["cx"] - G[c]["cx"], G[a]["cy"] - G[c]["cy"]) / 1000.0

    # ---- batches
    retained = [c for c in prop15.project_cell_id if c not in REMOVE]
    assert len(retained) == 10, retained
    user_literal = [f"AP_GRID_10K_CELL_{n}" for n in USER_LIST]
    log.append(f"[BATCH] Task315 batch minus removed = {len(retained)} cells; user literal list differs: "
               f"in_user_not_retained={sorted(set(user_literal)-set(retained))}, in_retained_not_user={sorted(set(retained)-set(user_literal))}")

    exact_w1 = {c: float(exact.loc[(c, 'W1'), 'seasonal_multi_date_union_pct']) for c in G if (c, 'W1') in exact.index}
    sig = {r.cell_id: (int(r.W1_scenes), round(float(r.W1_min_cloud_pct), 2)) for r in pool.itertuples()}

    # ---- eligibility audit
    rows = []; sel_cands = {}
    for r in pool.itertuples():
        c = r.cell_id; g = G[c]
        n_hist = sum((c, w) in av_key.index for w in WINS)
        acquired = inv.get(c) != "NOT_ACQUIRED" or g["bounds"] in occ or c in set(assets.cell_id)
        fail_nb = [e for e in exact_w1 if e != c and exact_w1[e] < 80 and sig.get(e) == sig[c] and dist(c, e) <= GATE_KM]
        pass_nb = [e for e in exact_w1 if e != c and exact_w1[e] >= 80 and sig.get(e) == sig[c] and dist(c, e) <= GATE_KM]
        if c in REMOVE: status, why = "REMOVED_BY_INSTRUCTION", "Task 316 brief removes this adjacent standby"
        elif c in retained: status, why = "RETAINED", "In retained 10"
        elif acquired: status, why = "EXCLUDED_ACQUIRED_OR_DUPLICATE_ASSET", "Optical asset exists or status != NOT_ACQUIRED"
        elif not g["ok"]: status, why = "EXCLUDED_IDENTITY_UNRESOLVED", "GPKG id mismatch"
        elif n_hist < 4: status, why = "EXCLUDED_NO_HISTORICAL_EVIDENCE", f"{n_hist}/4 windows in Task 286/288"
        elif c in exact_w1 and exact_w1[c] < 80: status, why = "EXCLUDED_EXACT_W1_FOOTPRINT_FAIL", f"Saved exact W1 union {exact_w1[c]:.2f}% < 80%"
        elif fail_nb: status, why = "GATED_INFERRED_W1_FOOTPRINT_RISK", f"Same W1 signature {sig[c]} as exact-failing {fail_nb} within {GATE_KM:.0f} km (inference, not verified)"
        else: status, why = "ELIGIBLE", "Passes all checks"
        rows.append(dict(project_cell_id=c, authoritative_gpkg_cell_id=g["gid"], gpkg_feature_idx=g["gi"], grid_row=g["grow"],
                         grid_col=g["gcol"], zone=zone(g["grow"]), identity_verified_vs_gpkg=g["ok"], inventory_status=inv.get(c),
                         local_asset_or_bounds_duplicate=acquired, historical_windows_found=n_hist,
                         w1_signature_scenes_mincloud=str(sig[c]), exact_w1_union_pct=exact_w1.get(c, "UNKNOWN"),
                         nearby_same_signature_exact_fail=";".join(fail_nb) or "NONE",
                         nearby_same_signature_exact_pass=";".join(pass_nb) or "NONE",
                         eligibility_status=status, reason=why))
        if status == "ELIGIBLE": sel_cands[c] = dict(support=pass_nb, fail=fail_nb)
    elig = pd.DataFrame(rows); elig.to_csv(OUT / "TASK316_CANDIDATE_ELIGIBILITY_AUDIT.csv", index=False)

    # ---- scoring
    def components(c, selected):
        g = G[c]
        nn = min(dist(c, s) for s in selected)
        zc = sum(zone(G[s]["grow"]) == zone(g["grow"]) for s in selected)
        w1 = av_key.loc[(c, "W1")]; n1 = int(w1.scenes_complete_bands); cc1 = float(w1.min_scene_cloud_pct)
        w2w4 = np.mean([min(int(av_key.loc[(c, w)].scenes_complete_bands), 3) / 3 for w in WINS[1:]])
        ev = 0.8 if sel_cands.get(c, {}).get("support") else 0.5
        comp = {"spatial": min(nn, SPACING_CAP_KM) / SPACING_CAP_KM, "zone": max(0.0, 1 - zc / ZONE_TARGET),
                "w1_avail": min(n1, 3) / 3, "w1_cloud": max(0.0, 1 - cc1 / 40.0), "w2w4": w2w4, "evidence": ev, "identity": 1.0}
        score = sum(W[k] * v for k, v in comp.items())
        return dict(nn=nn, comp=comp, score=score, n1=n1, cc1=cc1)

    def scored(cands, selected):
        out = []
        for c in cands:
            if min(dist(c, s) for s in selected) <= ADJ_KM:
                out.append((c, None)); continue
            out.append((c, components(c, selected)))
        return out

    base = scored(list(sel_cands), retained)
    top = sorted([(c, s) for c, s in base if s], key=lambda x: -x[1]["score"])
    adj_excl = [c for c, s in base if s is None]

    # greedy two-step pick
    selected = list(retained); picks = []; step_rows = []
    for step in (1, 2):
        cands = [c for c in sel_cands if c not in selected]
        sc = sorted([(c, s) for c, s in scored(cands, selected) if s], key=lambda x: -x[1]["score"])
        best = sc[0]; picks.append(best[0]); selected.append(best[0])
        step_rows.append((step, best[0], best[1]["score"], [(c, round(s["score"], 2)) for c, s in sc]))
    log.append(f"[SELECTION] picks={picks}; adjacency-excluded vs retained={adj_excl}")

    # top five table (scored against retained 10)
    t5 = []
    for rk, (c, s) in enumerate(top[:5], 1):
        g = G[c]; cm = s["comp"]
        t5.append(dict(rank=rk, project_cell_id=c, authoritative_gpkg_cell_id=g["gid"], grid_row=g["grow"], grid_col=g["gcol"],
                       zone=zone(g["grow"]), score_vs_retained10=round(s["score"], 2),
                       nn_dist_to_retained_km=round(s["nn"], 2), **{f"comp_{k}": round(v, 3) for k, v in cm.items()},
                       w1_scenes_granule_level=s["n1"], w1_min_cloud_pct=s["cc1"], w1_footprint_pct="UNKNOWN",
                       independent_w1_overpasses="UNKNOWN", selected_final=c in picks,
                       selection_order=(picks.index(c) + 1) if c in picks else ""))
    pd.DataFrame(t5).to_csv(OUT / "TASK316_TOP_FIVE_REPLACEMENTS.csv", index=False)

    # W1 resilience for all pool candidates
    w1rows = []
    for c in pool.cell_id:
        w1 = av_key.loc[(c, "W1")]
        ex = (c, "W1") in exact.index
        w1rows.append(dict(project_cell_id=c, eligibility_status=elig.set_index("project_cell_id").loc[c, "eligibility_status"],
                           w1_granule_level_scene_count=int(w1.scenes_complete_bands), w1_min_scene_cloud_pct=float(w1.min_scene_cloud_pct),
                           w1_source=w1.src, w1_scene_ids_or_dates_saved="YES" if ex else "NO",
                           w1_exact_footprint_union_pct=exact_w1.get(c, "UNKNOWN"),
                           independent_w1_overpasses=int(exact.loc[(c, 'W1'), 'independent_overpass_groups']) if ex else "UNKNOWN",
                           w2_scenes=int(av_key.loc[(c, 'W2')].scenes_complete_bands), w3_scenes=int(av_key.loc[(c, 'W3')].scenes_complete_bands),
                           w4_scenes=int(av_key.loc[(c, 'W4')].scenes_complete_bands),
                           caveat="Scene counts are granule-level and are NOT independent overpass counts; scene cloud is tile-wide and does not imply 80% valid pixels."))
    pd.DataFrame(w1rows).to_csv(OUT / "TASK316_W1_RESILIENCE_ANALYSIS.csv", index=False)

    # ---- final 12
    final = retained + picks
    assert len(final) == 12 and len(set(final)) == 12
    def md(c, others): return min(dist(c, o) for o in others if o != c)
    f_rows = []
    for c in final:
        g = G[c]; new = c in picks; ev = {}
        for w in WINS:
            if (c, w) in exact.index and not new:
                e = exact.loc[(c, w)]
                ev[w] = f"exact union={e.seasonal_multi_date_union_pct:.2f}%; raw_scenes={int(e.raw_stac_scene_records)}; min_cc={e.min_cloud_pct:.2f}%"
            else:
                a = av_key.loc[(c, w)]
                ev[w] = f"aggregate only: granule_scenes={int(a.scenes_complete_bands)}; min_cc={float(a.min_scene_cloud_pct):.2f}%; footprint=UNKNOWN"
        ops = "/".join(str(int(exact.loc[(c, w), 'independent_overpass_groups'])) for w in WINS) if (not new and (c, 'W1') in exact.index) else "UNKNOWN"
        sup = sel_cands.get(c, {}).get("support")
        conf = ("HIGH_EXACT_SCENE_LEVEL" if not new else
                ("MEDIUM_AGGREGATE_ONLY_WITH_NEARBY_EXACT_PASS_SAME_SIGNATURE" if sup else "MEDIUM_LOW_AGGREGATE_ONLY"))
        if not new and exact_w1.get(c, 100) < 95: conf = "HIGH_EXACT_SCENE_LEVEL_W1_ACCEPTABLE_NOT_STRONG"
        f_rows.append(dict(slot=len(f_rows) + 1, origin="RETAINED_FROM_TASK315" if not new else "NEW_TASK316_REPLACEMENT",
                           project_cell_id=c, authoritative_gpkg_cell_id=g["gid"], grid_row=g["grow"], grid_col=g["gcol"], zone=zone(g["grow"]),
                           centroid_x_6933=round(g["cx"], 1), centroid_y_6933=round(g["cy"], 1),
                           W1_evidence=ev["W1"], W2_evidence=ev["W2"], W3_evidence=ev["W3"], W4_evidence=ev["W4"],
                           independent_overpasses_W1_W4=ops, min_dist_to_other_selected_km=round(md(c, final), 2),
                           overall_confidence=conf, status="PLANNING_ONLY — EXPLICIT USER APPROVAL REQUIRED"))
    fdf = pd.DataFrame(f_rows); fdf.to_csv(OUT / "TASK316_FINAL_12_CELL_PROPOSAL.csv", index=False)

    # ---- spatial analysis + batch comparison
    batch13 = list(pd.read_csv(T313_BATCH).project_cell_id.drop_duplicates())
    batch15 = list(prop15.project_cell_id)
    def metrics(b_):
        d = np.array([[dist(a, c) if a != c else np.inf for c in b_] for a in b_])
        nn = d.min(axis=1)
        z = {k: sum(zone(G[c]["grow"]) == k for c in b_) for k in ["Z1_R000_R027", "Z2_R028_R054", "Z3_R055_R081"]}
        adj = int(((d <= ADJ_KM).sum()) // 2)
        w1f = [c for c in b_ if exact_w1.get(c, 100) < 80]
        return dict(n=len(b_), min_spacing_km=round(float(d.min()), 2), mean_nn_km=round(float(nn.mean()), 2),
                    adjacent_or_diagonal_pairs=adj, **z, cells_with_exact_w1_below_80=len(w1f), w1_fail_cells=";".join(w1f) or "NONE")
    batches = {"TASK313_BATCH": batch13, "TASK315_BATCH": batch15, "TASK316_RETAINED_10_ONLY": retained, "TASK316_FINAL": final,
               "USER_LITERAL_LIST_PLUS_2_PICKS (hypothetical)": user_literal + picks}
    # literal list needs geometry for 0773/0859 (already in G via pool)
    spat = pd.DataFrame([dict(batch=k, **metrics(v)) for k, v in batches.items()]); spat.to_csv(OUT / "TASK316_SPATIAL_DIVERSITY_ANALYSIS.csv", index=False)
    mfin = metrics(final)

    cmp_lines = "\n".join(f"| {r.batch} | {r.n} | {r.min_spacing_km} | {r.mean_nn_km} | {r.adjacent_or_diagonal_pairs} | {r.Z1_R000_R027}/{r.Z2_R028_R054}/{r.Z3_R055_R081} | {r.cells_with_exact_w1_below_80} |" for r in spat.itertuples())

    # ---- storage (recomputed from Task 309 raw file sizes)
    pb = assets.groupby(["cell_id", "window"], as_index=False)["size_bytes"].sum()
    csm = pd.read_csv(T309_CSM); comp_ids = set(csm[csm.recalculated_cell_status == "COMPLETE_VALIDATED"].cell_id)
    cc = pb[pb.cell_id.isin(comp_ids)].groupby("cell_id").size_bytes.sum()
    mean_c, p95_c, max_c = int(round(cc.mean())), int(round(cc.quantile(0.95))), int(cc.max())
    max_pair = int(pb.size_bytes.max())
    temp, cache, retry, proc = 8 * max_pair, 30_000_000, 3 * max_pair, 5_000_000
    fixed = temp + cache + retry + proc
    exp_f, p95_f, max_f = 12 * mean_c, 12 * p95_c, 12 * max_c
    exp_t, p95_t, worst_t = exp_f + fixed, p95_f + fixed, max_f + fixed
    assert worst_t < CEIL
    storage = f"""# TASK 316 - Storage Recalculation (12 cells, 48 windows)
Recomputed from `TASK309_COMPLETE_ASSET_INVENTORY.csv` ({len(assets)} files; {len(comp_ids)} complete 6-band cells). Ceiling: **{CEIL:,} bytes** (decimal).

| Item | Bytes | Decimal MB |
|---|---:|---:|
| Mean complete cell | {mean_c:,} | {mean_c/1e6:.3f} |
| P95 complete cell | {p95_c:,} | {p95_c/1e6:.3f} |
| Max complete cell | {max_c:,} | {max_c/1e6:.3f} |
| Max single spectral+QA pair | {max_pair:,} | {max_pair/1e6:.3f} |
| Temp (8 workers x max pair) | {temp:,} | {temp/1e6:.3f} |
| Cache allowance (assumption) | {cache:,} | {cache/1e6:.3f} |
| Retry (3 x max pair) | {retry:,} | {retry/1e6:.3f} |
| Processing overhead (assumption) | {proc:,} | {proc/1e6:.3f} |
| **Allowances total** | **{fixed:,}** | **{fixed/1e6:.3f}** |
| Expected final (12 x mean) | {exp_f:,} | {exp_f/1e6:.2f} |
| P95 final (12 x P95) | {p95_f:,} | {p95_f/1e6:.2f} |
| Worst-case final (12 x max) | {max_f:,} | {max_f/1e6:.2f} |
| **Expected total** | **{exp_t:,}** | **{exp_t/1e6:.2f}** |
| P95 total | {p95_t:,} | {p95_t/1e6:.2f} |
| **Worst-case total** | **{worst_t:,}** | **{worst_t/1e6:.2f}** |
| Expected headroom | {CEIL-exp_t:,} | {(CEIL-exp_t)/1e6:.2f} |
| Worst-case headroom | {CEIL-worst_t:,} | {(CEIL-worst_t)/1e6:.2f} |

Cache and processing allowances are assumptions, not measurements. Cell sizes are measured from existing complete cells; new cells may differ (cells with more land/texture compress less).
"""
    (OUT / "TASK316_STORAGE_RECALCULATION.md").write_text(storage, encoding="utf-8")

    # ---- scoring method + comparison
    sm = f"""# TASK 316 - Candidate Scoring Method
Score = sum(weight x component), components in [0,1], weights sum to 100.

| Component | Weight | Definition |
|---|---:|---|
| Spatial separation | {W['spatial']} | min(nearest selected cell distance in EPSG:6933 km, {SPACING_CAP_KM:.0f}) / {SPACING_CAP_KM:.0f} |
| Zone representation | {W['zone']} | max(0, 1 - cells already in zone / {ZONE_TARGET}); zones R000-R027, R028-R054, R055-R081 |
| W1 availability | {W['w1_avail']} | min(W1 granule-level scenes, 3) / 3 (not independent overpasses) |
| W1 cloud risk | {W['w1_cloud']} | 1 - W1 min scene cloud / 40 |
| W2-W4 availability | {W['w2w4']} | mean over W2-W4 of min(scenes, 3) / 3 |
| Evidence confidence | {W['evidence']} | 0.8 if a nearby (<= {GATE_KM:.0f} km) cell with identical W1 signature has an exact W1 union >= 80%; else 0.5 (aggregate only) |
| Identity confidence | {W['identity']} | 1.0 (verified 1:1 against GPKG row via Task 313 mapping) |

**Hard rules (applied before scoring):**
1. Exclude any candidate within {ADJ_KM} km (adjacent or diagonal) of a selected cell.
2. Exclude candidates with saved exact W1 footprint < 80%.
3. Gate (not select) candidates whose (W1 scene count, W1 min cloud) signature matches an exact-failing cell within {GATE_KM:.0f} km. This is an inference: identical aggregates suggest the same scenes and swath edge, but it is not verified.

**UNKNOWN handling:** W1 footprint and independent overpass count are UNKNOWN for every pool candidate (no scene IDs saved). They are not scored and not filled in. Their absence is reflected only through the evidence-confidence component and the gate.

**Selection:** greedy, two steps; after the first pick, spacing, zone counts and adjacency are recomputed.
Step results: {json.dumps([(s, c, round(sc, 2)) for s, c, sc, _ in step_rows])}
Full step rankings: {json.dumps([(s, r) for s, _, _, r in step_rows])}

**Sensitivity:** the zone weight ({W['zone']}) is what would favour southern cells; they are excluded by the gate, not by the score. Change the weights and the picks may change among the five eligible candidates, but not the southern outcome.
"""
    (OUT / "TASK316_CANDIDATE_SCORING_METHOD.md").write_text(sm, encoding="utf-8")

    south = elig[elig.zone == "Z3_R055_R081"]
    south_lines = "\n".join(f"- `{r.project_cell_id}` ({r.authoritative_gpkg_cell_id}): {r.eligibility_status} - {r.reason}" for r in south.itertuples())
    cmp_md = f"""# TASK 316 - Batch Comparison
| Batch | Cells | Min spacing km | Mean NN km | Adjacent/diagonal pairs | Zone counts Z1/Z2/Z3 | Cells with exact W1 < 80% |
|---|---:|---:|---:|---:|---|---:|
{cmp_lines}

The last row is hypothetical: your literal retain-list plus the two picks. It keeps CELL_0773 (W1 41.21%) and CELL_0859 (W1 26.18%), which fail the footprint screen.

## Southern zone (R055-R081) assessment
{south_lines}

No southern candidate in the Task 312 pool is selectable. Two have saved exact W1 failures, and the other three share an identical W1 signature with CELL_1573, which failed at 46.48%. The southern zone stays empty rather than forcing a candidate with weak W1 evidence. Filling it needs new screening of southern cells, which this task does not do (no STAC).

## Picks
{', '.join(picks)}. Per-cell numbers are in `TASK316_FINAL_12_CELL_PROPOSAL.csv`.
"""
    (OUT / "TASK316_BATCH_COMPARISON.md").write_text(cmp_md, encoding="utf-8")

    elapsed = round(time.time() - t0, 2)
    gpkg_post = sha(GPKG)
    assert gpkg_post == gpkg_pre
    log.append(f"[RESULT] final={final}; metrics={mfin}; storage expected={exp_t:,} worst={worst_t:,}")
    log.append(f"[DONE] GPKG unchanged=True; runtime={elapsed}s; exit=0")
    (OUT / "TASK316_SOURCE_AND_COMMAND_LOG.txt").write_text("\n".join(log) + "\n", encoding="utf-8")

    pick_txt = "\n".join(f"- `{r['project_cell_id']}` ({r['authoritative_gpkg_cell_id']}, {r['zone']}, nearest selected {r['min_dist_to_other_selected_km']} km): {r['overall_confidence']}" for r in f_rows if r["origin"].startswith("NEW"))
    rep = f"""# TASK 316 - Implementation Report
- Status: completed, local files only. 0 STAC requests, 0 downloads. Runtime {elapsed}s, exit 0.
- Command: `python V2.0_STATEWIDE_RESEARCH/scripts/task316_pilot_batch_optimization.py`
- Proposal status: **PLANNING_ONLY — EXPLICIT USER APPROVAL REQUIRED**

## Discrepancy in the brief
The "retain 10" list names CELL_0773 and CELL_0859 (W1 footprint 41.21% and 26.18%, below the 80% screen) and omits CELL_1076 and CELL_1084 (the passing Task 315 replacements). I retained the Task 315 batch minus CELL_0973 and CELL_1015, so the retained 10 are: {', '.join(retained)}. The hypothetical literal-list batch is in the comparison table.

## Replacements
{pick_txt}
Both picks are scored on aggregate Task 286/288 data only: W1 footprint and independent overpass counts are UNKNOWN.

## Spatial result (final 12)
Min spacing {mfin['min_spacing_km']} km, mean nearest neighbour {mfin['mean_nn_km']} km, adjacent/diagonal pairs {mfin['adjacent_or_diagonal_pairs']}, zones Z1/Z2/Z3 = {mfin['Z1_R000_R027']}/{mfin['Z2_R028_R054']}/{mfin['Z3_R055_R081']}. See `TASK316_BATCH_COMPARISON.md`.
The southern zone remains empty (see comparison file for the reason).

## Storage
Expected {exp_t:,} bytes ({exp_t/1e6:.2f} MB); worst case {worst_t:,} bytes ({worst_t/1e6:.2f} MB); worst-case headroom {CEIL-worst_t:,} bytes. Allowances include assumed cache and overhead figures.

## Integrity
GeoPackage SHA-256 unchanged ({gpkg_post}). PROTECTED_BASELINE_HASHES.json present: {hashes_manifest_present}. If False, the 113/113 figure is only the Task 292 recorded result and was **not re-verified** here (this also applies to the same line in Tasks 313-315 logs).

## Caveats
- Footprint coverage and scene cloud do not guarantee 80% valid pixels.
- Granule-level scene counts are not independent overpasses.
- The W1 gate is an inference from identical aggregate signatures.
"""
    (OUT / "TASK316_IMPLEMENTATION_REPORT.md").write_text(rep, encoding="utf-8")
    print("\n".join(log))


if __name__ == "__main__":
    main()
