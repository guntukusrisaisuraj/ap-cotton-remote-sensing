# TASK 112 — LUBBOCK EXPANDED AOI FEASIBILITY REPORT

## Final Decision: `PARTIAL_REFERENCE_OR_IMAGERY_COVERAGE`

- **20×20 km & 30×30 km AOIs:** Geometrically defined around the Lubbock 10×10 km pilot center in `EPSG:5070`, preserving the southern test region.
- **STAC Discovery (20×20 km):**
  - Sentinel-2 L2A: `20` candidate scenes (`<20%` cloud) across `4/4` seasonal windows.
  - Sentinel-1 RTC (gamma0): `20` candidate scenes across `4/4` seasonal windows.
- **CDL Reference Coverage:** Local `lubbock_2024_cdl_10m.tif` covers `10×10 km` only; expanded AOI CDL counts are marked `OUTSIDE_10KM_ARCHIVE` until the wider 2024 CDL extent is acquired.
- **Scientific Consistency:** Regenerated expanded-AOI features must use identical 31-band formulas, `EPSG:5070` `10 m` grid, and `gamma0` RTC conventions; Lubbock results do not validate Andhra Pradesh `sigma0` GRD performance.
