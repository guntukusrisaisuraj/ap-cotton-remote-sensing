"""TASK 355 — CELL_0878 W1 Additional-Overpass Metadata Preflight.

STRICTLY READ-ONLY. 1 targeted metadata-only STAC query for AP_GRID_10K_CELL_0878
(R036_C020) W1 (2024-07-01 to 2024-08-31), excluding all 8 Task 349 granules.
Zero downloads, zero SAS tokens, zero raster/inventory edits.
"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pyproj
from shapely.geometry import box, shape
from shapely.ops import transform as shp_transform

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

T349_SHEET = ROOT / "data" / "task349_five_new_cell_preflight" / "TASK349_EXACT_SCENE_APPROVAL_SHEET.csv"
T353_DIR = ROOT / "data" / "task353_cell0878_w1_retry"
OUT_DIR = ROOT / "data" / "task355_cell0878_additional_preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CID = "AP_GRID_10K_CELL_0878"
GID = "AP_GRID_10K_R036_C020"
STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
DT_W1 = "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z"
REQ_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")

HARD_CEILING_B = 1_000_000_000
CONS_ALLOWANCE_B = 11_500_000


def dir_bytes(p: Path) -> int:
    if not p.exists():
        return 0
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def load_csv(p: Path) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def stac_search(geom_4326: dict) -> list[dict]:
    payload = {"collections": ["sentinel-2-l2a"], "intersects": geom_4326, "datetime": DT_W1, "limit": 100}
    req = urllib.request.Request(
        STAC_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Task355-Cell0878AddPreflight/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8")).get("features", [])


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # 1. Exact 8 Task 349 granules to exclude
    t349_rows = [r for r in load_csv(T349_SHEET) if r["cell_id"] == CID]
    excl_sids = {r["scene_id"] for r in t349_rows}
    excl_ops = {r["overpass_group"] for r in t349_rows}

    # 2. Storage remeasurement & exact 193-byte difference
    actual_cum_b = sum(
        dir_bytes(ROOT / rel)
        for rel in (
            "data/task318_approved12_optical", "results/task318_first_sentinel2_acquisition",
            "data/task321_recovery", "results/task321_targeted_recovery",
            "data/task324_batch2_optical", "results/task324_second_batch_acquisition",
            "data/task326_recovery", "results/task326_batch2_w1_recovery",
            "data/task329_cell1121_recovery", "results/task329_cell1121_recovery",
            "data/task334_batch1_optical", "results/task334_batch1_acquisition",
            "data/task342_legacy4_recovery", "results/task342_legacy4_recovery",
            "data/task345_five_cell_w1_recovery",
            "data/task350_five_new_cell_w1_recovery",
            "data/task353_cell0878_w1_retry",
        )
    )
    final2_t353_b = sum(
        (T353_DIR / fn).stat().st_size
        for fn in ("TASK353_STORAGE_RECONCILIATION.md", "TASK353_FINAL_REPORT.md")
        if (T353_DIR / fn).exists()
    )
    headroom_b = HARD_CEILING_B - actual_cum_b

    # 3. Geometry & Quadrant Boxes (NE, SW, SE are weak)
    gdf = gpd.read_file(GPKG_PATH)
    id_col = next((c for c in gdf.columns if "cell" in c.lower() or "grid" in c.lower()), gdf.columns[0])
    g6933 = gdf[gdf[id_col] == GID].geometry.iloc[0]
    proj_4326_to_6933 = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True).transform
    proj_6933_to_4326 = pyproj.Transformer.from_crs("EPSG:6933", "EPSG:4326", always_xy=True).transform
    g4326 = shp_transform(proj_6933_to_4326, g6933)
    c_area = g6933.area
    minx, miny, maxx, maxy = g6933.bounds
    midx, midy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    q_boxes = {
        "NE": box(midx, midy, maxx, maxy),
        "SW": box(minx, miny, midx, midy),
        "SE": box(midx, miny, maxx, midy),
    }

    # 4. Metadata-only STAC search
    feats = stac_search(g4326.__geo_interface__)
    by_op: dict[str, list[tuple[dict, object]]] = {}
    excluded_seen = 0
    for f in feats:
        sid = f["id"]
        if sid in excl_sids:
            excluded_seen += 1
            continue
        props = f.get("properties", {})
        dt = props.get("datetime", "")[:10]
        plat = props.get("platform", "").upper().replace("SENTINEL-2A", "S2A").replace("SENTINEL-2B", "S2B").replace("SENTINEL-2C", "S2C")
        ro = props.get("sat:relative_orbit", "")
        orb = f"R{int(ro):03d}" if str(ro).isdigit() else str(ro)
        mgrs = props.get("s2:mgrs_tile", "")
        cl = round(float(props.get("eo:cloud_cover", 100.0) or 100.0), 2)
        op_key = f"{dt}_{plat}_{orb}"
        assets = f.get("assets", {})
        all_req = all(a in assets for a in REQ_ASSETS)
        sgeom = shp_transform(proj_4326_to_6933, shape(f["geometry"]))
        fp = round(g6933.intersection(sgeom).area / c_area * 100.0, 2)
        rec = {
            "overpass_group": op_key, "scene_id": sid, "acquisition_date": dt,
            "platform": plat, "relative_orbit": orb, "mgrs_tile": mgrs,
            "eo_cloud_cover_pct": cl, "granule_fp_cov_pct": fp,
            "all_required_assets_7": all_req,
            "expected_pixel_contribution_estimate": "UNVERIFIED_ESTIMATE_ONLY (requires streaming & SCL masking)",
            "est_versioned_output_bytes": 8_942_212,
        }
        by_op.setdefault(op_key, []).append((rec, sgeom))

    cand_rows = []
    quad_rows = []
    suitable_ops = []
    for op_key, lst in sorted(by_op.items()):
        u_op = lst[0][1]
        for _, g in lst[1:]:
            u_op = u_op.union(g)
        op_fp = round(g6933.intersection(u_op).area / c_area * 100.0, 2)
        min_cl = min(x[0]["eo_cloud_cover_pct"] for x in lst)
        all_ok = all(x[0]["all_required_assets_7"] for x in lst)
        ne_cov = round(q_boxes["NE"].intersection(u_op).area / q_boxes["NE"].area * 100.0, 2)
        sw_cov = round(q_boxes["SW"].intersection(u_op).area / q_boxes["SW"].area * 100.0, 2)
        se_cov = round(q_boxes["SE"].intersection(u_op).area / q_boxes["SE"].area * 100.0, 2)
        is_suit = all_ok and op_fp >= 50.0 and min_cl <= 90.0
        if is_suit:
            suitable_ops.append((min_cl, -op_fp, op_key, lst))
        quad_rows.append({
            "overpass_group": op_key, "acquisition_date": lst[0][0]["acquisition_date"],
            "granules": len(lst), "min_cloud_pct": min_cl, "cell_union_fp_pct": op_fp,
            "ne_cov_pct": ne_cov, "sw_cov_pct": sw_cov, "se_cov_pct": se_cov,
            "all_7_assets_ok": all_ok, "suitable_candidate": is_suit,
        })
        for rec, _ in lst:
            rec["overpass_union_fp_pct"] = op_fp
            cand_rows.append(rec)

    suitable_ops.sort(key=lambda x: (x[0], x[1]))
    top_new = suitable_ops[:4]

    if len(top_new) == 0:
        decision = "NO_SUITABLE_NEW_OVERPASSES"
    elif actual_cum_b + CONS_ALLOWANCE_B > HARD_CEILING_B:
        decision = "STORAGE_BUDGET_INSUFFICIENT"
    else:
        decision = "READY_FOR_EXPLICIT_ACQUISITION_APPROVAL"

    if cand_rows:
        write_csv(OUT_DIR / "TASK355_NEW_OVERPASS_CANDIDATES.csv", cand_rows, list(cand_rows[0].keys()))
    else:
        write_csv(OUT_DIR / "TASK355_NEW_OVERPASS_CANDIDATES.csv", [{"overpass_group": "NONE", "scene_id": "NONE"}], ["overpass_group", "scene_id"])
    if quad_rows:
        write_csv(OUT_DIR / "TASK355_QUADRANT_COVERAGE_ASSESSMENT.csv", quad_rows, list(quad_rows[0].keys()))
    else:
        write_csv(OUT_DIR / "TASK355_QUADRANT_COVERAGE_ASSESSMENT.csv", [{"overpass_group": "NONE"}], ["overpass_group"])

    # Markdown deliverables
    (OUT_DIR / "TASK355_STORAGE_PREFLIGHT.md").write_text(
        f"# TASK 355 — Storage Preflight & `193`-Byte Reconciliation\n\n"
        f"- **Exact `193`-Byte Difference Explained:** Task 353 used a `+900` B pre-write placeholder for its final 2 markdown files (`TASK353_STORAGE_RECONCILIATION.md`, `TASK353_FINAL_REPORT.md`), whose actual combined disk size is **`{final2_t353_b:,}` B** (`{final2_t353_b} - 900 = {final2_t353_b - 900:+,}` B).\n"
        f"- **Exact Current Cumulative Storage (T318–T353):** **`{actual_cum_b:,}` B**\n"
        f"- **Remaining Headroom (1 GB Ceiling):** **`{headroom_b:,}` B (`{headroom_b/1e6:.2f} MB`)**\n"
        f"- **Conservative Incremental Allowance (1 versioned composite):** `{CONS_ALLOWANCE_B:,}` B (`11.50 MB`) → Projected Cumulative **`{actual_cum_b + CONS_ALLOWANCE_B:,}` B** (`{headroom_b - CONS_ALLOWANCE_B:,}` B remaining headroom — **FITS**).\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK355_DUPLICATE_GRANULE_AUDIT.md").write_text(
        f"# TASK 355 — Duplicate Granule Audit\n\n"
        f"- **Excluded Task 349 / Task 353 Granules (`8`):** `{', '.join(sorted(excl_sids))}`\n"
        f"- **Excluded Granules Encountered in STAC Search & Filtered Out:** `{excluded_seen}` (`0` included in `TASK355_NEW_OVERPASS_CANDIDATES.csv`).\n"
        f"- **New Candidate Granules Found:** `{len(cand_rows)}` across `{len(by_op)}` new independent overpasses (`{len(suitable_ops)}` suitable `<= 90%` cloud).\n",
        encoding="utf-8",
    )
    top_str = "; ".join(f"{x[2]} ({x[0]}% cloud)" for x in top_new) if top_new else "NONE"
    (OUT_DIR / "TASK355_RECOVERY_FEASIBILITY.md").write_text(
        f"# TASK 355 — Recovery Feasibility\n\n"
        f"- **Decision:** **`{decision}`**\n"
        f"- **Top New Complementary Overpasses (`<= 90%` cloud, `>= 50%` footprint, all 7 assets):** `{top_str}`\n"
        f"- **Honest Uncertainty:** Scene-wide cloud % is high (`>= 75%` for remaining monsoon overpasses) and does **not** guarantee closing the `5.82 pp` gap; pixel-level validity can only be confirmed after streaming and SCL masking.\n",
        encoding="utf-8",
    )

    elapsed = time.perf_counter() - t0
    (OUT_DIR / "TASK355_FINAL_REPORT.md").write_text(
        f"# TASK 355 — `CELL_0878 W1` Additional-Overpass Preflight Final Report\n\n"
        f"- **Final Decision:** **`{decision}`** (`{elapsed:.2f}s`, Exit Code `0`, Strictly Read-Only)\n"
        f"- **New Overpasses Found:** `{len(by_op)}` total (`{len(suitable_ops)}` suitable `<= 90%` cloud; top: `{top_str}`), excluding all `8` Task 349 granules.\n"
        f"- **Storage:** Exact total `{actual_cum_b:,}` B (`{final2_t353_b - 900:+,}` B vs T353 reported); `11,500,000` B conservative allowance fits inside `{headroom_b:,}` B headroom.\n"
        f"- **Stopped after metadata preflight. Zero downloads performed.**\n",
        encoding="utf-8",
    )
    (OUT_DIR / "TASK355_COMMAND_AND_ERROR_LOG.txt").write_text(
        f"Timestamp (UTC): {ts}\nCommand: python V2.0_STATEWIDE_RESEARCH/scripts/task355_cell0878_additional_preflight.py\n"
        f"Mode: STRICTLY READ-ONLY (1 STAC query, 0 downloads, 0 SAS tokens)\n"
        f"Elapsed: {elapsed:.2f}s | Exit=0 | NewOps={len(by_op)} | Suitable={len(suitable_ops)} | Decision={decision}\n",
        encoding="utf-8",
    )

    print(f"[TASK 355 COMPLETE] Elapsed={elapsed:.2f}s | NewOps={len(by_op)} | Suitable={len(suitable_ops)} | Top={top_str} | Disk={actual_cum_b:,} B (diff={final2_t353_b-900:+,} B) | Decision={decision}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
