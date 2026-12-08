import numpy as np
from rasterio.features import shapes
from scipy import ndimage
from shapely.geometry import shape

def extract_field_polygons(prob_interior: np.ndarray, prob_boundary: np.ndarray, transform, p_int_thr: float = 0.50, p_bnd_thr: float = 0.40, min_area_m2: float = 4000.0) -> list:
    """Convert 3-class U-Net probabilities into topologically valid field polygons."""
    core = (prob_interior >= p_int_thr) & (prob_boundary < p_bnd_thr)
    core = ndimage.binary_opening(core, structure=np.ones((2, 2)))
    labeled, _ = ndimage.label(core)
    polys = []
    for geom_dict, val in shapes(labeled.astype(np.int32), mask=(labeled > 0), transform=transform):
        g = shape(geom_dict)
        if g.is_valid and not g.is_empty and g.area >= min_area_m2:
            polys.append(g)
    return polys
