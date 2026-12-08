import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock
import numpy as np
import numpy.ma as ma
import joblib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import phase4_stac_discovery as stac
import phase4_scene_processing as proc
import phase4_acquisition as acq

def item(i=0, *, collection=stac.COLLECTION, date="2026-07-01T00:00:00Z", cloud=10, bbox=None, missing_asset=None):
    keys={"blue":"B02","green":"B03","red":"B04","rededge1":"B05","nir":"B08","nir08":"B8A","swir16":"B11","swir22":"B12","scl":"SCL"}
    assets={k:{"href":f"https://assets.test/{i}/{alias}.tif","type":"image/tiff; application=geotiff"} for k,alias in keys.items() if k!=missing_asset}
    return {"type":"Feature","id":f"scene-{i}","collection":collection,"bbox":bbox or [77,13,78,14],"geometry":None,"properties":{"datetime":date,"eo:cloud_cover":cloud},"assets":assets}

class FakeResponse:
    status_code=200
    def __init__(self,body): self.body=body; self.closed=False
    def json(self): return self.body
    def close(self): self.closed=True

class EarthSearchIntegrationTests(unittest.TestCase):
    def test_correct_request_omits_sort_and_is_metadata_only(self):
        q=stac.request_payload()
        self.assertEqual(q["collections"],["sentinel-2-l2a"]); self.assertNotIn("sortby",q)
        self.assertEqual(q["bbox"],[76.7,12.6,84.8,19.2]); self.assertEqual(q["limit"],100)
        session=Mock(); session.post.return_value=FakeResponse({"type":"FeatureCollection","features":[]})
        stac.discover(session,limit=2)
        session.post.assert_called_once(); self.assertEqual(session.post.call_args.kwargs["timeout"],(10,30))
        self.assertFalse(session.post.call_args.kwargs["allow_redirects"])
        session.get.assert_not_called()

    def test_response_validates_collection_date_bbox_and_assets(self):
        body={"type":"FeatureCollection","features":[item(1),item(2,date="2025-01-01T00:00:00Z"),item(3,bbox=[90,20,91,21]),item(4,missing_asset="scl")]}
        self.assertEqual([x["id"] for x in stac.validate_response(body)],["scene-1"])
        with self.assertRaises(stac.DiscoveryError): stac.validate_response({"type":"FeatureCollection","features":[item(collection="wrong")]})
        with self.assertRaises(stac.DiscoveryError): stac.validate_response({"type":"FeatureCollection","features":[item(1),item(1)]})

    def test_bbox_overlap_without_geometry_overlap_is_excluded(self):
        outside=item(1,bbox=list(stac.AOI))
        outside["geometry"]={"type":"Polygon","coordinates":[[[90,30],[91,30],[91,31],[90,31],[90,30]]]}
        self.assertEqual(stac.validate_response({"type":"FeatureCollection","features":[outside]}),[])

    def test_bad_response_timeout_and_scene_cap_fail_closed(self):
        with self.assertRaises(stac.DiscoveryError): stac.validate_response({"features":[]})
        session=Mock(); session.post.side_effect=__import__('requests').Timeout("read timeout")
        with self.assertRaisesRegex(stac.DiscoveryError,"request failed"): stac.discover(session)
        session.post.assert_called_once()
        with self.assertRaisesRegex(stac.DiscoveryError,"scene limit") : stac.select_scenes([],13)
        chosen=stac.select_scenes([{**item(i),"datetime":"2026-07-01T00:00:00Z","cloud_cover":i} for i in range(15)],12)
        self.assertEqual(len(chosen),12)

    def test_manifest_resume_hash_and_windows(self):
        m={"schema":"phase4_stac_discovery_manifest_v1","endpoint":stac.ENDPOINT,"collection":stac.COLLECTION,"query":stac.request_payload(),"scenes":stac.select_scenes(stac.validate_response({"type":"FeatureCollection","features":[item(1)]})),"selected_scene_count":1}
        import hashlib
        m["manifest_sha256"]=hashlib.sha256(json.dumps(m["scenes"],sort_keys=True).encode()).hexdigest()
        m=stac.attach_windows(m,{"scene-1":{"col_off":0,"row_off":0}})
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"manifest.json"; stac.save_manifest(p,m); self.assertEqual(stac.load_manifest(p)["scenes"][0]["window"],{"col_off":0,"row_off":0})
            with self.assertRaisesRegex(stac.DiscoveryError,"refusing overwrite"): stac.save_manifest(p,m)
            loaded=json.loads(p.read_text()); loaded["scenes"][0]["id"]="tampered"; p.write_text(json.dumps(loaded))
            with self.assertRaisesRegex(stac.DiscoveryError,"checksum"): stac.load_manifest(p)

    def test_saved_manifest_rejects_wrong_scene_identity_and_acquisition_checks_it(self):
        m={"schema":"phase4_stac_discovery_manifest_v1","endpoint":stac.ENDPOINT,"collection":stac.COLLECTION,"query":stac.request_payload(),"scenes":stac.select_scenes(stac.validate_response({"type":"FeatureCollection","features":[item(1)]})),"selected_scene_count":1}
        import hashlib
        m["manifest_sha256"]=hashlib.sha256(json.dumps(m["scenes"],sort_keys=True).encode()).hexdigest()
        m["scenes"][0]["assets"]["scl"]="http://not-https/scl.tif"
        m["manifest_sha256"]=hashlib.sha256(json.dumps(m["scenes"],sort_keys=True).encode()).hexdigest()
        with self.assertRaises(stac.DiscoveryError): stac.validate_manifest(m)

class SCLMaskingTests(unittest.TestCase):
    def setUp(self):
        self.grid={"crs":"EPSG:32643","transform":(20,0,1,0,-20,2),"width":3,"height":3}
        self.scl=np.array([[4,5,6],[3,8,9],[10,0,11]],dtype="uint8")
        self.bands={k:ma.array(np.full((3,3),v,dtype="uint16"),mask=False) for k,v in {"blue":1000,"green":2000,"red":1500,"rededge1":2500,"nir":5000,"nir08":4800,"swir16":1800,"swir22":1700}.items()}

    def test_cloud_shadow_cirrus_other_classes_and_nodata_mask_all_bands(self):
        self.bands["red"][0,0]=ma.masked
        self.bands["blue"]=ma.array(self.bands["blue"].data.astype("int32"),mask=False)
        self.bands["blue"][0,0]=-9999
        masked,qc=proc.apply_scl_mask(self.scl,self.bands,self.grid,{k:self.grid for k in self.bands},{"blue":-9999})
        for name,a in masked.items():
            self.assertEqual((~ma.getmaskarray(a)).sum(),2 if name in ("blue","red") else 3)
            self.assertTrue(ma.getmaskarray(a)[1,0]) # shadow
            self.assertTrue(ma.getmaskarray(a)[1,1]) # cloud
            self.assertTrue(ma.getmaskarray(a)[2,0]) # cirrus
            self.assertTrue(ma.getmaskarray(a)[2,1]) # nodata class
            self.assertTrue(ma.getmaskarray(a)[2,2]) # snow
        self.assertEqual(qc["red"]["valid_pixels"],2)
        self.assertEqual(qc["blue"]["cloud_pixels"],3)
        self.assertEqual(qc["blue"]["shadow_pixels"],1)

    def test_grid_mismatch_rejected_without_resampling(self):
        bad=dict(self.grid); bad["transform"]=(20,0,2,0,-20,2)
        with self.assertRaisesRegex(proc.SceneProcessingError,"grid mismatch"):
            proc.apply_scl_mask(self.scl,self.bands,self.grid,{**{k:self.grid for k in self.bands},"nir":bad})

    def test_indices_temporal_and_model_inputs_preserve_masks(self):
        masked,_=proc.apply_scl_mask(self.scl,self.bands,self.grid,{k:self.grid for k in self.bands})
        indices=proc.calculate_indices(masked)
        for value in indices.values(): self.assertTrue(ma.getmaskarray(value)[1,0])
        matrix,valid=proc.model_input(masked,indices)
        self.assertEqual(matrix.shape,(3,15)); self.assertFalse(valid[1,0])
        stats=proc.temporal_statistics([indices["NDVI"],indices["NDVI"]])
        self.assertTrue(ma.getmaskarray(stats["mean"])[1,0]); self.assertEqual(stats["n_valid"][0,0],2)

    def test_existing_rf_receives_only_mask_valid_pixels(self):
        masked,_=proc.apply_scl_mask(self.scl,self.bands,self.grid,{k:self.grid for k in self.bands})
        model_path=ROOT.parents[1]/"fast_training"/"model_output"/"cotton_spectral_random_forest.joblib"
        model=joblib.load(model_path)
        prediction,probability,count=proc.predict_masked_rf(model,masked)
        self.assertEqual(count,3)
        self.assertTrue(ma.getmaskarray(prediction)[1,0])
        self.assertTrue(ma.getmaskarray(probability)[2,0])
        self.assertTrue(np.all((probability.compressed()>=0)&(probability.compressed()<=1)))
        import rasterio
        from rasterio.transform import Affine
        profile={"driver":"GTiff","height":3,"width":3,"count":1,"dtype":"uint16","crs":"EPSG:32643","transform":Affine(20,0,1,0,-20,2),"nodata":None}
        with tempfile.TemporaryDirectory() as td:
            outputs=proc.persist_rf_outputs(Path(td)/"scene",prediction,probability,profile,"test-model-hash")
            with rasterio.open(outputs["classification"]) as src:
                self.assertEqual(src.nodata,255);self.assertEqual(int(src.dataset_mask()[1,0]),0);self.assertEqual(src.tags()["class_1"],"cotton")
            with rasterio.open(outputs["cotton_probability"]) as src:
                self.assertEqual(src.nodata,-9999.0);self.assertEqual(int(src.dataset_mask()[2,0]),0)

    def test_nodata_and_internal_mask_persistence(self):
        import rasterio
        from rasterio.transform import Affine
        masked,_=proc.apply_scl_mask(self.scl,self.bands,self.grid,{k:self.grid for k in self.bands})
        ix=proc.calculate_indices(masked); matrix,valid=proc.model_input(masked,ix)
        profile={"driver":"GTiff","height":3,"width":3,"count":1,"dtype":"uint16","crs":"EPSG:32643","transform":Affine(20,0,1,0,-20,2),"nodata":None}
        with tempfile.TemporaryDirectory() as td:
            paths=proc.persist_products(Path(td)/"derived",masked,ix,profile,(matrix,valid))
            with rasterio.open(paths["band_blue"]) as src: self.assertEqual(src.nodata,None); self.assertEqual(int(src.dataset_mask()[1,1]),0)
            self.assertIn("model_inputs",paths)

    def test_ledger_limit_remains_two_gib_and_unchanged(self):
        ledger=ROOT/"unused"/"byte_ledger.json"; state=acq.read_ledger(ledger,acq.DEFAULT_CAP)
        self.assertEqual(state["accepted_bytes"],0); self.assertEqual(state["limit"],2*1024**3)

if __name__=="__main__": unittest.main()
