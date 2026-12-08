"""TASK 359 / TASK 361 — Unified Andhra Pradesh Statewide Optical Acquisition Engine.

Manages all 6,855 remaining cell-window combinations across the 1,872-cell AP
statewide grid through a single transactional SQLite queue, thread-safe 75 GB
storage reservation & startup reconciliation ledger, in-memory auto-refreshing
credential provider, paginated MGRS-grouped STAC scheduler, atomic WarpedVRT/QA
processor, and production live-worker interfaces (tested offline with mocks).

Task 361 Remediations Applied:
  A. Live worker architecture interfaces (pystac_client, PC signing, WarpedVRT
     streaming, 6-band + SCL masking, 401/403 force-refresh retry, max_retries -> FAILED).
  B. recover_abandoned_jobs() includes VALIDATING and releases reservations once.
  C. StorageLedger startup disk reconciliation + orphan .tmp detection (non-destructive)
     + uncertain-accounting block guard.
  D. Explicit ALLOWED_TRANSITIONS state-machine enforcement + rowcount == 1 guard.
  E. Deterministic SQLite connection closure via _open_conn() context manager.
  F. Extended redact_secrets() for sig=, se=, SAS query strings, signed URLs,
     and Authorization headers.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

import numpy as np
import rasterio
from rasterio.transform import from_bounds

WINDOWS_DATE_RANGES = {
    "W1": "2024-07-01T00:00:00Z/2024-08-31T23:59:59Z",
    "W2": "2024-09-01T00:00:00Z/2024-10-31T23:59:59Z",
    "W3": "2024-11-01T00:00:00Z/2024-12-31T23:59:59Z",
    "W4": "2025-01-01T00:00:00Z/2025-02-28T23:59:59Z",
}
REQUIRED_ASSETS = ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")
SPECTRAL_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")
VALID_SCL_CLASSES = (4, 5, 6, 7, 11)
NODATA_U16 = 65535
VALID_THRESHOLD_PCT = 80.0

VALID_STATUSES = {
    "PENDING", "METADATA_READY", "RESERVED", "DOWNLOADING", "PROCESSING",
    "VALIDATING", "COMPLETE_VALIDATED", "PARTIAL", "RETRY_PENDING",
    "FAILED", "BLOCKED_STORAGE",
}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"METADATA_READY", "RESERVED", "DOWNLOADING", "BLOCKED_STORAGE", "FAILED"},
    "METADATA_READY": {"RESERVED", "BLOCKED_STORAGE", "RETRY_PENDING", "FAILED"},
    "RESERVED": {"DOWNLOADING", "RETRY_PENDING", "BLOCKED_STORAGE", "FAILED", "COMPLETE_VALIDATED", "PARTIAL"},
    "DOWNLOADING": {"PROCESSING", "RETRY_PENDING", "FAILED"},
    "PROCESSING": {"VALIDATING", "RETRY_PENDING", "FAILED"},
    "VALIDATING": {"COMPLETE_VALIDATED", "PARTIAL", "RETRY_PENDING", "FAILED"},
    "RETRY_PENDING": {"METADATA_READY", "RESERVED", "DOWNLOADING", "BLOCKED_STORAGE", "FAILED"},
    "BLOCKED_STORAGE": {"PENDING", "RETRY_PENDING", "RESERVED", "FAILED"},
    "PARTIAL": {"RETRY_PENDING", "METADATA_READY", "RESERVED"},
    "FAILED": {"RETRY_PENDING"},
    "COMPLETE_VALIDATED": set(),
}

DEFAULT_CONFIG = {
    "hard_storage_ceiling_bytes": 120_000_000_000,
    "default_per_job_reservation_bytes": 15_000_000,
    "sas_refresh_interval_seconds": 1800,
    "sas_expiry_buffer_seconds": 300,
    "worker_concurrency": 4,
    "max_retries_per_window": 3,
    "valid_pixel_threshold_pct": 80.0,
    "output_crs": "EPSG:6933",
    "output_res_m": 10.0,
    "output_dims": [1000, 1000],
    "nodata_uint16": 65535,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def redact_secrets(msg: str) -> str:
    """Redact SAS query strings, signed URLs, sig=/se= params, and Auth headers."""
    text = str(msg)
    # 1. URL query strings (e.g. https://...tif?se=...&sig=...)
    text = re.sub(r"\?[^'\s\"\)\]]+", "?[REDACTED]", text)
    # 2. Authorization headers (Bearer / Basic / raw tokens)
    text = re.sub(
        r"(?i)(authorization\s*[:=]\s*)(?:bearer\s+|basic\s+)?[^\s,;'\"]+",
        r"\1[REDACTED]",
        text,
    )
    # 3. Bare SAS / token key-value pairs (sig=, se=, st=, sp=, sv=, sr=, token=, api_key=)
    text = re.sub(
        r"(?i)\b(sig|se|st|sp|sv|sr|token|api_key|apikey|access_token)=[^&\s,;'\"]+",
        r"\1=[REDACTED]",
        text,
    )
    return text


class AuthFailureError(RuntimeError):
    """Raised when an asset read or signing call fails with HTTP 401/403."""

    def __init__(self, status_code: int, message: str = ""):
        self.status_code = int(status_code)
        super().__init__(redact_secrets(f"HTTP {self.status_code}: {message}"))


class StatewideQueue:
    """Authoritative SQLite transactional queue for all 6,855 remaining combinations."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    @contextmanager
    def _open_conn(self) -> Iterator[sqlite3.Connection]:
        conn = self._conn()
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._open_conn() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS queue_jobs (
                    cell_id TEXT NOT NULL,
                    window TEXT NOT NULL,
                    date_range TEXT NOT NULL,
                    gpkg_cell_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    candidate_granules_json TEXT DEFAULT '[]',
                    required_assets TEXT DEFAULT 'B02,B03,B04,B08,B11,B12,SCL',
                    est_storage_bytes INTEGER DEFAULT 15000000,
                    reserved_bytes INTEGER DEFAULT 0,
                    attempt_count INTEGER DEFAULT 0,
                    last_error TEXT DEFAULT '',
                    checkpoint_utc TEXT NOT NULL,
                    mgrs_group TEXT DEFAULT '',
                    valid_pixel_pct REAL DEFAULT -1.0,
                    PRIMARY KEY (cell_id, window)
                )
            """)

    def load_from_task357_csv(self, cw_csv: Path, est_bytes: int = 15_000_000) -> dict[str, int]:
        """Load all remaining (needs_acquisition=True) combinations cleanly."""
        already_complete = 0
        total_rows = 0
        cells = set()
        now = utc_now()
        with cw_csv.open("r", encoding="utf-8", newline="") as f:
            reader = list(csv.DictReader(f))
        with self._lock, self._open_conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                for r in reader:
                    total_rows += 1
                    cells.add(r["cell_id"])
                    if r["needs_acquisition"] != "True":
                        already_complete += 1
                        continue
                    c.execute(
                        """INSERT OR IGNORE INTO queue_jobs
                           (cell_id, window, date_range, gpkg_cell_id, status, est_storage_bytes, checkpoint_utc)
                           VALUES (?, ?, ?, ?, 'PENDING', ?, ?)""",
                        (r["cell_id"], r["window"], WINDOWS_DATE_RANGES[r["window"]], r["gpkg_cell_id"], est_bytes, now),
                    )
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
        return {
            "total_combinations": total_rows,
            "unique_cells": len(cells),
            "already_complete": already_complete,
            "remaining_loaded": self.count_jobs(),
        }

    def insert_job(self, cell_id: str, window: str, gpkg_cell_id: str, est_bytes: int = 15_000_000) -> bool:
        """Strictly reject duplicate (cell_id, window) entries."""
        with self._lock, self._open_conn() as c:
            try:
                c.execute("BEGIN IMMEDIATE")
                c.execute(
                    """INSERT INTO queue_jobs
                       (cell_id, window, date_range, gpkg_cell_id, status, est_storage_bytes, checkpoint_utc)
                       VALUES (?, ?, ?, ?, 'PENDING', ?, ?)""",
                    (cell_id, window, WINDOWS_DATE_RANGES[window], gpkg_cell_id, est_bytes, utc_now()),
                )
                c.execute("COMMIT")
                return True
            except sqlite3.IntegrityError:
                c.execute("ROLLBACK")
                return False

    def count_jobs(self, status: str | None = None) -> int:
        with self._open_conn() as c:
            if status is None:
                return c.execute("SELECT COUNT(*) FROM queue_jobs").fetchone()[0]
            return c.execute("SELECT COUNT(*) FROM queue_jobs WHERE status=?", (status,)).fetchone()[0]

    def get_job(self, cell_id: str, window: str) -> dict | None:
        with self._open_conn() as c:
            row = c.execute("SELECT * FROM queue_jobs WHERE cell_id=? AND window=?", (cell_id, window)).fetchone()
            return dict(row) if row else None

    def transition(
        self,
        cell_id: str,
        window: str,
        new_status: str,
        reserved_bytes: int | None = None,
        error: str | None = None,
        valid_pct: float | None = None,
        inc_attempt: bool = False,
        granules: list[str] | None = None,
        mgrs_group: str | None = None,
        expected_status: str | None = None,
    ) -> None:
        """Enforce legal state transitions and verify rowcount == 1."""
        if new_status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {new_status}")
        with self._lock, self._open_conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                row = c.execute(
                    "SELECT status FROM queue_jobs WHERE cell_id=? AND window=?",
                    (cell_id, window),
                ).fetchone()
                if row is None:
                    raise KeyError(f"Job not found: ({cell_id}, {window})")
                cur_status = row["status"]
                if expected_status is not None and cur_status != expected_status:
                    raise ValueError(
                        f"Concurrent state mismatch for ({cell_id}, {window}): "
                        f"expected {expected_status}, found {cur_status}"
                    )
                if cur_status != new_status and new_status not in ALLOWED_TRANSITIONS.get(cur_status, set()):
                    raise ValueError(
                        f"Illegal state transition for ({cell_id}, {window}): {cur_status} -> {new_status}"
                    )

                sets = ["status=?", "checkpoint_utc=?"]
                vals: list[Any] = [new_status, utc_now()]
                if reserved_bytes is not None:
                    sets.append("reserved_bytes=?")
                    vals.append(reserved_bytes)
                if error is not None:
                    sets.append("last_error=?")
                    vals.append(redact_secrets(error))
                if valid_pct is not None:
                    sets.append("valid_pixel_pct=?")
                    vals.append(valid_pct)
                if inc_attempt:
                    sets.append("attempt_count=attempt_count+1")
                if granules is not None:
                    sets.append("candidate_granules_json=?")
                    vals.append(json.dumps(granules))
                if mgrs_group is not None:
                    sets.append("mgrs_group=?")
                    vals.append(mgrs_group)
                vals.extend([cell_id, window, cur_status])
                cur = c.execute(
                    f"UPDATE queue_jobs SET {', '.join(sets)} WHERE cell_id=? AND window=? AND status=?",
                    vals,
                )
                if cur.rowcount != 1:
                    raise RuntimeError(
                        f"Expected rowcount==1 for ({cell_id}, {window}), got {cur.rowcount}"
                    )
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise

    def recover_abandoned_jobs(self) -> int:
        """Detect abandoned RESERVED/DOWNLOADING/PROCESSING/VALIDATING jobs and reset to RETRY_PENDING."""
        with self._lock, self._open_conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                cur = c.execute(
                    """UPDATE queue_jobs
                       SET status='RETRY_PENDING', reserved_bytes=0, last_error='RECOVERED_AFTER_INTERRUPTION', checkpoint_utc=?
                       WHERE status IN ('RESERVED', 'DOWNLOADING', 'PROCESSING', 'VALIDATING')""",
                    (utc_now(),),
                )
                n = cur.rowcount
                c.execute("COMMIT")
                return n
            except Exception:
                c.execute("ROLLBACK")
                raise

    def total_reserved_bytes(self) -> int:
        with self._open_conn() as c:
            val = c.execute("SELECT COALESCE(SUM(reserved_bytes), 0) FROM queue_jobs").fetchone()[0]
            return int(val)

    def export_audit_jsonl(self, out_path: Path, limit: int = 100) -> int:
        with self._open_conn() as c:
            rows = c.execute("SELECT * FROM queue_jobs LIMIT ?", (limit,)).fetchall()
        with out_path.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(dict(r)) + "\n")
        return len(rows)


class StorageLedger:
    """Thread-safe 75 GB storage reservation, startup reconciliation, and hard-stop enforcer."""

    def __init__(
        self,
        queue: StatewideQueue,
        hard_ceiling_bytes: int,
        initial_used_bytes: int = 0,
        project_root: Path | None = None,
    ):
        self.queue = queue
        self.hard_ceiling_bytes = hard_ceiling_bytes
        self.used_bytes = initial_used_bytes
        self.project_root = Path(project_root) if project_root is not None else None
        self.accounting_uncertain: bool = False
        self.orphan_tmp_files: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def reconcile_on_startup(self, scan_dir: Path | None = None) -> dict[str, Any]:
        """Re-measure disk usage, detect orphan .tmp files (non-destructively), and reconcile reservations."""
        target = Path(scan_dir) if scan_dir is not None else self.project_root
        with self._lock:
            if target is None or not target.exists():
                self.accounting_uncertain = True
                return {
                    "reconciled": False,
                    "accounting_uncertain": True,
                    "measured_used_bytes": self.used_bytes,
                    "persisted_reserved_bytes": self.queue.total_reserved_bytes(),
                    "orphan_tmp_files": [],
                }
            try:
                measured_bytes = 0
                orphans: list[dict[str, Any]] = []
                for p in target.rglob("*"):
                    if not p.is_file():
                        continue
                    sz = p.stat().st_size
                    if p.name.endswith(".tmp"):
                        orphans.append({"path": str(p), "bytes": sz})
                    else:
                        measured_bytes += sz
                self.used_bytes = measured_bytes
                self.orphan_tmp_files = orphans
                self.accounting_uncertain = False
                persisted_reserved = self.queue.total_reserved_bytes()
                return {
                    "reconciled": True,
                    "accounting_uncertain": False,
                    "measured_used_bytes": measured_bytes,
                    "persisted_reserved_bytes": persisted_reserved,
                    "orphan_tmp_count": len(orphans),
                    "orphan_tmp_bytes": sum(o["bytes"] for o in orphans),
                    "orphan_tmp_files": orphans,
                    "effective_committed_bytes": measured_bytes + persisted_reserved,
                    "headroom_bytes": self.hard_ceiling_bytes - (measured_bytes + persisted_reserved),
                }
            except OSError:
                self.accounting_uncertain = True
                return {
                    "reconciled": False,
                    "accounting_uncertain": True,
                    "measured_used_bytes": self.used_bytes,
                    "persisted_reserved_bytes": self.queue.total_reserved_bytes(),
                    "orphan_tmp_files": [],
                }

    def reserve(self, cell_id: str, window: str, reserve_bytes: int) -> bool:
        with self._lock:
            if self.accounting_uncertain:
                self.queue.transition(
                    cell_id, window, "BLOCKED_STORAGE", reserved_bytes=0, error="STORAGE_ACCOUNTING_UNCERTAIN"
                )
                return False
            reserved_now = self.queue.total_reserved_bytes()
            if self.used_bytes + reserved_now + reserve_bytes > self.hard_ceiling_bytes:
                self.queue.transition(
                    cell_id, window, "BLOCKED_STORAGE", reserved_bytes=0, error="HARD_CEILING_REACHED"
                )
                return False
            self.queue.transition(cell_id, window, "RESERVED", reserved_bytes=reserve_bytes)
            return True

    def release(
        self,
        cell_id: str,
        window: str,
        actual_written_bytes: int,
        final_status: str,
        valid_pct: float = -1.0,
    ) -> None:
        with self._lock:
            self.used_bytes += max(0, actual_written_bytes)
            self.queue.transition(cell_id, window, final_status, reserved_bytes=0, valid_pct=valid_pct)


class CredentialProvider:
    """Thread-safe in-memory SAS credential lifecycle manager (never logs/persists secrets)."""

    def __init__(
        self,
        fetch_fn: Callable[[], tuple[str, float]],
        clock_fn: Callable[[], float] = time.time,
        refresh_interval_s: float = 1800.0,
        expiry_buffer_s: float = 300.0,
    ):
        self._fetch_fn = fetch_fn
        self._clock_fn = clock_fn
        self._refresh_interval_s = refresh_interval_s
        self._expiry_buffer_s = expiry_buffer_s
        self._lock = threading.Lock()
        self._token: str | None = None
        self._minted_at: float = 0.0
        self._expires_at: float = 0.0
        self.refresh_count: int = 0

    def get_token(self, force_refresh: bool = False) -> str:
        with self._lock:
            now = self._clock_fn()
            needs_refresh = (
                force_refresh
                or self._token is None
                or (now - self._minted_at) >= self._refresh_interval_s
                or (self._expires_at - now) <= self._expiry_buffer_s
            )
            if needs_refresh:
                tok, exp = self._fetch_fn()
                self._token = tok
                self._minted_at = now
                self._expires_at = exp
                self.refresh_count += 1
            return self._token


class STACDiscoveryScheduler:
    """Paginated STAC discovery, deduplication, and MGRS-grouped reuse scheduler."""

    @staticmethod
    def paginate_and_deduplicate(fetch_page_fn: Callable[[str | None], dict]) -> list[dict]:
        seen = set()
        results = []
        token = None
        while True:
            page = fetch_page_fn(token)
            for feat in page.get("features", []):
                sid = feat["id"]
                if sid not in seen:
                    seen.add(sid)
                    results.append(feat)
            token = page.get("next_token")
            if not token:
                break
        return results

    @staticmethod
    def schedule_by_mgrs(jobs_with_granules: list[dict]) -> tuple[list[dict], int]:
        """Group jobs by MGRS tile and count shared-granule reuse savings."""
        ordered = sorted(jobs_with_granules, key=lambda x: (x["window"], x["mgrs_tile"], x["cell_id"]))
        total_refs = sum(len(x["granules"]) for x in ordered)
        unique_granules = len({g for x in ordered for g in x["granules"]})
        avoided_downloads = max(0, total_refs - unique_granules)
        return ordered, avoided_downloads


class LiveAcquisitionWorker:
    """Production worker interface for STAC discovery, PC signing, WarpedVRT streaming, and 401/403 retry.

    All network/I/O dependencies are injectable so the full worker lifecycle can be
    rigorously unit-tested offline using mocks with zero network calls.
    """

    def __init__(
        self,
        queue: StatewideQueue,
        ledger: StorageLedger,
        credential_provider: CredentialProvider,
        stac_fetch_page_fn: Callable[[str, str, str | None], dict],
        sign_asset_fn: Callable[[str, str], str],
        vrt_stream_fn: Callable[[dict[str, str], tuple[float, float, float, float]], dict[str, np.ndarray]],
        max_retries_per_window: int = 3,
        reserve_bytes: int = 15_000_000,
    ):
        self.queue = queue
        self.ledger = ledger
        self.credential_provider = credential_provider
        self.stac_fetch_page_fn = stac_fetch_page_fn
        self.sign_asset_fn = sign_asset_fn
        self.vrt_stream_fn = vrt_stream_fn
        self.max_retries_per_window = max_retries_per_window
        self.reserve_bytes = reserve_bytes

    def discover_and_sign_assets(self, cell_id: str, window: str, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Run paginated STAC discovery and sign required 6-band + SCL asset hrefs."""
        scenes = STACDiscoveryScheduler.paginate_and_deduplicate(
            lambda tok: self.stac_fetch_page_fn(cell_id, window, tok)
        )
        token = self.credential_provider.get_token(force_refresh=force_refresh)
        signed_scenes = []
        for sc in scenes:
            assets = sc.get("assets", {})
            if not all(b in assets for b in REQUIRED_ASSETS):
                continue
            signed_hrefs = {b: self.sign_asset_fn(assets[b]["href"], token) for b in REQUIRED_ASSETS}
            signed_scenes.append({"id": sc["id"], "signed_assets": signed_hrefs})
        return signed_scenes

    @staticmethod
    def apply_scl_mask_and_composite(scene_arrays: list[dict[str, np.ndarray]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Apply SCL valid-class masking across scenes and compute per-pixel median composite."""
        if not scene_arrays:
            raise ValueError("No scene arrays provided for compositing")
        first_b02 = scene_arrays[0]["B02"]
        h, w = first_b02.shape
        obs_count = np.zeros((h, w), dtype=np.uint8)
        stack = {b: [] for b in SPECTRAL_BANDS}

        for arrs in scene_arrays:
            scl = arrs["SCL"]
            valid_scl = np.isin(scl, VALID_SCL_CLASSES)
            obs_count += valid_scl.astype(np.uint8)
            for b in SPECTRAL_BANDS:
                band = arrs[b].astype(np.float32)
                band = np.where(valid_scl & (arrs[b] != NODATA_U16), band, np.nan)
                stack[b].append(band)

        comp = np.full((6, h, w), NODATA_U16, dtype=np.uint16)
        for i, b in enumerate(SPECTRAL_BANDS):
            stacked = np.stack(stack[b], axis=0)
            with np.errstate(all="ignore"):
                med = np.nanmedian(stacked, axis=0)
            finite = np.isfinite(med)
            comp[i, finite] = np.clip(np.rint(med[finite]), 0, 65534).astype(np.uint16)

        valid_mask = np.all(comp != NODATA_U16, axis=0).astype(np.uint8)
        return comp, valid_mask, obs_count

    def process_job(
        self,
        cell_id: str,
        window: str,
        bounds_6933: tuple[float, float, float, float],
        out_dir: Path,
    ) -> dict[str, Any]:
        """Execute one cell-window job with 401/403 force-refresh retry and max_retries -> FAILED."""
        job = self.queue.get_job(cell_id, window)
        if job is None:
            raise KeyError(f"Job not found: ({cell_id}, {window})")
        if job["status"] == "PENDING":
            self.queue.transition(cell_id, window, "METADATA_READY")

        if not self.ledger.reserve(cell_id, window, self.reserve_bytes):
            return {"status": "BLOCKED_STORAGE", "attempts": job["attempt_count"]}

        force_refresh = False
        while True:
            self.queue.transition(cell_id, window, "DOWNLOADING", inc_attempt=True)
            cur_attempts = self.queue.get_job(cell_id, window)["attempt_count"]
            try:
                signed_scenes = self.discover_and_sign_assets(cell_id, window, force_refresh=force_refresh)
                if not signed_scenes:
                    raise RuntimeError("No complete 7-asset scenes discovered")

                scene_arrays = [
                    self.vrt_stream_fn(sc["signed_assets"], bounds_6933) for sc in signed_scenes
                ]
                self.queue.transition(cell_id, window, "PROCESSING")
                comp, vmask, obs_cnt = self.apply_scl_mask_and_composite(scene_arrays)

                self.queue.transition(cell_id, window, "VALIDATING")
                res = atomic_write_arrays_and_validate(out_dir, cell_id, window, comp, vmask, obs_cnt, bounds_6933)
                self.ledger.release(cell_id, window, res["bytes"], res["status"], res["valid_pct"])
                return {"status": res["status"], "valid_pct": res["valid_pct"], "attempts": cur_attempts, "bytes": res["bytes"]}

            except AuthFailureError as exc:
                if cur_attempts >= self.max_retries_per_window:
                    self.queue.transition(cell_id, window, "FAILED", reserved_bytes=0, error=str(exc))
                    return {"status": "FAILED", "attempts": cur_attempts, "error": redact_secrets(str(exc))}
                self.queue.transition(cell_id, window, "RETRY_PENDING", error=str(exc))
                force_refresh = True
                continue

            except Exception as exc:
                if cur_attempts >= self.max_retries_per_window:
                    self.queue.transition(cell_id, window, "FAILED", reserved_bytes=0, error=str(exc))
                    return {"status": "FAILED", "attempts": cur_attempts, "error": redact_secrets(str(exc))}
                self.queue.transition(cell_id, window, "RETRY_PENDING", error=str(exc))
                continue


def atomic_write_arrays_and_validate(
    out_dir: Path,
    cell_id: str,
    window: str,
    spec: np.ndarray,
    vmask: np.ndarray,
    obs_cnt: np.ndarray,
    bounds_6933: tuple[float, float, float, float],
) -> dict[str, Any]:
    """Atomic .tif.tmp -> .tif write + independent disk QA enforcing >=80% threshold."""
    out_dir.mkdir(parents=True, exist_ok=True)
    _, height, width = spec.shape
    sp = out_dir / f"{cell_id}_{window}_6band_uint16_EPSG6933_10m.tif"
    qp = out_dir / f"{cell_id}_{window}_qa_valid_mask_EPSG6933_10m.tif"
    sp_tmp = out_dir / f"{sp.name}.tmp"
    qp_tmp = out_dir / f"{qp.name}.tmp"

    tf = from_bounds(*bounds_6933, width, height)
    with rasterio.open(
        sp_tmp, "w", driver="GTiff", height=height, width=width, count=6,
        dtype="uint16", crs="EPSG:6933", transform=tf, nodata=NODATA_U16, compress="deflate",
    ) as dst:
        dst.write(spec)
        dst.descriptions = SPECTRAL_BANDS
    sp_tmp.replace(sp)

    with rasterio.open(
        qp_tmp, "w", driver="GTiff", height=height, width=width, count=2,
        dtype="uint8", crs="EPSG:6933", transform=tf, compress="deflate",
    ) as dst:
        dst.write(vmask, 1)
        dst.write(obs_cnt, 2)
        dst.descriptions = ("valid_mask_0_1", "valid_obs_count")
    qp_tmp.replace(qp)

    with rasterio.open(sp) as ds_s, rasterio.open(qp) as ds_q:
        s_disk = ds_s.read()
        q1_disk = ds_q.read(1)
    all_v = np.all(s_disk != NODATA_U16, axis=0)
    cons_pct = float(np.mean(all_v == (q1_disk == 1)) * 100.0)
    valid_pct = round(float(all_v.mean() * 100.0), 2)
    status = "COMPLETE_VALIDATED" if valid_pct >= VALID_THRESHOLD_PCT else "PARTIAL"
    return {
        "spectral_path": str(sp),
        "qa_path": str(qp),
        "bytes": sp.stat().st_size + qp.stat().st_size,
        "valid_pct": valid_pct,
        "consistency_pct": cons_pct,
        "status": status,
    }


def atomic_write_and_validate_synthetic(
    out_dir: Path,
    cell_id: str,
    window: str,
    valid_fraction: float,
    size: int = 32,
) -> dict:
    """Atomic .tif.tmp -> .tif write + independent disk QA enforcing >=80% threshold."""
    n_px = size * size
    n_valid = int(round(n_px * valid_fraction))
    flat_mask = np.zeros(n_px, dtype=np.uint8)
    flat_mask[:n_valid] = 1
    vmask = flat_mask.reshape((size, size))
    obs_cnt = vmask.copy()
    spec = np.full((6, size, size), NODATA_U16, dtype=np.uint16)
    spec[:, vmask == 1] = 2500
    return atomic_write_arrays_and_validate(
        out_dir, cell_id, window, spec, vmask, obs_cnt, (0.0, 0.0, float(size * 10), float(size * 10))
    )
