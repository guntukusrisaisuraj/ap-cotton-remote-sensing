"""High-resolution satellite imagery ingestion and validation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

import rasterio


class HighResolutionIngestionError(ValueError):
    """Raised when high-resolution imagery or metadata fails validation."""


@dataclass(frozen=True)
class HighResImageRecord:
    image_id: str
    file_path: Path
    provider: str
    product_level: str
    acquisition_date: date
    crs: str
    pixel_resolution_m: float
    band_names: List[str]
    radiometric_scale_factor: float
    nodata_value: float
    width: int
    height: int
    cloud_cover_pct: Optional[float] = None
    quality_mask_path: Optional[Path] = None


def ingest_high_res_geotiff(
    raster_path: Path,
    metadata: Dict[str, Any],
    max_resolution_m: float = 5.0,
) -> HighResImageRecord:
    """Validate and ingest an authorized high-resolution GeoTIFF."""
    if not raster_path.exists():
        raise HighResolutionIngestionError(f"Raster not found: {raster_path}")

    required_keys = (
        "image_id",
        "provider",
        "product_level",
        "acquisition_date",
        "band_names",
        "radiometric_scale_factor",
    )
    missing = [k for k in required_keys if k not in metadata or metadata[k] in (None, "")]
    if missing:
        raise HighResolutionIngestionError(f"Missing required metadata keys: {missing}")

    acq_date = date.fromisoformat(str(metadata["acquisition_date"]))
    scale_factor = float(metadata["radiometric_scale_factor"])
    if scale_factor <= 0:
        raise HighResolutionIngestionError(f"Invalid radiometric_scale_factor: {scale_factor}")

    with rasterio.open(raster_path) as src:
        if src.crs is None:
            raise HighResolutionIngestionError("Raster has no CRS")
        if src.width <= 0 or src.height <= 0:
            raise HighResolutionIngestionError(f"Invalid raster dimensions: {src.width}x{src.height}")
        if src.count < len(metadata["band_names"]):
            raise HighResolutionIngestionError(
                f"Raster has {src.count} bands, expected at least {len(metadata['band_names'])}"
            )
        res_x, res_y = abs(float(src.res[0])), abs(float(src.res[1]))
        if res_x > max_resolution_m or res_y > max_resolution_m:
            raise HighResolutionIngestionError(
                f"Pixel resolution ({res_x}, {res_y}) exceeds max_resolution_m={max_resolution_m}"
            )
        nodata_val = float(src.nodata) if src.nodata is not None else float(metadata.get("nodata_value", 0.0))
        return HighResImageRecord(
            image_id=str(metadata["image_id"]),
            file_path=raster_path,
            provider=str(metadata["provider"]),
            product_level=str(metadata["product_level"]),
            acquisition_date=acq_date,
            crs=str(src.crs),
            pixel_resolution_m=res_x,
            band_names=list(metadata["band_names"]),
            radiometric_scale_factor=scale_factor,
            nodata_value=nodata_val,
            width=src.width,
            height=src.height,
            cloud_cover_pct=metadata.get("cloud_cover_pct"),
            quality_mask_path=Path(metadata["quality_mask_path"]) if metadata.get("quality_mask_path") else None,
        )
