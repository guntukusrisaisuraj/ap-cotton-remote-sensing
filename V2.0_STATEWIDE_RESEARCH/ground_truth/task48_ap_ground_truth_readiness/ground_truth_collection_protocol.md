# Andhra Pradesh Ground-Truth Collection Protocol

## Target Classes
- `cotton`, `paddy`, `maize`, `chilli`, `groundnut`, `redgram`, `other_crop`, `fallow`, `unknown_unverified`

## Sampling & GPS Requirements
- **GPS Accuracy:** `<= 5.0 m` horizontal accuracy (record `gps_accuracy_m`).
- **Field Interior Sampling:** Sample at least `15 m` inside field boundaries to avoid mixed-pixel edge effects.
- **Boundary Capture:** Record polygon vertices where feasible; never auto-promote historical polygons without human verification.
- **Temporal & Stage Metadata:** Record `observation_date` (ISO-8601) and `growth_stage` (vegetative, flowering, boll_formation, harvest, fallow).
- **Evidence & Privacy:** Attach geotagged `photo_evidence_id` and `reviewer_id`. Do not collect farmer PII.
