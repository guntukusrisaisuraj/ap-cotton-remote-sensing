"""Field-level seasonal feature extraction for AP Cotton/Non-Cotton/Fallow classification."""
from __future__ import annotations

import numpy as np

WINDOWS = ("W1", "W2", "W3", "W4")
S2_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")


def extract_field_s2_features(window_band_means: dict[str, dict[str, float]]) -> dict[str, float]:
    """Compute per-window band reflectance means and NDVI/NDMI/EVI/SAVI/BSI indices."""
    feats: dict[str, float] = {}
    eps = 1e-6
    for w in WINDOWS:
        bm = window_band_means.get(w, {})
        missing = not all(b in bm and np.isfinite(bm[b]) for b in S2_BANDS)
        feats[f"{w}_missing"] = 1.0 if missing else 0.0
        if missing:
            for k in (*S2_BANDS, "NDVI", "NDMI", "EVI", "SAVI", "BSI"):
                feats[f"{w}_{k}"] = float("nan")
            continue
        b2, b3, b4, b8, b11, b12 = (float(bm[b]) for b in S2_BANDS)
        for b, v in zip(S2_BANDS, (b2, b3, b4, b8, b11, b12)):
            feats[f"{w}_{b}"] = round(v, 6)
        feats[f"{w}_NDVI"] = round((b8 - b4) / (b8 + b4 + eps), 6)
        feats[f"{w}_NDMI"] = round((b8 - b11) / (b8 + b11 + eps), 6)
        feats[f"{w}_EVI"] = round(2.5 * (b8 - b4) / (b8 + 6.0 * b4 - 7.5 * b2 + 1.0 + eps), 6)
        feats[f"{w}_SAVI"] = round(1.5 * (b8 - b4) / (b8 + b4 + 0.5 + eps), 6)
        feats[f"{w}_BSI"] = round(((b11 + b4) - (b8 + b2)) / ((b11 + b4) + (b8 + b2) + eps), 6)
    return feats
