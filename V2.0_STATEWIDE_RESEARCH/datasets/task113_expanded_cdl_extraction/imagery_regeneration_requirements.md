# Imagery Regeneration Requirements (20×20 km Lubbock AOI)

- **Candidate Scenes Confirmed (Task 112):** `20` Sentinel-2 L2A scenes and `20` Sentinel-1 RTC scenes across all 4 seasonal windows.
- **Non-Reusable Features:** Existing `10×10 km` Task 106 features cannot be combined directly with outer `20×20 km` pixels without regenerating the full `2000×2000` (`EPSG:5070`, `10 m`) 31-band stack using identical formulas and scaling.
