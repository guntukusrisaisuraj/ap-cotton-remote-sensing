"""TASK 390 — AP Cotton/Non-Cotton Ground-Truth Dataset Store, Two-Reviewer Workflow & Training Gate.

Strictly separate from the Task 381/388 U-Net field-boundary segmentation dataset.
Enforces:
- 5 distinct classes: COTTON, NON_COTTON, FALLOW, UNKNOWN, NEEDS_REVIEW
- Two distinct human reviewers (primary + independent)
- Conflicts -> NEEDS_REVIEW; missing evidence -> UNKNOWN
- NDVI/SAR-only evidence blocked from training_eligible=True
- Append-only crop_label_audit_log
- Training gate disabled when verified COTTON == 0 or NON_COTTON == 0
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

VALID_CROP_LABELS = {"COTTON", "NON_COTTON", "FALLOW", "UNKNOWN", "NEEDS_REVIEW"}
TRAINABLE_LABELS = {"COTTON", "NON_COTTON", "FALLOW"}
VALID_REVIEW_STATUSES = {"VERIFIED", "NEEDS_REVIEW", "UNKNOWN"}
NON_AUTHORITATIVE_SOURCES = {"NDVI_ONLY", "SAR_ONLY", "MODEL_PREDICTION", "PSEUDO_LABEL"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CottonGroundTruthStore:
    """Transactional SQLite store + append-only audit log for AP crop classification ground truth."""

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
                CREATE TABLE IF NOT EXISTS crop_labels (
                    annotation_id TEXT PRIMARY KEY,
                    field_id TEXT NOT NULL,
                    district TEXT NOT NULL,
                    mandal TEXT DEFAULT '',
                    spatial_block_id TEXT NOT NULL,
                    geometry_reference TEXT NOT NULL,
                    crop_label TEXT NOT NULL,
                    crop_season TEXT NOT NULL,
                    crop_year INTEGER NOT NULL,
                    observation_date TEXT NOT NULL,
                    reference_source TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL,
                    independent_reviewer_id TEXT DEFAULT '',
                    review_status TEXT NOT NULL,
                    confidence TEXT DEFAULT 'MEDIUM',
                    evidence_notes TEXT DEFAULT '',
                    training_eligible INTEGER NOT NULL DEFAULT 0
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS crop_label_audit_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    annotation_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                )
            """)

    def add_primary_label(
        self,
        annotation_id: str,
        field_id: str,
        district: str,
        spatial_block_id: str,
        geometry_reference: str,
        crop_label: str,
        crop_season: str,
        crop_year: int,
        observation_date: str,
        reference_source: str,
        provenance: str,
        reviewer_id: str,
        mandal: str = "",
        evidence_notes: str = "",
    ) -> dict[str, Any]:
        if crop_label not in VALID_CROP_LABELS:
            raise ValueError(f"Invalid crop_label: {crop_label}")
        if not reviewer_id.strip():
            raise ValueError("reviewer_id required")
        if not district.strip():
            raise ValueError("district is required")
        if not reference_source.strip() or not provenance.strip():
            raise ValueError("reference_source and provenance are required")
        try:
            datetime.fromisoformat(observation_date)
        except ValueError as exc:
            raise ValueError(f"Invalid ISO observation_date: {observation_date}") from exc
        now = utc_now()
        init_status = "UNKNOWN" if crop_label == "UNKNOWN" else "NEEDS_REVIEW"
        with self._open() as c:
            dup = c.execute(
                "SELECT annotation_id FROM crop_labels WHERE field_id=? AND crop_season=? AND crop_year=?",
                (field_id, crop_season, int(crop_year)),
            ).fetchone()
            if dup is not None:
                raise ValueError(f"Duplicate ground-truth record for ({field_id}, {crop_season}, {crop_year})")
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """INSERT INTO crop_labels
                   (annotation_id, field_id, district, mandal, spatial_block_id, geometry_reference,
                    crop_label, crop_season, crop_year, observation_date, reference_source, provenance,
                    reviewer_id, review_status, evidence_notes, training_eligible)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (
                    annotation_id, field_id, district, mandal, spatial_block_id, geometry_reference,
                    crop_label, crop_season, int(crop_year), observation_date, reference_source,
                    provenance, reviewer_id, init_status, evidence_notes,
                ),
            )
            c.execute(
                "INSERT INTO crop_label_audit_log (timestamp_utc, annotation_id, action, actor_id, detail_json) VALUES (?, ?, 'PRIMARY_LABEL', ?, ?)",
                (now, annotation_id, reviewer_id, json.dumps({"crop_label": crop_label, "status": init_status})),
            )
            c.execute("COMMIT")
        return self.get(annotation_id)

    def independent_verify(
        self,
        annotation_id: str,
        independent_reviewer_id: str,
        confirmed_label: str,
        confidence: str = "HIGH",
    ) -> dict[str, Any]:
        if confirmed_label not in VALID_CROP_LABELS:
            raise ValueError(f"Invalid confirmed_label: {confirmed_label}")
        rec = self.get(annotation_id)
        if rec is None:
            raise KeyError(f"Annotation not found: {annotation_id}")
        if not independent_reviewer_id.strip() or independent_reviewer_id.strip() == rec["reviewer_id"].strip():
            raise ValueError("Independent reviewer must be a distinct real human reviewer")

        now = utc_now()
        if confirmed_label == "UNKNOWN":
            final_label, final_status, eligible = "UNKNOWN", "UNKNOWN", 0
        elif confirmed_label != rec["crop_label"] or confirmed_label == "NEEDS_REVIEW":
            final_label, final_status, eligible = "NEEDS_REVIEW", "NEEDS_REVIEW", 0
        else:
            final_label = confirmed_label
            final_status = "VERIFIED"
            is_auth_src = rec["reference_source"].upper() not in NON_AUTHORITATIVE_SOURCES
            eligible = int(final_label in TRAINABLE_LABELS and is_auth_src)

        with self._open() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """UPDATE crop_labels
                   SET crop_label=?, independent_reviewer_id=?, review_status=?, confidence=?, training_eligible=?
                   WHERE annotation_id=?""",
                (final_label, independent_reviewer_id, final_status, confidence, eligible, annotation_id),
            )
            c.execute(
                "INSERT INTO crop_label_audit_log (timestamp_utc, annotation_id, action, actor_id, detail_json) VALUES (?, ?, 'INDEPENDENT_VERIFY', ?, ?)",
                (now, annotation_id, independent_reviewer_id, json.dumps({"confirmed_label": confirmed_label, "final_status": final_status, "training_eligible": bool(eligible)})),
            )
            c.execute("COMMIT")
        return self.get(annotation_id)

    def get(self, annotation_id: str) -> dict[str, Any] | None:
        with self._open() as c:
            r = c.execute("SELECT * FROM crop_labels WHERE annotation_id=?", (annotation_id,)).fetchone()
            return dict(r) if r else None

    def update_label(
        self,
        annotation_id: str,
        actor_id: str,
        crop_label: str | None = None,
        evidence_notes: str | None = None,
        reference_source: str | None = None,
    ) -> dict[str, Any]:
        """Update an unverified record while preserving full append-only audit history."""
        rec = self.get(annotation_id)
        if rec is None:
            raise KeyError(f"Annotation not found: {annotation_id}")
        if rec["review_status"] == "VERIFIED":
            raise PermissionError("Cannot update a VERIFIED ground-truth record")
        new_crop = crop_label if crop_label is not None else rec["crop_label"]
        if new_crop not in VALID_CROP_LABELS:
            raise ValueError(f"Invalid crop_label: {new_crop}")
        new_notes = evidence_notes if evidence_notes is not None else rec["evidence_notes"]
        new_src = reference_source if reference_source is not None else rec["reference_source"]
        now = utc_now()
        with self._open() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                "UPDATE crop_labels SET crop_label=?, evidence_notes=?, reference_source=?, training_eligible=0 WHERE annotation_id=?",
                (new_crop, new_notes, new_src, annotation_id),
            )
            c.execute(
                "INSERT INTO crop_label_audit_log (timestamp_utc, annotation_id, action, actor_id, detail_json) VALUES (?, ?, 'UPDATE_LABEL', ?, ?)",
                (now, annotation_id, actor_id, json.dumps({"crop_label": new_crop, "reference_source": new_src})),
            )
            c.execute("COMMIT")
        return self.get(annotation_id)

    def list_records(self, review_status: str | None = None, district: str | None = None) -> list[dict[str, Any]]:
        q = "SELECT * FROM crop_labels WHERE 1=1"
        params: list[Any] = []
        if review_status is not None:
            q += " AND review_status=?"
            params.append(review_status)
        if district is not None:
            q += " AND district=?"
            params.append(district)
        q += " ORDER BY annotation_id"
        with self._open() as c:
            return [dict(r) for r in c.execute(q, params).fetchall()]

    def get_audit_log(self, annotation_id: str | None = None) -> list[dict[str, Any]]:
        with self._open() as c:
            if annotation_id:
                rows = c.execute("SELECT * FROM crop_label_audit_log WHERE annotation_id=? ORDER BY log_id", (annotation_id,)).fetchall()
            else:
                rows = c.execute("SELECT * FROM crop_label_audit_log ORDER BY log_id").fetchall()
            return [dict(r) for r in rows]

    def get_class_distribution(self) -> dict[str, Any]:
        """Return exact counts, district-wise distribution, disagreements, and missing-evidence count."""
        rows = self.list_records()
        counts = {k: 0 for k in ("COTTON", "NON_COTTON", "FALLOW", "UNKNOWN", "NEEDS_REVIEW")}
        by_dist: dict[str, dict[str, int]] = {}
        verified = 0
        eligible = 0
        disagreements = 0
        missing_ev = 0
        for r in rows:
            lbl = r["crop_label"]
            counts[lbl] = counts.get(lbl, 0) + 1
            d = r["district"] or "UNSPECIFIED"
            by_dist.setdefault(d, {k: 0 for k in counts})
            by_dist[d][lbl] = by_dist[d].get(lbl, 0) + 1
            if r["review_status"] == "VERIFIED":
                verified += 1
            if r["training_eligible"] == 1:
                eligible += 1
            if r["review_status"] == "NEEDS_REVIEW" and r["independent_reviewer_id"]:
                disagreements += 1
            if not (r["provenance"] or "").strip() or (r["reference_source"] or "").upper() in NON_AUTHORITATIVE_SOURCES:
                missing_ev += 1
        return {
            "total_records": len(rows),
            "verified_records": verified,
            "unverified_records": len(rows) - verified,
            "class_counts": counts,
            "reviewer_disagreements": disagreements,
            "training_eligible_records": eligible,
            "missing_or_non_authoritative_evidence": missing_ev,
            "district_distribution": by_dist,
        }

    def export_verified_training_dataset(self, out_csv: Path) -> int:
        """Export ONLY review_status=='VERIFIED' AND training_eligible==1 records."""
        import csv as _csv
        rows = [
            r for r in self.list_records(review_status="VERIFIED")
            if r["training_eligible"] == 1 and r["crop_label"] in TRAINABLE_LABELS
        ]
        fields = [
            "annotation_id", "field_id", "district", "mandal", "spatial_block_id",
            "geometry_reference", "crop_label", "crop_season", "crop_year",
            "observation_date", "reference_source", "provenance",
            "reviewer_id", "independent_reviewer_id", "review_status", "training_eligible",
        ]
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        with out_csv.open("w", encoding="utf-8", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for r in rows:
                w.writerow({k: r[k] for k in fields})
        return len(rows)

    def check_training_gate(self) -> dict[str, Any]:
        with self._open() as c:
            rows = c.execute(
                "SELECT crop_label, COUNT(*) FROM crop_labels WHERE review_status='VERIFIED' AND training_eligible=1 GROUP BY crop_label"
            ).fetchall()
        counts = {r[0]: r[1] for r in rows}
        n_cot = counts.get("COTTON", 0)
        n_non = counts.get("NON_COTTON", 0)
        ready = (n_cot >= 10 and n_non >= 10)
        return {
            "training_enabled": ready,
            "verified_cotton": n_cot,
            "verified_non_cotton": n_non,
            "verified_fallow": counts.get("FALLOW", 0),
            "reason": "READY" if ready else "Training disabled: insufficient independently verified COTTON and NON_COTTON labels.",
        }
