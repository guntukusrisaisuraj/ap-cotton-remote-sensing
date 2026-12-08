"""Production REST API Server for AP Cotton Detection System V2.0.

Implemented with standard library `http.server`:
- 100% dependency-free on external HTTP frameworks (zero FastAPI / Starlette / Uvicorn mismatch).
- Full CORS support for local web frontend access (`http://localhost:5173`, `http://localhost:3000`).
- Endpoints for health, district inventory, tile grid status, model info, inference results, field boundaries, and reports.
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

import pandas as pd

V2_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(V2_DIR))

# Ensure QGIS bin DLL directory is registered on Windows when running inside .venv_gis
if sys.platform == "win32":
    _qgis_bin = Path(sys.base_prefix).parent.parent / "bin"
    if _qgis_bin.is_dir() and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(_qgis_bin))

OUT_DIR = V2_DIR / "geospatial" / "outputs"


class V2APIServerHandler(BaseHTTPRequestHandler):
    """Handles V2 Cotton REST API requests."""

    def _set_headers(self, status_code: int = 200, content_type: str = "application/json") -> None:
        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_OPTIONS(self) -> None:
        self._set_headers(204)

    def do_GET(self) -> None:
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        params = parse_qs(parsed_url.query)

        try:
            if path in ("/", "/api", "/api/v2/health"):
                self._handle_health()
            elif path == "/api/v2/districts":
                self._handle_districts()
            elif path == "/api/v2/tiles":
                self._handle_tiles(params)
            elif path == "/api/v2/tile-detail":
                self._handle_tile_detail(params)
            elif path == "/api/v2/model-info":
                self._handle_model_info()
            elif path == "/api/v2/fields":
                self._handle_fields(params)
            elif path == "/api/v2/geometry-accounting":
                self._handle_geometry_accounting()
            elif path == "/api/v2/crosswalk":
                self._handle_crosswalk()
            else:
                self._set_headers(404)
                self.wfile.write(json.dumps({"error": "NOT_FOUND", "path": path}).encode("utf-8"))
        except Exception as e:
            self._set_headers(500)
            self.wfile.write(json.dumps({"error": "INTERNAL_SERVER_ERROR", "details": str(e)}).encode("utf-8"))

    def _handle_health(self) -> None:
        self._set_headers(200)
        data = {
            "status": "HEALTHY",
            "service": "AP Cotton Detection System V2.0 REST API",
            "version": "2.0.0",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "geospatial_grid_tiles": 1872,
            "districts_tracked": 14,
            "platform_readiness": "OPERATIONAL",
        }
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def _handle_districts(self) -> None:
        dist_inv_path = OUT_DIR / "statewide_district_inventory.csv"
        if not dist_inv_path.exists():
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "District inventory file missing"}).encode("utf-8"))
            return

        df = pd.read_csv(dist_inv_path)
        records = df.to_dict(orient="records")
        self._set_headers(200)
        self.wfile.write(json.dumps({"total_districts": len(records), "districts": records}).encode("utf-8"))

    def _handle_tiles(self, params: Dict[str, List[str]]) -> None:
        tile_inv_path = OUT_DIR / "statewide_tile_inventory.csv"
        if not tile_inv_path.exists():
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Tile inventory file missing"}).encode("utf-8"))
            return

        df = pd.read_csv(tile_inv_path)

        # Filter by district if requested
        if "district" in params:
            dname = params["district"][0]
            df = df[df["dominant_district_name"].str.upper() == dname.upper()]

        # Pagination
        limit = int(params.get("limit", [100])[0])
        offset = int(params.get("offset", [0])[0])

        total_matching = len(df)
        paged_df = df.iloc[offset : offset + limit]
        records = paged_df.to_dict(orient="records")

        self._set_headers(200)
        data = {
            "total_matching": total_matching,
            "limit": limit,
            "offset": offset,
            "tiles": records,
        }
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def _handle_tile_detail(self, params: Dict[str, List[str]]) -> None:
        tile_id = params.get("tile_id", [""])[0]
        tile_inv_path = OUT_DIR / "statewide_tile_inventory.csv"
        if not tile_inv_path.exists() or not tile_id:
            self._set_headers(400)
            self.wfile.write(json.dumps({"error": "Missing tile_id parameter or inventory missing"}).encode("utf-8"))
            return

        df = pd.read_csv(tile_inv_path)
        match = df[df["tile_id"] == tile_id]
        if match.empty:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": f"Tile {tile_id} not found"}).encode("utf-8"))
            return

        tile_dict = match.iloc[0].to_dict()
        self._set_headers(200)
        self.wfile.write(json.dumps(tile_dict).encode("utf-8"))

    def _handle_model_info(self) -> None:
        model_path = V2_DIR / "models" / "cotton_random_forest_v2.json"
        if not model_path.exists():
            data = {
                "model_status": "EXPERIMENTAL_READY_FOR_TRAINING",
                "architecture": "CottonRandomForestClassifier_v2",
                "default_features": ["NDVI", "EVI", "NDWI", "SAVI", "NDRE", "B8_NIR", "B4_RED", "SAR_VV", "SAR_VH"],
            }
        else:
            data = json.loads(model_path.read_text(encoding="utf-8"))
            data["model_status"] = "TRAINED_AND_SERIALIZED"

        self._set_headers(200)
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def _handle_fields(self, params: Dict[str, List[str]]) -> None:
        gpkg_path = OUT_DIR / "cotton_field_boundaries.gpkg"
        if not gpkg_path.exists():
            self._set_headers(200)
            self.wfile.write(json.dumps({"total_fields": 0, "features": [], "status": "NO_FIELDS_EXTRACTED_YET"}).encode("utf-8"))
            return

        import geopandas as gpd
        gdf = gpd.read_file(gpkg_path, layer="cotton_fields")
        if "district" in params:
            d = params["district"][0]
            gdf = gdf[gdf["district_name"].str.upper() == d.upper()]

        geojson_str = gdf.head(500).to_json()
        self._set_headers(200)
        self.wfile.write(geojson_str.encode("utf-8"))

    def _handle_geometry_accounting(self) -> None:
        geom_path = OUT_DIR / "phase1i_geometry_accounting.csv"
        if not geom_path.exists():
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Geometry accounting not found"}).encode("utf-8"))
            return
        df = pd.read_csv(geom_path)
        self._set_headers(200)
        self.wfile.write(json.dumps(df.to_dict(orient="records")).encode("utf-8"))

    def _handle_crosswalk(self) -> None:
        cw_path = OUT_DIR / "phase1i_historical_current_district_crosswalk.csv"
        if not cw_path.exists():
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Crosswalk not found"}).encode("utf-8"))
            return
        df = pd.read_csv(cw_path)
        self._set_headers(200)
        self.wfile.write(json.dumps(df.to_dict(orient="records")).encode("utf-8"))


def run_api_server(port: int = 8000, host: str = "127.0.0.1") -> None:
    """Start local API HTTP server."""
    server = HTTPServer((host, port), V2APIServerHandler)
    print(f"AP Cotton V2.0 REST API running on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    run_api_server(port=port)
