# M11 Test Results

- **Passed:** `6/6` (`0` failed)

| Test ID | Check | Status |
|---|---|---|
| `M11-01` | Overlapping train/test blocks rejected | **PASS** |
| `M11-02` | Buffer < 5 km violation rejected | **PASS** |
| `M11-03` | Duplicated field_id leakage rejected | **PASS** |
| `M11-04` | 0 reference samples -> SCIENTIFICALLY_VALIDATED=False | **PASS** |
| `M11-05` | Insufficient sample size (n=5 < 10) refuses Wilson CI | **PASS** |
| `M11-06` | Confusion matrix, imbalance ratio (2.0) & empty area-error refusal | **PASS** |
