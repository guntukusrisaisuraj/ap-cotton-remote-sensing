# AP Satellite-Only & Reference Strategy (Task 120)

- **A. AP-Native Reference Strategy:** No public open-access dataset provides verified AP pixel-level cotton labels. Institutional access to AP e-Panta / MNCFC FASAL is required for supervised cotton training.
- **B. Satellite-Only Fallback:** Use **ESA WorldCereal 2021** (`CC BY 4.0`, `10 m`) to mask active cropland vs. non-cropland and cereals/maize in AP, combined with Task 118's `45-band` AP-native phenology clusters (`UNVERIFIED_EXPLORATORY`) for targeted field verification.
- **C. External Transfer Research:** Use **SICKLE** (Tamil Nadu) and **AgriFieldNet** (North/East India) strictly for smallholder phenology/segmentation benchmarking—never as AP cotton ground truth.
