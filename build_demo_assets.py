"""Audit existing pilot assets and create isolated demonstration summaries."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import rasterio
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "experimental_sentinel2_detection"
OUT = Path(__file__).resolve().parent / "outputs"
OUT.mkdir(parents=True, exist_ok=True)

def audit_raster(path: Path) -> dict:
    with rasterio.open(path) as src:
        data = src.read(1, masked=True)
        valid = int(np.count_nonzero(~data.mask))
        return {"path": str(path.relative_to(ROOT)), "rows": src.height, "cols": src.width, "crs": str(src.crs), "transform": list(src.transform)[:6], "nodata": src.nodata, "valid_pixels": valid, "total_pixels": int(src.width * src.height), "min": float(data.min()) if valid else None, "max": float(data.max()) if valid else None}

def main() -> None:
    pilot = EXP / "pilot_outputs"
    index_files = sorted((pilot / "indices").glob("*.tif"))
    model_files = sorted((pilot / "model").glob("*.tif"))
    temporal_files = sorted((pilot / "temporal").glob("*.tif"))
    scene_dirs = sorted((EXP / "imagery" / "pilot_windows").glob("*/"))
    same_footprint = json.loads((EXP / "same_footprint_v4_20261104" / "metadata" / "run_summary.json").read_text(encoding="utf-8"))
    bands = {}
    for scene in scene_dirs:
        bands[scene.name] = [audit_raster(p) for p in sorted(scene.glob("*.tif"))]
    summary = {"status": "complete_with_warnings", "source": "existing_pilot_outputs_only", "scene_count": len(scene_dirs), "same_footprint_footprint_count": len(same_footprint), "same_footprint_run": same_footprint, "scenes": list(bands), "band_audit": bands, "indices": [audit_raster(p) for p in index_files], "model_outputs": [audit_raster(p) for p in model_files], "temporal_outputs": [audit_raster(p) for p in temporal_files], "mask_rule": "SCL classes 4, 5, 6 retained; cloud/shadow/no-data excluded", "warnings": ["Pilot windows are small and representative, not statewide coverage.", "The Random Forest was trained on Central Asian labels and is not AP validated.", "The October pilot scene is fully masked and contributes no valid observations."]}
    (OUT / "pilot_processing_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    boxes = []
    for scene, audits in bands.items():
        if not audits: continue
        with rasterio.open(EXP / "imagery" / "pilot_windows" / scene / "B2.tif") as src: left, bottom, right, top = src.bounds
        boxes.append((scene, left, bottom, right, top))
    image = Image.new("RGB", (1100, 650), "white"); draw = ImageDraw.Draw(image)
    if boxes:
        minx=min(b[1] for b in boxes); maxx=max(b[3] for b in boxes); miny=min(b[2] for b in boxes); maxy=max(b[4] for b in boxes)
        def xy(x,y): return (80 + int((x-minx)/(maxx-minx or 1)*950), 570 - int((y-miny)/(maxy-miny or 1)*500))
        draw.text((80, 20), "Existing Sentinel-2 pilot window coverage", fill="black")
        for i,(scene,left,bottom,right,top) in enumerate(boxes):
            p1=xy(left,top); p2=xy(right,bottom); color=(35+60*i,90,180)
            draw.rectangle((*p1,*p2), outline=color, width=4); draw.text((p1[0]+4,p1[1]+4), scene.split("_")[1], fill=color)
        draw.line((80,570,1030,570), fill="black", width=2); draw.line((80,70,80,570), fill="black", width=2)
    image.save(OUT / "pilot_coverage.png")
    print(json.dumps({"summary": str(OUT / "pilot_processing_summary.json"), "coverage": str(OUT / "pilot_coverage.png"), "scenes": len(scene_dirs)}))

if __name__ == "__main__": main()
