"""Build auditable candidate-region features from existing local pilot rasters."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import math

import numpy as np
import rasterio
from rasterio.features import shapes
from rasterio.warp import transform_geom
from scipy import ndimage


class RegionDataError(ValueError):
    """Raised when an input raster cannot support geospatial regions."""


def _same_grid(left: rasterio.io.DatasetReader, right: rasterio.io.DatasetReader) -> bool:
    return (left.crs == right.crs and left.transform == right.transform
            and left.width == right.width and left.height == right.height)


def build_candidate_regions(
    class_path: Path,
    score_path: Path,
    *,
    min_pixels: int = 1,
    min_area_ha: float | None = None,
    connectivity: int = 8,
) -> dict[str, Any]:
    """Polygonize connected pixels from the existing relative spectral class raster.

    The input is a relative top-20%-within-pilot screen, not a supervised RF
    classification. Pixel areas are reported only for projected metre grids.
    """
    if min_pixels < 1:
        raise ValueError("min_pixels must be at least 1")
    if min_area_ha is not None and (not math.isfinite(min_area_ha) or min_area_ha <= 0):
        raise ValueError("min_area_ha must be a finite positive number")
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8")
    with rasterio.open(class_path) as classes, rasterio.open(score_path) as scores:
        if classes.crs is None or not classes.crs.is_projected:
            raise RegionDataError("candidate raster must use a projected CRS")
        if not _same_grid(classes, scores):
            raise RegionDataError("candidate class and score rasters have mismatched grids")
        if classes.crs.linear_units.lower() not in {"metre", "meter"}:
            raise RegionDataError("area calculation requires a projected metre CRS")
        class_values = classes.read(1)
        score_values = scores.read(1, masked=True)
        valid = (class_values == 1) & ~np.ma.getmaskarray(score_values) & np.isfinite(score_values.data)
        structure = ndimage.generate_binary_structure(2, 1 if connectivity == 4 else 2)
        labels, count = ndimage.label(valid, structure=structure)
        sizes = np.bincount(labels.ravel(), minlength=count + 1)
        pixel_area = abs(classes.transform.a * classes.transform.e - classes.transform.b * classes.transform.d)
        pixel_area_ha = pixel_area / 10_000.0
        effective_min_pixels = max(min_pixels, math.ceil(min_area_ha / pixel_area_ha - 1e-12)) if min_area_ha is not None else min_pixels
        features = []
        for component in range(1, count + 1):
            pixel_count = int(sizes[component])
            if pixel_count < effective_min_pixels:
                continue
            component_mask = labels == component
            score_values_component = score_values.data[component_mask].astype("float64")
            rows, cols = np.nonzero(component_mask)
            x, y = rasterio.transform.xy(classes.transform, float(rows.mean()), float(cols.mean()), offset="center")
            parts = [
                geometry
                for geometry, value in shapes(
                    labels.astype("int32"), mask=component_mask, transform=classes.transform,
                    # 4-neighbor polygonization keeps diagonally touching cells
                    # as separate valid polygon members when the CC uses 8-neighbors.
                    connectivity=4,
                )
                if int(value) == component
            ]
            if not parts:
                raise RegionDataError(f"component {component} could not be polygonized")
            geom_native = parts[0] if len(parts)==1 else {"type":"GeometryCollection","geometries":parts}
            if geom_native["type"]=="GeometryCollection":
                geom_wgs84={"type":"GeometryCollection","geometries":[transform_geom(classes.crs,"EPSG:4326",part,precision=8) for part in geom_native["geometries"]]}
            else:
                geom_wgs84 = transform_geom(classes.crs, "EPSG:4326", geom_native, precision=8)
            lon, lat = rasterio.warp.transform(classes.crs, "EPSG:4326", [x], [y])
            # GeoJSON bounding boxes are calculated from transformed vertices.
            def walk(value):
                if isinstance(value,dict):
                    yield from walk(value.get("coordinates",value.get("geometries",[])))
                    return
                if isinstance(value, (list, tuple)) and len(value) >= 2 and all(isinstance(v, (int, float)) for v in value[:2]):
                    yield float(value[0]), float(value[1])
                elif isinstance(value, (list, tuple)):
                    for child in value:
                        yield from walk(child)
            vertices = list(walk(geom_wgs84))
            bbox = [min(p[0] for p in vertices), min(p[1] for p in vertices), max(p[0] for p in vertices), max(p[1] for p in vertices)]
            features.append({
                "type": "Feature",
                "id": f"pilot_spectral_{component:03d}",
                "geometry": geom_wgs84,
                "properties": {
                    "candidate_id": f"pilot_spectral_{component:03d}",
                    "candidate_type": "unverified relative spectral candidate region",
                    "pixel_count": pixel_count,
                    "approx_area_ha": round(pixel_count * pixel_area_ha, 6),
                    "mean_relative_score": float(np.mean(score_values_component)),
                    "centroid_longitude": float(lon[0]),
                    "centroid_latitude": float(lat[0]),
                    "longitude": float(lon[0]),
                    "latitude": float(lat[0]),
                    "coordinate_reference_system": "EPSG:4326",
                    "source_scene": "S2A_T43PHS_20240616T051417_L2A",
                    "acquisition_date": "2024-06-16",
                    "candidate_score": float(np.mean(score_values_component)),
                    "bbox_wgs84": bbox,
                    "source_crs": classes.crs.to_string(),
                    "resolution_m": [abs(classes.transform.a), abs(classes.transform.e)],
                    "connectivity": connectivity,
                    "minimum_pixels": effective_min_pixels,
                    "minimum_area_ha": round(effective_min_pixels * pixel_area_ha, 6),
                },
            })
        valid_total = int(np.count_nonzero((class_values != classes.nodata) if classes.nodata is not None else np.ones(class_values.shape, dtype=bool)))
        return {
            "type": "FeatureCollection",
            "features": features,
            "metadata": {
                "source_class_raster": str(class_path),
                "source_score_raster": str(score_path),
                "source_scene": "S2A_T43PHS_20240616T051417_L2A",
                "acquisition_date": "2024-06-16",
                "source_crs": classes.crs.to_string(),
                "output_crs": "EPSG:4326",
                "dimensions": [classes.height, classes.width],
                "resolution_m": [abs(classes.transform.a), abs(classes.transform.e)],
                "valid_grid_pixels": valid_total,
                "selected_candidate_pixels": int(valid.sum()),
                "component_count_before_filter": int(count),
                "component_count_after_filter": len(features),
                "minimum_pixels": effective_min_pixels,
                "requested_minimum_area_ha": min_area_ha,
                "effective_minimum_area_ha": round(effective_min_pixels * pixel_area_ha, 6),
                "connectivity": connectivity,
                "pixel_area_ha": pixel_area_ha,
                "selection_rule": "Existing pilot relative spectral score at or above the stored 80th-percentile cutoff; not an RF class and not a calibrated probability.",
                "region_semantics": "Connected candidate pixels; not verified cotton fields or parcel boundaries.",
            },
        }


def rf_class_summary(path: Path) -> dict[str, Any]:
    """Summarize existing RF class output without inventing candidate pixels."""
    with rasterio.open(path) as src:
        arr = src.read(1, masked=True)
        data = arr.compressed()
        cotton = int(np.count_nonzero(data == 1))
        return {
            "path": str(path), "crs": str(src.crs), "dimensions": [src.height, src.width],
            "valid_pixels": int(data.size), "cotton_class_pixels": cotton,
            "non_cotton_class_pixels": int(np.count_nonzero(data == 0)),
            "nodata_pixels": int(arr.size - data.size), "has_cotton_regions": cotton > 0,
        }
