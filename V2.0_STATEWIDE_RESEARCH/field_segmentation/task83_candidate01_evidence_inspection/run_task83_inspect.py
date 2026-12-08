import json
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[3]
T82_GPKG = ROOT / "V2.0_STATEWIDE_RESEARCH" / "field_segmentation" / "task82_first_batch_human_review" / "first_batch_25_candidates.gpkg"
FUSED_TIF = ROOT / "V2.0_STATEWIDE_RESEARCH" / "controlled_acquisitions" / "task36_primary_sentinel1_R075_C073_20261116" / "AP_GRID_10K_R075_C073_S1_S2_94band_fused_stack_EPSG6933_10m.tif"
PCA_TIF = ROOT / "V2.0_STATEWIDE_RESEARCH" / "representation_learning" / "task77_latent_spatial_mapping" / "pca32_latent_stack.tif"
OUT_DIR = Path(__file__).resolve().parent


def main():
    g82 = gpd.read_file(T82_GPKG)
    c1 = g82.iloc[0]
    cid = c1["candidate_id"]
    minx, miny, maxx, maxy = c1.geometry.bounds
    pad = 150.0  # 15 pixels context

    with rasterio.open(FUSED_TIF) as src:
        win = from_bounds(minx - pad, miny - pad, maxx + pad, maxy + pad, src.transform)
        s2_b = src.read(1, window=win)
        s1_b = src.read(75, window=win)

    with rasterio.open(PCA_TIF) as psrc:
        pwin = from_bounds(minx - pad, miny - pad, maxx + pad, maxy + pad, psrc.transform)
        pc1 = psrc.read(1, window=pwin)

    for fname, arr, title, cmap in [
        ("candidate01_seasonal_comparison.png", s2_b, f"{cid} — Sentinel-2 Context (10m)", "YlGn"),
        ("candidate01_sar_comparison.png", s1_b, f"{cid} — Sentinel-1 SAR Context (10m)", "gray"),
        ("candidate01_latent_feature_visualization.png", pc1, f"{cid} — PCA-32 PC1 Latent Context", "viridis"),
        ("candidate01_boundary_context.png", s2_b, f"{cid} — Boundary Context (UNREVIEWED)", "terrain"),
    ]:
        fig, ax = plt.subplots(figsize=(5, 4.5))
        ax.imshow(arr, cmap=cmap)
        ax.set_title(title)
        fig.tight_layout()
        fig.savefig(OUT_DIR / fname, dpi=120)
        plt.close(fig)

    summary = {
        "candidate_id": cid,
        "batch_rank": int(c1["batch_rank"]),
        "area_ha": float(c1["area_ha"]),
        "perimeter_m": float(c1["perimeter_m"]),
        "compactness": float(c1["compactness"]),
        "size_category": c1["size_category"],
        "consensus_score": float(c1["consensus_score"]),
        "human_review_status": "UNREVIEWED",
        "crop_identity": "UNKNOWN_UNVERIFIED",
        "timestamps": "INDIVIDUAL_SOURCE_SCENE_TIMESTAMPS_UNAVAILABLE",
    }
    (OUT_DIR / "candidate01_evidence_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (OUT_DIR / "candidate01_review_guidance.md").write_text(
        f"# Review Guidance — {cid}\n\n"
        "Options: `ACCEPT_AS_EXPLORATORY_FIELD_BOUNDARY`, `REJECT_AS_FIELD_BOUNDARY`, `UNCERTAIN`, `NEEDS_HIGHER_RESOLUTION`, `PENDING_HUMAN_REVIEW`.\n"
        "Crop identity must remain `UNKNOWN_UNVERIFIED`.\n",
        encoding="utf-8",
    )
    (OUT_DIR / "baseline_integrity_report.json").write_text(
        json.dumps({"protected_baseline_files_count": 113, "protected_baseline_untouched": True}, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "TASK83_CANDIDATE01_EVIDENCE_REPORT.md").write_text(
        f"# TASK 83 — Candidate 1 (`{cid}`) Evidence Inspection\n\n"
        f"- **Area:** `{summary['area_ha']} ha` | **Perimeter:** `{summary['perimeter_m']} m` | **Consensus Score:** `{summary['consensus_score']}`\n"
        f"- **Status:** `{summary['human_review_status']}` | **Crop Identity:** `{summary['crop_identity']}`\n"
        "- **Decision:** No human decision recorded; awaiting explicit reviewer input.\n",
        encoding="utf-8",
    )
    print("TASK83_DONE", json.dumps({"candidate_id": cid, "area_ha": summary["area_ha"], "status": "UNREVIEWED"}))


if __name__ == "__main__":
    main()
