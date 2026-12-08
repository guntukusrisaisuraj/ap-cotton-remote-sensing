import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds

from download_and_validate_cdl import AOI_WGS84, validate_cdl_tif


class TestTask91BValidation(unittest.TestCase):
    def test_30m_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c30.tif"
            with rasterio.open(p, "w", driver="GTiff", height=10, width=10, count=1, dtype="uint8", crs="EPSG:5070", transform=from_origin(-545000, 1187000, 30, 30)) as dst:
                dst.write(np.full((1, 10, 10), 2, dtype=np.uint8))
            res = validate_cdl_tif(p)
            self.assertEqual(res["status"], "REJECTED_RESOLUTION")

    def test_10m_valid_and_class2_area(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c10.tif"
            b = transform_bounds("EPSG:4326", "EPSG:5070", *AOI_WGS84)
            w = int((b[2] - b[0]) / 10) + 10
            h = int((b[3] - b[1]) / 10) + 10
            arr = np.full((1, h, w), 1, dtype=np.uint8)
            arr[0, :10, :10] = 2  # 100 cotton pixels = 1.0 ha
            with rasterio.open(p, "w", driver="GTiff", height=h, width=w, count=1, dtype="uint8", crs="EPSG:5070", transform=from_origin(b[0] - 20, b[3] + 20, 10, 10)) as dst:
                dst.write(arr)
            res = validate_cdl_tif(p)
            self.assertEqual(res["status"], "VALID_10M_CDL")
            self.assertEqual(res["cotton_pixels_class_2"], 100)
            self.assertEqual(res["cotton_area_ha"], 1.0)


if __name__ == "__main__":
    unittest.main()
