import numpy as np
import pandas as pd

def spatial_group_kfold(df: pd.DataFrame, group_col: str = "cell_id", n_splits: int = 5, seed: int = 42) -> list[tuple[np.ndarray, np.ndarray]]:
    if "verified" not in df.columns or not bool(df["verified"].all()):
        raise ValueError("Rejected: unverified labels present in dataset")
    groups = np.array(sorted(df[group_col].unique()))
    if len(groups) < n_splits:
        raise ValueError("Fewer unique spatial groups than n_splits")
    rng = np.random.default_rng(seed)
    rng.shuffle(groups)
    folds = np.array_split(groups, n_splits)
    splits = []
    for f in folds:
        val_mask = df[group_col].isin(f).values
        tr_idx = np.where(~val_mask)[0]
        va_idx = np.where(val_mask)[0]
        splits.append((tr_idx, va_idx))
    return splits
