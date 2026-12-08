# Automated Test Results

- **Total:** `12/12 PASS` (`0` failed)

| Test ID | Check | Status |
|---|---|---|
| `M07-01` | Invalid mask shape mismatch rejected | **PASS** |
| `M07-02` | Empty prediction mask -> 0 candidate polygons | **PASS** |
| `M07-03` | Valid interior mask -> UNVERIFIED & training_eligible=False GeoJSON | **PASS** |
| `M07-04` | Invalid checkpoint (0 verified masks) rejected | **PASS** |
| `M07-05` | Missing weights -> NOT_READY_NO_TRAINED_WEIGHTS | **PASS** |
| `M07-06` | RTX 3050 4GB VRAM budget & CPU/GPU readiness check | **PASS** |
| `M09-01` | 48-feature schema & missing-feature NaN handling | **PASS** |
| `M09-02` | Unverified training record excluded | **PASS** |
| `M09-03` | Insufficient class counts (<30/class) refused | **PASS** |
| `M09-04` | Model serialization & verified SHA-256 reload | **PASS** |
| `M09-05` | Corrupted/tampered model artifact rejected | **PASS** |
| `M09-06` | Downstream M10 (NOT_AVAILABLE) & M11 (SCIENTIFICALLY_VALIDATED=False) compatibility | **PASS** |
