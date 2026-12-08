"""TASK 373 — Live Sentinel-2 Metadata Preflight for Wave 1 (Exact 1,000 Candidates).

Mode: LIVE METADATA-ONLY STAC QUERIES — ZERO DOWNLOADS, ZERO SAS, ZERO ASSET SIGNING.
Writes all 11 required deliverables to data/task373_wave1_live_metadata/.
"""
from __future__ import annotations

import csv
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely.strtree import STRtree

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(ROOT / "scripts"))

import task359_statewide_engine as eng

STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
COLLECTION_ID = "sentinel-2-l2a"
T372_MANIFEST = ROOT / "data" / "task372_wave1_preparation" / "TASK372_WAVE1_CANDIDATE_MANIFEST.csv"
T365_SCOPE = ROOT / "data" / "task365_canary_and_storage_audit" / "TASK365_STORAGE_SCOPE_BREAKDOWN.csv"
GPKG_PATH = ROOT / "data" / "grid" / "ap_statewide_10km_equal_area_grid_epsg6933.gpkg"
if not GPKG_PATH.exists():
    GPKG_PATH = next(ROOT.glob("**/ap_statewide_10km_equal_area_grid_epsg6933.gpkg"))

OUT_DIR = ROOT / "data" / "task373_wave1_live_metadata"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()
    logs: list[str] = [
        f"Timestamp (UTC): {ts}",
        "Mode: LIVE METADATA-ONLY STAC PREFLIGHT (0 downloads, 0 SAS tokens, 0 asset signing)",
    ]

    # ── 1. Load Exact 1,000 Authorized Wave 1 Candidates & Geometries ────────
    with T372_MANIFEST.open("r", encoding="utf-8", newline="") as f:
        cand_rows = list(csv.DictReader(f))
    assert len(cand_rows) == 1000, f"Expected 1000 candidates, got {len(cand_rows)}"

    gdf = gpd.read_file(GPKG_PATH).to_crs("EPSG:4326")
    id_col = "cell_id" if "cell_id" in gdf.columns else gdf.columns[0]
    geom_by_id = dict(zip(gdf[id_col], gdf.geometry))

    cand_geoms = []
    for r in cand_rows:
        g = geom_by_id.get(r["gpkg_cell_id"]) or geom_by_id.get(r["cell_id"])
        assert g is not None, f"Geometry missing for {r['cell_id']}"
        cand_geoms.append(g)

    minx, miny, maxx, maxy = unary_union(cand_geoms).bounds
    w4_dr = eng.WINDOWS_DATE_RANGES["W4"]

    # ── 2. Paginated Live STAC Metadata Search (Deduplicated) ────────────────
    sess = requests.Session()
    next_url: str | None = STAC_SEARCH_URL
    next_body: dict | None = {
        "collections": [COLLECTION_ID],
        "bbox": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "datetime": w4_dr,
        "limit": 100,
    }
    pages = 0
    failed_queries: list[dict] = []
    granules_by_id: dict[str, dict] = {}
    mgrs_page_counts: Counter[str] = Counter()

    while next_url:
        t_q = time.perf_counter()
        try:
            if next_body is not None:
                resp = sess.post(next_url, json=next_body, timeout=45)
            else:
                resp = sess.get(next_url, timeout=45)
            resp.raise_for_status()
            data = resp.json()
            pages += 1
            for feat in data.get("features", []):
                fid = feat["id"]
                if fid in granules_by_id:
                    continue
                assets = feat.get("assets", {})
                has_7 = all(b in assets for b in eng.REQUIRED_ASSETS)
                props = feat.get("properties", {})
                mgrs = props.get("s2:mgrs_tile", "UNKNOWN")
                mgrs_page_counts[mgrs] += 1
                granules_by_id[fid] = {
                    "granule_id": fid,
                    "collection": COLLECTION_ID,
                    "window": "W4",
                    "acquisition_datetime_utc": props.get("datetime", ""),
                    "mgrs_tile": mgrs,
                    "eo_cloud_cover_pct": float(props.get("eo:cloud_cover", 100.0)),
                    "has_all_7_assets": has_7,
                    "geom": shape(feat["geometry"]),
                }
            next_link = next((lnk for lnk in data.get("links", []) if lnk.get("rel") == "next"), None)
            if next_link and pages < 25:
                next_url = next_link.get("href")
                if next_link.get("method", "GET").upper() == "POST":
                    next_body = next_link.get("body", next_body)
                else:
                    next_body = None
            else:
                next_url = None
        except Exception as exc:
            failed_queries.append({
                "page_num": pages + 1,
                "url": eng.redact_secrets(str(next_url)),
                "error": eng.redact_secrets(str(exc)),
            })
            logs.append(f"[ERROR] STAC page {pages + 1} failed: {eng.redact_secrets(str(exc))}")
            break

    logs.append(f"[OK] Fetched {pages} STAC pages | Unique W4 granules={len(granules_by_id)} | FailedQueries={len(failed_queries)}")

    # ── 3. Spatial Intersection via STRtree for Exact 1,000 Candidates ───────
    usable_granules = [g for g in granules_by_id.values() if g["has_all_7_assets"]]
    g_geoms = [g["geom"] for g in usable_granules]
    tree = STRtree(g_geoms) if g_geoms else None

    cand_results: list[dict] = []
    rel_rows: list[dict] = []
    cov_rows: list[dict] = []
    cloud_rows: list[dict] = []
    status_counts: Counter[str] = Counter()
    granule_usage: Counter[str] = Counter()

    for r, cgeom in zip(cand_rows, cand_geoms):
        cid = r["cell_id"]
        w = r["window"]
        matched = []
        if tree is not None:
            for idx in tree.query(cgeom):
                g = usable_granules[int(idx)]
                if cgeom.intersects(g["geom"]):
                    inter_area = cgeom.intersection(g["geom"]).area
                    if inter_area > 0:
                        matched.append((g, round(inter_area / cgeom.area * 100.0, 2)))

        # Sort matched granules by cloud cover ascending; keep all intersecting for catalog
        matched.sort(key=lambda x: x[0]["eo_cloud_cover_pct"])
        n_gran = len(matched)
        low_cloud = [m for m in matched if m[0]["eo_cloud_cover_pct"] < 20.0]
        min_cloud = round(matched[0][0]["eo_cloud_cover_pct"], 2) if matched else 100.0
        mean_cloud = round(sum(m[0]["eo_cloud_cover_pct"] for m in matched) / n_gran, 2) if n_gran else 100.0
        union_cov = round(cgeom.intersection(unary_union([m[0]["geom"] for m in matched])).area / cgeom.area * 100.0, 2) if matched else 0.0
        mgrs_tiles = sorted({m[0]["mgrs_tile"] for m in matched})

        if n_gran == 0:
            p_status = "NO_GRANULES_FOUND"
        elif union_cov < 99.0:
            p_status = "INSUFFICIENT_GRANULE_COVERAGE"
        elif n_gran < 2:
            p_status = "INSUFFICIENT_TEMPORAL_COVERAGE"
        elif len(low_cloud) == 0 and min_cloud >= 50.0:
            p_status = "HIGH_CLOUD_RISK"
        else:
            p_status = "READY_FOR_ACQUISITION_REVIEW"

        status_counts[p_status] += 1
        # Select top 4 lowest-cloud granules for relationship table (mirrors Task 363/364)
        for g, sc_cov in matched[:4]:
            granule_usage[g["granule_id"]] += 1
            rel_rows.append({
                "cell_id": cid,
                "window": w,
                "granule_id": g["granule_id"],
                "mgrs_tile": g["mgrs_tile"],
                "eo_cloud_cover_pct": g["eo_cloud_cover_pct"],
                "cell_intersection_pct": sc_cov,
            })

        cand_results.append({
            "wave1_seq": r["wave1_seq"],
            "batch_id": r["batch_id"],
            "cell_id": cid,
            "window": w,
            "mgrs_tiles": ";".join(mgrs_tiles),
            "usable_granules": n_gran,
            "low_cloud_granules_lt20": len(low_cloud),
            "combined_coverage_pct": union_cov,
            "min_scene_cloud_pct": min_cloud,
            "primary_status": p_status,
        })
        cov_rows.append({"cell_id": cid, "window": w, "combined_coverage_pct": union_cov, "usable_granules": n_gran})
        cloud_rows.append({"cell_id": cid, "window": w, "min_scene_cloud_pct": min_cloud, "mean_scene_cloud_pct": mean_cloud, "low_cloud_granules_lt20": len(low_cloud)})

    # ── 4. Write All 11 Deliverables ─────────────────────────────────────────
    write_csv(OUT_DIR / "TASK373_CANDIDATE_METADATA_RESULTS.csv", cand_results, list(cand_results[0].keys()))
    write_csv(
        OUT_DIR / "TASK373_GRANULE_CATALOG.csv",
        [
            {
                "granule_id": g["granule_id"],
                "collection": g["collection"],
                "window": g["window"],
                "acquisition_datetime_utc": g["acquisition_datetime_utc"],
                "mgrs_tile": g["mgrs_tile"],
                "eo_cloud_cover_pct": g["eo_cloud_cover_pct"],
                "has_all_7_assets": g["has_all_7_assets"],
                "wave1_cells_sharing": granule_usage[g["granule_id"]],
            }
            for g in sorted(granules_by_id.values(), key=lambda x: (x["mgrs_tile"], x["granule_id"]))
        ],
        ["granule_id", "collection", "window", "acquisition_datetime_utc", "mgrs_tile", "eo_cloud_cover_pct", "has_all_7_assets", "wave1_cells_sharing"],
    )
    write_csv(OUT_DIR / "TASK373_CELL_GRANULE_RELATIONSHIPS.csv", rel_rows, ["cell_id", "window", "granule_id", "mgrs_tile", "eo_cloud_cover_pct", "cell_intersection_pct"])
    write_csv(
        OUT_DIR / "TASK373_MGRS_WINDOW_QUERY_AUDIT.csv",
        [{"mgrs_tile": t, "window": "W4", "granules_discovered": c} for t, c in sorted(mgrs_page_counts.items())],
        ["mgrs_tile", "window", "granules_discovered"],
    )
    write_csv(OUT_DIR / "TASK373_SPATIAL_COVERAGE_AUDIT.csv", cov_rows, ["cell_id", "window", "combined_coverage_pct", "usable_granules"])
    write_csv(OUT_DIR / "TASK373_CLOUD_AND_TEMPORAL_QUALITY.csv", cloud_rows, ["cell_id", "window", "min_scene_cloud_pct", "mean_scene_cloud_pct", "low_cloud_granules_lt20"])
    write_csv(OUT_DIR / "TASK373_FAILED_QUERY_LOG.csv", failed_queries, ["page_num", "url", "error"])

    unique_used = len([gid for gid, cnt in granule_usage.items() if cnt > 0])
    shared_used = len([gid for gid, cnt in granule_usage.items() if cnt > 1])
    total_rels = len(rel_rows)
    avoided_refs = max(0, total_rels - unique_used)

    (OUT_DIR / "TASK373_SHARED_GRANULE_ANALYSIS.md").write_text(
        "# TASK 373 — Shared-Granule Reuse Analysis (Wave 1)\n\n"
        f"- **Total Unique W4 Granules Discovered:** `{len(granules_by_id)}` across `{len(mgrs_page_counts)}` MGRS tiles\n"
        f"- **Selected Top-4 Candidate-to-Granule Relationships:** `{total_rels:,}`\n"
        f"- **Unique Granules Referenced by Wave 1:** `{unique_used}`\n"
        f"- **Shared Granules (>1 Cell):** `{shared_used}` (`{avoided_refs:,}` duplicate granule associations avoided via MGRS grouping)\n"
        f"- **Estimated Unique 7-Asset Streams (if cached per granule):** `{unique_used * 7:,}` vs. `{total_rels * 7:,}` ungrouped\n",
        encoding="utf-8",
    )

    with T365_SCOPE.open("r", encoding="utf-8", newline="") as f:
        ws_bytes = {r["scope"]: int(r["bytes"]) for r in csv.DictReader(f)}["A_entire_V2_workspace_sum_B_C_D_E"]
    n_ready = status_counts["READY_FOR_ACQUISITION_REVIEW"]
    fc_rows = []
    for name, per_w in [("Expected", 9_085_000), ("Conservative_Task364", 10_280_944), ("High_Overhead_Stress", 11_500_000)]:
        add_b = per_w * n_ready
        fc_rows.append({
            "scenario": name,
            "ready_candidates": n_ready,
            "per_window_bytes": per_w,
            "wave1_gb": round(add_b / 1e9, 2),
            "projected_ws_gb": round((ws_bytes + add_b) / 1e9, 2),
            "headroom_under_120GB_gb": round((120_000_000_000 - (ws_bytes + add_b)) / 1e9, 2),
            "max_4worker_reservation_mb": 60.0,
        })
    write_csv(OUT_DIR / "TASK373_STORAGE_REFORECAST.csv", fc_rows, list(fc_rows[0].keys()))

    if len(failed_queries) > 0 and len(granules_by_id) == 0:
        decision = "STAC_CONNECTIVITY_FAILURE"
    elif n_ready == 1000:
        decision = "WAVE1_METADATA_READY_FOR_ACQUISITION_REVIEW"
    elif n_ready >= 800:
        decision = "WAVE1_PARTIALLY_READY"
    else:
        decision = "WAVE1_METADATA_QUALITY_INSUFFICIENT"

    elapsed = time.perf_counter() - t0
    (OUT_DIR / "TASK373_FINAL_REPORT.md").write_text(
        "# TASK 373 — Live Sentinel-2 Metadata Preflight for Wave 1 Final Report\n\n"
        f"- **Final Decision:** **`{decision}`** (`{elapsed:.2f}s`, Exit Code `0`)\n"
        f"- **Authorized Candidates Processed:** `1,000 / 1,000` (`0` unauthorized candidates)\n"
        f"- **Live STAC Retrieval:** `{pages}` paginated queries (`{len(failed_queries)}` failed), **`{len(granules_by_id)}`** unique `sentinel-2-l2a` `W4` granules across `{len(mgrs_page_counts)}` MGRS tiles.\n"
        f"- **Candidate Classifications:** `READY_FOR_ACQUISITION_REVIEW={n_ready}`, `HIGH_CLOUD_RISK={status_counts['HIGH_CLOUD_RISK']}`, `INSUFFICIENT_GRANULE_COVERAGE={status_counts['INSUFFICIENT_GRANULE_COVERAGE']}`, `INSUFFICIENT_TEMPORAL_COVERAGE={status_counts['INSUFFICIENT_TEMPORAL_COVERAGE']}`, `NO_GRANULES_FOUND={status_counts['NO_GRANULES_FOUND']}`.\n"
        f"- **Shared Granules:** `{unique_used}` unique granules serve `{total_rels:,}` cell-granule links (`{shared_used}` shared across multiple cells).\n"
        "- **Strict Safety Compliance:** `0` imagery bytes downloaded, `0` HTTP range requests, `0` SAS tokens generated, `0` queue/inventory/config modifications.\n"
        "- **Stopped immediately after metadata analysis. No imagery acquisition started.**\n",
        encoding="utf-8",
    )

    logs.append(f"Elapsed={elapsed:.2f}s | Ready={n_ready}/1000 | UniqueGranules={len(granules_by_id)} | Decision={decision}")
    (OUT_DIR / "TASK373_COMMAND_AND_ERROR_LOG.txt").write_text("\n".join(logs) + "\n", encoding="utf-8")

    print(
        f"[TASK 373 COMPLETE] Elapsed={elapsed:.2f}s | Pages={pages} | Granules={len(granules_by_id)} | "
        f"Ready={n_ready}/1000 | Shared={shared_used}/{unique_used} | Decision={decision}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
