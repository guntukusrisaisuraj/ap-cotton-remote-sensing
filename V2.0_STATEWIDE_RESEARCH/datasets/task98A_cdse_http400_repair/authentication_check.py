"""Task 98A: Corrected CDSE OAuth2 password-grant diagnostic with safe HTTP 400 parsing."""
import argparse
import json
import os
import requests

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"


def classify_http_400(resp_json: dict) -> str:
    err = str(resp_json.get("error", "")).strip().lower()
    desc = str(resp_json.get("error_description", "")).strip().lower()
    if "totp" in desc or "otp" in desc or "2fa" in desc:
        return "account_or_2fa_issue"
    if err in {"invalid_grant", "invalid_client", "invalid_request"}:
        return err
    if "missing" in desc:
        return "missing_parameter"
    return "unexpected_response"


def run_auth_check(totp: str | None = None) -> dict:
    u = os.environ.get("CDSE_USER", "").strip()
    p = os.environ.get("CDSE_PASSWORD", "").strip()
    if not u or not p:
        return {"status": "FAILURE", "category": "MISSING_ENV_CREDENTIALS"}

    form = {"client_id": "cdse-public", "username": u, "password": p, "grant_type": "password"}
    if totp:
        form["totp"] = totp

    try:
        r = requests.post(
            TOKEN_URL,
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=20,
        )
        if r.status_code == 200 and "access_token" in r.json():
            return {"status": "SUCCESS", "category": "AUTHENTICATED"}
        if r.status_code == 400:
            try:
                cat = classify_http_400(r.json())
            except Exception:
                cat = "unexpected_response"
            return {"status": "FAILURE", "http_status": 400, "category": cat}
        return {"status": "FAILURE", "http_status": r.status_code, "category": "unexpected_response"}
    except requests.exceptions.Timeout:
        return {"status": "FAILURE", "category": "network_timeout"}
    except Exception as e:
        return {"status": "FAILURE", "category": type(e).__name__}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--totp", type=str, default=None, help="Optional 2FA TOTP code (never stored)")
    args = p.parse_args()
    print(json.dumps(run_auth_check(totp=args.totp)))


if __name__ == "__main__":
    main()
