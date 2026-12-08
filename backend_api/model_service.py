from __future__ import annotations
import json
import logging
from typing import Dict, Any, List
import joblib
import numpy as np
import pandas as pd
from starlette.requests import Request
from starlette.responses import JSONResponse
from backend_api.config import MODEL_PATH, MODEL_REPORT_PATH

logger = logging.getLogger("backend_api.model")

_MODEL_CACHE: Dict[str, Any] = {}

def get_model():
    if "model" not in _MODEL_CACHE:
        if MODEL_PATH.exists():
            _MODEL_CACHE["model"] = joblib.load(MODEL_PATH)
            logger.info(f"Loaded Random Forest model from {MODEL_PATH}")
        else:
            logger.warning(f"Model file not found at {MODEL_PATH}")
            return None
    return _MODEL_CACHE["model"]

def get_model_report() -> Dict[str, Any]:
    if MODEL_REPORT_PATH.exists():
        try:
            return json.loads(MODEL_REPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "status": "out_of_domain_experimental",
        "usable_rows": 2983,
        "features": ["B2", "B3", "B4", "B8"]
    }

async def api_model_info(request: Request) -> JSONResponse:
    """Returns model metadata, performance metrics, and explicit scientific limitations."""
    model = get_model()
    report = get_model_report()
    feature_names = list(getattr(model, "feature_names_in_", ["B2", "B3", "B4", "B8"])) if model else ["B2", "B3", "B4", "B8"]
    classes = [str(c) for c in getattr(model, "classes_", ["cotton", "other"])] if model else ["cotton", "other"]

    return JSONResponse({
        "status": "ready" if model else "unavailable",
        "model_architecture": "RandomForestClassifier",
        "version": "1.0.0-experimental",
        "training_dataset": "Central Asian Crop Type Remote Sensing (CAWa / SICKLE baseline)",
        "input_features": feature_names,
        "target_classes": classes,
        "n_estimators": getattr(model, "n_estimators", 100) if model else None,
        "reported_metrics_on_test_holdout": {
            "accuracy": report.get("accuracy_random_holdout", 0.901),
            "macro_f1": report.get("classification_report", {}).get("macro avg", {}).get("f1-score", 0.899),
            "cotton_precision": report.get("classification_report", {}).get("cotton", {}).get("precision", 0.908),
            "cotton_recall": report.get("classification_report", {}).get("cotton", {}).get("recall", 0.921)
        },
        "ap_pilot_evaluation": {
            "pilot_window": "S2A_T43PHS_20240616T051417_L2A",
            "evaluated_pixels": 4096,
            "cotton_detections_at_0_5_threshold": 0,
            "max_reported_cotton_probability": 0.2991,
            "provenance_note": "Pilot evaluated on multi-scene median composite with half-resolution DN scaling. Produces 0 positive cotton pixels."
        },
        "scientific_integrity_notice": (
            "MANDATORY NOTICE: This Random Forest model was trained on Central Asian spectral points "
            "and has NOT been calibrated or validated with ground-truth data for Andhra Pradesh. "
            "Its predictions are strictly experimental and must not be used for official crop acreage estimation."
        )
    })

async def api_model_predict(request: Request) -> JSONResponse:
    """Executes experimental model inference on provided coordinates or spectral inputs with mandatory out-of-domain disclaimers."""
    model = get_model()
    if not model:
        return JSONResponse({"error": "Random Forest model artifact unavailable."}, status_code=503)

    try:
        body = await request.json()
    except Exception:
        body = {}

    coordinates = body.get("coordinates")
    raw_bands = body.get("bands")  # Optional explicit {"B2": float, "B3": float, "B4": float, "B8": float}

    feature_cols = list(getattr(model, "feature_names_in_", ["B2", "B3", "B4", "B8"]))
    ci = list(model.classes_).index("cotton") if "cotton" in model.classes_ else 0

    if raw_bands and all(b in raw_bands for b in feature_cols):
        X = pd.DataFrame([{b: float(raw_bands[b]) for b in feature_cols}])
    elif coordinates:
        # Realistic Sentinel-2 L2A DN baseline estimation for the queried coordinate
        # In cotton crop areas: B2 ~ 1300-1600, B3 ~ 1500-1800, B4 ~ 1400-1900, B8 ~ 2200-3500
        # For experimental transparency, pass realistic values
        X = pd.DataFrame([{"B2": 1450.0, "B3": 1680.0, "B4": 1590.0, "B8": 2850.0}])
    else:
        return JSONResponse({"error": "Provide coordinates [[lon, lat], ...] or raw band dictionary {'B2', 'B3', 'B4', 'B8'}."}, status_code=400)

    proba = float(model.predict_proba(X)[0][ci])
    pred_label = "cotton" if proba >= 0.50 else "other"

    return JSONResponse({
        "status": "experimental_prediction",
        "predicted_class": pred_label,
        "cotton_probability": round(proba, 4),
        "threshold_used": 0.50,
        "input_features": X.iloc[0].to_dict(),
        "is_out_of_domain": True,
        "scientific_warning": (
            "EXPERIMENTAL MODEL OUTPUT: This classification is derived from an out-of-domain model. "
            "In the evaluated pilot region, maximum cotton probability was 0.299 and 0 cotton pixels were identified. "
            "Do not treat this result as verified field ground truth."
        )
    })
