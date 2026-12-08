# TASK 98A — CDSE HTTP 400 Authentication Diagnosis & Repair

- **Repair:** Updated `authentication_check.py` with explicit `Content-Type: application/x-www-form-urlencoded`, optional `--totp` parameter, and safe Keycloak HTTP 400 error classification (`invalid_grant`, `invalid_client`, `invalid_request`, `missing_parameter`, `account_or_2fa_issue`, `unexpected_response`).
- **Unit Tests:** `5/5` passed (`0.009s`).
- **Sandbox Check:** `MISSING_ENV_CREDENTIALS` (run on Windows with `CDSE_USER` and `CDSE_PASSWORD` set).
