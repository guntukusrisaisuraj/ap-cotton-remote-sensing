"""M08 Enhancements (Sections 13-21) — Sampling Strategy, Satellite-to-Field Temporal Matching,
Dataset Sufficiency, Spatially Independent Splitting, and M09 Training-Ready Export.

Builds directly on scripts/task390_cotton_gt_store.py without duplicating existing functionality.
Zero fabricated samples, zero model training, task-11207 uninterrupted.
"""
from __future__ import annotations

import csv
import random
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

import task390_cotton_gt_store as cgt

SEASONAL_WINDOWS_ISO = {
    "W1": ("2024-07-01", "2024-08-31"),
    "W2": ("2024-09-01", "2024-10-31"),
    "W3": ("2024-11-01", "2024-12-31"),
    "W4": ("2025-01-01", "2025-02-28"),
}


def match_satellite_observation(
    gt_record: dict[str, Any],
    scene_id: str,
    acquisition_date: str,
    processing_level: str,
    image_path: str,
    cloud_cover_pct: float,
    valid_pixel_pct: float,
    feature_version: str = "s2_48feat_v1",
    max_day_offset: int = 60,
) -> dict[str, Any]:
    """Match a verified ground-truth record with a Sentinel-2 observation and check temporal validity."""
    obs_dt = datetime.fromisoformat(gt_record["observation_date"])
    acq_dt = datetime.fromisoformat(acquisition_date)
    day_diff = abs((acq_dt - obs_dt).days)
    temporal_valid = day_diff <= max_day_offset
    return {
        "field_id": gt_record["field_id"],
        "annotation_id": gt_record["annotation_id"],
        "scene_id": scene_id,
        "acquisition_date": acquisition_date,
        "processing_level": processing_level,
        "image_path": image_path,
        "cloud_cover_pct": round(float(cloud_cover_pct), 2),
        "valid_pixel_pct": round(float(valid_pixel_pct), 2),
        "geometry_reference": gt_record["geometry_reference"],
        "feature_version": feature_version,
        "temporal_offset_days": day_diff,
        "temporal_match_valid": temporal_valid,
        "flag": "OK" if temporal_valid else "TEMPORAL_MISMATCH_FLAGGED",
    }


def detect_crop_transitions(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Track multi-season crop history per field_id and flag uncertain/conflicting transitions."""
    by_field: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_field[r["field_id"]].append(r)
    transitions = []
    flagged = []
    for fid, recs in by_field.items():
        recs_sorted = sorted(recs, key=lambda x: (x["crop_year"], x["observation_date"]))
        if len(recs_sorted) > 1:
            seq = [(x["crop_year"], x["crop_season"], x["crop_label"]) for x in recs_sorted]
            transitions.append({"field_id": fid, "history": seq})
            if any(x["crop_label"] in ("UNKNOWN", "NEEDS_REVIEW") for x in recs_sorted):
                flagged.append({"field_id": fid, "reason": "UNCERTAIN_TRANSITION_NEEDS_HUMAN_REVIEW"})
    return {"multi_season_fields": len(transitions), "transitions": transitions, "flagged_transitions": flagged}


def assess_dataset_sufficiency(store: cgt.CottonGroundTruthStore, target_districts: list[str] | None = None) -> dict[str, Any]:
    """Compute full dataset sufficiency, class imbalance, and district/seasonal coverage report."""
    rows = store.list_records()
    ver_rows = [r for r in rows if r["review_status"] == "VERIFIED" and r["training_eligible"] == 1]
    by_class = Counter(r["crop_label"] for r in ver_rows)
    by_dist = Counter(r["district"] for r in ver_rows)
    by_season = Counter((r["crop_year"], r["crop_season"]) for r in ver_rows)
    unique_fields = {r["field_id"] for r in ver_rows}
    unique_blocks = {r["spatial_block_id"] for r in ver_rows}

    dist_rep = store.get_class_distribution()
    underrep_districts = [d for d in (target_districts or []) if by_dist.get(d, 0) == 0]
    minority_cls = min(cgt.TRAINABLE_LABELS, key=lambda c: by_class.get(c, 0)) if ver_rows else "ALL_CLASSES_EMPTY"
    majority_cls = max(cgt.TRAINABLE_LABELS, key=lambda c: by_class.get(c, 0)) if ver_rows else "NONE"

    # Strict sufficiency: requires verified COTTON & NON_COTTON across >= 3 distinct spatial blocks
    training_ready = (by_class.get("COTTON", 0) >= 10 and by_class.get("NON_COTTON", 0) >= 10 and len(unique_blocks) >= 3)
    return {
        "total_genuine_records": len(rows),
        "verified_eligible_records": len(ver_rows),
        "verified_by_class": dict(by_class),
        "verified_by_district": dict(by_dist),
        "verified_by_season": {f"{y}_{s}": c for (y, s), c in by_season.items()},
        "unique_fields": len(unique_fields),
        "unique_spatial_blocks": len(unique_blocks),
        "missing_evidence_count": dist_rep["missing_or_non_authoritative_evidence"],
        "reviewer_disagreements": dist_rep["reviewer_disagreements"],
        "minority_class": minority_cls,
        "majority_class": majority_cls,
        "underrepresented_districts": underrep_districts,
        "training_ready": training_ready,
    }


def split_spatially_independent(
    verified_records: list[dict[str, Any]],
    seed: int = 42,
) -> dict[str, Any]:
    """Split verified records by 10km spatial_block_id with 0 field or block leakage."""
    blocks = sorted({r["spatial_block_id"] for r in verified_records})
    rng = random.Random(seed)
    rng.shuffle(blocks)
    n = len(blocks)
    if n < 3:
        return {"status": "INSUFFICIENT_SPATIAL_BLOCKS", "seed": seed, "train": [], "val": [], "test": []}
    n_tr = max(1, int(round(n * 0.6)))
    n_va = max(1, int(round(n * 0.2)))
    tr_b = set(blocks[:n_tr])
    va_b = set(blocks[n_tr:n_tr + n_va])
    te_b = set(blocks[n_tr + n_va:])
    return {
        "status": "SPLIT_READY",
        "seed": seed,
        "train": [r for r in verified_records if r["spatial_block_id"] in tr_b],
        "val": [r for r in verified_records if r["spatial_block_id"] in va_b],
        "test": [r for r in verified_records if r["spatial_block_id"] in te_b],
    }


def export_m09_training_manifests(
    store: cgt.CottonGroundTruthStore,
    out_dir: Path,
    seed: int = 42,
) -> dict[str, Any]:
    """Export train/val/test manifests for M09 ONLY if dataset sufficiency passes; else TRAINING_NOT_READY."""
    suff = assess_dataset_sufficiency(store)
    if not suff["training_ready"]:
        return {
            "status": "TRAINING_NOT_READY",
            "exported_files": [],
            "verified_eligible_records": suff["verified_eligible_records"],
            "reason": "Insufficient genuine verified labels or spatially independent blocks; no artificial dataset generated.",
        }
    ver_rows = [r for r in store.list_records(review_status="VERIFIED") if r["training_eligible"] == 1]
    sp = split_spatially_independent(ver_rows, seed=seed)
    if sp["status"] != "SPLIT_READY":
        return {"status": "TRAINING_NOT_READY", "exported_files": [], "reason": sp["status"]}

    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for part in ("train", "val", "test"):
        p = out_dir / f"m09_{part}_manifest.csv"
        rows = sp[part]
        with p.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) + ["partition", "split_seed"])
            w.writeheader()
            for r in rows:
                w.writerow({**r, "partition": part, "split_seed": seed})
        files.append(str(p))
    return {"status": "EXPORTED", "exported_files": files}
