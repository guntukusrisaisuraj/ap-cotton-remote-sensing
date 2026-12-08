"""Tests for the guarded end-to-end cotton classification pipeline.

Fixtures are in-memory, clearly TEST data used only to test eligibility/split logic.
No model is trained on them and no accuracy is reported from them.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from cotton_classifier import e2e_pipeline as e2e

OUT = ROOT / "data" / "e2e_classification_challenge"
OUT.mkdir(parents=True, exist_ok=True)
tests = []


def rec(tid, name, ok, detail):
    tests.append({"test_id": tid, "name": name, "status": "PASS" if ok else "FAIL", "detail": detail})


mk = lambda i, lbl, st="VERIFIED", el=1, src="GPS_SURVEY", x=0.0, y=0.0: {  # noqa: E731
    "field_id": f"TEST_{i}", "crop_label": lbl, "review_status": st, "training_eligible": el,
    "reference_source": src, "centroid_x": x, "centroid_y": y}

# T1 eligibility exclusion
bad = [mk(1, "UNKNOWN"), mk(2, "NEEDS_REVIEW"), mk(3, "COTTON", src="NDVI_ONLY"), mk(4, "COTTON", src="SAR_ONLY"),
       mk(5, "COTTON", st="UNVERIFIED"), mk(6, "COTTON", el=0)]
f = e2e.filter_eligible(bad + [mk(7, "COTTON")])
rec("E2E-01", "Exclude UNKNOWN/NEEDS_REVIEW/NDVI_ONLY/SAR_ONLY/UNVERIFIED/ineligible", len(f["eligible"]) == 1 and f["excluded_count"] == 6, f"eligible={len(f['eligible'])}, excluded={f['excluded_count']}")

# T2 spatial split: no block/field leakage, 5 km buffer enforced
fx = [mk(i, "COTTON" if i % 2 else "NON_COTTON", x=(i % 10) * 10_000 + 100, y=(i // 10) * 10_000 + 100) for i in range(100)]
sp = e2e.spatial_split(fx)
tb = {e2e._block_id(r["centroid_x"], r["centroid_y"]) for r in sp["train"]}
eb = {e2e._block_id(r["centroid_x"], r["centroid_y"]) for r in sp["test"]}
mind = min((e2e_d for e2e_d in [max(abs(a[0]-b[0]) - 1, 0) * 1e4 if abs(a[0]-b[0]) >= abs(a[1]-b[1]) else max(abs(a[1]-b[1]) - 1, 0) * 1e4 for a in tb for b in eb]), default=1e9)
rec("E2E-02", "10km block split, zero leakage, 5km buffer", sp["spatially_independent"] and not (tb & eb) and mind >= 5000 and sp["buffer_dropped_blocks"] > 0, f"train_blocks={sp['train_blocks']}, test_blocks={sp['test_blocks']}, buffer_dropped={sp['buffer_dropped_blocks']}")

# T3 sufficiency gate refuses small sets
s = e2e.sufficiency([mk(i, "COTTON", x=i * 1e4) for i in range(5)])
rec("E2E-03", "Dataset sufficiency gate refuses insufficient labels", s["sufficient"] is False and s["missing_per_class"]["NON_COTTON"] == 30, f"missing={s['missing_per_class']}")

# T4 raster writer refuses overwrite & tags UNVERIFIED (written to temp dir only)
import tempfile
import numpy as np
from rasterio.transform import from_origin
d = Path(tempfile.mkdtemp())
p = d / "t.tif"
e2e.write_prediction_raster(p, np.ones((4, 4)), from_origin(0, 4, 1, 1), "EPSG:6933", {"source_scene": "TEST"})
try:
    e2e.write_prediction_raster(p, np.ones((4, 4)), from_origin(0, 4, 1, 1), "EPSG:6933", {})
    ow = False
except FileExistsError:
    ow = True
import rasterio
with rasterio.open(p) as r:
    tags = r.tags()
    crs_ok = str(r.crs) == "EPSG:6933"
rec("E2E-04", "Prediction raster: CRS, UNVERIFIED tag, no overwrite", ow and crs_ok and tags.get("review_status") == "UNVERIFIED", f"crs={crs_ok}, tags_review={tags.get('review_status')}")

# T5 production run (genuine data) -> guarded
rep = e2e.run_pipeline()
rec("E2E-05", "Production pipeline guarded: TRAINING_NOT_READY with 0 genuine labels", rep["status"] == "TRAINING_NOT_READY" and rep["operating_state"] == "MODEL_NOT_TRAINED" and rep["acreage"] == "NOT_AVAILABLE" and rep["prediction_raster"] is None, f"eligible={rep['eligible_verified_records']}, status={rep['status']}")
rec("E2E-06", "Validated scenes discovered read-only from queue", rep["scenes"].get("available") and rep["scenes"]["complete_validated"] > 0, f"complete_validated={rep['scenes'].get('complete_validated')}, meeting_80pct={rep['scenes'].get('meeting_80pct_gate')}")

with (OUT / "E2E_CLASSIFICATION_TEST_RESULTS.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["test_id", "name", "status", "detail"]); w.writeheader(); w.writerows(tests)
(OUT / "E2E_CLASSIFICATION_PIPELINE_REPORT.json").write_text(json.dumps(rep, indent=2, default=str))
passed = sum(t["status"] == "PASS" for t in tests)
print(f"E2E_PIPELINE_TESTS {passed}/{len(tests)}")
for t in tests:
    print(t["test_id"], t["status"], t["detail"])
raise SystemExit(0 if passed == len(tests) else 1)
