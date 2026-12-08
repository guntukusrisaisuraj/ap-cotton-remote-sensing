"""M09 Research-Inspired Multi-Source Feature Fusion & Model Comparison Framework.

Inspired by MDPI Agriculture 2025, 15(17), 1814 (https://www.mdpi.com/2077-0472/15/17/1814).
- Extracts GLCM texture features (contrast, dissimilarity, homogeneity, energy, correlation, entropy).
- Supports Sentinel-2 red-edge indices when B05/B06/B07/B8A are present (returns NaN when absent).
- Fuses S2 optical + red-edge + GLCM texture + S1 SAR with explicit missing-data handling.
- Provides a reproducible RandomForest / ExtraTrees / CBAM-ASPP-U-Net comparison registry,
  strictly gated on genuine verified training & independent evaluation data (MODEL_NOT_TRAINED when 0).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np


def compute_glcm_texture_features(patch_2d: np.ndarray, levels: int = 16) -> dict[str, float]:
    """Compute horizontal 1-pixel offset GLCM texture features on a 2D array (NaN-safe)."""
    arr = np.asarray(patch_2d, dtype=np.float64)
    valid = np.isfinite(arr)
    if valid.sum() < 4:
        return {k: float("nan") for k in ("GLCM_contrast", "GLCM_dissimilarity", "GLCM_homogeneity", "GLCM_energy", "GLCM_correlation", "GLCM_entropy")}

    vmin, vmax = float(arr[valid].min()), float(arr[valid].max())
    if vmax - vmin < 1e-12:
        return {
            "GLCM_contrast": 0.0,
            "GLCM_dissimilarity": 0.0,
            "GLCM_homogeneity": 1.0,
            "GLCM_energy": 1.0,
            "GLCM_correlation": 1.0,
            "GLCM_entropy": 0.0,
        }

    q = np.floor((arr - vmin) / (vmax - vmin) * (levels - 1)).astype(np.int64)
    q = np.clip(q, 0, levels - 1)
    pair_valid = valid[:, :-1] & valid[:, 1:]
    a = q[:, :-1][pair_valid]
    b = q[:, 1:][pair_valid]
    glcm = np.zeros((levels, levels), dtype=np.float64)
    np.add.at(glcm, (a, b), 1.0)
    glcm = glcm + glcm.T  # symmetric
    total = glcm.sum()
    if total <= 0:
        return {k: float("nan") for k in ("GLCM_contrast", "GLCM_dissimilarity", "GLCM_homogeneity", "GLCM_energy", "GLCM_correlation", "GLCM_entropy")}
    p = glcm / total

    i_idx, j_idx = np.meshgrid(np.arange(levels), np.arange(levels), indexing="ij")
    diff = np.abs(i_idx - j_idx)
    contrast = float((p * (diff ** 2)).sum())
    dissimilarity = float((p * diff).sum())
    homogeneity = float((p / (1.0 + diff ** 2)).sum())
    energy = float(math.sqrt((p ** 2).sum()))
    nz = p[p > 0]
    entropy = float(-(nz * np.log2(nz)).sum())

    mu_i = float((i_idx * p).sum())
    mu_j = float((j_idx * p).sum())
    sig_i = math.sqrt(max(float((((i_idx - mu_i) ** 2) * p).sum()), 1e-12))
    sig_j = math.sqrt(max(float((((j_idx - mu_j) ** 2) * p).sum()), 1e-12))
    corr = float((((i_idx - mu_i) * (j_idx - mu_j) * p).sum()) / (sig_i * sig_j))

    return {
        "GLCM_contrast": round(contrast, 6),
        "GLCM_dissimilarity": round(dissimilarity, 6),
        "GLCM_homogeneity": round(homogeneity, 6),
        "GLCM_energy": round(energy, 6),
        "GLCM_correlation": round(corr, 6),
        "GLCM_entropy": round(entropy, 6),
    }


def compute_red_edge_indices(bands: dict[str, float]) -> dict[str, Any]:
    """Compute Sentinel-2 red-edge indices (NDRE1, CIre) when B05/B07/B08 exist; else NaN."""
    eps = 1e-6
    b05, b07, b08 = bands.get("B05"), bands.get("B07"), bands.get("B08")
    if b05 is None or b07 is None or b08 is None:
        return {
            "red_edge_available": False,
            "RE_NDRE1": float("nan"),
            "RE_CIre": float("nan"),
        }
    return {
        "red_edge_available": True,
        "RE_NDRE1": round((float(b08) - float(b05)) / (float(b08) + float(b05) + eps), 6),
        "RE_CIre": round((float(b07) / (float(b05) + eps)) - 1.0, 6),
    }


def build_multisource_feature_vector(
    s2_features: dict[str, float],
    s1_features: dict[str, Any],
    texture_features: dict[str, float],
    red_edge_features: dict[str, Any],
) -> dict[str, Any]:
    """Fuse multi-source features with deterministic key ordering and explicit missing-data handling."""
    merged: dict[str, Any] = {}
    for src in (s2_features, s1_features, texture_features, red_edge_features):
        for k in sorted(src.keys()):
            merged[k] = src[k]
    merged["feature_schema_version"] = "M09_MULTISOURCE_V1"
    return merged


def run_model_comparison_guarded(verified_train_count: int, verified_eval_count: int) -> dict[str, Any]:
    """Reproducible model-comparison entry point (RandomForest, ExtraTrees, CBAM-ASPP-U-Net).

    Refuses to train or report accuracy when genuine verified data is insufficient.
    """
    candidates = ["RandomForest_Baseline", "ExtraTrees_Baseline", "CBAM_ASPP_UNet_Segmentation"]
    if verified_train_count <= 0 or verified_eval_count <= 0:
        return {
            "operating_state": "MODEL_NOT_TRAINED",
            "SCIENTIFICALLY_VALIDATED": False,
            "verified_train_count": verified_train_count,
            "verified_eval_count": verified_eval_count,
            "registered_models": candidates,
            "research_reference": "https://www.mdpi.com/2077-0472/15/17/1814",
            "notice": "MDPI paper methodology is used as architectural inspiration only; no accuracy is transferred and no models were trained.",
        }
    raise RuntimeError("Model comparison training requires explicit authorization and verified datasets.")


EXCLUDED_TRAINING_CLASSES = {"UNKNOWN", "NEEDS_REVIEW"}


def detect_crop_transitions(field_history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect seasonal/inter-annual crop transitions for a field without fabricating missing seasons."""
    ordered = sorted(field_history, key=lambda r: (int(r.get("crop_year", 0)), str(r.get("crop_season", ""))))
    transitions = []
    for prev, curr in zip(ordered, ordered[1:]):
        transitions.append({
            "field_id": curr.get("field_id"),
            "from_period": f"{prev.get('crop_year')}_{prev.get('crop_season')}",
            "to_period": f"{curr.get('crop_year')}_{curr.get('crop_season')}",
            "from_label": prev.get("crop_label"),
            "to_label": curr.get("crop_label"),
            "changed": prev.get("crop_label") != curr.get("crop_label"),
        })
    return transitions


def filter_training_eligible_labels(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Strictly exclude UNKNOWN, NEEDS_REVIEW, NDVI_ONLY, SAR_ONLY, and unverified records."""
    eligible = []
    excluded = []
    for r in records:
        lbl = str(r.get("crop_label", "")).upper()
        src = str(r.get("reference_source", "")).upper()
        st = str(r.get("review_status", "")).upper()
        if lbl in EXCLUDED_TRAINING_CLASSES or src in {"NDVI_ONLY", "SAR_ONLY"} or st != "VERIFIED":
            excluded.append(r.get("annotation_id"))
        else:
            eligible.append(r)
    return {"eligible_count": len(eligible), "excluded_count": len(excluded), "excluded_ids": excluded, "eligible": eligible}


def create_model_registry_entry(model_name: str, feature_schema: str, verified_train_n: int) -> dict[str, Any]:
    """Create a traceable model registry entry with provenance; refuses READY status when verified_train_n == 0."""
    return {
        "model_name": model_name,
        "feature_schema": feature_schema,
        "verified_training_samples": verified_train_n,
        "status": "MODEL_NOT_TRAINED" if verified_train_n <= 0 else "REQUIRES_VALIDATION",
        "prediction_provenance_policy": "UNVERIFIED_UNTIL_INDEPENDENT_M11_VALIDATION",
    }


def validate_feature_completeness(feature_dict: dict[str, Any]) -> dict[str, Any]:
    """Audit feature completeness, NaN/missing counts, and provenance metadata."""
    total = 0
    finite = 0
    missing = 0
    for k, v in feature_dict.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            total += 1
            if math.isfinite(float(v)):
                finite += 1
            else:
                missing += 1
    return {
        "numeric_feature_count": total,
        "finite_count": finite,
        "missing_or_nan_count": missing,
        "completeness_ratio": round(finite / max(total, 1), 4),
        "schema_version": feature_dict.get("feature_schema_version", "UNSPECIFIED"),
    }
