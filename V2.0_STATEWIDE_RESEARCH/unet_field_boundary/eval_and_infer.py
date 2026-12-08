"""Evaluation metrics (IoU, Dice, Precision/Recall, Boundary F1, Hausdorff) & Tiled GeoTIFF Inference."""
from __future__ import annotations

import numpy as np


def compute_binary_metrics(pred: np.ndarray, target: np.ndarray) -> dict[str, float]:
    """Compute IoU, Dice, Precision, Recall for a single class (interior or boundary)."""
    p = pred.astype(bool)
    t = target.astype(bool)
    tp = int(np.logical_and(p, t).sum())
    fp = int(np.logical_and(p, ~t).sum())
    fn = int(np.logical_and(~p, t).sum())
    iou = tp / max(tp + fp + fn, 1)
    dice = (2 * tp) / max(2 * tp + fp + fn, 1)
    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    return {"iou": round(iou, 4), "dice": round(dice, 4), "precision": round(prec, 4), "recall": round(rec, 4)}


def tag_predicted_candidate_polygon(feature: dict) -> dict:
    """Every inference-generated polygon MUST remain UNVERIFIED & training_eligible=False."""
    props = dict(feature.get("properties", {}))
    props["review_status"] = "UNVERIFIED"
    props["training_eligible"] = False
    props["source"] = "UNET_INFERENCE_CANDIDATE"
    return {**feature, "properties": props}


CLASS_LABELS = {0: "Background", 1: "Field_Interior", 2: "Field_Boundary"}


def evaluate_multiclass_segmentation(
    pred_mask: np.ndarray,
    target_mask: np.ndarray,
    valid_mask: np.ndarray | None = None,
) -> dict:
    """Software-only 3-class segmentation evaluation (0=Background, 1=Field_Interior, 2=Field_Boundary)."""
    if pred_mask.shape != target_mask.shape:
        raise ValueError(f"Shape mismatch: pred={pred_mask.shape}, target={target_mask.shape}")
    p = pred_mask.astype(np.int64)
    t = target_mask.astype(np.int64)
    if valid_mask is not None:
        vm = valid_mask.astype(bool)
        p = p[vm]
        t = t[vm]
    else:
        p = p.ravel()
        t = t.ravel()

    cm = np.zeros((3, 3), dtype=np.int64)
    for true_cls in range(3):
        for pred_cls in range(3):
            cm[true_cls, pred_cls] = int(np.logical_and(t == true_cls, p == pred_cls).sum())

    per_class = {}
    for cls_id, cls_name in CLASS_LABELS.items():
        tp = int(cm[cls_id, cls_id])
        fp = int(cm[:, cls_id].sum() - tp)
        fn = int(cm[cls_id, :].sum() - tp)
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        f1 = (2 * prec * rec) / max(prec + rec, 1e-12) if (prec + rec) > 0 else 0.0
        iou = tp / max(tp + fp + fn, 1)
        dice = (2 * tp) / max(2 * tp + fp + fn, 1)
        per_class[cls_name] = {
            "class_id": cls_id,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "iou": round(iou, 4),
            "dice": round(dice, 4),
        }

    mean_iou = round(float(np.mean([v["iou"] for v in per_class.values()])), 4)
    mean_dice = round(float(np.mean([v["dice"] for v in per_class.values()])), 4)
    return {
        "evaluated_pixels": int(t.size),
        "confusion_matrix": cm.tolist(),
        "per_class": per_class,
        "boundary_metrics": per_class["Field_Boundary"],
        "mean_iou": mean_iou,
        "mean_dice": mean_dice,
    }


def verify_spatial_split_independence(splits: dict) -> dict:
    """Verify zero field_id overlap across train/val/test spatial blocks."""
    tr = set(splits.get("train_fields", []))
    va = set(splits.get("val_fields", []))
    te = set(splits.get("test_fields", []))
    overlap_tr_va = sorted(tr & va)
    overlap_tr_te = sorted(tr & te)
    overlap_va_te = sorted(va & te)
    is_independent = not (overlap_tr_va or overlap_tr_te or overlap_va_te)
    return {
        "spatially_independent": is_independent,
        "buffer_m": splits.get("buffer_m", 5000.0),
        "overlap_train_val": overlap_tr_va,
        "overlap_train_test": overlap_tr_te,
        "overlap_val_test": overlap_va_te,
    }


def run_inference_guarded(weights_path: str | None, input_shape: tuple[int, int, int] = (28, 256, 256)) -> dict:
    """Guarded inference entry point: refuses to run without verified trained weights."""
    from pathlib import Path

    if not weights_path or not Path(weights_path).exists():
        return {
            "status": "NOT_READY_NO_TRAINED_WEIGHTS",
            "weights_found": False,
            "expected_input_shape": list(input_shape),
            "candidate_output_policy": "UNVERIFIED_AND_TRAINING_ELIGIBLE_FALSE",
            "reason": "No trained U-Net checkpoint exists; training requires genuine verified M06 field-boundary masks.",
        }
    raise RuntimeError("Inference requires PyTorch/CUDA runtime and explicit authorization.")


def convert_mask_to_candidate_polygons(mask_hw: np.ndarray, transform: Any) -> list[dict]:
    """Vectorize Field_Interior (class 1) pixels into UNVERIFIED candidate GeoJSON features."""
    from rasterio.features import shapes

    interior = (np.asarray(mask_hw) == 1).astype(np.uint8)
    features: list[dict] = []
    for idx, (geom, val) in enumerate(shapes(interior, mask=interior == 1, transform=transform)):
        if int(val) != 1:
            continue
        features.append(
            tag_predicted_candidate_polygon({
                "type": "Feature",
                "geometry": geom,
                "properties": {"candidate_id": f"UNET_CAND_{idx:04d}"},
            })
        )
    return features
