"""
Task 245 - Independent validation of Task 244 Method M3.

Independence statement (honest scope):
  * Boundary-pair extraction, LOSO, energy share, contiguity, sign reversal, ring/core,
    NDVI splits, NDVI span and dormant-window metrics are RE-IMPLEMENTED here with a
    vectorised array-shift approach (Task 244 used per-pixel python loops + scipy erosion),
    computed directly from the 45-band source cubes and polygon geometry.
  * The FCC-panel split metric (max_split_sepring_fcc) depends on rendered Task 235 PNG panels;
    it is NOT independently recomputed here. The stored Task 244 value is reused and flagged.
  * Same author/project => this is an implementation-independence check, not a human-independent audit.
"""
import json, hashlib, datetime
from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.windows import from_bounds
from rasterio.features import rasterize

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
R = ROOT / "V2.0_STATEWIDE_RESEARCH" / "results"
OUT = R / "task245_independent_m3_validation"
OUT.mkdir(parents=True, exist_ok=True)
CUBES = ROOT / "V2.0_STATEWIDE_RESEARCH" / "data" / "task217_19_cell_feature_cubes"

T244 = pd.read_csv(R / "task244_edge_case_robustness_audit" / "EDGE_SUPPORT_REGRESSION_380.csv").set_index("candidate_id")
T243 = pd.read_csv(R / "task243_corrected_automated_visual_review" / "TASK243_ALL_380_CORRECTED_ASSESSMENTS.csv").set_index("candidate_id")
T233 = pd.read_csv(R / "task233_controlled_360_candidate_expansion" / "COMPLETE_380_CANDIDATE_AI_INDEX.csv").set_index("candidate_id")
T237 = pd.read_csv(R / "task237_ai_assisted_review_automation" / "AUTOMATED_CANDIDATE_ANALYSIS.csv").set_index("candidate_id")
T241 = pd.read_csv(R / "task241_automated_visual_review" / "ALL_380_VISUAL_AI_ASSESSMENTS.csv").set_index("candidate_id")
PILOT = set(pd.read_csv(R / "task236_human_review_workflow_preparation" / "PILOT_20_REVIEW_MANIFEST.csv")["candidate_id"])

gdf = gpd.read_file(R / "task222_independent_candidate_audit" / "HUMAN_REVIEW_PACKAGE.gpkg")
if gdf.crs.to_epsg() != 6933:
    gdf = gdf.to_crs(epsg=6933)
GEOM = {str(r["candidate_id"]): r.geometry for _, r in gdf.iterrows()}

DIRS = {"N": (-1, 0), "S": (1, 0), "W": (0, -1), "E": (0, 1)}


def shift(a, dr, dc, fill):
    """b[r,c] = a[r+dr, c+dc]; out-of-bounds -> fill."""
    out = np.full_like(a, fill)
    H, W = a.shape
    rs = slice(max(0, -dr), min(H, H - dr))
    cs = slice(max(0, -dc), min(W, W - dc))
    rs2 = slice(max(0, dr), min(H, H + dr))
    cs2 = slice(max(0, dc), min(W, W + dc))
    out[rs, cs] = a[rs2, cs2]
    return out


def erode4(m):
    e = m.copy()
    for dr, dc in DIRS.values():
        e &= shift(m, dr, dc, False)
    return e


def sector_split(vals, ys, xs, cy, cx, min_total, min_group):
    if len(ys) < min_total:
        return 0.0
    best = 0.0
    dy, dx = ys - cy, xs - cx
    for vec in (dx, dy, dx + dy, dx - dy):
        pos = vec >= 0
        if pos.sum() >= min_group and (~pos).sum() >= min_group:
            best = max(best, abs(float(vals[pos].mean() - vals[~pos].mean())))
    return best


def candidate_metrics(cid, src):
    geom = GEOM[cid]
    minx, miny, maxx, maxy = geom.bounds
    win = from_bounds(minx - 120, miny - 120, maxx + 120, maxy + 120, src.transform)
    wt = rasterio.windows.transform(win, src.transform)
    arr = src.read(window=win, boundless=True, fill_value=np.nan).astype(np.float32)
    _, H, W = arr.shape
    nm = rasterize([(geom, 1)], out_shape=(H, W), transform=wt, fill=0, dtype=np.uint8) > 0
    core = erode4(nm)
    ring = nm & ~core
    ys, xs = np.where(nm)
    cy, cx = ys.mean(), xs.mean()

    # directed outward boundary pairs, vectorised
    pairs = {}
    for s, (dr, dc) in DIRS.items():
        out1 = shift(nm, dr, dc, True)       # neighbour inside window?  (True => treated as "inside polygon" => not an edge)
        edge = nm & ~out1
        # out-of-bounds neighbour filled True => excluded, matching "in-bounds only" rule
        pairs[s] = edge

    res = dict(best_loso_10m=0.0, best_loso_20m=0.0, e10=1.0, e20=1.0, same20=0, contig=0,
               rev=0, span=0.0, nd_full=0.0, nd_ring=0.0, dormant=0, n_valid_min=10 ** 9,
               valid_frac_min=1.0, windows_ok=0)
    best_score = 0.0
    means = []
    for wi in range(4):
        nd = arr[wi * 9 + 0]; nmi = arr[wi * 9 + 2]; bsi = arr[wi * 9 + 5]
        bad = ~np.isfinite(nd) | ~np.isfinite(nmi) | ~np.isfinite(bsi)
        nvalid = int((nm & ~bad).sum())
        res["n_valid_min"] = min(res["n_valid_min"], nvalid)
        vf = nvalid / max(int(nm.sum()), 1)
        res["valid_frac_min"] = min(res["valid_frac_min"], vf)
        if nvalid < 12 or vf < 0.80:
            continue
        res["windows_ok"] += 1
        v = nd[nm & ~bad]
        means.append(float(v.mean()))
        res["span"] = max(res["span"], float(v.max() - v.min()))
        okfull = nm & ~bad
        yy, xx = np.where(okfull)
        res["nd_full"] = max(res["nd_full"], sector_split(nd[yy, xx], yy, xx, cy, cx, 6, 2))
        okr = ring & ~bad
        yy, xx = np.where(okr)
        res["nd_ring"] = max(res["nd_ring"], sector_split(nd[yy, xx], yy, xx, cy, cx, 6, 2))

        m10, m20, active_px = {}, {}, {}
        for s, (dr, dc) in DIRS.items():
            e = pairs[s]
            n1 = shift(nd, dr, dc, np.nan)
            n2 = shift(nd, 2 * dr, 2 * dc, np.nan)
            o2_in_poly = shift(nm, 2 * dr, 2 * dc, True)
            ok = e & np.isfinite(nd) & np.isfinite(n1)
            if ok.sum() == 0:
                continue
            d1 = (nd - n1)[ok]
            use2 = (~o2_in_poly) & np.isfinite(n2)
            d2full = np.where(use2, nd - n2, nd - n1)
            d2 = d2full[ok]
            m10[s] = float(d1.mean()); m20[s] = float(d2.mean())
            act = (np.abs(d1) >= 0.035) | (np.abs(d2) >= 0.045)
            active_px[s] = int(act.sum())      # each edge pair belongs to a unique polygon pixel per side
        if len(m10) < 3 or len(m20) < 3:
            continue
        a10 = sorted(abs(x) for x in m10.values()); a20 = sorted(abs(x) for x in m20.values())
        loso10 = float(np.mean(a10[:-1])); loso20 = float(np.mean(a20[:-1]))
        t10 = sum(x * x for x in a10); t20 = sum(x * x for x in a20)
        e10 = a10[-1] ** 2 / t10 if t10 > 1e-8 else 1.0
        e20 = a20[-1] ** 2 / t20 if t20 > 1e-8 else 1.0
        pos = sum(1 for x in m20.values() if x >= 0.030); neg = sum(1 for x in m20.values() if x <= -0.030)
        contig = sum(1 for s in "NSWE" if active_px.get(s, 0) >= 2)
        score = loso10 * (1 - 0.5 * e10)
        if score > best_score:
            best_score = score
            res.update(best_loso_10m=loso10, best_loso_20m=loso20, e10=e10, e20=e20,
                       same20=max(pos, neg), contig=contig)
        if ("W" in m20 and "E" in m20 and m20["W"] * m20["E"] < -0.0005) or \
           ("N" in m20 and "S" in m20 and m20["N"] * m20["S"] < -0.0005):
            res["rev"] += 1
    res["dormant"] = sum(1 for m in means if m < 0.05)
    res["native_total"] = int(nm.sum()); res["native_ring"] = int(ring.sum()); res["native_core"] = int(core.sum())
    return res


def classify_m3(cid, m, sp_sep, nodata_pct, thr=None):
    t = dict(loso=0.020, share=0.75)
    if thr: t.update(thr)
    r233, r237 = T233.loc[cid], T237.loc[cid]
    area = float(r237["area_ha"]); comp = float(r237["compactness"]); vpct = float(r237["valid_pixel_pct"])
    missing = 4 - int(r233["optical_windows_available"])
    ndmax = float(r233["pixelwise_ndvi_max_b39_mean"]); nstd = float(r237["peak_window_interior_ndvi_std"])
    contrast = abs(float(r237["peak_window_edge_contrast"])); multi = bool(r233["multi_parcel_heterogeneity_flag"])
    if (missing >= 1 or vpct < 95.0 or nodata_pct > 5.0 or m["valid_frac_min"] < 0.90
            or m["n_valid_min"] < 15 or m["windows_ok"] < 4):
        return "INSUFFICIENT_VISUAL_EVIDENCE"
    sp = sp_sep if np.isfinite(sp_sep) else 0.0
    ndsplit = max(m["nd_full"], m["nd_ring"])
    merged = (area > 0.72 or multi or (area > 0.58 and (nstd > 0.080 or (sp > 0.20 and ndsplit >= 0.065)))
              or (area >= 0.65 and m["dormant"] >= 3 and m["span"] >= 0.145))
    transit = (m["rev"] >= 1 and m["best_loso_10m"] < 0.020 and m["best_loso_20m"] < 0.038) or (sp > 0.22 and ndsplit >= 0.070)
    gate = m["e10"] < t["share"] and m["best_loso_10m"] >= t["loso"] and m["contig"] >= 2
    if merged and area >= 0.58: return "POSSIBLE_MERGED_ADJACENT_FIELDS"
    if transit: return "IRREGULAR_OR_AMBIGUOUS_BOUNDARY"
    if comp < 0.45:
        if 0.38 <= comp < 0.45 and gate and nstd <= 0.055 and area <= 0.60 and ndsplit < 0.065:
            return "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE"
        if contrast >= 0.022 and ndmax >= 0.42: return "POSSIBLE_FRAGMENTED_FIELD"
        return "IRREGULAR_OR_AMBIGUOUS_BOUNDARY"
    if not gate: return "IRREGULAR_OR_AMBIGUOUS_BOUNDARY"
    if contrast >= 0.018 and area <= 0.72: return "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE"
    return "IRREGULAR_OR_AMBIGUOUS_BOUNDARY"


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    prior = {str(p.relative_to(ROOT)): sha(p) for d in ["task241_automated_visual_review", "task242_independent_methodology_audit",
             "task243_corrected_automated_visual_review", "task244_edge_case_robustness_audit"] for p in (R / d).glob("*") if p.is_file()}

    cells = sorted(T244["grid_cell"].unique())
    srcs = {c: rasterio.open(CUBES / f"{c}_45band_canonical_EPSG6933_10m.tif") for c in cells}
    audit, recon, fragile = [], [], []
    try:
        for cid in T244.sort_values("global_queue_order").index:
            row = T244.loc[cid]
            m = candidate_metrics(cid, srcs[row["grid_cell"]])
            sp = row["max_split_sepring_fcc"]
            lab = classify_m3(cid, m, sp, float(row["max_opt_nodata_pct"]))
            lab_a = classify_m3(cid, m, sp, float(row["max_opt_nodata_pct"]), dict(loso=0.018, share=0.80))
            lab_b = classify_m3(cid, m, sp, float(row["max_opt_nodata_pct"]), dict(loso=0.022, share=0.70))
            cmp_ = {
                "loso10": (m["best_loso_10m"], row["best_loso_10m"]),
                "loso20": (m["best_loso_20m"], row["best_loso_20m"]),
                "share10": (m["e10"], row["single_side_energy_share_10m"]),
                "span": (m["span"], row["max_span_uneroded_ndvi"]),
                "ndsplit_full": (m["nd_full"], row["max_split_full_ndvi"]),
            }
            diffs = {k: (abs(a - b) if np.isfinite(b) else np.nan) for k, (a, b) in cmp_.items()}
            cnt_ok = (m["native_total"] == row["native_10m_total_px"] and m["native_ring"] == row["native_10m_ring_px"]
                      and m["native_core"] == row["native_10m_core_px"])
            disc = [k for k, d in diffs.items() if np.isfinite(d) and d > 0.002]
            if m["contig"] != row["contiguous_2px_sides"]: disc.append("contiguous_sides")
            if m["rev"] != row["sign_reversal_windows"]: disc.append("sign_reversal_windows")
            if m["same20"] != row["same_sign_sides_20m"]: disc.append("same_sign_sides_20m")
            if not cnt_ok: disc.append("pixel_counts")
            t244 = row["task244_selected_m3_boundary"]
            audit.append(dict(candidate_id=cid, grid_cell=row["grid_cell"],
                              subset="PILOT_20" if cid in PILOT else "EXPANSION_360",
                              native_total=m["native_total"], native_ring=m["native_ring"], native_core=m["native_core"],
                              pixel_counts_match=cnt_ok,
                              loso10_indep=round(m["best_loso_10m"], 4), loso10_t244=row["best_loso_10m"],
                              loso20_indep=round(m["best_loso_20m"], 4), loso20_t244=row["best_loso_20m"],
                              share10_indep=round(m["e10"], 4), share10_t244=row["single_side_energy_share_10m"],
                              contig_indep=m["contig"], contig_t244=row["contiguous_2px_sides"],
                              sign_rev_indep=m["rev"], sign_rev_t244=row["sign_reversal_windows"],
                              span_indep=round(m["span"], 4), span_t244=row["max_span_uneroded_ndvi"],
                              ndsplit_full_indep=round(m["nd_full"], 4), ndsplit_full_t244=row["max_split_full_ndvi"],
                              dormant_windows_indep=m["dormant"], windows_ok_indep=m["windows_ok"],
                              fcc_split_reused_from_t244=True,
                              metric_discrepancies="|".join(disc) if disc else "NONE",
                              max_abs_metric_diff=float(np.nanmax(list(diffs.values()))) if diffs else 0.0))
            fl = (lab != lab_a) or (lab != lab_b)
            recon.append(dict(candidate_id=cid, grid_cell=row["grid_cell"], subset="PILOT_20" if cid in PILOT else "EXPANSION_360",
                              task243_label=T243.loc[cid, "task243_corrected_boundary"],
                              task243_label_matches_csv=(T243.loc[cid, "task243_corrected_boundary"] == row["task243_fixed4px_boundary"]),
                              task244_label=t244, independent_m3_label=lab,
                              labels_match=(lab == t244),
                              task244_changed_flag=bool(row["changed_from_task243"]),
                              changed_recomputed=(T243.loc[cid, "task243_corrected_boundary"] != t244),
                              change_flag_consistent=(bool(row["changed_from_task243"]) == (T243.loc[cid, "task243_corrected_boundary"] != t244)),
                              label_if_loso_0p018_share_0p80=lab_a, label_if_loso_0p022_share_0p70=lab_b,
                              threshold_fragile=fl,
                              task241_original=T241.loc[cid, "task241_visual_boundary_assessment"],
                              human_review_status="NOT_REVIEWED", verification_status="UNVERIFIED", training_eligible=False))
    finally:
        for s in srcs.values(): s.close()

    A = pd.DataFrame(audit); Rc = pd.DataFrame(recon)
    A.to_csv(OUT / "M3_INDEPENDENT_REPRODUCIBILITY_AUDIT.csv", index=False)
    Rc.to_csv(OUT / "TASK244_CLASSIFICATION_RECONCILIATION.csv", index=False)

    # Exceptions
    exc = []
    for _, r in A[A.metric_discrepancies != "NONE"].iterrows():
        exc.append(dict(exception_id=f"E-METRIC-{len(exc)+1:03d}", candidate_id=r.candidate_id, type="METRIC_DISCREPANCY",
                        detail=r.metric_discrepancies, severity="LOW" if r.max_abs_metric_diff < 0.01 else "MEDIUM"))
    for _, r in Rc[~Rc.labels_match].iterrows():
        exc.append(dict(exception_id=f"E-LABEL-{len(exc)+1:03d}", candidate_id=r.candidate_id, type="LABEL_MISMATCH_INDEPENDENT_VS_T244",
                        detail=f"T244={r.task244_label}; independent={r.independent_m3_label}", severity="HIGH"))
    for _, r in Rc[Rc.threshold_fragile].iterrows():
        exc.append(dict(exception_id=f"E-FRAGILE-{len(exc)+1:03d}", candidate_id=r.candidate_id, type="THRESHOLD_FRAGILE_LABEL",
                        detail=f"label flips under +-10% LOSO/share threshold ({r.independent_m3_label} -> {r.label_if_loso_0p018_share_0p80} / {r.label_if_loso_0p022_share_0p70})", severity="MEDIUM"))
    for _, r in Rc[~Rc.change_flag_consistent | ~Rc.task243_label_matches_csv].iterrows():
        exc.append(dict(exception_id=f"E-RECON-{len(exc)+1:03d}", candidate_id=r.candidate_id, type="RECONCILIATION_INCONSISTENCY",
                        detail="changed flag or Task243 label inconsistent", severity="HIGH"))
    pd.DataFrame(exc, columns=["exception_id", "candidate_id", "type", "detail", "severity"]).to_csv(OUT / "TASK245_EXCEPTION_REGISTER.csv", index=False)

    # Edge cases
    ec = {}
    for name, cid in {"M0309": "AP_GRID_10K_CELL_0652_M0309", "M0070": "AP_GRID_10K_CELL_1489_M0070", "M0107": "AP_GRID_10K_CELL_0466_M0107"}.items():
        r = Rc.set_index("candidate_id").loc[cid]
        ec[name] = dict(task244=r.task244_label, independent=r.independent_m3_label)
    expected = {"M0309": "IRREGULAR_OR_AMBIGUOUS_BOUNDARY", "M0070": "IRREGULAR_OR_AMBIGUOUS_BOUNDARY", "M0107": "POSSIBLE_MERGED_ADJACENT_FIELDS"}
    ec_pass = all(ec[k]["independent"] == expected[k] for k in ec)

    counts_t244 = Rc.task244_label.value_counts().to_dict()
    counts_ind = Rc.independent_m3_label.value_counts().to_dict()
    expected_counts = {"VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE": 154, "POSSIBLE_MERGED_ADJACENT_FIELDS": 47,
                       "IRREGULAR_OR_AMBIGUOUS_BOUNDARY": 99, "POSSIBLE_FRAGMENTED_FIELD": 21, "INSUFFICIENT_VISUAL_EVIDENCE": 59}
    after = {str(p.relative_to(ROOT)): sha(p) for d in ["task241_automated_visual_review", "task242_independent_methodology_audit",
             "task243_corrected_automated_visual_review", "task244_edge_case_robustness_audit"] for p in (R / d).glob("*") if p.is_file()}

    # protected baseline
    matched = tot = 0
    for line in (ROOT / "deployment" / "protected_hashes_baseline.tsv").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip(): continue
        h, _, p = line.split("\t")[:3]; tot += 1
        if Path(p.strip()).exists() and sha(p.strip()).lower() == h.strip().lower(): matched += 1

    summary = dict(
        task="TASK245", timestamp_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        candidates=len(Rc), unique_ids=int(Rc.candidate_id.nunique()),
        task244_counts=counts_t244, independent_counts=counts_ind, expected_counts=expected_counts,
        task244_counts_match_expected=(counts_t244 == expected_counts),
        independent_counts_match_expected=(counts_ind == expected_counts),
        label_match=int(Rc.labels_match.sum()), label_mismatch=int((~Rc.labels_match).sum()),
        changes_flagged_t244=int(Rc.task244_changed_flag.sum()), changes_recomputed=int(Rc.changed_recomputed.sum()),
        change_flag_inconsistencies=int((~Rc.change_flag_consistent).sum()),
        metric_discrepancy_candidates=int((A.metric_discrepancies != "NONE").sum()),
        pixel_count_mismatches=int((~A.pixel_counts_match).sum()),
        threshold_fragile_labels=int(Rc.threshold_fragile.sum()),
        edge_cases=ec, edge_cases_pass=ec_pass,
        prior_outputs_unchanged=(prior == after), prior_files_hashed=len(after),
        protected_baseline=f"{matched}/{tot}",
        all_unverified=bool((Rc.verification_status == "UNVERIFIED").all()), training_eligible_true=int(Rc.training_eligible.sum()),
        reviewed_count=0, cell1303_candidates=int(Rc.grid_cell.str.contains("1303").sum()),
        fcc_split_independently_recomputed=False)
    (OUT / "TASK245_DATA_INTEGRITY_REPORT.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
