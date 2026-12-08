"""Sentinel-1 and Sentinel-2 feature-fusion alignment helper."""
from __future__ import annotations

from typing import Dict
import numpy as np


def fuse_s1_s2_arrays(
    s2_74band: np.ndarray,
    s1_features: Dict[str, np.ndarray],
) -> np.ndarray:
    """Concatenate S1 features after the preserved 74 Sentinel-2 bands."""
    if s2_74band.shape[0] != 74:
        raise ValueError(f"Expected 74 Sentinel-2 bands, got {s2_74band.shape[0]}")
    s1_stack = np.stack(list(s1_features.values()), axis=0).astype(np.float32)
    if s1_stack.shape[1:] != s2_74band.shape[1:]:
        raise ValueError(
            f"Spatial shape mismatch: S2 {s2_74band.shape[1:]} vs S1 {s1_stack.shape[1:]}"
        )
    return np.concatenate([s2_74band.astype(np.float32), s1_stack], axis=0)
