"""Task 97: Safe CDSE authentication diagnostic (never prints credentials or tokens)."""
import json
import os
import requests

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"


def main():
    u = os.environ.get("CDSE_USER")
    p = os.environ.get("CDSE_PASSWORD")
    if not u or not p:
        print(json.dumps({"status": "FAILURE", "category": "MISSING_ENV_CREDENTIALS"}))
        return
    try:
        r = requests.post(TOKEN_URL, data={"client_id": "cdse-public", "username": u, "password": p, "grant_type": "password"}, timeout=20)
        if r.status_code == 200 and "access_token" in r.json():
            print(json.dumps({"status": "SUCCESS", "category": "AUTHENTICATED"}))
        else:
            print(json.dumps({"status": "FAILURE", "category": f"HTTP_{r.status_code}"}))
    except Exception as e:
        print(json.dumps({"status": "FAILURE", "category": type(e).__name__}))


if __name__ == "__main__":
    main()
