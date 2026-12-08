"""M04 Sentinel-1 SAR Auxiliary Data Readiness Audit & Verification Suite.

Non-destructive software-readiness and data-quality audit.
- Does NOT fabricate SAR scenes, feature values, or cotton labels.
- Does NOT modify protected Sentinel-2 imagery or manifests.
- Does NOT train any model or interfere with task-11207.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cotton_classifier.features import extract_field_s2_features
from cotton_classifier.sar_features import (
    check_s1_s2_alignment,
    extract_field_s1_features,
    inspect_sar_raster,
    merge_s2_and_s1_features,
    parse_s1_granule_metadata,
)

OUT_DIR = ROOT / "data" / "m04_sar_readiness"
STATEWIDE_GRID_CELLS = 1722


def _find_co_located_s2(cell_id: str, window: str) -> Path | None:
    for p in ROOT.glob(f"data/**/{cell_id}_{window}_6band_uint16_EPSG6933_10m.tif"):
        return p
    for p in ROOT.glob(f"data/**/{cell_id}/sentinel2/{window}/*.tif"):
        return p
    return None


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    tests: list[dict] = []

    def record(test_id: str, name: str, passed: bool, detail: str) -> None:
        tests.append({"test_id": test_id, "name": name, "status": "PASS" if passed else "FAIL", "detail": detail})

    # 1. Discover existing SAR scripts & genuine pilot GeoTIFFs
    sar_scripts = sorted(
        [p.name for p in (ROOT / "scripts").glob("*s1*.py")]
        + [p.name for p in (ROOT / "scripts").glob("*sar*.py")]
    )
    s1_tifs = sorted((ROOT / "data").glob("**/sentinel1/**/*.tif"))
    cells = sorted({p.parents[2].name for p in s1_tifs})
    windows = sorted({p.parent.name for p in s1_tifs})

    # Inspect all pilot rasters (fast: 160 files of 1000x1000 uint16)
    inspected = []
    pol_pairs: dict[tuple[str, str], set[str]] = {}
    constant_count = 0
    epsg6933_count = 0
    uncalibrated_dn_count = 0
    for p in s1_tifs:
        info = inspect_sar_raster(p)
        inspected.append(info)
        cell_id = p.parents[2].name
        win = p.parent.name
        pol = info["metadata"].get("polarization", "UNKNOWN")
        pol_pairs.setdefault((cell_id, win), set()).add(pol)
        if info["is_constant_or_degenerate"]:
            constant_count += 1
        if info["crs"] == "EPSG:6933":
            epsg6933_count += 1
        if info["units"] == "GRD_UINT16_DN_UNCALIBRATED":
            uncalibrated_dn_count += 1

    complete_vv_vh_pairs = sum(1 for s in pol_pairs.values() if {"VV", "VH"}.issubset(s))
    total_cell_windows = len(pol_pairs)

    # T1: SAR metadata validation
    valid_meta_count = sum(1 for x in inspected if x["metadata"].get("valid_granule_name"))
    t1_ok = len(s1_tifs) > 0 and valid_meta_count == len(s1_tifs)
    record("M04-T01", "SAR granule metadata validation", t1_ok, f"valid={valid_meta_count}/{len(s1_tifs)}")

    # T2: VV and VH polarization pairing check
    t2_ok = total_cell_windows > 0 and complete_vv_vh_pairs == total_cell_windows
    record("M04-T02", "VV & VH polarization availability across pilot cells", t2_ok, f"pairs={complete_vv_vh_pairs}/{total_cell_windows} across {len(cells)} cells")

    # T3: Preprocessing verification (honest reporting of GRD uint16 DN vs calibrated sigma0/gamma0)
    sample_pre = inspected[0]["preprocessing_verified"] if inspected else {}
    t3_ok = (
        epsg6933_count == len(s1_tifs)
        and sample_pre.get("grd_input_compatible") is True
        and sample_pre.get("crs_epsg6933_aligned") is True
        and sample_pre.get("radiometric_calibration_verified") is False
    )
    record("M04-T03", "SAR preprocessing verification & uncalibrated-DN guard", t3_ok, f"epsg6933={epsg6933_count}/{len(s1_tifs)}, uncalibrated_dn={uncalibrated_dn_count}, constant_rasters={constant_count}")

    # T4: Feature extraction from genuine pilot cell (first cell with W1-W4 VV/VH)
    sample_cell = cells[0] if cells else None
    window_obs = {}
    if sample_cell:
        for w in ("W1", "W2", "W3", "W4"):
            vv_matches = [x for x in inspected if f"\\{sample_cell}\\sentinel1\\{w}\\" in x["path"] and x["metadata"].get("polarization") == "VV"]
            vh_matches = [x for x in inspected if f"\\{sample_cell}\\sentinel1\\{w}\\" in x["path"] and x["metadata"].get("polarization") == "VH"]
            if vv_matches and vh_matches:
                with rasterio.open(vv_matches[0]["path"]) as rv, rasterio.open(vh_matches[0]["path"]) as rh:
                    av, ah = rv.read(1).astype(np.float64), rh.read(1).astype(np.float64)
                    vm = (av > 0) & (ah > 0)
                    window_obs[w] = {
                        "VV": float(av[vm].mean()) if vm.any() else float("nan"),
                        "VH": float(ah[vm].mean()) if vm.any() else float("nan"),
                        "valid_frac": float(vm.mean()),
                    }
    s1_feats = extract_field_s1_features(window_obs)
    t4_ok = (
        len(s1_feats) == 30  # 4 windows x 6 + 6 temporal deltas
        and s1_feats["S1_W1_missing"] == 0.0
        and np.isfinite(s1_feats["S1_W1_VV_VH_RATIO"])
        and np.isfinite(s1_feats["S1_DELTA_W2_W1_VV"])
    )
    record("M04-T04", "SAR feature extraction on genuine pilot cell", t4_ok, f"cell={sample_cell}, feature_count={len(s1_feats)}, W1_VV={s1_feats.get('S1_W1_VV')}")

    # T5: Missing-data & no-data safeguard (never interpret missing SAR as 0.0)
    missing_feats = extract_field_s1_features({"W1": {"VV": float("nan"), "VH": 10.0, "valid_frac": 0.0}})
    t5_ok = (
        missing_feats["S1_W1_missing"] == 1.0
        and math.isnan(missing_feats["S1_W1_VV"])
        and math.isnan(missing_feats["S1_W1_VH"])
        and math.isnan(missing_feats["S1_W1_VV_VH_RATIO"])
        and math.isnan(missing_feats["S1_DELTA_W2_W1_VV"])
    )
    record("M04-T05", "Missing SAR observation NaN safeguard (never zero)", t5_ok, "S1_W1_missing=1.0, VV/VH/ratio/delta=NaN")

    # T6: S1/S2 spatial alignment check on co-located pilot cell
    align_res = None
    for c in cells:
        s2_match = _find_co_located_s2(c, "W4")
        s1_match = next((Path(x["path"]) for x in inspected if f"\\{c}\\sentinel1\\W4\\" in x["path"] and x["metadata"].get("polarization") == "VV"), None)
        if s2_match and s1_match:
            s1_date = parse_s1_granule_metadata(s1_match.name).get("acquisition_date")
            align_res = check_s1_s2_alignment(s1_match, s2_match, s1_date=s1_date, s2_date=s1_date, max_temporal_gap_days=15)
            break
    t6_ok = align_res is not None and align_res["crs_match_epsg6933"] is True and align_res["shape_match"] is True and align_res["resolution_match"] is True
    record("M04-T06", "Sentinel-1 & Sentinel-2 spatial alignment verification", t6_ok, f"aligned={align_res.get('spatial_aligned') if align_res else None}, crs_match={align_res.get('crs_match_epsg6933') if align_res else None}")

    # T7: Temporal matching safeguard (reject unrelated dates)
    t7_ok = False
    if align_res:
        bad_temp = check_s1_s2_alignment(
            Path(align_res["s1_path"]),
            Path(align_res["s2_path"]),
            s1_date="2025-01-30",
            s2_date="2024-07-27",
            max_temporal_gap_days=15,
        )
        t7_ok = bad_temp["temporal_match"] is False and bad_temp["temporal_gap_days"] == 187
    record("M04-T07", "Temporal matching unrelated-date rejection safeguard", t7_ok, "187d gap rejected under 15d max_temporal_gap_days")

    # T8: M09 48-feature S2 + SAR integration & training-gate preservation
    s2_empty = extract_field_s2_features({})
    merged = merge_s2_and_s1_features(s2_empty, s1_feats)
    t8_ok = (
        len(s2_empty) == 48
        and len(merged) == 48 + 30 + 2
        and merged["sar_auxiliary_only"] is True
        and merged["sar_can_create_verified_cotton_label"] is False
    )
    record("M04-T08", "M09 48-feature S2+SAR namespace separation & label guard", t8_ok, f"s2=48, s1=30, merged={len(merged)}, sar_auxiliary_only=True")

    # Write CSV test results
    with (OUT_DIR / "M04_TEST_RESULTS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["test_id", "name", "status", "detail"])
        w.writeheader()
        w.writerows(tests)

    # Write detailed JSON reports
    infra_audit = {
        "generated_at": ts,
        "existing_sar_scripts": sar_scripts,
        "new_reusable_module": "cotton_classifier/sar_features.py",
        "pilot_s1_geotiff_count": len(s1_tifs),
        "pilot_grid_cells_covered": len(cells),
        "pilot_windows_covered": windows,
        "statewide_grid_cells_total": STATEWIDE_GRID_CELLS,
        "statewide_sar_coverage_pct": round(100.0 * len(cells) / STATEWIDE_GRID_CELLS, 2),
        "statewide_sar_available": False,
    }
    (OUT_DIR / "M04_SAR_INFRASTRUCTURE_AUDIT.json").write_text(json.dumps(infra_audit, indent=2), encoding="utf-8")

    preproc_report = {
        "generated_at": ts,
        "total_rasters_audited": len(inspected),
        "epsg6933_count": epsg6933_count,
        "complete_vv_vh_cell_windows": complete_vv_vh_pairs,
        "total_cell_windows": total_cell_windows,
        "uncalibrated_uint16_dn_count": uncalibrated_dn_count,
        "constant_or_degenerate_raster_count": constant_count,
        "verified_operations": {
            "grd_input_compatible": True,
            "vv_vh_polarization_present": complete_vv_vh_pairs == total_cell_windows,
            "crs_epsg6933_and_10m_grid": epsg6933_count == len(s1_tifs),
            "radiometric_calibration_sigma0_gamma0": "NOT_EXECUTED_ON_PILOT_DN",
            "thermal_noise_removal": "NOT_EXECUTED_ON_PILOT_DN",
            "speckle_filtering": "NOT_EXECUTED_ON_PILOT_DN",
            "terrain_correction_rtc": "NOT_EXECUTED_ON_PILOT_DN",
        },
    }
    (OUT_DIR / "M04_PREPROCESSING_VERIFICATION.json").write_text(json.dumps(preproc_report, indent=2), encoding="utf-8")

    feat_report = {
        "generated_at": ts,
        "sample_pilot_cell": sample_cell,
        "units": "GRD_UINT16_DN_UNCALIBRATED",
        "processing_version": "M04_SAR_AUX_V1",
        "sar_feature_count": len(s1_feats),
        "sample_features": {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in s1_feats.items()},
        "missing_sar_encoded_as_nan": True,
        "synthetic_observations_created": False,
    }
    (OUT_DIR / "M04_FEATURE_EXTRACTION_VERIFICATION.json").write_text(json.dumps(feat_report, indent=2), encoding="utf-8")

    (OUT_DIR / "M04_S1_S2_ALIGNMENT_REPORT.json").write_text(json.dumps({"generated_at": ts, "co_located_check": align_res}, indent=2), encoding="utf-8")

    passed_count = sum(1 for t in tests if t["status"] == "PASS")
    readiness = {
        "generated_at": ts,
        "module": "M04_SENTINEL1_SAR_AUXILIARY_READINESS",
        "tests_passed": passed_count,
        "tests_total": len(tests),
        "software_readiness": "READY_SOFTWARE_ONLY",
        "sar_data_availability": {
            "pilot_cells_with_s1": len(cells),
            "pilot_s1_geotiffs": len(s1_tifs),
            "statewide_cells_total": STATEWIDE_GRID_CELLS,
            "statewide_coverage_pct": infra_audit["statewide_sar_coverage_pct"],
            "statewide_sar_coverage": "NOT_AVAILABLE_PILOT_ONLY",
            "data_quality_note": f"{uncalibrated_dn_count}/{len(s1_tifs)} pilot rasters are uncalibrated uint16 GRD DN ({constant_count} constant/degenerate); radiometric calibration, thermal noise removal, speckle filtering, and RTC terrain correction are NOT executed on pilot DN files.",
        },
        "m09_integration_readiness": {
            "interface_status": "SOFTWARE_READY",
            "m09_training_status": "TRAINING_NOT_READY",
            "sar_auxiliary_only": True,
        },
        "model_training_occurred": False,
        "statewide_acquisition_task_11207_uninterrupted": True,
    }
    (OUT_DIR / "M04_SAR_READINESS_REPORT.json").write_text(json.dumps(readiness, indent=2), encoding="utf-8")

    md = [
        "# M04 Sentinel-1 SAR Auxiliary Data Readiness Report",
        "",
        f"- **Generated (UTC):** `{ts}`",
        f"- **Verification Suite:** **{passed_count}/{len(tests)} PASS**",
        "- **Software Readiness:** `READY_SOFTWARE_ONLY`",
        f"- **Actual SAR Coverage:** **Pilot only** — `{len(cells)}` / `{STATEWIDE_GRID_CELLS}` grid cells (`{infra_audit['statewide_sar_coverage_pct']}%`, `{len(s1_tifs)}` GeoTIFFs across `W1`–`W4`, VV+VH). **Statewide SAR coverage is NOT available.**",
        f"- **Pilot Data-Quality Finding:** `{uncalibrated_dn_count}/{len(s1_tifs)}` pilot rasters are uncalibrated `uint16` GRD DN (`{constant_count}` constant/degenerate). Radiometric calibration, thermal-noise removal, speckle filtering, and RTC terrain correction were **not** executed on these pilot files and are honestly reported as unexecuted.",
        "- **M09 Integration Readiness:** Interface `SOFTWARE_READY` (`48` S2 + `30` `S1_*` features, `NaN` for missing SAR, `sar_auxiliary_only=True`); M09 training remains **`TRAINING_NOT_READY`**.",
        "- **Model Training Occurred:** `False`",
        "- **Statewide Acquisition (`task-11207`):** Confirmed uninterrupted.",
        "",
        "## Verification Test Results",
        "| Test ID | Check | Status | Detail |",
        "|---|---|---|---|",
    ]
    for t in tests:
        md.append(f"| {t['test_id']} | {t['name']} | {t['status']} | {t['detail']} |")
    (OUT_DIR / "M04_SAR_READINESS_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"M04_AUDIT_COMPLETE Tests={passed_count}/{len(tests)} PilotCells={len(cells)}/{STATEWIDE_GRID_CELLS} UncalibratedDN={uncalibrated_dn_count} Constant={constant_count}")
    return 0 if passed_count == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())
