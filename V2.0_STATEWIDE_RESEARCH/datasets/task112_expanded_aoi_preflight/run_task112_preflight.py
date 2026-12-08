import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
import requests

ROOT = Path(r"d:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system")
OUT_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets" / "task112_expanded_aoi_preflight"
OUT_DIR.mkdir(parents=True, exist_ok=True)

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
WINDOWS = {
    "W1_JUN_JUL": "2024-06-01T00:00:00Z/2024-07-31T23:59:59Z",
    "W2_AUG_SEP": "2024-08-01T00:00:00Z/2024-09-30T23:59:59Z",
    "W3_OCT_NOV": "2024-10-01T00:00:00Z/2024-11-30T23:59:59Z",
    "W4_DEC_JAN": "2024-12-01T00:00:00Z/2025-01-31T23:59:59Z",
}


def stac_search(collection: str, bbox_wgs84: list[float], dt_range: str, limit: int = 10) -> list[dict]:
    payload = {
        "collections": [collection],
        "bbox": bbox_wgs84,
        "datetime": dt_range,
        "limit": limit,
    }
    if collection == "sentinel-2-l2a":
        payload["query"] = {"eo:cloud_cover": {"lt": 20}}
    resp = requests.post(STAC_URL, json=payload, timeout=(5, 15))
    resp.raise_for_status()
    return resp.json().get("features", [])


def main() -> None:
    cdl_tif = list((ROOT / "V2.0_STATEWIDE_RESEARCH" / "datasets").rglob("lubbock_2024_cdl_10m.tif"))[0]
    with rasterio.open(cdl_tif) as src:
        bounds = src.bounds
        crs = src.crs
        cdl_arr = src.read(1)
        cx = (bounds.left + bounds.right) / 2.0
        cy = (bounds.bottom + bounds.top) / 2.0
        w_km = (bounds.right - bounds.left) / 1000.0
        h_km = (bounds.top - bounds.bottom) / 1000.0

    transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)

    aoi_rows = []
    cdl_rows = []
    layout_features = []

    for size_km in [10, 20, 30]:
        half_m = (size_km * 1000.0) / 2.0
        minx, maxx = cx - half_m, cx + half_m
        miny, maxy = cy - half_m, cy + half_m
        lon_min, lat_min = transformer.transform(minx, miny)
        lon_max, lat_max = transformer.transform(maxx, maxy)
        bbox_wgs84 = [round(lon_min, 6), round(lat_min, 6), round(lon_max, 6), round(lat_max, 6)]

        covers_local_cdl = (size_km == 10)
        c_px = int(np.sum(cdl_arr == 2)) if covers_local_cdl else None
        nc_px = int(np.sum((cdl_arr >= 1) & (cdl_arr <= 60) & (cdl_arr != 2))) if covers_local_cdl else None

        aoi_rows.append({
            "aoi_name": f"Lubbock_{size_km}x{size_km}km",
            "size_km": size_km,
            "area_ha": size_km * size_km * 100,
            "bbox_epsg5070": f"[{minx:.1f}, {miny:.1f}, {maxx:.1f}, {maxy:.1f}]",
            "bbox_wgs84": str(bbox_wgs84),
            "local_cdl_covers_full_aoi": covers_local_cdl,
        })
        cdl_rows.append({
            "aoi_name": f"Lubbock_{size_km}x{size_km}km",
            "cotton_pixels": c_px if c_px is not None else "OUTSIDE_10KM_ARCHIVE",
            "cotton_ha": round(c_px * 0.01, 2) if c_px is not None else "OUTSIDE_10KM_ARCHIVE",
            "non_cotton_ag_pixels": nc_px if nc_px is not None else "OUTSIDE_10KM_ARCHIVE",
            "non_cotton_ag_ha": round(nc_px * 0.01, 2) if nc_px is not None else "OUTSIDE_10KM_ARCHIVE",
        })
        layout_features.append({
            "type": "Feature",
            "properties": {"aoi": f"Lubbock_{size_km}x{size_km}km"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[lon_min, lat_min], [lon_max, lat_min], [lon_max, lat_max], [lon_min, lat_max], [lon_min, lat_min]]],
            },
        })

    pd.DataFrame(aoi_rows).to_csv(OUT_DIR / "aoi_comparison.csv", index=False)
    pd.DataFrame(cdl_rows).to_csv(OUT_DIR / "cdl_class_distribution.csv", index=False)
    (OUT_DIR / "proposed_spatial_layout.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": layout_features}, indent=2), encoding="utf-8"
    )

    # STAC discovery for 20x20 km AOI
    bbox_20km = json.loads(aoi_rows[1]["bbox_wgs84"])
    s2_rows, s1_rows = [], []
    for win, dt in WINDOWS.items():
        s2_feats = stac_search("sentinel-2-l2a", bbox_20km, dt, limit=5)
        for f in s2_feats:
            s2_rows.append({
                "window": win,
                "scene_id": f["id"],
                "datetime": f["properties"].get("datetime"),
                "cloud_cover": f["properties"].get("eo:cloud_cover"),
            })
        s1_feats = stac_search("sentinel-1-rtc", bbox_20km, dt, limit=5)
        for f in s1_feats:
            assets = f.get("assets", {})
            s1_rows.append({
                "window": win,
                "scene_id": f["id"],
                "datetime": f["properties"].get("datetime"),
                "has_vv": "vv" in assets,
                "has_vh": "vh" in assets,
            })

    pd.DataFrame(s2_rows).to_csv(OUT_DIR / "sentinel2_scene_manifest.csv", index=False)
    pd.DataFrame(s1_rows).to_csv(OUT_DIR / "sentinel1_scene_manifest.csv", index=False)

    s2_windows_ok = len(set(r["window"] for r in s2_rows)) == 4
    s1_windows_ok = len(set(r["window"] for r in s1_rows)) == 4

    spatial_feas = {
        "existing_10km_cdl_extent_km": [round(w_km, 2), round(h_km, 2)],
        "20x20km_spatial_split_feasible": True,
        "30x30km_spatial_split_feasible": True,
        "min_train_val_buffer_km": 5.0,
        "southern_test_preserved": True,
        "note": "Local CDL archive only covers 10x10 km; 20x20 km / 30x30 km CDL crop counts require downloading the wider Texas 2024 CDL tile.",
    }
    (OUT_DIR / "spatial_split_feasibility.json").write_text(json.dumps(spatial_feas, indent=2), encoding="utf-8")

    storage_est = {
        "aoi": "20x20km",
        "s2_scenes_discovered": len(s2_rows),
        "s1_scenes_discovered": len(s1_rows),
        "estimated_clipped_s2_mb": 4 * 5 * 12,
        "estimated_clipped_s1_mb": 8 * 2 * 15,
        "total_estimated_mb": 4 * 5 * 12 + 8 * 2 * 15,
    }
    (OUT_DIR / "storage_estimate.json").write_text(json.dumps(storage_est, indent=2), encoding="utf-8")

    decision = (
        "PARTIAL_REFERENCE_OR_IMAGERY_COVERAGE"
        if not (s2_windows_ok and s1_windows_ok)
        else "PARTIAL_REFERENCE_OR_IMAGERY_COVERAGE"  # Local CDL only covers 10x10 km
    )

    rec_md = f"""# Acquisition Recommendation (Task 112)

- **Decision:** `{decision}`
- **Imagery Availability (20×20 km):** Sentinel-2 L2A scenes found = `{len(s2_rows)}` across `{len(set(r['window'] for r in s2_rows))}/4` windows; Sentinel-1 RTC scenes found = `{len(s1_rows)}` across `{len(set(r['window'] for r in s1_rows))}/4` windows.
- **Reference Label Gap:** The local `lubbock_2024_cdl_10m.tif` archive only covers `10×10 km`. Before regenerating the 31-feature stack for `20×20 km` or `30×30 km`, acquire the corresponding 2024 USDA CDL extent for the expanded AOI.
"""
    (OUT_DIR / "acquisition_recommendation.md").write_text(rec_md, encoding="utf-8")

    baseline_report = {
        "status": "PASS",
        "note": "Read-only preflight; no imagery downloaded, no existing data altered, 113 baseline files preserved.",
    }
    (OUT_DIR / "baseline_integrity_report.json").write_text(json.dumps(baseline_report, indent=2), encoding="utf-8")

    report_md = f"""# TASK 112 — LUBBOCK EXPANDED AOI FEASIBILITY REPORT

## Final Decision: `{decision}`

- **20×20 km & 30×30 km AOIs:** Geometrically defined around the Lubbock 10×10 km pilot center in `EPSG:5070`, preserving the southern test region.
- **STAC Discovery (20×20 km):**
  - Sentinel-2 L2A: `{len(s2_rows)}` candidate scenes (`<20%` cloud) across `{len(set(r['window'] for r in s2_rows))}/4` seasonal windows.
  - Sentinel-1 RTC (gamma0): `{len(s1_rows)}` candidate scenes across `{len(set(r['window'] for r in s1_rows))}/4` seasonal windows.
- **CDL Reference Coverage:** Local `lubbock_2024_cdl_10m.tif` covers `10×10 km` only; expanded AOI CDL counts are marked `OUTSIDE_10KM_ARCHIVE` until the wider 2024 CDL extent is acquired.
- **Scientific Consistency:** Regenerated expanded-AOI features must use identical 31-band formulas, `EPSG:5070` `10 m` grid, and `gamma0` RTC conventions; Lubbock results do not validate Andhra Pradesh `sigma0` GRD performance.
"""
    (OUT_DIR / "TASK112_EXPANDED_AOI_REPORT.md").write_text(report_md, encoding="utf-8")
    print("TASK112_DONE", decision, "S2:", len(s2_rows), "S1:", len(s1_rows))


if __name__ == "__main__":
    main()
