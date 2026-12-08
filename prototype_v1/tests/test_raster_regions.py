import sys
import tempfile
import unittest
import json
from pathlib import Path

import numpy as np
import pydeck as pdk
import rasterio
from rasterio.transform import from_origin

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from raster_regions import RegionDataError, build_candidate_regions, rf_class_summary
from build_candidates import _in_state


class RasterRegionTests(unittest.TestCase):
    def _write(self, path, array, transform, crs="EPSG:32643", nodata=255):
        with rasterio.open(path,"w",driver="GTiff",width=array.shape[1],height=array.shape[0],count=1,dtype=array.dtype,crs=crs,transform=transform,nodata=nodata) as dst:
            dst.write(array,1)

    def test_connected_candidate_regions_area_centroid_bbox_and_crs(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); cls=np.zeros((5,5),dtype="uint8"); cls[1:3,1:3]=1; cls[4,4]=1
            score=np.ones((5,5),dtype="float32"); tr=from_origin(500000,1700000,20,20)
            self._write(root/"class.tif",cls,tr); self._write(root/"score.tif",score,tr,nodata=-9999)
            result=build_candidate_regions(root/"class.tif",root/"score.tif",connectivity=8)
            self.assertEqual(result["metadata"]["selected_candidate_pixels"],5)
            self.assertEqual(len(result["features"]),2)
            first=result["features"][0]["properties"]
            self.assertEqual(first["pixel_count"],4); self.assertAlmostEqual(first["approx_area_ha"],0.16)
            self.assertEqual(first["source_crs"],"EPSG:32643")
            self.assertTrue(-180<=first["centroid_longitude"]<=180)
            self.assertTrue(-90<=first["centroid_latitude"]<=90)
            self.assertEqual(len(first["bbox_wgs84"]),4)

    def test_area_filter_and_connectivity_parameters_are_effective(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); cls=np.zeros((3,3),dtype="uint8"); cls[0,0]=1; cls[1,1]=1; cls[2,2]=1
            tr=from_origin(500000,1700000,20,20)
            self._write(root/"class.tif",cls,tr); self._write(root/"score.tif",np.ones((3,3),dtype="float32"),tr,nodata=-9999)
            conn8=build_candidate_regions(root/"class.tif",root/"score.tif",connectivity=8)
            conn4=build_candidate_regions(root/"class.tif",root/"score.tif",connectivity=4)
            filtered=build_candidate_regions(root/"class.tif",root/"score.tif",min_area_ha=0.16,connectivity=8)
            self.assertEqual(len(conn8["features"]),1)
            self.assertEqual(conn8["features"][0]["geometry"]["type"],"GeometryCollection")
            self.assertEqual(len(conn8["features"][0]["geometry"]["geometries"]),3)
            self.assertEqual(len(conn4["features"]),3)
            self.assertEqual(filtered["metadata"]["minimum_pixels"],4)
            self.assertEqual(len(filtered["features"]),0)

    def test_mismatched_grids_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); tr=from_origin(500000,1700000,20,20)
            self._write(root/"class.tif",np.ones((2,2),dtype="uint8"),tr)
            self._write(root/"score.tif",np.ones((2,2),dtype="float32"),from_origin(500020,1700000,20,20),nodata=-9999)
            with self.assertRaises(RegionDataError): build_candidate_regions(root/"class.tif",root/"score.tif")

    def test_existing_rf_has_no_candidate_pixels(self):
        from raster_regions import rf_class_summary
        exp=ROOT.parent.parent/"experimental_sentinel2_detection"/"pilot_outputs"/"model"/"central_asian_model_classification.tif"
        if not exp.exists(): self.skipTest("project RF pilot raster not present")
        summary=rf_class_summary(exp)
        self.assertEqual(summary["valid_pixels"],4096)
        self.assertEqual(summary["cotton_class_pixels"],0)
        self.assertFalse(summary["has_cotton_regions"])

    def test_real_pilot_candidate_regions_are_inside_ap_and_match_grid(self):
        base=ROOT.parent.parent/"experimental_sentinel2_detection"/"pilot_outputs"
        class_path=base/"candidate"/"spectral_candidate_class.tif"
        score_path=base/"candidate"/"spectral_temporal_score.tif"
        if not class_path.exists(): self.skipTest("existing pilot candidate raster not present")
        result=build_candidate_regions(class_path,score_path,min_area_ha=0.04,connectivity=8)
        self.assertEqual(result["metadata"]["selected_candidate_pixels"],819)
        self.assertEqual(result["metadata"]["component_count_after_filter"],26)
        self.assertTrue(all(_in_state(f["properties"]["centroid_longitude"],f["properties"]["centroid_latitude"]) for f in result["features"]))
        serialized=pdk.Deck(layers=[pdk.Layer("GeoJsonLayer",data=result,id="pilot_candidate_regions",filled=True,stroked=True,pickable=True)]).to_json()
        self.assertEqual(len(json.loads(serialized)["layers"]),1)
        with rasterio.open(class_path) as cls, rasterio.open(score_path) as score, rasterio.open(base/"indices"/"ndvi.tif") as ndvi:
            self.assertEqual((cls.crs,cls.transform,cls.shape),(score.crs,score.transform,score.shape))
            self.assertEqual((cls.crs,cls.transform,cls.shape),(ndvi.crs,ndvi.transform,ndvi.shape))


if __name__=="__main__": unittest.main()
