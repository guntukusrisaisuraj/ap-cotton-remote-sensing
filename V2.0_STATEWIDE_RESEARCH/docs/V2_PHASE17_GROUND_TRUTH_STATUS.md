# AP Cotton V2.0 — Ground-Truth Status & Sampling Strategy Review (Phase 17)

## 1. Ground-Truth Data Holdings Audit

As of Phase 17 execution:
- **Total Proposed Sampling Target:** 8,150 annual samples across 26 districts.
- **Total Real Field Observations Ingested:** 0 records.
- **Verified Cotton Samples:** 0.
- **Verified Non-Cotton Samples:** 0.
- **Pending Field Observations:** 0.
- **Rejected Observations:** 0.
- **Xinjiang Samples Status:** 2,983 points classified strictly as `SYNTHETIC_TEST_FIXTURE_ONLY` ($0.0\%$ Andhra Pradesh spatial overlap; coordinates $40^\circ\text{N}-42^\circ\text{N}, 80^\circ\text{E}-82^\circ\text{E}$).

---

## 2. Statistical Review of Phase 16 Sampling Target (8,150 Samples)

The Phase 16 sampling plan established an annual target of 8,150 samples across all 26 Andhra Pradesh districts. In Part 4 of Phase 17, this figure is subjected to rigorous statistical and geospatial scrutiny.

### 2.1 Statistical Sample Size Formulation
For binomial classification (Cotton vs. Non-Cotton) within a district:
$$n = \frac{Z^2 \cdot p \cdot (1 - p)}{e^2}$$
Where:
- $Z = 1.96$ (for 95% confidence interval),
- $p = 0.50$ (maximum variance assumption),
- $e = 0.05$ (margin of error $\pm 5\%$).

$$n = \frac{(1.96)^2 \cdot (0.50) \cdot (0.50)}{(0.05)^2} = \frac{3.8416 \cdot 0.25}{0.0025} \approx 384.16 \approx 385\text{ samples per district}$$

When factoring in finite population correction across agricultural mandals and a spatial clustering design effect ($\text{DEFF} \approx 1.25$ due to spatial auto-correlation between adjacent fields), the robust requirement is:
$$n_{\text{adjusted}} = 385 \times 1.25 \approx 480\text{ samples per major district}$$

### 2.2 Production-Tiered Sample Allocation
Rather than a uniform flat target, Phase 17 confirms that stratified tiering by actual cotton acreage is statistically justified:

| Tier | Districts | Justification & Production Share | Recommended Per-District Target | Total Proposed |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1: High Production** | Kurnool, Nandyal, Guntur, Palnadu, Prakasam, Anantapur, Sri Sathya Sai, YSR, Bapatla (9 districts) | Account for $>85\%$ of Andhra Pradesh cotton acreage. High heterogeneity in soil (black regur vs. red alfisol) and irrigation. | $450 - 650$ samples | 4,900 samples |
| **Tier 2: Medium Production** | Chittoor, Annamayya, NTR, Krishna, Eluru, East Godavari, Anakapalli, Nellore (8 districts) | Cotton grown in select mandals as a cash crop rotation with chilli or maize. | $250 - 300$ samples | 2,200 samples |
| **Tier 3: Low / Marginal** | Srikakulam, Vizianagaram, Parvathipuram Manyam, Visakhapatnam, ASR, Kakinada, Konaseema, West Godavari, Tirupati (9 districts) | Predominantly paddy, horticulture, or tribal agency tracts. Minimal cotton. | $150$ samples | 1,350 samples |
| **Statewide Total** | **26 Districts** | **Complete statewide statistical representation** | — | **8,450 samples** |

### 2.3 Key Sampling Recommendations
1. **Cotton to Non-Cotton Balance:** Maintain an exact 1:1 ratio ($50\%$ cotton, $50\%$ major competing Kharif crops: chilli, groundnut, maize, paddy, red gram).
2. **Spatial Separation:** Enforce a minimum Euclidean distance of $50\text{ m}$ between any two sample points to avoid sampling the same Sentinel-2 $3 \times 3$ footprint.
3. **Multi-Window Phenological Sampling:** Samples must record sowing date, squaring date (Window A: Sept), and flowering/boll date (Window B: Oct/Nov) to evaluate multi-temporal feature trajectories.

---

## 3. Sample Lifecycle State Machine

To prevent data contamination, every field record must progress through the audited state machine:

```
[FIELD SURVEY INGESTION] (CSV / GeoJSON)
          │
          ▼
   PENDING_INSPECTION
     ├── Boundary error, coordinates out of AP, duplicate field ID ──► REJECTED
     ├── Missing photos, unverified observer, temporal conflict ──────► NEEDS_FURTHER_VERIFICATION
     └── Tier 1/2/3 verified evidence, independent agronomist sign-off
          │
          ▼
    VERIFIED_COTTON  or  VERIFIED_NON_COTTON
          │
          ▼
    SPATIAL BLOCK CROSS-VALIDATION (70% Train / 15% Val / 15% Test)
```

No pending or candidate record is ever automatically promoted to verified status.
