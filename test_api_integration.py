import os
import sys

qgis_bin = r"C:\Program Files\QGIS 3.44.15\bin"
if os.path.exists(qgis_bin):
    os.add_dll_directory(qgis_bin)

fast_training_site = r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Lib\site-packages"
if os.path.exists(fast_training_site) and fast_training_site not in sys.path:
    sys.path.insert(0, fast_training_site)

sys.path.insert(0, ".")

import asyncio
from starlette.requests import Request
from backend_api.server import (
    api_health,
    api_locations,
    api_district_coverage,
    api_detect_fields,
    _load_ap_boundaries,
    _load_v2_kurnool_pilot_features,
    FRONTEND_DIST,
)

async def run_tests():
    # 1. Boundaries & Districts
    b = _load_ap_boundaries()
    districts = b["districts_list"]
    assert len(districts) == 26, f"Expected 26 districts, got {len(districts)}"
    print(f"[PASS] 26 districts loaded cleanly")
    dnames = [d["name"] for d in districts]
    assert "Yanam" not in dnames, "Error: Yanam was found in districts list!"
    print("[PASS] Yanam enclave properly excluded from AP districts")

    # 2. Locations endpoint mock request
    class MockRequest:
        def __init__(self, query_params=None, body_data=None):
            self.query_params = query_params or {}
            self._body_data = body_data or {}
        async def json(self):
            return self._body_data

    loc_resp = await api_locations(MockRequest())
    loc_data = json.loads(loc_resp.body.decode("utf-8"))
    ap_districts = loc_data["countries"][0]["states"][0]["districts"]
    assert len(ap_districts) == 26, f"Expected 26 districts in /api/locations, got {len(ap_districts)}"
    print(f"[PASS] /api/locations: {len(ap_districts)} districts verified")

    # 3. Coverage endpoint mock request
    cov_resp = await api_district_coverage(MockRequest())
    cov_data = json.loads(cov_resp.body.decode("utf-8"))
    assert cov_data["district_count"] == 26, f"Expected 26 coverage entries, got {cov_data['district_count']}"
    print("[PASS] /api/coverage: 26-district coverage API verified")

    # 4. Detect Kurnool without experimental toggle (0 candidates, INFERENCE_NOT_RUN)
    det_kurnool_resp = await api_detect_fields(MockRequest(body_data={"state": "Andhra Pradesh", "district": "Kurnool", "include_experimental_pilot": False}))
    det_kurnool_data = json.loads(det_kurnool_resp.body.decode("utf-8"))
    assert len(det_kurnool_data["geojson"]["features"]) == 0, f"Expected 0 regular candidates for Kurnool, got {len(det_kurnool_data['geojson']['features'])}"
    assert det_kurnool_data["coverage_status"] == "INFERENCE_NOT_RUN", f"Expected INFERENCE_NOT_RUN, got {det_kurnool_data['coverage_status']}"
    print("[PASS] /api/detect (Kurnool default): 0 fields, status =", det_kurnool_data["coverage_status"])

    # 5. Detect Kurnool WITH experimental toggle (125 synthetic fixtures)
    det_exp_resp = await api_detect_fields(MockRequest(body_data={"state": "Andhra Pradesh", "district": "Kurnool", "include_experimental_pilot": True}))
    det_exp_data = json.loads(det_exp_resp.body.decode("utf-8"))
    exp_features = det_exp_data["geojson"]["features"]
    assert len(exp_features) == 125, f"Expected 125 experimental features, got {len(exp_features)}"
    assert exp_features[0]["properties"]["provenance"] == "SYNTHETIC_TEST_FIXTURE"
    print("[PASS] /api/detect (Kurnool experimental toggle ON): 125 features, provenance =", exp_features[0]["properties"]["provenance"])

    # 6. Detect YSR (verified existing candidates preserved)
    det_ysr_resp = await api_detect_fields(MockRequest(body_data={"state": "Andhra Pradesh", "district": "YSR", "include_experimental_pilot": False}))
    det_ysr_data = json.loads(det_ysr_resp.body.decode("utf-8"))
    assert len(det_ysr_data["geojson"]["features"]) > 0, "Expected candidates for YSR"
    print(f"[PASS] /api/detect (YSR): {len(det_ysr_data['geojson']['features'])} existing candidates preserved")

    # 7. Frontend static distribution directory
    assert FRONTEND_DIST.exists(), f"Frontend dist directory missing: {FRONTEND_DIST}"
    index_file = FRONTEND_DIST / "index.html"
    assert index_file.exists(), "index.html missing in dist"
    print(f"[PASS] Frontend static dist verified at {FRONTEND_DIST}")

    print("\n>>> ALL 7 INTEGRATION TESTS PASSED CLEANLY <<<")

import json
asyncio.run(run_tests())
sys.exit(0)
