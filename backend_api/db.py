from __future__ import annotations
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import os
from backend_api.config import DATABASE_URL, SAVED_FARMS_PATH, ACTIVITY_LOG_PATH

logger = logging.getLogger("backend_api.db")

def is_production() -> bool:
    return bool(os.environ.get("K_SERVICE") or os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("APP_ENV") == "production")

# In-memory fallback if file IO fails
_MEMORY_FARMS: List[Dict[str, Any]] = []
_MEMORY_ACTIVITY: List[Dict[str, Any]] = []

def init_db() -> None:
    """Initialize database schemas (PostgreSQL / PostGIS if configured). In production, fails loudly if Cloud SQL cannot be reached."""
    if DATABASE_URL:
        try:
            import psycopg2
            conn = psycopg2.connect(DATABASE_URL)
            with conn.cursor() as cur:
                # Enable PostGIS extension for geospatial queries
                cur.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
                cur.execute("""
                CREATE TABLE IF NOT EXISTS user_profiles (
                    id VARCHAR(64) PRIMARY KEY,
                    email VARCHAR(255) UNIQUE NOT NULL,
                    name VARCHAR(255),
                    role VARCHAR(128),
                    organization VARCHAR(255),
                    region VARCHAR(128),
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    last_login TIMESTAMPTZ
                );
                CREATE TABLE IF NOT EXISTS user_saved_farms (
                    farm_id VARCHAR(64) PRIMARY KEY,
                    user_id VARCHAR(64) NOT NULL,
                    field_id VARCHAR(64) NOT NULL,
                    name VARCHAR(255),
                    crop_type VARCHAR(128),
                    country VARCHAR(64),
                    state VARCHAR(64),
                    district VARCHAR(64),
                    area_ha DOUBLE PRECISION,
                    latitude DOUBLE PRECISION,
                    longitude DOUBLE PRECISION,
                    candidate_score DOUBLE PRECISION,
                    priority_level VARCHAR(32),
                    classification VARCHAR(255),
                    ndvi DOUBLE PRECISION,
                    evi DOUBLE PRECISION,
                    savi DOUBLE PRECISION,
                    ndre DOUBLE PRECISION,
                    ndwi DOUBLE PRECISION,
                    source_scene VARCHAR(128),
                    acquisition_date VARCHAR(32),
                    added_at TIMESTAMPTZ DEFAULT NOW(),
                    notes TEXT,
                    geometry JSONB
                );
                CREATE INDEX IF NOT EXISTS idx_user_saved_farms_user_id ON user_saved_farms(user_id);
                CREATE TABLE IF NOT EXISTS activity_logs (
                    id VARCHAR(64) PRIMARY KEY,
                    action VARCHAR(128) NOT NULL,
                    target VARCHAR(255),
                    details TEXT,
                    user_id VARCHAR(64),
                    status VARCHAR(32),
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );
                CREATE INDEX IF NOT EXISTS idx_activity_logs_user_id ON activity_logs(user_id);
                """)
                conn.commit()
            conn.close()
            logger.info("Cloud SQL PostgreSQL + PostGIS schema verified.")
            return
        except Exception as e:
            if is_production():
                logger.critical(f"FATAL: Cloud SQL connection failed in production: {e}")
                raise RuntimeError(f"Database connection failure in production: {e}")
            logger.warning(f"Could not connect to DATABASE_URL in development: {e}. Falling back to file persistence.")
    elif is_production():
        raise RuntimeError("DATABASE_URL must be configured in production environment for Cloud SQL PostgreSQL.")

def get_saved_farms(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    if DATABASE_URL:
        try:
            import psycopg2
            from psycopg2.extras import RealDictCursor
            conn = psycopg2.connect(DATABASE_URL)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if user_id:
                    cur.execute("SELECT * FROM user_saved_farms WHERE user_id = %s ORDER BY added_at DESC", (user_id,))
                else:
                    cur.execute("SELECT * FROM user_saved_farms ORDER BY added_at DESC")
                rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows
        except Exception as e:
            if is_production():
                raise RuntimeError(f"Database read failure in production: {e}")
            logger.warning(f"Error querying PostgreSQL: {e}")
            
    # Local JSON file fallback (with user_id isolation)
    try:
        if SAVED_FARMS_PATH.exists():
            all_farms = json.loads(SAVED_FARMS_PATH.read_text(encoding="utf-8"))
            if user_id:
                # Strictly isolate user records: only return farms belonging to user_id or legacy farms without user_id if matching default
                return [f for f in all_farms if f.get("user_id") == user_id or (not f.get("user_id") and user_id == "USR-AP-LOCAL-DEMO")]
            return all_farms
    except Exception:
        pass
    if user_id:
        return [f for f in _MEMORY_FARMS if f.get("user_id") == user_id]
    return list(_MEMORY_FARMS)

def save_farm_record(farm: Dict[str, Any], user_id: str = "USR-AP-LOCAL-DEMO") -> List[Dict[str, Any]]:
    farm["user_id"] = user_id
    if DATABASE_URL:
        try:
            import psycopg2
            conn = psycopg2.connect(DATABASE_URL)
            with conn.cursor() as cur:
                cur.execute("""
                INSERT INTO user_saved_farms (
                    farm_id, user_id, field_id, name, crop_type, country, state, district,
                    area_ha, latitude, longitude, candidate_score, priority_level, classification,
                    ndvi, evi, savi, ndre, ndwi, source_scene, acquisition_date, notes, geometry
                ) VALUES (
                    %(farm_id)s, %(user_id)s, %(field_id)s, %(name)s, %(crop_type)s, %(country)s, %(state)s, %(district)s,
                    %(area_ha)s, %(latitude)s, %(longitude)s, %(candidate_score)s, %(priority_level)s, %(classification)s,
                    %(ndvi)s, %(evi)s, %(savi)s, %(ndre)s, %(ndwi)s, %(source_scene)s, %(acquisition_date)s, %(notes)s, %(geometry)s
                ) ON CONFLICT (farm_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    notes = EXCLUDED.notes;
                """, {
                    **farm,
                    "geometry": json.dumps(farm.get("geometry")) if farm.get("geometry") else None
                })
                conn.commit()
            conn.close()
            return get_saved_farms(user_id)
        except Exception as e:
            if is_production():
                raise RuntimeError(f"Database write failure in production: {e}")
            logger.warning(f"Error saving to PostgreSQL: {e}")

    # Local file fallback with user isolation
    all_farms = []
    try:
        if SAVED_FARMS_PATH.exists():
            all_farms = json.loads(SAVED_FARMS_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass

    # Remove previous entry for this farm_id for this user
    all_farms = [f for f in all_farms if not (f.get("farm_id") == farm.get("farm_id") and f.get("user_id") == user_id)]
    all_farms.insert(0, farm)
    try:
        SAVED_FARMS_PATH.write_text(json.dumps(all_farms, indent=2), encoding="utf-8")
    except Exception:
        pass
    return [f for f in all_farms if f.get("user_id") == user_id]

def delete_farm_record(farm_id: str, user_id: str = "USR-AP-LOCAL-DEMO") -> List[Dict[str, Any]]:
    if DATABASE_URL:
        try:
            import psycopg2
            conn = psycopg2.connect(DATABASE_URL)
            with conn.cursor() as cur:
                cur.execute("DELETE FROM user_saved_farms WHERE (farm_id = %s OR field_id = %s) AND user_id = %s", (farm_id, farm_id, user_id))
                conn.commit()
            conn.close()
            return get_saved_farms(user_id)
        except Exception as e:
            if is_production():
                raise RuntimeError(f"Database delete failure in production: {e}")
            logger.warning(f"Error deleting from PostgreSQL: {e}")

    all_farms = []
    try:
        if SAVED_FARMS_PATH.exists():
            all_farms = json.loads(SAVED_FARMS_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
        
    remaining = [f for f in all_farms if not ((f.get("farm_id") == farm_id or f.get("field_id") == farm_id) and f.get("user_id") == user_id)]
    try:
        SAVED_FARMS_PATH.write_text(json.dumps(remaining, indent=2), encoding="utf-8")
    except Exception:
        pass
    return [f for f in remaining if f.get("user_id") == user_id]

def log_activity(action: str, target: str, details: str, status: str = "completed", user_id: str = "USR-AP-001") -> None:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    act_id = f"ACT-{int(datetime.now(timezone.utc).timestamp() * 1000)}"
    if DATABASE_URL:
        try:
            import psycopg2
            conn = psycopg2.connect(DATABASE_URL)
            with conn.cursor() as cur:
                cur.execute("""
                INSERT INTO activity_logs (id, action, target, details, user_id, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, NOW());
                """, (act_id, action, target, details, user_id, status))
                conn.commit()
            conn.close()
            return
        except Exception as e:
            logger.warning(f"Error logging activity to PostgreSQL: {e}")

    try:
        items = json.loads(ACTIVITY_LOG_PATH.read_text(encoding="utf-8")) if ACTIVITY_LOG_PATH.exists() else []
    except Exception:
        items = []
    new_item = {
        "id": act_id,
        "action": action,
        "target": target,
        "details": details,
        "timestamp": now_iso,
        "status": status
    }
    items.insert(0, new_item)
    try:
        ACTIVITY_LOG_PATH.write_text(json.dumps(items[:50], indent=2), encoding="utf-8")
    except Exception:
        pass

def get_recent_activity(limit: int = 10) -> List[Dict[str, Any]]:
    if DATABASE_URL:
        try:
            import psycopg2
            from psycopg2.extras import RealDictCursor
            conn = psycopg2.connect(DATABASE_URL)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT id, action, target, details, status, created_at as timestamp FROM activity_logs ORDER BY created_at DESC LIMIT %s", (limit,))
                rows = [dict(r) for r in cur.fetchall()]
                for r in rows:
                    if isinstance(r.get("timestamp"), datetime):
                        r["timestamp"] = r["timestamp"].isoformat()
            conn.close()
            return rows
        except Exception as e:
            logger.warning(f"Error querying activity logs: {e}")
    try:
        if ACTIVITY_LOG_PATH.exists():
            return json.loads(ACTIVITY_LOG_PATH.read_text(encoding="utf-8"))[:limit]
    except Exception:
        pass
    return []
