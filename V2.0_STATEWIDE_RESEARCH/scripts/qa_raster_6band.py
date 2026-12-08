from pathlib import Path
import pandas as pd
import rasterio

EXPECTED_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")

def run_raster_qa(data_dir: Path) -> pd.DataFrame:
    rows = []
    for sp in sorted(data_dir.glob("*_6band_uint16_EPSG6933_10m.tif")):
        qp = sp.with_name(sp.name.replace("_6band_uint16_EPSG6933_10m.tif", "_qa_valid_mask_EPSG6933_10m.tif"))
        reasons = []
        with rasterio.open(sp) as s:
            if str(s.crs) != "EPSG:6933":
                reasons.append(f"BAD_CRS:{s.crs}")
            if s.width != 1000 or s.height != 1000 or s.count != 6:
                reasons.append(f"BAD_DIMS:{s.width}x{s.height}x{s.count}")
            if tuple(s.descriptions) != EXPECTED_BANDS:
                reasons.append("BAD_BAND_ORDER")
            if s.dtypes[0] != "uint16" or s.nodata != 65535:
                reasons.append(f"BAD_DTYPE_NODATA:{s.dtypes[0]}/{s.nodata}")
        vp = 0.0
        if not qp.exists():
            reasons.append("MISSING_QA_MASK")
        else:
            with rasterio.open(qp) as q:
                vp = float((q.read(1) == 1).mean() * 100.0)
            if vp < 80.0:
                reasons.append(f"VALID_PCT_BELOW_80:{vp:.2f}%")
        rows.append({"file": sp.name, "valid_pct": round(vp, 2), "pass_80": len(reasons) == 0, "failure_reasons": ";".join(reasons)})
    return pd.DataFrame(rows)
