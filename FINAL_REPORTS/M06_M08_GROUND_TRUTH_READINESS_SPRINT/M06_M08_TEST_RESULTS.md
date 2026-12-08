# M06 & M08 Test Results

- **Total:** `20/20 PASS` (`0` failed) + Live API `4/4 HTTP 200 PASS`.

| Test ID | Check | Status |
|---|---|---|
| `M06-01` | Valid polygon accepted & projected to EPSG:6933 | **PASS** |
| `M06-02` | Empty geometry rejected | **PASS** |
| `M06-03` | Invalid self-intersecting geometry rejected | **PASS** |
| `M06-04` | Missing CRS rejected | **PASS** |
| `M06-05` | Duplicate field_id rejected | **PASS** |
| `M06-06` | Overlapping polygons detected | **PASS** |
| `M06-07` | Missing properties auto-assigned safe field_id & UNVERIFIED | **PASS** |
| `M06-08` | Empty feature list rejected | **PASS** |
| `M06-09` | UNVERIFIED export exclusion enforced | **PASS** |
| `M06-10` | GPKG ingest & SHA-256 provenance archive persistence | **PASS** |
| `M08-01` | Valid COTTON 2-reviewer verified | **PASS** |
| `M08-02` | Valid NON_COTTON 2-reviewer verified | **PASS** |
| `M08-03` | Unreviewed record stays training_eligible=0 | **PASS** |
| `M08-04` | Reviewer disagreement excluded from training | **PASS** |
| `M08-05` | Duplicate annotation_id rejected | **PASS** |
| `M08-06` | Invalid crop class rejected | **PASS** |
| `M08-07` | NDVI_ONLY evidence stays training_eligible=0 | **PASS** |
| `M08-08` | SQLite persistence across store reload | **PASS** |
| `M08-09` | Verified-only export returns only eligible records | **PASS** |
| `M08-10` | Training gate stays disabled when < 30 per class | **PASS** |
