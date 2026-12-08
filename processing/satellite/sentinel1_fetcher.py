"""Sentinel-1 GRD metadata fetcher (Google Earth Engine COPERNICUS/S1_GRD)."""
from __future__ import annotations

from typing import Any, Dict, List
import ee


def query_sentinel1_grd_availability(
    ee_aoi: ee.Geometry,
    start_date: str,
    end_date: str,
) -> Dict[str, Any]:
    """Query COPERNICUS/S1_GRD IW VV+VH availability without downloading or exporting."""
    col = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(ee_aoi)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
    )
    scene_ids: List[str] = col.aggregate_array("system:index").getInfo()
    orbits: List[str] = col.aggregate_array("orbitProperties_pass").getInfo()
    return {
        "scene_count": len(scene_ids),
        "orbit_passes": sorted(set(orbits)),
        "sample_scene_ids": scene_ids[:5],
    }
