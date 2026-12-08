import hashlib
import json
import shutil
from pathlib import Path
import pandas as pd

ROOT = Path(".")
IN_225 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task225_human_review_evidence"
IN_227 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task227_controlled_human_review_pilot"
OUT_226 = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task226_review_dashboard_validation"
OUT_226.mkdir(parents=True, exist_ok=True)

comp_df = pd.read_csv(IN_225 / "EVIDENCE_COMPLETENESS_REPORT.csv")
comp_map = {
    str(r["candidate_id"]): {
        "status": str(r["evidence_status"]),
        "valid_pct": float(r["valid_pixel_pct"]),
        "panels": int(r["panels_available"]),
    }
    for _, r in comp_df.iterrows()
}
(ROOT / "web_app/public/data/task225_completeness_map.json").write_text(
    json.dumps(comp_map), encoding="utf-8"
)
print("WROTE task225_completeness_map.json entries=", len(comp_map))
