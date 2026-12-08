from shapely.geometry.base import BaseGeometry

def audit_polygon(geom: BaseGeometry, min_area_m2: float = 4000.0) -> tuple[bool, list[str]]:
    reasons = []
    if geom is None or geom.is_empty:
        return False, ["EMPTY_GEOMETRY"]
    if not geom.is_valid:
        reasons.append("INVALID_OR_SELF_INTERSECTING_RING")
    if geom.area < min_area_m2:
        reasons.append(f"AREA_BELOW_MIN ({geom.area:.1f} m2 < {min_area_m2} m2)")
    return len(reasons) == 0, reasons
