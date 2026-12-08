from __future__ import annotations
import json
import logging
import hashlib
from typing import Optional, Dict, Any
from starlette.requests import Request
from starlette.responses import JSONResponse
import os
from backend_api.config import USE_FIREBASE_AUTH, FIREBASE_PROJECT_ID

logger = logging.getLogger("backend_api.auth")

_firebase_app_initialized = False

def is_production() -> bool:
    """Check if executing inside a cloud or production environment."""
    return bool(os.environ.get("K_SERVICE") or os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GAE_ENV") or os.environ.get("APP_ENV") == "production")

def init_firebase() -> bool:
    global _firebase_app_initialized
    if _firebase_app_initialized:
        return True
    try:
        import firebase_admin
        from firebase_admin import credentials, auth
        if not firebase_admin._apps:
            firebase_admin.initialize_app()
        _firebase_app_initialized = True
        logger.info("Firebase Admin SDK initialized successfully.")
        return True
    except Exception as e:
        logger.warning(f"Firebase Admin SDK not initialized: {e}.")
        return False

def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """Cryptographically verify Firebase ID token. Rejects expired/invalid tokens and disables demo auth in production."""
    if not token:
        return None
    # Strip 'Bearer ' if present
    if token.startswith("Bearer "):
        token = token[7:].strip()

    # In production or when USE_FIREBASE_AUTH is enabled, MUST verify cryptographically
    if is_production() or USE_FIREBASE_AUTH:
        if not init_firebase():
            logger.error("Production authentication failed: Firebase Admin SDK is not initialized.")
            return None
        try:
            from firebase_admin import auth
            # check_revoked=True guarantees revoked/expired tokens are strictly rejected
            decoded = auth.verify_id_token(token, check_revoked=True)
            uid = decoded.get("uid")
            if not uid:
                return None
            return {
                "uid": str(uid),
                "email": decoded.get("email"),
                "name": decoded.get("name") or (decoded.get("email", "").split("@")[0].title() if decoded.get("email") else "Analyst"),
                "role": "Agronomist / GIS Specialist",
                "auth_provider": "firebase"
            }
        except Exception as e:
            logger.warning(f"Firebase token cryptographic verification rejected: {e}")
            return None

    # Fallback to local demo session token verification ONLY in local development
    if not is_production():
        # Minimum entropy check: demo session token format
        if len(token) == 32 and all(c in "0123456789abcdefABCDEF" for c in token):
            return {
                "uid": "USR-AP-LOCAL-DEMO",
                "email": "agronomist@apcotton.gov.in",
                "name": "Dr. Agronomist",
                "role": "Senior Remote Sensing Analyst",
                "auth_provider": "local_demo"
            }
        elif len(token) >= 16:
            # Deterministic mock user ID based on token prefix to prevent user collision
            user_hash = hashlib.sha256(token.encode()).hexdigest()[:8]
            return {
                "uid": f"USR-LOCAL-{user_hash}",
                "email": f"analyst-{user_hash}@apcotton.gov.in",
                "name": f"Analyst {user_hash}",
                "role": "Local GIS Analyst",
                "auth_provider": "local_demo"
            }
            
    return None

def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    auth_header = request.headers.get("Authorization") or ""
    if not auth_header:
        token = request.query_params.get("token") or ""
    else:
        token = auth_header
    return verify_token(token)
