import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import rasterio
from rasterio.transform import from_origin

from acquire_cdl_cropscape_bounded import parse_return_url, transform_aoi_to_5070, validate_raster_10m


class TestCropScapeBounded(unittest.TestCase):
    def test_transform_5070(self):
        b = transform_aoi_to_5070([-101.90, 33.50, -101.79, 33.59])
        self.assertEqual(len(b), 4)
        self.assertLess(b[0], b[2])

    def test_valid_xml(self):
        url = parse_return_url("<ns:GetCDLFileResponse xmlns:ns='x'><returnURL>https://example.com/a.tif</returnURL></ns:GetCDLFileResponse>")
        self.assertEqual(url, "https://example.com/a.tif")

    def test_invalid_xml(self):
        with self.assertRaises(Exception):
            parse_return_url("<bad_xml")

    def test_missing_return_url(self):
        with self.assertRaises(ValueError):
            parse_return_url("<root><other>1</other></root>")

    def test_wrong_resolution_30m_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cdl30.tif"
            with rasterio.open(p, "w", driver="GTiff", height=10, width=10, count=1, dtype="uint8", crs="EPSG:5070", transform=from_origin(0, 0, 30, 30)) as dst:
                dst.write(np.ones((1, 10, 10), dtype=np.uint8))
            with self.assertRaises(ValueError):
                validate_raster_10m(p)

    def test_valid_10m_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cdl10.tif"
            arr = np.full((1, 10, 10), 2, dtype=np.uint8)
            with rasterio.open(p, "w", driver="GTiff", height=10, width=10, count=1, dtype="uint8", crs="EPSG:5070", transform=from_origin(0, 0, 10, 10)) as dst:
                dst.write(arr)
            res = validate_raster_10m(p)
            self.assertEqual(res["cotton_pixels_class_2"], 100)


if __name__ == "__main__":
    unittest.main()
