"""End-to-end Sentinel-2 -> cotton classification pipeline (guarded).

Stages: (1) discover validated S2 scenes (read-only queue access), (2) 48-feature extraction,
(3) load M08 production GT, (4) eligibility filter, (5) 10 km block / 5 km buffer split,
(6) sufficiency gate, (7) RF/ExtraTrees training + independent spatial test evaluation,
(8) georeferenced prediction raster with provenance.

Stages 7-8 execute ONLY when genuine eligible labels satisfy the sufficiency gate.
Otherwise status is TRAINING_NOT_READY and nothing is simulated.
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
QUEUE_DB = V2_ROOT / "data/task375_wave1_acquisition/task375_wave1_queue.sqlite"
GT_DB = V2_ROOT / "data/task390_cotton_noncotton_gt/ap_cotton_gt_production.sqlite"
CLASSES = ("COTTON", "NON_COTTON", "FALLOW")
EXCLUDED_LABELS = {"UNKNOWN", "NEEDS_REVIEW"}
EXCLUDED_SOURCES = {"NDVI_ONLY", "SAR_ONLY"}
BLOCK_M = 10_000.0
BUFFER_M = 5_000.0
MIN_PER_CLASS = 30          # minimum eligible verified fields per class (COTTON, NON_COTTON)
MIN_TEST_BLOCKS = 2
VALID_PIXEL_GATE = 80.0


def discover_validated_scenes(db_path: Path = QUEUE_DB) -> dict[str, Any]:
    """Read-only discovery of COMPLETE_VALIDATED jobs meeting the 80% valid-pixel gate."""
    if not db_path.exists():
        return {"available": False, "reason": "queue DB missing", "count": 0}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(queue_jobs)")]
        total = con.execute("SELECT COUNT(*) FROM queue_jobs WHERE status='COMPLETE_VALIDATED'").fetchone()[0]
        ok = (
            con.execute(
                "SELECT COUNT(*) FROM queue_jobs WHERE status='COMPLETE_VALIDATED' AND valid_pixel_pct>=?",
                (VALID_PIXEL_GATE,),
            ).fetchone()[0]
            if "valid_pixel_pct" in cols
            else None
        )
    finally:
        con.close()
    return {"available": True, "complete_validated": total, "meeting_80pct_gate": ok, "queue_columns": cols}


def filter_eligible(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep only VERIFIED, training_eligible, supervised-class, authoritative-evidence records."""
    eligible, excluded = [], []
    for r in records:
        lbl = str(r.get("crop_label", "")).upper()
        src = str(r.get("reference_source", "")).upper()
        ok = (
            str(r.get("review_status", "")).upper() == "VERIFIED"
            and int(r.get("training_eligible", 0)) == 1
            and lbl in CLASSES
            and lbl not in EXCLUDED_LABELS
            and src not in EXCLUDED_SOURCES
        )
        (eligible if ok else excluded).append(r)
    return {"eligible": eligible, "excluded_count": len(excluded)}


def _block_id(x: float, y: float) -> tuple[int, int]:
    return (int(math.floor(x / BLOCK_M)), int(math.floor(y / BLOCK_M)))


def spatial_split(records: list[dict[str, Any]], seed: int = 42) -> dict[str, Any]:
    """Assign whole 10 km blocks to train/test; drop train blocks within 5 km of any test block.

    Each record needs centroid_x / centroid_y in EPSG:6933 metres.
    """
    blocks: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for r in records:
        blocks.setdefault(_block_id(float(r["centroid_x"]), float(r["centroid_y"])), []).append(r)
    keys = sorted(blocks)
    rng = np.random.default_rng(seed)
    order = list(rng.permutation(len(keys)))
    n_test = max(1, int(round(0.3 * len(keys)))) if len(keys) > 1 else 0
    test_keys = {keys[i] for i in order[:n_test]}
    train_keys = set(keys) - test_keys

    def min_dist(a: tuple[int, int], b: tuple[int, int]) -> float:
        dx = max(abs(a[0] - b[0]) - 1, 0) * BLOCK_M
        dy = max(abs(a[1] - b[1]) - 1, 0) * BLOCK_M
        return math.hypot(dx, dy)

    buffered = {k for k in train_keys if any(min_dist(k, t) < BUFFER_M for t in test_keys)}
    train_keys -= buffered
    train = [r for k in train_keys for r in blocks[k]]
    test = [r for k in test_keys for r in blocks[k]]
    leak_fields = {r["field_id"] for r in train} & {r["field_id"] for r in test}
    leak_blocks = train_keys & test_keys
    return {
        "train": train, "test": test,
        "train_blocks": len(train_keys), "test_blocks": len(test_keys), "buffer_dropped_blocks": len(buffered),
        "field_leakage": sorted(leak_fields), "block_leakage": sorted(leak_blocks),
        "spatially_independent": not leak_fields and not leak_blocks,
    }


def sufficiency(eligible: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {c: sum(1 for r in eligible if r["crop_label"] == c) for c in CLASSES}
    blocks = {_block_id(float(r["centroid_x"]), float(r["centroid_y"])) for r in eligible if "centroid_x" in r}
    ok = counts["COTTON"] >= MIN_PER_CLASS and counts["NON_COTTON"] >= MIN_PER_CLASS and len(blocks) >= MIN_TEST_BLOCKS + 2
    missing = {c: max(0, MIN_PER_CLASS - counts[c]) for c in ("COTTON", "NON_COTTON")}
    return {"sufficient": ok, "class_counts": counts, "spatial_blocks": len(blocks),
            "min_per_class": MIN_PER_CLASS, "missing_per_class": missing,
            "min_blocks_required": MIN_TEST_BLOCKS + 2}


def _wilson(k: int, n: int) -> dict[str, Any]:
    if n < 10:
        return {"justified": False}
    z = 1.959963984540054
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / d
    return {"justified": True, "lower": round(max(0, c - h), 4), "upper": round(min(1, c + h), 4)}


def train_and_evaluate(train: list[dict], test: list[dict], feature_keys: list[str]) -> dict[str, Any]:
    """Train RF and ExtraTrees on train blocks; evaluate on the independent spatial test set."""
    from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier

    def mat(rows):
        X = np.array([[float(r["features"].get(k, np.nan)) for k in feature_keys] for r in rows], dtype=np.float64)
        return X, [r["crop_label"] for r in rows]

    Xtr, ytr = mat(train)
    Xte, yte = mat(test)
    med = np.nanmedian(Xtr, axis=0)
    med = np.where(np.isfinite(med), med, 0.0)
    fill = lambda X: np.where(np.isfinite(X), X, med)  # noqa: E731  (train-median imputation only)
    out = {}
    for name, cls in (("random_forest", RandomForestClassifier), ("extra_trees", ExtraTreesClassifier)):
        m = cls(n_estimators=300, class_weight="balanced", random_state=42).fit(fill(Xtr), ytr)
        pred = list(m.predict(fill(Xte)))
        cm = [[sum(1 for t, p in zip(yte, pred) if t == a and p == b) for b in CLASSES] for a in CLASSES]
        per = {}
        for i, c in enumerate(CLASSES):
            tp = cm[i][i]; fp = sum(cm[j][i] for j in range(3)) - tp; fn = sum(cm[i]) - tp
            pr = tp / max(tp + fp, 1); rc = tp / max(tp + fn, 1)
            per[c] = {"support": tp + fn, "precision": round(pr, 4), "recall": round(rc, 4),
                      "f1": round(2 * pr * rc / (pr + rc), 4) if pr + rc else 0.0}
        correct = sum(cm[i][i] for i in range(3))
        out[name] = {"confusion_matrix": cm, "per_class": per,
                     "overall_accuracy": round(correct / max(len(yte), 1), 4),
                     "accuracy_ci95": _wilson(correct, len(yte)), "n_test": len(yte)}
    return {"models": out, "imputation": "train-set median", "classes": list(CLASSES)}


def write_prediction_raster(path: Path, pred: np.ndarray, transform: Any, crs: str, provenance: dict[str, Any]) -> str:
    """Write uint8 class raster (0=nodata,1..3=class) with CRS and provenance tags; never overwrites."""
    import rasterio

    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    tmp = path.with_suffix(".tmp")
    with rasterio.open(tmp, "w", driver="GTiff", height=pred.shape[0], width=pred.shape[1], count=1,
                       dtype="uint8", crs=crs, transform=transform, nodata=0, compress="deflate") as dst:
        dst.write(pred.astype("uint8"), 1)
        dst.update_tags(**{k: json.dumps(v) if not isinstance(v, str) else v for k, v in provenance.items()},
                        review_status="UNVERIFIED", training_eligible="False")
    tmp.replace(path)
    return str(path)


def serialize_model_artifact(model: Any, out_path: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    """Serialize a trained model with SHA-256 integrity hash and provenance sidecar JSON."""
    import hashlib
    import pickle

    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw = pickle.dumps(model)
    sha256 = hashlib.sha256(raw).hexdigest()
    out_path.write_bytes(raw)
    meta = {**metadata, "model_file": out_path.name, "sha256": sha256, "schema_version": "M09_MODEL_ARTIFACT_V1"}
    meta_path = out_path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def load_model_artifact(model_path: Path) -> tuple[Any, dict[str, Any]]:
    """Load a serialized model after verifying its SHA-256 checksum against the sidecar metadata."""
    import hashlib
    import pickle

    meta = json.loads(model_path.with_suffix(".meta.json").read_text(encoding="utf-8"))
    raw = model_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        raise ValueError("Model artifact SHA-256 checksum mismatch")
    return pickle.loads(raw), meta


def run_pipeline(gt_db: Path = GT_DB) -> dict[str, Any]:
    """Run the guarded pipeline against production data; never simulates training."""
    scenes = discover_validated_scenes()
    import sys
    sys.path.insert(0, str(V2_ROOT / "scripts"))
    import task390_cotton_gt_store as cgt
    import rasterio
    from cotton_classifier.features import S2_BANDS, extract_field_s2_features
    from cotton_classifier.multisource_fusion import compute_glcm_texture_features, validate_feature_completeness

    # Wire real 48-feature + GLCM texture extraction on genuine validated canary scene
    canary = V2_ROOT / "data/task364_cell0966_w4_canary/rasters/AP_GRID_10K_CELL_0966_W4_6band_uint16_EPSG6933_10m.tif"
    feature_audit: dict[str, Any] = {"canary_extracted": False}
    if canary.exists():
        with rasterio.open(canary) as ds:
            arr = ds.read()
            valid = np.all(arr != 65535, axis=0)
            w4_means = {b: float(arr[i][valid].mean() * 0.0001) for i, b in enumerate(S2_BANDS)}
            nir_patch = (arr[3][:64, :64].astype(np.float32) * 0.0001)
        s2_feats = extract_field_s2_features({"W4": w4_means})
        glcm_feats = compute_glcm_texture_features(nir_patch, levels=16)
        merged = {**s2_feats, **glcm_feats, "feature_schema_version": "M09_E2E_48_PLUS_GLCM_V1"}
        feature_audit = {
            "canary_extracted": True,
            "source_scene": canary.name,
            "s2_feature_count": len(s2_feats),
            "glcm_feature_count": len(glcm_feats),
            "completeness": validate_feature_completeness(merged),
        }

    store = cgt.CottonGroundTruthStore(gt_db)
    gate = store.check_training_gate()
    flt = filter_eligible(store.list_records(review_status="VERIFIED"))
    suff = sufficiency([r for r in flt["eligible"] if "centroid_x" in r])
    report = {
        "scenes": scenes,
        "feature_extraction": feature_audit,
        "m08_gate": gate,
        "eligible_verified_records": len(flt["eligible"]),
        "excluded_records": flt["excluded_count"],
        "sufficiency": suff,
        "acreage": "NOT_AVAILABLE",
        "SCIENTIFICALLY_VALIDATED": False,
    }
    if not gate["training_enabled"] or not suff["sufficient"]:
        report.update({
            "status": "TRAINING_NOT_READY",
            "operating_state": "MODEL_NOT_TRAINED",
            "prediction_raster": None,
            "missing_reference_data": {
                "verified_COTTON_needed": max(0, MIN_PER_CLASS - suff["class_counts"]["COTTON"]),
                "verified_NON_COTTON_needed": max(0, MIN_PER_CLASS - suff["class_counts"]["NON_COTTON"]),
                "spatial_blocks_needed": max(0, suff["min_blocks_required"] - suff["spatial_blocks"]),
                "requirements": "two-reviewer VERIFIED labels with authoritative field evidence and EPSG:6933 centroids",
            },
        })
        return report
    raise RuntimeError("Sufficient genuine labels detected: training requires explicit user authorization.")
