# Prototype V1.0 — 10-Minute Demonstration Guide

## Launch

Open PowerShell and run:

```powershell
Set-Location 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training'
& '.\.venv\Scripts\python.exe' -m streamlit run '..\ap_cotton_master_system\dashboard\app.py' --server.address 127.0.0.1 --server.port 8531
```

Open **http://localhost:8531**. The dashboard uses the existing local pilot data and does not start satellite acquisition.

## Walkthrough

| Time | Action | What to show |
|---|---|---|
| 0:00–1:00 | Open the dashboard and read the status banner and counts. | Two pilot windows; 386 existing candidate records; zero AP reference records; 14-district 2021 geometry; 128 AP-filtered candidate points. State clearly that candidates are unverified. |
| 1:00–2:00 | Open **Pilot imagery** and choose a scene. | Switch true-colour B4/B3/B2 and false-colour vegetation B8/B4/B3. Show the SCL quality-mask legend and scene/date/grid metadata. Explain that the October pilot window has zero valid pixels. |
| 2:00–3:15 | Open **Indices & temporal**. | Select NDVI, then another index. Show dimensionless min/max/mean/valid count and the seven-index comparison. Point out the existing temporal outputs and the requirement for same-footprint observations. |
| 3:15–4:15 | Open **RF inference**. | Show the precomputed pilot classification/probability rasters. Select **Load model metadata** to confirm B2/B3/B4/B8 and `cotton`/`other`. Explain the Central Asian model origin and uncalibrated AP probabilities. |
| 4:15–5:15 | Open **Candidates / review**. | Filter ranking categories, select a candidate, show its preserved ID, relative persistence score and current review status. Do not describe the score as probability or the object as verified cotton. |
| 5:15–6:30 | Open **Candidate map**. | Start at **Pilot region detail**. Show the 26 connected relative spectral candidate components over the June 2024 pilot footprint, then select a component to display pixels, approximate pixel area, bounds, CRS, connectivity and mean relative score. Explain this is not RF output or verified field geometry. Switch to **Statewide candidate context** for the separate candidate-point layer and click a marker for its details. |
| 6:30–7:15 | Open **Candidate data**. | Search by candidate ID, filter by district, and review the coordinate CRS and empty candidate-level observation-count field where unavailable. |
| 7:15–8:00 | Open **Ground truth V2** and **District GIS**. | Show zero verified references and explain the validation blocker. Show the 14-feature boundary metadata; do not claim 26-district geometry coverage. |
| 8:00–9:00 | Open **Exports**. | Download `PROTOTYPE_V1_CANDIDATES.csv` or the filtered CSV. It contains all 386 existing IDs and coordinates; 258 points outside the state polygon are flagged and excluded from the map. |
| 9:00–10:00 | Open **AP research readiness** and close with limitations. | Explain that this is a local pilot demonstration, not statewide coverage or scientific AP validation. The 258 out-of-state centroids are excluded from the AP point map/CSV but remain in the V1 database. |

## Candidate review safety

The V1 review form is connected to the existing protected database. For a no-write demonstration, show candidate details and current review history without submitting a new review. Review persistence was tested separately on a temporary database copy.

## Restart

Stop Streamlit with `Ctrl+C` in its terminal, then run the launch command again. The verified URL remains `http://localhost:8531`.
