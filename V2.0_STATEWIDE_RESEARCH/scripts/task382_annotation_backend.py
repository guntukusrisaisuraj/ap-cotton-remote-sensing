"""TASK 382 — Non-Destructive Field-Boundary Annotation & Human-Review Backend.

Reuses the Task 381 ground-truth schema (EPSG:6933) and spatial QA rules:
- Create, edit, and delete ONLY unverified draft annotations.
- Enforce review_status in {VERIFIED, NEEDS_REVIEW, UNKNOWN}.
- Require explicit human reviewer_id before VERIFIED.
- Set training_eligible=True ONLY when review_status=='VERIFIED', QA passes,
  and reference_source is not Sentinel-2 10m alone.
- Maintain append-only annotation_audit_log in SQLite.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import geopandas as gpd
from shapely import wkt as shapely_wkt

VALID_STATUSES = {"VERIFIED", "NEEDS_REVIEW", "UNKNOWN"}
MIN_AREA_M2 = 200.0


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FieldBoundaryAnnotationStore:
    """Transactional SQLite store + audit log for AP field-boundary annotations."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._open() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS annotations (
                    field_id TEXT PRIMARY KEY,
                    geom_wkt_6933 TEXT NOT NULL,
                    district TEXT NOT NULL,
                    mandal TEXT DEFAULT '',
                    village TEXT DEFAULT '',
                    grid_cell_id TEXT NOT NULL,
                    reference_source TEXT NOT NULL,
                    reference_resolution_m REAL NOT NULL,
                    reference_date TEXT NOT NULL,
                    annotation_date TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL,
                    review_status TEXT NOT NULL,
                    positional_confidence TEXT DEFAULT 'MEDIUM',
                    boundary_quality TEXT DEFAULT 'UNCERTAIN',
                    evidence_reference TEXT NOT NULL,
                    training_eligible INTEGER NOT NULL DEFAULT 0
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS annotation_audit_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    field_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                )
            """)

    @staticmethod
    def _validate_geom_wkt(geom_wkt: str) -> float:
        geom = shapely_wkt.loads(geom_wkt)
        if geom.is_empty or not geom.is_valid:
            raise ValueError("Invalid or empty polygon geometry")
        area = float(geom.area)
        if area < MIN_AREA_M2:
            raise ValueError(f"Sliver geometry rejected: area={area:.1f} m^2 < {MIN_AREA_M2} m^2")
        return area

    def create_draft(
        self,
        field_id: str,
        geom_wkt_6933: str,
        district: str,
        grid_cell_id: str,
        reference_source: str,
        reference_resolution_m: float,
        reference_date: str,
        reviewer_id: str,
        evidence_reference: str,
        mandal: str = "",
        village: str = "",
    ) -> dict[str, Any]:
        if not reviewer_id.strip():
            raise ValueError("reviewer_id is required")
        area_m2 = self._validate_geom_wkt(geom_wkt_6933)
        now = utc_now()
        with self._open() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """INSERT INTO annotations
                   (field_id, geom_wkt_6933, district, mandal, village, grid_cell_id,
                    reference_source, reference_resolution_m, reference_date, annotation_date,
                    reviewer_id, review_status, evidence_reference, training_eligible)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NEEDS_REVIEW', ?, 0)""",
                (
                    field_id, geom_wkt_6933, district, mandal, village, grid_cell_id,
                    reference_source, float(reference_resolution_m), reference_date, now,
                    reviewer_id, evidence_reference,
                ),
            )
            c.execute(
                "INSERT INTO annotation_audit_log (timestamp_utc, field_id, action, reviewer_id, detail_json) VALUES (?, ?, 'CREATE_DRAFT', ?, ?)",
                (now, field_id, reviewer_id, json.dumps({"area_m2": round(area_m2, 2), "status": "NEEDS_REVIEW"})),
            )
            c.execute("COMMIT")
        return self.get(field_id)

    def edit_draft(self, field_id: str, reviewer_id: str, geom_wkt_6933: str) -> dict[str, Any]:
        rec = self.get(field_id)
        if rec is None:
            raise KeyError(f"Annotation not found: {field_id}")
        if rec["review_status"] == "VERIFIED":
            raise PermissionError("Cannot edit a VERIFIED annotation")
        area_m2 = self._validate_geom_wkt(geom_wkt_6933)
        now = utc_now()
        with self._open() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                "UPDATE annotations SET geom_wkt_6933=?, annotation_date=?, reviewer_id=?, training_eligible=0 WHERE field_id=?",
                (geom_wkt_6933, now, reviewer_id, field_id),
            )
            c.execute(
                "INSERT INTO annotation_audit_log (timestamp_utc, field_id, action, reviewer_id, detail_json) VALUES (?, ?, 'EDIT_DRAFT', ?, ?)",
                (now, field_id, reviewer_id, json.dumps({"area_m2": round(area_m2, 2)})),
            )
            c.execute("COMMIT")
        return self.get(field_id)

    def delete_draft(self, field_id: str, reviewer_id: str) -> bool:
        rec = self.get(field_id)
        if rec is None:
            return False
        if rec["review_status"] == "VERIFIED":
            raise PermissionError("Cannot delete a VERIFIED annotation")
        now = utc_now()
        with self._open() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM annotations WHERE field_id=?", (field_id,))
            c.execute(
                "INSERT INTO annotation_audit_log (timestamp_utc, field_id, action, reviewer_id, detail_json) VALUES (?, ?, 'DELETE_DRAFT', ?, ?)",
                (now, field_id, reviewer_id, json.dumps({"previous_status": rec["review_status"]})),
            )
            c.execute("COMMIT")
        return True

    def submit_human_review(
        self,
        field_id: str,
        reviewer_id: str,
        new_status: str,
        positional_confidence: str = "HIGH",
        boundary_quality: str = "CLEAN",
        qa_approved: bool = False,
    ) -> dict[str, Any]:
        if new_status not in VALID_STATUSES:
            raise ValueError(f"Invalid review_status: {new_status}")
        if not reviewer_id.strip():
            raise ValueError("Human reviewer_id is required for review")
        rec = self.get(field_id)
        if rec is None:
            raise KeyError(f"Annotation not found: {field_id}")
        self._validate_geom_wkt(rec["geom_wkt_6933"])

        # Sentinel-2 10m alone is NOT authoritative sub-meter boundary evidence
        is_submeter_or_gps = (float(rec["reference_resolution_m"]) <= 5.0)
        training_ok = int(new_status == "VERIFIED" and qa_approved and is_submeter_or_gps)
        now = utc_now()
        with self._open() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """UPDATE annotations
                   SET review_status=?, positional_confidence=?, boundary_quality=?,
                       reviewer_id=?, annotation_date=?, training_eligible=?
                   WHERE field_id=?""",
                (new_status, positional_confidence, boundary_quality, reviewer_id, now, training_ok, field_id),
            )
            c.execute(
                "INSERT INTO annotation_audit_log (timestamp_utc, field_id, action, reviewer_id, detail_json) VALUES (?, ?, 'HUMAN_REVIEW', ?, ?)",
                (now, field_id, reviewer_id, json.dumps({"new_status": new_status, "qa_approved": qa_approved, "training_eligible": bool(training_ok)})),
            )
            c.execute("COMMIT")
        return self.get(field_id)

    def get(self, field_id: str) -> dict[str, Any] | None:
        with self._open() as c:
            row = c.execute("SELECT * FROM annotations WHERE field_id=?", (field_id,)).fetchone()
            return dict(row) if row else None

    def get_audit_log(self, field_id: str | None = None) -> list[dict[str, Any]]:
        with self._open() as c:
            if field_id:
                rows = c.execute("SELECT * FROM annotation_audit_log WHERE field_id=? ORDER BY log_id", (field_id,)).fetchall()
            else:
                rows = c.execute("SELECT * FROM annotation_audit_log ORDER BY log_id").fetchall()
            return [dict(r) for r in rows]
