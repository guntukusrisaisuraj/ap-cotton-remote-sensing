"""M10 Acreage Estimation + M11 Scientific Validation Verification Suite.

Uses clearly identified in-memory test geometries and unit-test arrays ONLY.
Never describes test geometry acreage as real cotton acreage.
Never fabricates scientific model accuracy.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from acreage_estimation import SQM_PER_ACRE
from acreage_estimation.estimator import (
    aggregate_by_admin,
    compute_field_acreage,
    export_acreage_reports,
    run_production_acreage_guarded,
    validate_field_geometries,
)
from scientific_validation.validator import (
    evaluate_classification_metrics,
    get_scientific_validation_status,
    validate_spatial_independence,
    wilson_ci_95,
)
from unet_field_boundary.eval_and_infer import evaluate_multiclass_segmentation

OUT_DIR = ROOT / "data" / "m10_m11_readiness"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    tests: list[dict] = []

    def record(tid: str, name: str, passed: bool, detail: str) -> None:
        tests.append({"test_id": tid, "name": name, "status": "PASS" if passed else "FAIL", "detail": detail})

    # --- M10 Tests ---
    # 100m x 100m = 10,000 m2 = 1.0 ha = 2.471054 acres
    p1 = Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])
    p2 = Polygon([(200, 0), (300, 0), (300, 100), (200, 100)])
    p_overlap = Polygon([(50, 0), (150, 0), (150, 100), (50, 100)])
    p_bowtie = Polygon([(400, 0), (500, 100), (500, 0), (400, 100)])  # invalid self-intersection

    gdf = gpd.GeoDataFrame(
        [
            {"field_id": "TEST_F1", "district": "Guntur", "crop_label": "COTTON", "review_status": "VERIFIED", "provenance": "TEST_GEOM", "source": "UNIT_TEST", "geometry": p1},
            {"field_id": "TEST_F1", "district": "Guntur", "crop_label": "COTTON", "review_status": "VERIFIED", "provenance": "TEST_GEOM", "source": "UNIT_TEST", "geometry": p1},  # duplicate
            {"field_id": "TEST_F2", "district": "Prakasam", "crop_label": "NON_COTTON", "review_status": "UNVERIFIED", "provenance": "TEST_GEOM", "source": "UNIT_TEST", "geometry": p2},
            {"field_id": "TEST_F3", "district": "Guntur", "crop_label": "COTTON", "review_status": "VERIFIED", "provenance": "TEST_GEOM", "source": "UNIT_TEST", "geometry": p_overlap},
            {"field_id": "TEST_F4", "district": "Kurnool", "crop_label": "UNKNOWN", "review_status": "UNVERIFIED", "provenance": "TEST_GEOM", "source": "UNIT_TEST", "geometry": p_bowtie},
        ],
        crs="EPSG:6933",
    )

    val = validate_field_geometries(gdf)
    record("M10-T01", "Geometry validation, duplicate & overlap detection", val["invalid_rows"] == 1 and len(val["duplicate_field_ids"]) == 1 and len(val["overlapping_pairs"]) == 1, f"invalid={val['invalid_rows']}, dups={len(val['duplicate_field_ids'])}, overlaps={len(val['overlapping_pairs'])}")

    rows = compute_field_acreage(val["valid_gdf"])
    f1 = next(r for r in rows if r["field_id"] == "TEST_F1")
    record("M10-T02", "EPSG:6933 m2 -> ha -> acres conversion & provenance", abs(f1["area_m2"] - 10000.0) < 1e-4 and abs(f1["area_ha"] - 1.0) < 1e-6 and abs(f1["area_acres"] - (10000.0 / SQM_PER_ACRE)) < 1e-5 and f1["provenance"] == "TEST_GEOM", f"m2={f1['area_m2']}, ha={f1['area_ha']}, acres={f1['area_acres']}")

    agg = aggregate_by_admin(rows, "district")
    record("M10-T03", "District-wise verified vs unverified aggregation", "Guntur" in agg and "Prakasam" in agg and agg["Prakasam"]["unverified_classified_acres"] > 0 and agg["Prakasam"]["verified_cotton_acres"] == 0.0, f"districts={sorted(agg.keys())}")

    exported = export_acreage_reports(rows, agg, OUT_DIR / "test_export", is_test_geometry=True)
    record("M10-T04", "Exportable JSON & CSV acreage reports with test tag", Path(exported["json"]).exists() and Path(exported["csv"]).exists(), f"json={Path(exported['json']).name}, csv={Path(exported['csv']).name}")

    prod_guard = run_production_acreage_guarded(0)
    record("M10-T05", "Production cotton acreage NOT_AVAILABLE guard", prod_guard["actual_cotton_acreage"] == "NOT_AVAILABLE", f"status={prod_guard['actual_cotton_acreage']}")

    # --- M11 Tests ---
    indep_ok = validate_spatial_independence(["B1", "B2"], ["B3"], ["B4"], ["F1", "F2"], ["F3"], ["F4"], buffer_km=5.0)
    indep_leak = validate_spatial_independence(["B1", "B2"], ["B2"], ["B4"], ["F1"], ["F1"], ["F4"], buffer_km=5.0)
    record("M11-T01", "10km block + 5km buffer spatial leakage prevention", indep_ok["spatially_independent"] is True and indep_leak["spatially_independent"] is False and indep_leak["block_leakage"] == ["B2"], f"clean={indep_ok['spatially_independent']}, leak_detected={not indep_leak['spatially_independent']}")

    y_t = ["COTTON"] * 6 + ["NON_COTTON"] * 4 + ["FALLOW"] * 2
    y_p = ["COTTON"] * 5 + ["NON_COTTON"] * 5 + ["FALLOW"] * 2
    cls_ev = evaluate_classification_metrics(y_t, y_p)
    record("M11-T02", "Confusion matrix, per-class P/R/F1, imbalance & 95% CI", cls_ev["evaluated_samples"] == 12 and cls_ev["overall_accuracy_ci95"]["justified"] is True and cls_ev["class_imbalance"]["max_to_min_ratio"] == 3.0, f"n={cls_ev['evaluated_samples']}, ci95_justified={cls_ev['overall_accuracy_ci95']['justified']}, imbalance={cls_ev['class_imbalance']['max_to_min_ratio']}")

    ci_small = wilson_ci_95(4, 5)
    record("M11-T03", "Confidence interval refusal when n < 10", ci_small["justified"] is False, f"reason={ci_small['reason']}")

    seg_ev = evaluate_multiclass_segmentation(np.array([[0, 1, 2]]), np.array([[0, 1, 2]]))
    record("M11-T04", "3-class segmentation IoU & Dice math check", seg_ev["mean_iou"] == 1.0 and seg_ev["mean_dice"] == 1.0, f"mean_iou={seg_ev['mean_iou']}, mean_dice={seg_ev['mean_dice']}")

    sci_status = get_scientific_validation_status(0)
    record("M11-T05", "SCIENTIFICALLY_VALIDATED=False guard when 0 eval samples", sci_status["SCIENTIFICALLY_VALIDATED"] is False and sci_status["software_framework_ready"] is True, f"SCIENTIFICALLY_VALIDATED={sci_status['SCIENTIFICALLY_VALIDATED']}")

    # Write CSV & JSON & Markdown reports
    with (OUT_DIR / "M10_M11_TEST_RESULTS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["test_id", "name", "status", "detail"])
        w.writeheader()
        w.writerows(tests)

    passed = sum(1 for t in tests if t["status"] == "PASS")
    report = {
        "generated_at": ts,
        "tests_passed": passed,
        "tests_total": len(tests),
        "m10_status": {"software_ready": True, "actual_cotton_acreage": "NOT_AVAILABLE"},
        "m11_status": sci_status,
        "model_training_occurred": False,
        "tests": tests,
    }
    (OUT_DIR / "M10_M11_READINESS_REPORT.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md = [
        "# M10 Acreage Estimation + M11 Scientific Validation Readiness Report",
        "",
        f"- **Generated (UTC):** `{ts}`",
        f"- **Verification Suite:** **{passed}/{len(tests)} PASS**",
        "- **M10 Actual Cotton Acreage:** **`NOT_AVAILABLE`** (software verified on test geometries only)",
        "- **M11 Scientific Validation:** **`SCIENTIFICALLY_VALIDATED=False`** (software framework ready; 0 independent verified eval samples)",
        "- **Model Training Occurred:** `False`",
        "",
        "| Test ID | Check | Status | Detail |",
        "|---|---|---|---|",
    ] + [f"| {t['test_id']} | {t['name']} | {t['status']} | {t['detail']} |" for t in tests]
    (OUT_DIR / "M10_M11_READINESS_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"M10_M11_VERIFICATION_COMPLETE Tests={passed}/{len(tests)} ScientificallyValidated=False Acreage=NOT_AVAILABLE")
    return 0 if passed == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())
