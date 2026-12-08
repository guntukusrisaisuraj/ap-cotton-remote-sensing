"""M13 — Field Observation & Crop Health Monitoring (Separately Documented Module).

- Records GPS-tagged, date-stamped field observations, crop growth stage, and photo provenance.
- Displays auxiliary satellite indicators (e.g., NDVI) with explicit notice that NDVI alone
  does NOT establish cotton presence or diagnose disease.
- Links observations to M08 cotton ground truth, M09 classification, and M10 acreage IDs.
- Kept separate from the authoritative 12-module (M01-M12) completion score.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_GROWTH_STAGES = {
    "SOWING",
    "EMERGENCE",
    "VEGETATIVE",
    "SQUARING",
    "FLOWERING",
    "BOLL_DEVELOPMENT",
    "BOLL_OPENING",
    "HARVEST",
    "FALLOW",
    "UNKNOWN",
}


class FieldObservationStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS field_observations (
                    observation_id TEXT PRIMARY KEY,
                    field_id TEXT NOT NULL,
                    district TEXT NOT NULL,
                    mandal TEXT DEFAULT '',
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    observation_date TEXT NOT NULL,
                    growth_stage TEXT NOT NULL,
                    photo_path TEXT DEFAULT '',
                    photo_sha256 TEXT DEFAULT '',
                    auxiliary_ndvi REAL,
                    notes TEXT DEFAULT '',
                    observer_id TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'UNVERIFIED',
                    reviewer_id TEXT DEFAULT '',
                    m08_annotation_id TEXT DEFAULT '',
                    created_utc TEXT NOT NULL
                )
                """
            )

    def add_observation(
        self,
        observation_id: str,
        field_id: str,
        district: str,
        lat: float,
        lon: float,
        observation_date: str,
        growth_stage: str,
        observer_id: str,
        mandal: str = "",
        photo_path: str = "",
        auxiliary_ndvi: float | None = None,
        notes: str = "",
        m08_annotation_id: str = "",
    ) -> dict[str, Any]:
        stage = growth_stage.upper()
        if stage not in VALID_GROWTH_STAGES:
            raise ValueError(f"Invalid growth_stage: {growth_stage}")
        if not (-90.0 <= float(lat) <= 90.0 and -180.0 <= float(lon) <= 180.0):
            raise ValueError("Invalid GPS coordinates")
        photo_sha = ""
        if photo_path and Path(photo_path).exists():
            photo_sha = hashlib.sha256(Path(photo_path).read_bytes()).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO field_observations (
                    observation_id, field_id, district, mandal, lat, lon, observation_date,
                    growth_stage, photo_path, photo_sha256, auxiliary_ndvi, notes, observer_id,
                    review_status, m08_annotation_id, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'UNVERIFIED', ?, ?)
                """,
                (
                    observation_id, field_id, district, mandal, float(lat), float(lon),
                    observation_date, stage, photo_path, photo_sha, auxiliary_ndvi,
                    notes, observer_id, m08_annotation_id, now,
                ),
            )
        return {
            "observation_id": observation_id,
            "field_id": field_id,
            "review_status": "UNVERIFIED",
            "photo_sha256": photo_sha,
            "ndvi_auxiliary_notice": "NDVI alone does not establish cotton presence or diagnose crop disease.",
        }

    def review_observation(self, observation_id: str, reviewer_id: str, status: str = "REVIEWED") -> dict[str, Any]:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT observer_id FROM field_observations WHERE observation_id=?", (observation_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown observation_id: {observation_id}")
            if row[0] == reviewer_id:
                raise PermissionError("Independent reviewer must differ from observer_id")
            conn.execute(
                "UPDATE field_observations SET review_status=?, reviewer_id=? WHERE observation_id=?",
                (status.upper(), reviewer_id, observation_id),
            )
        return {"observation_id": observation_id, "review_status": status.upper(), "reviewer_id": reviewer_id}

    def list_observations(self, field_id: str | None = None) -> list[dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if field_id:
                rows = conn.execute("SELECT * FROM field_observations WHERE field_id=? ORDER BY observation_date DESC", (field_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM field_observations ORDER BY created_utc DESC").fetchall()
        return [dict(r) for r in rows]
