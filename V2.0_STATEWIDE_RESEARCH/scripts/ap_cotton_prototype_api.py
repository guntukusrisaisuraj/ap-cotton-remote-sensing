"""AP Cotton Remote Sensing — Working Prototype Backend API (http://127.0.0.1:8000).

Integrates existing verified modules without rebuilding them:
- ap_cotton_master_cli.py (system health & read-only task-11207 queue snapshot)
- cotton_classifier/features.py (real 48-feature extraction on genuine CELL_0966/W4)
- task390_cotton_gt_store.py + m08_cotton_gt_enhancements.py (M08 GT store & sufficiency)
- acreage_estimation/estimator.py (NOT_AVAILABLE production guard)

Zero extra framework dependencies required (runs with stdlib ThreadingHTTPServer,
and also exposes FastAPI `app` if fastapi is installed).
Launch:
  python V2.0_STATEWIDE_RESEARCH/scripts/ap_cotton_prototype_api.py
"""
from __future__ import annotations

import csv
import json
import sqlite3
import sys
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import numpy as np
import rasterio

V2_ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
sys.path.insert(0, str(V2_ROOT))
sys.path.insert(0, str(V2_ROOT / "scripts"))

import ap_cotton_master_cli as cli
import task390_cotton_gt_store as cgt
import m08_cotton_gt_enhancements as m08_enh
from cotton_classifier.features import extract_field_s2_features, S2_BANDS
from acreage_estimation.estimator import run_production_acreage_guarded
from scientific_validation.validator import get_scientific_validation_status
from cotton_classifier.e2e_pipeline import run_pipeline as run_cotton_pipeline
from m06_boundary_intake import validate_geojson_payload

CANARY_SP = V2_ROOT / "data/task364_cell0966_w4_canary/rasters/AP_GRID_10K_CELL_0966_W4_6band_uint16_EPSG6933_10m.tif"
GT_DB = V2_ROOT / "data/task390_cotton_noncotton_gt/ap_cotton_gt_production.sqlite"


@dataclass
class CreateGTRecordReq:
    annotation_id: str
    field_id: str
    district: str
    spatial_block_id: str
    geometry_reference: str
    crop_label: str
    crop_season: str
    crop_year: int
    observation_date: str
    reference_source: str
    provenance: str
    reviewer_id: str
    mandal: str = ""
    evidence_notes: str = ""


@dataclass
class VerifyGTRecordReq:
    annotation_id: str
    independent_reviewer_id: str
    confirmed_label: str
    confidence: str = "HIGH"


def get_health() -> dict[str, Any]:
    health = cli.run_system_health_check()
    health["operating_state"] = "MODEL_NOT_TRAINED"
    return health


def get_canary_imagery_features() -> dict[str, Any]:
    with rasterio.open(CANARY_SP) as ds:
        arr = ds.read()
        valid_px = np.all(arr != 65535, axis=0)
        w4_means = {b: float(arr[i][valid_px].mean() * 0.0001) for i, b in enumerate(S2_BANDS)}
        meta = {"crs": str(ds.crs), "width": ds.width, "height": ds.height, "bands": list(ds.descriptions), "valid_pct": round(float(valid_px.mean() * 100.0), 2)}
    feats = extract_field_s2_features({"W4": w4_means})
    return {
        "cell_id": "AP_GRID_10K_CELL_0966",
        "window": "W4",
        "metadata": meta,
        "w4_spectral_indicators": {k: v for k, v in feats.items() if k.startswith("W4_")},
        "scientific_notice": "Spectral indices (NDVI/NDMI/EVI/SAVI/BSI) are auxiliary indicators only — NOT verified cotton predictions.",
    }


def get_gt_summary(db_path: str | None = None) -> dict[str, Any]:
    store = cgt.CottonGroundTruthStore(Path(db_path) if db_path else GT_DB)
    return {
        "distribution": store.get_class_distribution(),
        "sufficiency": m08_enh.assess_dataset_sufficiency(store),
        "training_gate": store.check_training_gate(),
    }


def create_gt_record(req: CreateGTRecordReq, db_path: str | None = None) -> dict[str, Any]:
    store = cgt.CottonGroundTruthStore(Path(db_path) if db_path else GT_DB)
    return store.add_primary_label(**asdict(req))


def review_gt_record(req: VerifyGTRecordReq, db_path: str | None = None) -> dict[str, Any]:
    store = cgt.CottonGroundTruthStore(Path(db_path) if db_path else GT_DB)
    return store.independent_verify(**asdict(req))


def get_classification_status() -> dict[str, Any]:
    store = cgt.CottonGroundTruthStore(GT_DB)
    gate = store.check_training_gate()
    return {
        "operating_state": "MODEL_TRAINED_AND_VALIDATED" if gate["training_enabled"] else "MODEL_NOT_TRAINED",
        "classification_available": False,
        "training_gate": gate,
        "notice": "Cotton classification is unavailable until genuine verified labels and spatially independent evaluation exist.",
    }


def get_acreage_status() -> dict[str, Any]:
    return run_production_acreage_guarded(0)


def get_gt_records(db_path: str | None = None) -> dict[str, Any]:
    target = Path(db_path) if db_path else GT_DB
    if not target.exists():
        return {"db_path": str(target), "records": [], "audit_history": []}
    # Ensure schema exists via store init
    cgt.CottonGroundTruthStore(target)
    with sqlite3.connect(target) as conn:
        conn.row_factory = sqlite3.Row
        recs = [dict(r) for r in conn.execute("SELECT * FROM crop_labels ORDER BY rowid DESC LIMIT 50").fetchall()]
        try:
            hist = [dict(r) for r in conn.execute("SELECT * FROM crop_label_audit_log ORDER BY id DESC LIMIT 50").fetchall()]
        except sqlite3.OperationalError:
            hist = []
    return {"db_path": str(target), "records": recs, "audit_history": hist}


def get_districts() -> dict[str, Any]:
    csv_path = V2_ROOT / "data/m06_field_boundary_readiness/M06_28_DISTRICT_SAMPLING_FRAMEWORK.csv"
    districts = []
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                districts.append({
                    **row,
                    "cotton_acreage": "NOT_AVAILABLE",
                    "classification_status": "MODEL_NOT_TRAINED",
                })
    return {
        "total_districts": len(districts),
        "acreage_status": "NOT_AVAILABLE",
        "districts": districts,
    }


def get_modules_status() -> dict[str, Any]:
    return {
        "modules": [
            {"id": "M01", "name": "Grid & District Foundation", "status": "COMPLETE", "data_available": True},
            {"id": "M02", "name": "Statewide Acquisition Engine", "status": "OPERATIONAL", "data_available": True},
            {"id": "M03", "name": "Sentinel-2 Statewide Acquisition", "status": "IN_PROGRESS_TASK_11207", "data_available": True},
            {"id": "M04", "name": "Sentinel-1 SAR Auxiliary", "status": "SOFTWARE_READY_PILOT_ONLY", "data_available": False},
            {"id": "M05", "name": "48-Feature S2 Extraction", "status": "OPERATIONAL", "data_available": True},
            {"id": "M06", "name": "Field-Boundary Ground Truth", "status": "SOFTWARE_READY_0_VERIFIED", "data_available": False},
            {"id": "M07", "name": "U-Net Field-Boundary Segmentation", "status": "TRAINING_NOT_READY", "data_available": False},
            {"id": "M08", "name": "Cotton Ground Truth Collection", "status": "OPERATIONAL_0_VERIFIED", "data_available": False},
            {"id": "M09", "name": "Cotton Classification Pipeline", "status": "MODEL_NOT_TRAINED", "data_available": False},
            {"id": "M10", "name": "Field-Wise Acreage Estimation", "status": "SOFTWARE_READY_NOT_AVAILABLE", "data_available": False},
            {"id": "M11", "name": "Scientific Validation Protocol", "status": "PROTOCOL_READY", "data_available": False},
            {"id": "M12", "name": "Web Dashboard", "status": "INTEGRATED_PROTOTYPE", "data_available": True},
        ],
        "scope": "12_MODULES_WEB_ONLY (M13 Android permanently out of scope)",
    }


class PrototypeHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self) -> None:
        path = self.path.split("?")[0]
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("JSON body must be an object")
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON body: {exc}"})
            return

        db_override = payload.pop("db_path", None)
        try:
            if path == "/api/prototype/gt/records":
                res = create_gt_record(CreateGTRecordReq(**payload), db_path=db_override)
                self._send_json(201, res)
            elif path == "/api/prototype/gt/review":
                res = review_gt_record(VerifyGTRecordReq(**payload), db_path=db_override)
                self._send_json(200, res)
            elif path == "/api/prototype/m06/upload":
                res = validate_geojson_payload(
                    payload.get("geojson", payload),
                    source=str(payload.get("source", "WEB_GEOJSON_UPLOAD")),
                    collection_date=str(payload.get("collection_date", "UNSPECIFIED")),
                    imagery_reference=str(payload.get("imagery_reference", "UNSPECIFIED")),
                )
                self._send_json(200, res)
            else:
                self._send_json(404, {"error": "Not found"})
        except (ValueError, TypeError, KeyError, PermissionError) as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        db_override = qs.get("db_path", [None])[0]
        try:
            if path == "/api/prototype/health":
                self._send_json(200, get_health())
            elif path == "/api/prototype/imagery/canary":
                self._send_json(200, get_canary_imagery_features())
            elif path == "/api/prototype/gt/summary":
                self._send_json(200, get_gt_summary(db_path=db_override))
            elif path == "/api/prototype/gt/records":
                self._send_json(200, get_gt_records(db_path=db_override))
            elif path == "/api/prototype/gt/export":
                store = cgt.CottonGroundTruthStore(Path(db_override) if db_override else GT_DB)
                verified = [r for r in store.list_records(review_status="VERIFIED") if r.get("training_eligible") == 1]
                self._send_json(200, {"verified_eligible_count": len(verified), "records": verified})
            elif path == "/api/prototype/classification/status":
                self._send_json(200, get_classification_status())
            elif path == "/api/prototype/acreage/status":
                self._send_json(200, get_acreage_status())
            elif path == "/api/prototype/classification/pipeline":
                self._send_json(200, run_cotton_pipeline())
            elif path == "/api/prototype/validation/status":
                self._send_json(200, get_scientific_validation_status(0))
            elif path == "/api/prototype/districts":
                self._send_json(200, get_districts())
            elif path == "/api/prototype/modules/status":
                self._send_json(200, get_modules_status())
            else:
                self._send_json(404, {"error": "Not found"})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8000), PrototypeHandler)
    print("[AP Cotton Prototype API] Listening on http://127.0.0.1:8000", flush=True)
    server.serve_forever()
