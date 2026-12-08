"""Training entry point (Implementation Only — gated on verified_eligible_samples > 0)."""
from __future__ import annotations

from pathlib import Path
from .dataset import load_verified_training_records


def run_training_guarded(gt_gpkg: Path) -> dict:
    """Refuses to start training if zero verified training-eligible masks exist."""
    verified = load_verified_training_records(gt_gpkg)
    if len(verified) == 0:
        return {
            "status": "NOT_STARTED",
            "eligible_verified_masks": 0,
            "reason": "Training halted by mandatory safeguard: 0 VERIFIED training_eligible=True masks available.",
        }
    raise RuntimeError("Training execution requires explicit authorization and CUDA PyTorch environment.")
