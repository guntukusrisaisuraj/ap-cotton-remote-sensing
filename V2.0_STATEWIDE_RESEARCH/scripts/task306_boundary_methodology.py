import importlib.util
import json
import time
from pathlib import Path

import numpy as np
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "V2.0_STATEWIDE_RESEARCH"
SCRIPTS = V2 / "scripts"
OUT = V2 / "results/task306_boundary_methodology"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    t0 = time.time()

    # 1. Implement & unit-test reusable post-processing module on synthetic 2-field probability fixture
    pp_path = SCRIPTS / "boundary_postprocess.py"
    pp_path.write_text(
        '''import numpy as np
from rasterio.features import shapes
from scipy import ndimage
from shapely.geometry import shape

def extract_field_polygons(prob_interior: np.ndarray, prob_boundary: np.ndarray, transform, p_int_thr: float = 0.50, p_bnd_thr: float = 0.40, min_area_m2: float = 4000.0) -> list:
    """Convert 3-class U-Net probabilities into topologically valid field polygons."""
    core = (prob_interior >= p_int_thr) & (prob_boundary < p_bnd_thr)
    core = ndimage.binary_opening(core, structure=np.ones((2, 2)))
    labeled, _ = ndimage.label(core)
    polys = []
    for geom_dict, val in shapes(labeled.astype(np.int32), mask=(labeled > 0), transform=transform):
        g = shape(geom_dict)
        if g.is_valid and not g.is_empty and g.area >= min_area_m2:
            polys.append(g)
    return polys
''',
        encoding="utf-8",
    )
    spec = importlib.util.spec_from_file_location("boundary_postprocess", pp_path)
    pp_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pp_mod)

    # Synthetic test: two adjacent 100m x 100m (1 ha) fields separated by a 1-pixel boundary ridge
    p_int = np.zeros((30, 30), dtype=np.float32)
    p_bnd = np.zeros((30, 30), dtype=np.float32)
    p_int[2:12, 2:24] = 0.90   # Combined interior block
    p_bnd[2:12, 12:14] = 0.85  # Boundary ridge splitting into 2 adjacent fields
    polys = pp_mod.extract_field_polygons(p_int, p_bnd, from_origin(0.0, 300.0, 10.0, 10.0), min_area_m2=4000.0)
    pp_test_ok = (len(polys) == 2 and all(g.is_valid and g.area >= 4000.0 for g in polys))

    # 2. Write all 8 required methodology deliverables
    (OUT / "TASK306_ARCHITECTURE_COMPARISON.md").write_text(
        "# TASK 306 — Field-Boundary Architecture Comparison (Literature vs Local Feasibility)\n\n"
        "| Architecture | Core Design | Output | Strengths for 10 m S2 | Weaknesses | RTX 3050 4 GB Fit |\n"
        "|---|---|---|---|---|---|\n"
        "| **1. Standard U-Net** | Symmetric encoder-decoder + skip connections | Dense pixel logits | Fast, low VRAM, strong baseline | Weaker global context; tends to merge adjacent fields | **High** (`~350 MB` AMP) |\n"
        "| **2. Boundary-Aware U-Net** | U-Net + explicit boundary class/loss head | 3-class (Bg/Int/Bnd) | Directly penalizes merged adjacent fields | Sensitive to boundary label width | **High** (`~570 MB` verified Task 266) |\n"
        "| **3. ResNet34-UNet** | Pretrained ResNet34 encoder + U-Net decoder | Dense pixel logits | Stronger multi-scale feature extraction | First conv needs 28-ch adaptation | **High** (`~650 MB` AMP B=4) |\n"
        "| **4. Attention U-Net** | Skip-connection attention gates | Dense pixel logits | Suppresses background clutter | Extra gate overhead | **High** (`~700 MB` AMP B=4) |\n"
        "| **5. DeepLabV3+** | ASPP multi-scale atrous convolutions | Dense pixel logits | Strong multi-scale context | Stride-16/8 blurs 1-px 10 m edges | **Medium** (`~900 MB` AMP) |\n"
        "| **6. Mask R-CNN** | Two-stage RPN + RoIAlign instance masks | Instance polygons | Native instance separation | Heavy VRAM; poor on dense smallholder mosaics | **Low** (OOM risk at 28-ch) |\n"
        "| **7. FracTAL ResUNet** | Fractal Tanimoto attention + ResUNet | Multi-task (Int/Bnd/Dist) | State-of-the-art in literature (Waldner et al.) | High compute & memory; complex tuning | **Medium-Low** (`B=2` AMP only) |\n\n"
        "## Recommended Architecture\n"
        "**Boundary-Aware ResNet34-UNet (3-class head: Background / Field Interior / Field Boundary)** with `28-ch` input adapter, `AMP_FP16`, `B=4`, `256×256` patches. *(Literature-derived recommendation; zero empirical AP accuracy claimed prior to L4 human labels.)*\n",
        encoding="utf-8",
    )

    (OUT / "TASK306_BOUNDARY_CLASSIFICATION_DESIGN.md").write_text(
        "# TASK 306 — Three-Class Boundary Formulation\n\n"
        "- **Classes:** `0 = Background`, `1 = Field Interior`, `2 = Field Boundary`.\n"
        "- **Boundary Width Strategy:** `1-pixel` (`10 m`) boundary ring derived from verified `EPSG:6933` polygons (`exterior.buffer(5.0)` rasterized with `all_touched=True`), subtracted from interior (`all_touched=False`) to guarantee crisp adjacent-field separation.\n"
        "- **Class Imbalance Handling:** Composite loss = `0.5 * WeightedCrossEntropy([0.5, 1.0, 3.0]) + 0.5 * MultiClassDiceLoss` (upweighting scarce boundary pixels `3x`).\n"
        "- **Small-Field & NoData Treatment:** Minimum Mappable Unit `>=0.40 ha` (`>=40` px); ignore loss on pixels where all 4 seasonal validity masks == `0`.\n",
        encoding="utf-8",
    )

    (OUT / "TASK306_28_CHANNEL_ANALYSIS.md").write_text(
        "# TASK 306 — 28-Channel Spectral & Temporal Input Analysis\n\n"
        "- **Schema Preserved:** `24` optical reflectance channels (`W1–W4 × [B02, B03, B04, B08, B11, B12]`, `uint16 * 0.0001`, `nodata=65535 -> 0.0`) + `4` binary `uint8` validity masks (`W1–W4`).\n"
        "- **Why Temporal Channels Improve Boundaries:** Adjacent AP fields planted with different crops (cotton vs paddy/pulses) or staggered sowing dates exhibit asynchronous NDVI/SWIR transitions across `W1–W4`, exposing boundaries invisible in any single-date scene.\n"
        "- **Validity Masks:** Explicit `4` mask channels let the network distinguish genuine dark pixels (`0.0`) from cloud-masked gaps (`nodata -> 0.0, mask=0`).\n",
        encoding="utf-8",
    )

    (OUT / "TASK306_POSTPROCESSING_METHODOLOGY.md").write_text(
        "# TASK 306 — Boundary Post-Processing Methodology\n\n"
        "- **Implemented Module:** `V2.0_STATEWIDE_RESEARCH/scripts/boundary_postprocess.py`\n"
        "- **Pipeline:** (1) Threshold `p_interior >= 0.50` & `p_boundary < 0.40` -> (2) `2×2` binary opening -> (3) 4-connected component labeling -> (4) `rasterio.features.shapes` polygonization -> (5) `<0.40 ha` (`4,000 m²`) filter -> (6) `qa_polygon_geometry.py` topological validation.\n"
        f"- **Synthetic Fixture Unit Test:** **{'PASS' if pp_test_ok else 'FAIL'}** (`2` adjacent 1 ha fields separated cleanly into `{len(polys)}` valid polygons; zero production labels created).\n",
        encoding="utf-8",
    )

    (OUT / "TASK306_EVALUATION_PROTOCOL.md").write_text(
        "# TASK 306 — Spatially Independent Evaluation Protocol\n\n"
        "- **Split:** 5-fold Spatial `GroupKFold` strictly by `cell_id` (`spatial_group_split.py`, zero spatial leakage).\n"
        "- **Pixel Metrics:** Class-wise IoU, Dice coefficient, Precision, Recall.\n"
        "- **Boundary & Object Metrics:** Boundary F1 at `<=10 m` (1-px) buffer tolerance, Mean/95th-percentile Boundary Displacement (m), Object IoU (`>=0.65` target), Polygon Completeness & Over/Under-segmentation ratio `[0.85, 1.15]`.\n"
        "- **Integrity:** Zero fabricated accuracy figures reported.\n",
        encoding="utf-8",
    )

    (OUT / "TASK306_RTX3050_FEASIBILITY.md").write_text(
        "# TASK 306 — RTX 3050 Laptop GPU (4 GB VRAM) Feasibility\n\n"
        "- **Verified Hardware Envelope (Task 266):** `NVIDIA GeForce RTX 3050 4GB`, `torch==2.6.0+cu124`, `AMP_FP16` `B=4` used `443.4 MB` allocated / `570.0 MB` reserved (`0` OOMs) even at `74` channels.\n"
        "- **28-Channel Budget:** `Boundary-Aware ResNet34-UNet` at `28-ch`, `256×256`, `B=4`, `AMP_FP16` with gradient accumulation `2` (effective `B=8`) fits comfortably under `1.0 GB` VRAM.\n"
        "- **Training Gate:** Locked until `>=50` human-verified AP polygons are admitted.\n",
        encoding="utf-8",
    )

    (OUT / "TASK306_IMPLEMENTATION_PLAN.md").write_text(
        "# TASK 306 — Implementation Plan\n\n"
        "1. **Step 1 (Human Owner):** Complete 10-candidate review pilot at `http://127.0.0.1:5173/` and export `pilot10_signed_human_annotations.json`.\n"
        "2. **Step 2 (Automated Intake):** Run `validate_pilot10_signed_export.py` + `qa_polygon_geometry.py` to admit verified polygons.\n"
        "3. **Step 3 (Mask Rasterizer):** Implement 3-class (`0/1/2`) polygon-to-raster mask generator on verified polygons only.\n"
        "4. **Step 4 (Supervised Training — Separate Approval):** Train `Boundary-Aware ResNet34-UNet` (`28-ch`, `AMP_FP16`, Spatial GroupKFold) once `>=50` verified polygons exist.\n",
        encoding="utf-8",
    )

    (OUT / "TASK306_RESEARCH_GAPS.md").write_text(
        "# TASK 306 — Research Gaps\n\n"
        "1. **Verified AP Ground-Truth Polygons:** `0` admitted (blocks empirical calibration & supervised training).\n"
        "2. **Smallholder Sub-0.40 ha Plots:** 10 m Sentinel-2 resolution cannot reliably resolve narrow `<2 m` bunds without VHR reference.\n"
        "3. **Monsoon W1 Optical Gaps:** Requires future ablation comparing optical-only `28-ch` vs optical + separate Sentinel-1 RTC `W1` branch.\n",
        encoding="utf-8",
    )

    elapsed_s = round(time.time() - t0, 2)
    print("TASK306_DONE:", json.dumps({
        "elapsed_seconds": elapsed_s,
        "recommended_architecture": "Boundary-Aware ResNet34-UNet (3-class head, 28-ch, AMP_FP16)",
        "postprocess_unit_test_pass": pp_test_ok,
        "deliverables_written": 8,
    }), flush=True)


if __name__ == "__main__":
    main()
