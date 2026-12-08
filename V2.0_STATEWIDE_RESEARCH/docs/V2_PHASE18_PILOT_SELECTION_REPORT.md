# AP Cotton V2.0 — First Real Pilot Selection Report (Phase 18)

## 1. Executive Summary

This report evaluates candidate pilot districts for the first real-data Andhra Pradesh cotton detection experiment.

As directed in Phase 18 Part 5:
- **Priority 1:** Kurnool (Western Rayalaseema black-cotton belt).
- **Priority 2:** Guntur (Krishna-Godavari delta/upland high-yield cotton tract).

---

## 2. District Comparison & Multi-Factor Evaluation

| Evaluation Dimension | Kurnool Candidate (`AP_TILE_R0036_C0019`) | Guntur Candidate (`AP_TILE_R0036_C0028`) | Selection Assessment |
| :--- | :--- | :--- | :--- |
| **Agricultural Prominence** | Largest cotton acreage in AP (~2.5–3.0 lakh ha); deep black cotton soils (Vertisols). | Highest productivity/yield tract; irrigated & rainfed cotton; intensive pest monitoring at Lam Farm. | Both are prime agricultural candidates. |
| **Pilot Tile Grid Definition** | Tile `R0036_C0019` fully defined ($1000 \times 1000$ at 10m; EPSG:32644). | Tile `R0036_C0028` fully defined ($1000 \times 1000$ at 10m; EPSG:32644). | Both grids verified in statewide GPKG. |
| **Phase 1F Export Eligibility** | 4 products eligible (Window A 10m/20m, Window B 10m/20m). | 4 products eligible (Window A 10m/20m, Window B 10m/20m). | Both eligible in Phase 1F catalog. |
| **Phase 1G Dry-Run Status** | Dry-run completed; 7 safety gates tested. | Ready for dry-run. | Kurnool has established dry-run tooling. |
| **Real Ground-Truth Availability** | **0 verified AP field records**. | **0 verified AP field records**. | **Neither district has real ground truth locally**. |
| **Real Satellite Imagery Availability** | **0 authentic scenes** (Synthetic test fixtures only). | **0 authentic scenes**. | **Neither district has real satellite imagery downloaded**. |
| **Earth Engine Export Approval** | **0 products approved**; 0 tasks submitted. | **0 products approved**; 0 tasks submitted. | Requires user authorization. |

---

## 3. Official Verdict

$$\mathbf{NO\_REAL\_DATA\_PILOT\_REGION\_AVAILABLE}$$

### Scientific and Governance Justification:
In strict compliance with Part 5 of Phase 18:
> *"Do not select a region solely because synthetic fixtures exist there. If no district qualifies, return: `NO_REAL_DATA_PILOT_REGION_AVAILABLE`."*

While **Kurnool** is designated as the primary operational target for when data arrives (followed immediately by **Guntur**), declaring a region as a "validated real-data pilot" before real field records are certified and authentic satellite scenes are downloaded would violate scientific integrity.

The operational recommendation is to maintain Kurnool tile `AP_TILE_R0036_C0019` as the priority target upon receipt of e-Panta/CCE records and user authorization of Phase 1F export products.
