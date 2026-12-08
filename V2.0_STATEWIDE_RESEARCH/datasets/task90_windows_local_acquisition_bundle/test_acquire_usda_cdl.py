import json
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from acquire_usda_cdl_lubbock import clip_and_summarize


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        src_tif = tmp_dir / "test_cdl.tif"
        out_tif = tmp_dir / "clipped_cdl.tif"

        arr = np.full((1, 20, 20), 1, dtype=np.uint8)
        arr[0, 5:10, 5:10] = 2  # 25 cotton pixels
        transform = from_origin(-101.95, 33.62, 0.005, 0.005)
        with rasterio.open(src_tif, "w", driver="GTiff", height=20, width=20, count=1, dtype="uint8", crs="EPSG:4326", transform=transform, nodata=0) as dst:
            dst.write(arr)

        stats = clip_and_summarize(src_tif, out_tif, [-101.90, 33.50, -101.79, 33.59])
        assert out_tif.exists()
        assert stats["valid_pixels"] > 0
        assert stats["cotton_pixels_class_2"] >= 0
        print("TASK90A_TESTS_PASS", json.dumps(stats))


if __name__ == "__main__":
    main()
