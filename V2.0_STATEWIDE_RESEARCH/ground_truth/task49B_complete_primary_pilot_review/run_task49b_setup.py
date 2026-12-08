import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
T49A_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH" / "ground_truth" / "task49A_primary_pilot_human_review"
OUT_DIR = Path(__file__).resolve().parent
BACKUP_DIR = OUT_DIR / "backup_task49A"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    # 1. Backup Task 49A
    if BACKUP_DIR.exists():
        shutil.rmtree(BACKUP_DIR)
    shutil.copytree(T49A_DIR, BACKUP_DIR)

    # 2. Copy GeoPackage and Evidence Log
    shutil.copy2(T49A_DIR / "primary_pilot_review_decisions.gpkg", OUT_DIR / "primary_pilot_review_decisions.gpkg")
    shutil.copy2(T49A_DIR / "reviewer_evidence_log.csv", OUT_DIR / "reviewer_evidence_log.csv")

    # 3. Load status CSV and set POLY_06 to PENDING_HUMAN_CONFIRMATION
    df = pd.read_csv(T49A_DIR / "primary_pilot_review_status.csv")
    df["evidence_status"] = "UNVERIFIED"
    df["training_eligibility"] = "EXCLUDED"
    df.loc[df["pilot_poly_id"] == "POLY_01", "evidence_status"] = "PENDING_EVIDENCE"
    df.loc[df["pilot_poly_id"] == "POLY_06", "boundary_status"] = "PENDING_HUMAN_CONFIRMATION"
    df.loc[df["pilot_poly_id"] == "POLY_06", "crop_identity"] = "COTTON (PENDING_HUMAN_CONFIRMATION)"
    df.loc[df["pilot_poly_id"] == "POLY_06", "confidence_level"] = "LOW"
    df.loc[df["pilot_poly_id"] == "POLY_06", "evidence_notes"] = "Previously proposed NEEDS_HIGH_RESOLUTION / COTTON (LOW); awaiting explicit human confirmation."

    df.to_csv(OUT_DIR / "primary_pilot_review_status.csv", index=False)

    # 4. Summary JSON
    counts = df["boundary_status"].value_counts().to_dict()
    summary = {
        "grid_cell": "AP_GRID_10K_R075_C073",
        "total_polygons": int(len(df)),
        "ACCEPT_FIELD_BOUNDARY": int(counts.get("ACCEPT_FIELD_BOUNDARY", 0)),
        "REJECT_FIELD_BOUNDARY": int(counts.get("REJECT_FIELD_BOUNDARY", 0)),
        "UNCERTAIN": int(counts.get("UNCERTAIN", 0)),
        "NEEDS_HIGH_RESOLUTION": int(counts.get("NEEDS_HIGH_RESOLUTION", 0)),
        "PENDING_HUMAN_CONFIRMATION": int(counts.get("PENDING_HUMAN_CONFIRMATION", 0)),
        "UNREVIEWED": int(counts.get("UNREVIEWED", 0)),
        "verified_cotton_training_labels": 0,
    }
    (OUT_DIR / "polygon_review_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # 5. Separate inventories
    df[df["boundary_status"] == "ACCEPT_FIELD_BOUNDARY"].to_csv(OUT_DIR / "accepted_boundaries_inventory.csv", index=False)
    df[df["boundary_status"] == "REJECT_FIELD_BOUNDARY"].to_csv(OUT_DIR / "rejected_boundaries_inventory.csv", index=False)
    df[df["boundary_status"] == "NEEDS_HIGH_RESOLUTION"].to_csv(OUT_DIR / "needs_high_res_inventory.csv", index=False)
    df[df["boundary_status"] == "UNCERTAIN"].to_csv(OUT_DIR / "uncertain_inventory.csv", index=False)
    df[df["boundary_status"].isin(["UNREVIEWED", "PENDING_HUMAN_CONFIRMATION"])].to_csv(OUT_DIR / "unreviewed_inventory.csv", index=False)
    df[["pilot_poly_id", "crop_identity", "evidence_status", "training_eligibility"]].to_csv(
        OUT_DIR / "crop_label_verification_inventory.csv", index=False
    )
    df[["pilot_poly_id", "area_ha", "boundary_status", "crop_identity", "evidence_status", "evidence_notes"]].to_csv(
        OUT_DIR / "polygon_evidence_index.csv", index=False
    )

    # 6. Interactive 15-Polygon HTML Review Interface
    records_json = df.fillna("").to_dict(orient="records")
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Task 49B — Primary Pilot Sequential Human Review (15 Polygons)</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; background: #0f172a; color: #e2e8f0; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 1.5rem; margin-bottom: 1rem; }}
  label {{ display: block; margin-top: 0.75rem; font-weight: 600; }}
  select, textarea, input {{ width: 100%; padding: 0.5rem; margin-top: 0.25rem; background: #0f172a; color: #e2e8f0; border: 1px solid #475569; border-radius: 6px; }}
  button {{ margin-top: 1rem; padding: 0.6rem 1.2rem; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; }}
  .btn-primary {{ background: #10b981; color: #062e22; }}
  .btn-sec {{ background: #334155; color: #e2e8f0; margin-right: 0.5rem; }}
</style>
</head>
<body>
<h1>Task 49B — Primary Pilot Sequential Human Review (AP_GRID_10K_R075_C073)</h1>
<p>Sequential human-in-the-loop review for <code>POLY_01</code> through <code>POLY_15</code>. Progress is saved in browser storage and exportable as JSON.</p>
<div class="card" id="app"></div>
<script>
const initialData = {json.dumps(records_json)};
let data = JSON.parse(localStorage.getItem('task49b_review') || 'null') || initialData;
let idx = data.findIndex(r => r.boundary_status === 'UNREVIEWED' || r.boundary_status === 'PENDING_HUMAN_CONFIRMATION');
if (idx < 0) idx = 0;

function render() {{
  const r = data[idx];
  document.getElementById('app').innerHTML = `
    <h2>${{r.pilot_poly_id}} (${{idx + 1}} of ${{data.length}})</h2>
    <p><strong>Area:</strong> ${{r.area_ha}} ha | <strong>Current Status:</strong> ${{r.boundary_status}} | <strong>Crop:</strong> ${{r.crop_identity}}</p>
    <p><strong>Evidence:</strong> Sentinel-2 74-band seasonal composites & Sentinel-1 VV/VH 94-band stack available for AP_GRID_10K_R075_C073. No verified 2024-25 field-visit photos.</p>
    <label>Boundary Decision</label>
    <select id="b_dec">
      <option value="ACCEPT_FIELD_BOUNDARY">ACCEPT_FIELD_BOUNDARY</option>
      <option value="REJECT_FIELD_BOUNDARY">REJECT_FIELD_BOUNDARY</option>
      <option value="UNCERTAIN">UNCERTAIN</option>
      <option value="NEEDS_HIGH_RESOLUTION">NEEDS_HIGH_RESOLUTION</option>
    </select>
    <label>Crop Identity</label>
    <select id="c_id">
      <option value="UNKNOWN_UNVERIFIED">UNKNOWN_UNVERIFIED</option>
      <option value="COTTON">COTTON</option><option value="PADDY">PADDY</option>
      <option value="MAIZE">MAIZE</option><option value="CHILLI">CHILLI</option>
      <option value="GROUNDNUT">GROUNDNUT</option><option value="REDGRAM">REDGRAM</option>
      <option value="OTHER_CROP">OTHER_CROP</option><option value="FALLOW">FALLOW</option>
    </select>
    <label>Confidence</label>
    <select id="conf"><option value="LOW">LOW</option><option value="MEDIUM">MEDIUM</option><option value="HIGH">HIGH</option></select>
    <label>Evidence Notes</label>
    <textarea id="notes" rows="3">${{r.evidence_notes || ''}}</textarea>
    <button class="btn-sec" onclick="idx = Math.max(0, idx-1); render()">Previous</button>
    <button class="btn-primary" onclick="saveAndNext()">Confirm & Save</button>
    <button class="btn-sec" onclick="exportJson()">Export JSON</button>
  `;
}}
function saveAndNext() {{
  data[idx].boundary_status = document.getElementById('b_dec').value;
  data[idx].crop_identity = document.getElementById('c_id').value;
  data[idx].confidence_level = document.getElementById('conf').value;
  data[idx].evidence_notes = document.getElementById('notes').value;
  data[idx].review_date = new Date().toISOString();
  localStorage.setItem('task49b_review', JSON.stringify(data));
  if (idx < data.length - 1) idx++;
  render();
}}
function exportJson() {{
  const blob = new Blob([JSON.stringify(data, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'task49b_decisions.json'; a.click();
}}
render();
</script>
</body>
</html>"""
    (OUT_DIR / "primary_pilot_review_interface.html").write_text(html, encoding="utf-8")

    # 7. Final Report
    report = f"""# TASK 49B — Complete Primary Pilot Human Review Workflow (15 Polygons)

- **Grid Cell:** `AP_GRID_10K_R075_C073`
- **Total Polygons:** `{summary['total_polygons']}`
- **Status Counts:**
  - `ACCEPT_FIELD_BOUNDARY`: `{summary['ACCEPT_FIELD_BOUNDARY']}` (`POLY_01`)
  - `NEEDS_HIGH_RESOLUTION`: `{summary['NEEDS_HIGH_RESOLUTION']}` (`POLY_02`–`POLY_05`)
  - `PENDING_HUMAN_CONFIRMATION`: `{summary['PENDING_HUMAN_CONFIRMATION']}` (`POLY_06`)
  - `UNREVIEWED`: `{summary['UNREVIEWED']}` (`POLY_07`–`POLY_15`)
  - `verified_cotton_training_labels`: `0`
- **Interactive Interface:** `primary_pilot_review_interface.html` (supports sequential review of all 15 polygons).
"""
    (OUT_DIR / "TASK49B_FINAL_REVIEW_REPORT.md").write_text(report, encoding="utf-8")

    # 8. SHA-256 Checksums
    files = [
        "primary_pilot_review_status.csv",
        "reviewer_evidence_log.csv",
        "polygon_review_summary.json",
        "primary_pilot_review_decisions.gpkg",
        "primary_pilot_review_interface.html",
        "TASK49B_FINAL_REVIEW_REPORT.md",
    ]
    (OUT_DIR / "SHA256SUMS.txt").write_text("\n".join(f"{sha256_file(OUT_DIR / f)}  {f}" for f in files) + "\n", encoding="utf-8")
    print("TASK49B_DONE", json.dumps(summary))


if __name__ == "__main__":
    main()
