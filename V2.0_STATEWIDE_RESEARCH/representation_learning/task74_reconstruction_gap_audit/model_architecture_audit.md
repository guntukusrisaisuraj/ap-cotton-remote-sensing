# Model Architecture Audit

`MLPRegressor(64, 16, 64)` reconstructs 94-dim patch means; unbounded linear output amplifies out-of-range northern->southern shifts.
