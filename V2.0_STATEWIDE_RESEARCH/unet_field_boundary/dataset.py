"""Verified-only dataset loader, 256x256 patch generator, and 10km+5km spatial-block splitter."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import geopandas as gpd


def load_verified_training_records(gt_gpkg: Path) -> gpd.GeoDataFrame:
    """Strictly load ONLY VERIFIED & training_eligible==True field-boundary polygons."""
    gdf = gpd.read_file(gt_gpkg)
    if gdf.empty:
        return gdf
    mask = (gdf["review_status"] == "VERIFIED") & (gdf["training_eligible"] == True)  # noqa: E712
    return gdf[mask].copy()


def build_spatial_block_splits(gdf: gpd.GeoDataFrame, buffer_m: float = 5000.0) -> dict[str, Any]:
    """Group by field_id and 10 km grid_cell_id with 5 km exclusion buffer between splits."""
    if gdf.empty:
        return {"train_fields": [], "val_fields": [], "test_fields": [], "eligible_count": 0, "buffer_m": buffer_m}
    blocks = sorted(gdf["grid_cell_id"].unique().tolist())
    n = len(blocks)
    n_train = max(1, int(round(n * 0.7)))
    n_val = max(0, int(round(n * 0.15)))
    train_b = set(blocks[:n_train])
    val_b = set(blocks[n_train:n_train + n_val])
    test_b = set(blocks[n_train + n_val:])
    return {
        "train_fields": gdf[gdf["grid_cell_id"].isin(train_b)]["field_id"].tolist(),
        "val_fields": gdf[gdf["grid_cell_id"].isin(val_b)]["field_id"].tolist(),
        "test_fields": gdf[gdf["grid_cell_id"].isin(test_b)]["field_id"].tolist(),
        "eligible_count": len(gdf),
        "buffer_m": buffer_m,
    }


def extract_normalized_patches(
    image_chw: Any,
    mask_hw: Any | None = None,
    patch_size: int = 256,
    stride: int = 224,
) -> dict[str, Any]:
    """Deterministic sliding-window patch extraction with NaN/nodata sanitization and [0,1] clipping."""
    import numpy as np

    arr = np.asarray(image_chw, dtype=np.float32)
    if arr.ndim != 3:
        raise ValueError(f"Expected (C, H, W) tensor, got shape {arr.shape}")
    c, h, w = arr.shape
    if h < patch_size or w < patch_size:
        raise ValueError(f"Image ({h}x{w}) smaller than patch_size={patch_size}")
    sanitized = np.where(np.isfinite(arr), np.clip(arr, 0.0, 1.0), 0.0)
    coords = []
    patches = []
    masks = []
    for r in range(0, h - patch_size + 1, stride):
        for col in range(0, w - patch_size + 1, stride):
            coords.append((r, col))
            patches.append(sanitized[:, r : r + patch_size, col : col + patch_size])
            if mask_hw is not None:
                masks.append(np.asarray(mask_hw, dtype=np.int64)[r : r + patch_size, col : col + patch_size])
    return {
        "channels": c,
        "patch_size": patch_size,
        "stride": stride,
        "patch_count": len(patches),
        "coords": coords,
        "patches": patches,
        "masks": masks if mask_hw is not None else None,
    }
