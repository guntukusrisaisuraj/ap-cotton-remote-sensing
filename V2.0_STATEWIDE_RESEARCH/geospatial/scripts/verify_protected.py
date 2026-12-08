"""Verify V1.0 protected files against deployment/protected_hashes_baseline.tsv.

Strictly read-only verifier inside V2.0_STATEWIDE_RESEARCH:
- Reads the original baseline manifest (`deployment/protected_hashes_baseline.tsv`).
- Resolves protected file paths against the verified project root.
- Computes genuine SHA-256 checksums using `hashlib.sha256()`.
- Reports total entries, matched files, mismatches, missing files, and malformed entries.
- Never modifies protected files or the manifest, and never generates a replacement baseline.
- Exits with code 0 only if the manifest is valid, non-empty, has 0 malformed entries,
  0 missing files, and 0 SHA-256 or byte-size mismatches. Otherwise exits with non-zero code.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Tuple


V2_ROOT: Path = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT: Path = V2_ROOT.parent
DEFAULT_MANIFEST_PATH: Path = PROJECT_ROOT / "deployment" / "protected_hashes_baseline.tsv"

HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Calculate genuine 64-character hex SHA-256 digest of a file using hashlib.sha256()."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def resolve_protected_path(raw_path_str: str, project_root: Path) -> Path:
    """Resolve a manifest path string against project_root if relative, or directly if absolute."""
    candidate = Path(raw_path_str.strip())
    if candidate.is_absolute():
        return candidate
    return (project_root / candidate).resolve()


def verify_protected_manifest(
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    project_root: Path = PROJECT_ROOT,
) -> Tuple[int, Dict[str, Any]]:
    """Verify all entries in the protected baseline manifest.

    Returns:
        (exit_code, report_dict)
    """
    timestamp_utc = datetime.now(timezone.utc).isoformat()
    report: Dict[str, Any] = {
        "timestamp_utc": timestamp_utc,
        "project_root": str(project_root),
        "v2_root": str(V2_ROOT),
        "manifest_path": str(manifest_path),
        "manifest_exists": False,
        "total_entries": 0,
        "matched_files": 0,
        "mismatched_files": 0,
        "missing_files": 0,
        "malformed_entries": 0,
        "status": "BLOCKED",
        "malformed_details": [],
        "missing_details": [],
        "mismatch_details": [],
    }

    if not project_root.is_dir():
        report["error"] = f"Project root directory does not exist: {project_root}"
        return 2, report

    if not manifest_path.is_file():
        report["error"] = f"Protected baseline manifest not found: {manifest_path}"
        return 2, report

    report["manifest_exists"] = True
    try:
        raw_text = manifest_path.read_text(encoding="utf-8-sig")
    except Exception as exc:
        report["error"] = f"Failed to read manifest {manifest_path}: {exc}"
        return 2, report

    lines = [line for line in raw_text.splitlines() if line.strip()]
    if not lines:
        report["error"] = f"Protected baseline manifest is empty: {manifest_path}"
        return 2, report

    report["total_entries"] = len(lines)

    for line_no, raw_line in enumerate(lines, start=1):
        parts = raw_line.split("\t")
        if len(parts) != 3:
            report["malformed_entries"] += 1
            report["malformed_details"].append(
                {
                    "line_number": line_no,
                    "reason": f"Expected 3 tab-separated columns (sha256, size_bytes, path); got {len(parts)}",
                    "raw_line": raw_line,
                }
            )
            continue

        expected_sha_raw, expected_size_raw, raw_target_path = (
            parts[0].strip(),
            parts[1].strip(),
            parts[2].strip(),
        )

        if not HEX64_RE.match(expected_sha_raw):
            report["malformed_entries"] += 1
            report["malformed_details"].append(
                {
                    "line_number": line_no,
                    "reason": f"Invalid 64-character hex SHA-256 digest: {expected_sha_raw!r}",
                    "raw_line": raw_line,
                }
            )
            continue

        try:
            expected_size = int(expected_size_raw)
            if expected_size < 0:
                raise ValueError("negative file size")
        except ValueError:
            report["malformed_entries"] += 1
            report["malformed_details"].append(
                {
                    "line_number": line_no,
                    "reason": f"Invalid integer byte size: {expected_size_raw!r}",
                    "raw_line": raw_line,
                }
            )
            continue

        if not raw_target_path:
            report["malformed_entries"] += 1
            report["malformed_details"].append(
                {
                    "line_number": line_no,
                    "reason": "Empty file path column",
                    "raw_line": raw_line,
                }
            )
            continue

        target_path = resolve_protected_path(raw_target_path, project_root)
        if not target_path.is_file():
            report["missing_files"] += 1
            report["missing_details"].append(
                {
                    "line_number": line_no,
                    "path": str(target_path),
                    "expected_sha256": expected_sha_raw.upper(),
                    "expected_size_bytes": expected_size,
                }
            )
            continue

        try:
            actual_size = int(target_path.stat().st_size)
            actual_sha = compute_sha256(target_path)
        except Exception as exc:
            report["mismatched_files"] += 1
            report["mismatch_details"].append(
                {
                    "line_number": line_no,
                    "path": str(target_path),
                    "reason": f"Error hashing file: {exc}",
                }
            )
            continue

        expected_sha = expected_sha_raw.upper()
        if actual_sha != expected_sha or actual_size != expected_size:
            report["mismatched_files"] += 1
            report["mismatch_details"].append(
                {
                    "line_number": line_no,
                    "path": str(target_path),
                    "expected_sha256": expected_sha,
                    "actual_sha256": actual_sha,
                    "expected_size_bytes": expected_size,
                    "actual_size_bytes": actual_size,
                }
            )
        else:
            report["matched_files"] += 1

    all_clean = (
        report["total_entries"] > 0
        and report["malformed_entries"] == 0
        and report["missing_files"] == 0
        and report["mismatched_files"] == 0
        and report["matched_files"] == report["total_entries"]
    )
    if all_clean:
        report["status"] = "VERIFIED"
        return 0, report

    report["status"] = "FAILED"
    return 1, report


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify protected V1.0 files against deployment/protected_hashes_baseline.tsv"
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to protected_hashes_baseline.tsv",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=PROJECT_ROOT,
        help="Path to project root directory",
    )
    args = parser.parse_args(argv)

    exit_code, report = verify_protected_manifest(
        manifest_path=args.manifest.resolve(),
        project_root=args.project_root.resolve(),
    )

    print("======================================================================")
    print("AP COTTON V2.0 - V1.0 PROTECTED BASELINE SHA-256 VERIFICATION")
    print("======================================================================")
    print(f"Timestamp (UTC)     : {report['timestamp_utc']}")
    print(f"Project Root        : {report['project_root']}")
    print(f"V2.0 Workspace      : {report['v2_root']}")
    print(f"Manifest Path       : {report['manifest_path']}")
    print(f"Manifest Exists     : {report['manifest_exists']}")
    print("----------------------------------------------------------------------")
    print(f"Total Entries       : {report['total_entries']}")
    print(f"Matched Files       : {report['matched_files']}")
    print(f"Mismatched Files    : {report['mismatched_files']}")
    print(f"Missing Files       : {report['missing_files']}")
    print(f"Malformed Entries   : {report['malformed_entries']}")
    print("----------------------------------------------------------------------")
    print(f"Verification Status : {report['status']}")
    if "error" in report:
        print(f"Error               : {report['error']}")
    for item in report["malformed_details"]:
        print(f"[MALFORMED] Line {item['line_number']}: {item['reason']}")
    for item in report["missing_details"]:
        print(f"[MISSING]   Line {item['line_number']}: {item['path']}")
    for item in report["mismatch_details"]:
        print(
            f"[MISMATCH]  Line {item['line_number']}: {item['path']} "
            f"(expected SHA256={item.get('expected_sha256')}, actual={item.get('actual_sha256')})"
        )
    print("======================================================================")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
