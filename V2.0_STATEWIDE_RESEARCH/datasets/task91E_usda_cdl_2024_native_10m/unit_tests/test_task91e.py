import sys
import tempfile
import unittest
from pathlib import Path
import numpy as np
import rasterio
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_lubbock_raster import validate_10m


class TestTask91E(unittest.TestCase):
    def test_10m_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "t10.tif"
            with rasterio.open(p, "w", driver="GTiff", height=10, width=10, count=1, dtype="uint8", crs="EPSG:5070", transform=from_origin(0, 0, 10, 10)) as dst:
                dst.write(np.full((1, 10, 10), 2, dtype=np.uint8))
            res = validate_10m(p)
            self.assertEqual(res["status"], "DOWNLOAD_AND_EXTRACTION_VALIDATED")
            self.assertEqual(res["cotton_area_ha"], 1.0)


if __name__ == "__main__":
    unittest.main()
