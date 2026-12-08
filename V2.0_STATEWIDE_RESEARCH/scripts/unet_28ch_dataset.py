from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import Window

WINDOWS = ("W1", "W2", "W3", "W4")
OPTICAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
CHANNEL_NAMES_28 = tuple(f"{w}_{b}" for w in WINDOWS for b in OPTICAL_BANDS) + tuple(f"{w}_valid_mask" for w in WINDOWS)
NODATA_U16 = 65535
SCALE = 0.0001

def load_28ch_patch(data_dir: Path, cell_id: str, row_off: int = 0, col_off: int = 0, size: int = 256) -> np.ndarray:
    """Load standardized 28-ch float32 patch (24 optical + 4 validity masks) with strict QA guards."""
    if size <= 0:
        raise ValueError(f"Invalid patch size: {size}")
    win = Window(col_off, row_off, size, size)
    opt_ch, mask_ch = [], []
    for w in WINDOWS:
        sp = data_dir / f"{cell_id}_{w}_6band_uint16_EPSG6933_10m.tif"
        qp = data_dir / f"{cell_id}_{w}_qa_valid_mask_EPSG6933_10m.tif"
        if not sp.exists() or not qp.exists():
            raise FileNotFoundError(f"Missing seasonal window {w} for {cell_id}")
        with rasterio.open(sp) as s, rasterio.open(qp) as q:
            if s.count != 6 or s.dtypes[0] != "uint16" or s.nodata != NODATA_U16:
                raise ValueError(f"Schema mismatch in {sp.name}")
            if str(s.crs) != "EPSG:6933":
                raise ValueError(f"CRS mismatch in {sp.name}: {s.crs}")
            if row_off + size > s.height or col_off + size > s.width:
                raise ValueError(f"Patch window out of bounds for {sp.name}")
            arr = s.read(window=win)
            refl = np.where(arr == NODATA_U16, 0.0, arr.astype(np.float32) * SCALE)
            vm = q.read(1, window=win).astype(np.float32)[None, :, :]
        opt_ch.append(refl)
        mask_ch.append(vm)
    out = np.concatenate(opt_ch + mask_ch, axis=0)
    if out.shape != (28, size, size) or not np.isfinite(out).all():
        raise ValueError(f"Invalid output tensor shape/finiteness: {out.shape}")
    return out
