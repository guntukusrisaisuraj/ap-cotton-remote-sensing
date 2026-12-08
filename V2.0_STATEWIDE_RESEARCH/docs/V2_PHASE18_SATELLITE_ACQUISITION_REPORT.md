# AP Cotton V2.0 — Satellite Acquisition & Earth Engine Review (Phase 18)

## 1. Executive Summary

This report audits the Earth Engine Python API connection status, credentials environment, Sentinel-2/Sentinel-1 acquisition specifications, and export approval review package for the 18 eligible products.

In accordance with Phase 18 Part 6 & Part 7:
- **Zero export tasks have been submitted.**
- **Zero products have been approved without explicit user consent.**
- **Earth Engine connectivity reports `AUTHENTICATION_REQUIRED` (offline sandbox safe).**
- **All 18 eligible and 2 review-required products are preserved intact.**

---

## 2. Earth Engine Authentication Diagnostics

- **Diagnostic Status:** `AUTHENTICATION_REQUIRED`.
- **Environment Assessment:**
  - `earthengine-api` Python package is installed inside `.venv_gis`.
  - Credentials file (`.config/earthengine/credentials`) is not present in user profile inside sandbox.
  - Interactive authentication command: `earthengine authenticate`.
- **Safety Policy:** Automated sandbox runs must never prompt for OAuth tokens or incur paid billing. Live calls are cleanly suppressed and reported as offline safe.

---

## 3. Export Approval Review Package (18 Eligible Products)

All 18 products defined in Phase 1F were re-inspected against their canonical parameters:

| Product ID | District | Temporal Window | Resolution | Expected Dimensions | Affine Transform | Destination Folder | Approval Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `EXP_AP_TILE_R0036_C0019_WINDOW_A_10m` | Kurnool | WINDOW_A (Sep 2020) | 10 m | $1000 \times 1000$ | `[10, 0, 249360, 0, -10, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0036_C0019_WINDOW_A_20m` | Kurnool | WINDOW_A (Sep 2020) | 20 m | $500 \times 500$ | `[20, 0, 249360, 0, -20, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0036_C0019_WINDOW_B_10m` | Kurnool | WINDOW_B (Oct-Nov) | 10 m | $1000 \times 1000$ | `[10, 0, 249360, 0, -10, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0036_C0019_WINDOW_B_20m` | Kurnool | WINDOW_B (Oct-Nov) | 20 m | $500 \times 500$ | `[20, 0, 249360, 0, -20, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0036_C0028_WINDOW_A_10m` | Guntur | WINDOW_A (Sep 2020) | 10 m | $1000 \times 1000$ | `[10, 0, 339360, 0, -10, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0036_C0028_WINDOW_A_20m` | Guntur | WINDOW_A (Sep 2020) | 20 m | $500 \times 500$ | `[20, 0, 339360, 0, -20, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0036_C0028_WINDOW_B_10m` | Guntur | WINDOW_B (Oct-Nov) | 10 m | $1000 \times 1000$ | `[10, 0, 339360, 0, -10, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0036_C0028_WINDOW_B_20m` | Guntur | WINDOW_B (Oct-Nov) | 20 m | $500 \times 500$ | `[20, 0, 339360, 0, -20, 1720420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0039_C0018_WINDOW_A_10m` | Anantapur | WINDOW_A (Sep 2020) | 10 m | $1000 \times 1000$ | `[10, 0, 239360, 0, -10, 1690420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0039_C0018_WINDOW_A_20m` | Anantapur | WINDOW_A (Sep 2020) | 20 m | $500 \times 500$ | `[20, 0, 239360, 0, -20, 1690420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0039_C0018_WINDOW_B_10m` | Anantapur | WINDOW_B (Oct-Nov) | 10 m | $1000 \times 1000$ | `[10, 0, 239360, 0, -10, 1690420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0039_C0018_WINDOW_B_20m` | Anantapur | WINDOW_B (Oct-Nov) | 20 m | $500 \times 500$ | `[20, 0, 239360, 0, -20, 1690420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0045_C0025_WINDOW_A_10m` | Chittoor | WINDOW_A (Sep 2020) | 10 m | $1000 \times 1000$ | `[10, 0, 309360, 0, -10, 1630420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0045_C0025_WINDOW_A_20m` | Chittoor | WINDOW_A (Sep 2020) | 20 m | $500 \times 500$ | `[20, 0, 309360, 0, -20, 1630420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0045_C0025_WINDOW_B_10m` | Chittoor | WINDOW_B (Oct-Nov) | 10 m | $1000 \times 1000$ | `[10, 0, 309360, 0, -10, 1630420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0045_C0025_WINDOW_B_20m` | Chittoor | WINDOW_B (Oct-Nov) | 20 m | $500 \times 500$ | `[20, 0, 309360, 0, -20, 1630420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0037_C0028_WINDOW_B_10m` | Prakasam | WINDOW_B (Oct-Nov) | 10 m | $1000 \times 1000$ | `[10, 0, 339360, 0, -10, 1710420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |
| `EXP_AP_TILE_R0037_C0028_WINDOW_B_20m` | Prakasam | WINDOW_B (Oct-Nov) | 20 m | $500 \times 500$ | `[20, 0, 339360, 0, -20, 1710420]` | `AP_Cotton_V2_Sentinel2_Pilot` | `AWAITING_USER_APPROVAL` |

*Excluded Products (Preserved in REVIEW_REQUIRED):*
- `EXP_AP_TILE_R0037_C0028_WINDOW_A_10m`: Excessive cloud cover (>40% masked).
- `EXP_AP_TILE_R0037_C0028_WINDOW_A_20m`: Excessive cloud cover (>40% masked).

**Approved Products Count:** **0** (Stop gate enforced before task submission).
