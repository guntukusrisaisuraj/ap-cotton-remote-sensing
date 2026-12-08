from pathlib import Path
import importlib.util
import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent

def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def run_pretraining_pipeline_readonly(data_dir: Path, sample_patch_size: int = 256) -> dict:
    qa_mod = _load("qa_raster_6band")
    unet_mod = _load("unet_28ch_dataset")
    qa_df = qa_mod.run_raster_qa(data_dir)
    qa_df["cell_id"] = qa_df["file"].apply(lambda x: "_".join(x.split("_")[:5]))

    complete_cells, rejected_partial = [], []
    for cid, grp in qa_df.groupby("cell_id"):
        if len(grp) == 4 and bool(grp["pass_80"].all()):
            complete_cells.append(cid)
        else:
            rejected_partial.append(cid)

    loaded_sample = None
    if complete_cells:
        arr = unet_mod.load_28ch_patch(data_dir, sorted(complete_cells)[0], 0, 0, sample_patch_size)
        loaded_sample = {
            "cell_id": sorted(complete_cells)[0],
            "shape": list(arr.shape),
            "dtype": str(arr.dtype),
            "all_finite": bool(np.isfinite(arr).all()),
        }

    return {
        "rasters_audited": len(qa_df),
        "complete_cells_admitted": sorted(complete_cells),
        "partial_cells_rejected": sorted(rejected_partial),
        "loaded_28ch_sample": loaded_sample,
    }
