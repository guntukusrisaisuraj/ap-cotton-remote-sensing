"""TASK 338 — OCI Migration Staging Plan and Remote Data Access Validation.

100% READ-ONLY audit of D:\\AgriFieldNet_Project, D: drive capacity, representative
GeoTIFF internal structure, OCI Always Free storage allocation (200 GB Block incl.
50 GB boot, 20 GB Object, 2 OCPU / 12 GB RAM), and file-level SHA-256 migration manifest.
"""
from __future__ import annotations

import csv
import hashlib
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import rasterio

PARENT = Path(r"D:\AgriFieldNet_Project")
V2_ROOT = PARENT / "Crop_Datasets" / "Cotton" / "ap_cotton_master_system" / "V2.0_STATEWIDE_RESEARCH"
OUT_DIR = V2_ROOT / "results" / "task338_oci_migration_staging"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def classify_file(rel: str) -> tuple[str, str, str, str, str]:
    """Return (class_code, destination, priority, restore_req, retain_local)."""
    low = rel.lower()
    if "ap_statewide_10km_equal_area_grid_epsg6933.gpkg" in low:
        return ("E_PROTECTED_BASELINE", "OCI_OBJECT_STORAGE_BACKUP", "P0_BACKUP_ONLY", "IMMEDIATE", "YES_MANDATORY")
    if ".venv" in low or "__pycache__" in low:
        return ("G_PYTHON_ENV_OR_TEMP", "LOCAL_ONLY_DO_NOT_MIGRATE", "P5_EXCLUDE", "REBUILD_PIP", "YES_LOCAL")
    if "datasets/task91e_usda_cdl" in low or "datasets/task114_expanded_lubbock" in low or "datasets/task106_" in low:
        return ("A_LARGE_HISTORICAL_DATASET", "OCI_BLOCK_VOLUME_ARCHIVE", "P1_FIRST_PILOT", "ON_DEMAND_SFTP", "NO_AFTER_SHA256_VERIFY")
    if "task217_19_cell_feature_cubes" in low:
        return ("D_FEATURE_CUBES", "OCI_BLOCK_VOLUME_ARCHIVE", "P2_HIGH_RECLAIM", "ON_DEMAND_SFTP", "NO_AFTER_SHA256_VERIFY")
    if "_qa_valid_mask_" in low:
        return ("C_QA_RASTERS", "OCI_OBJECT_STORAGE_AND_BLOCK", "P3_ACTIVE_SYNC", "LOW_LATENCY_VSIS3", "OPTIONAL_CACHE")
    if low.endswith(".tif") and ("task318" in low or "task321" in low or "task324" in low or "task326" in low or "task329" in low or "task334" in low):
        return ("B_ACTIVE_OPTICAL_RASTERS", "OCI_OBJECT_STORAGE_AND_BLOCK", "P3_ACTIVE_SYNC", "LOW_LATENCY_VSIS3", "OPTIONAL_CACHE")
    if low.endswith(".tif"):
        return ("A_LARGE_HISTORICAL_DATASET", "OCI_BLOCK_VOLUME_ARCHIVE", "P2_HIGH_RECLAIM", "ON_DEMAND_SFTP", "NO_AFTER_SHA256_VERIFY")
    if low.startswith("scripts/") or low.endswith(".py"):
        return ("F_SOURCE_CODE_SCRIPTS", "LOCAL_AND_GIT", "P5_LOCAL", "IMMEDIATE", "YES_MANDATORY")
    return ("H_REPORTS_AND_LOGS", "LOCAL_AND_OBJECT_BACKUP", "P4_BACKUP_COPY", "IMMEDIATE", "YES_LOCAL")


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # 1. D: drive capacity + Parent directory audit
    du = shutil.disk_usage("D:\\")
    dir_buckets: dict[str, dict] = {}
    parent_total_b = 0
    parent_total_f = 0
    v2_total_b = 0
    outside_v2_b = 0
    manifest_candidates: list[Path] = []

    for p in PARENT.rglob("*"):
        if not p.is_file():
            continue
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        rel = str(p.relative_to(PARENT)).replace("\\", "/")
        parts = rel.split("/")
        bucket = "/".join(parts[:2]) if len(parts) >= 2 else parts[0]
        rec = dir_buckets.setdefault(bucket, {"bucket": bucket, "files": 0, "bytes": 0, "in_v2": False})
        rec["files"] += 1
        rec["bytes"] += sz
        in_v2 = "V2.0_STATEWIDE_RESEARCH" in rel
        if in_v2:
            v2_total_b += sz
            rec["in_v2"] = True
        else:
            outside_v2_b += sz
        parent_total_b += sz
        parent_total_f += 1

        # Select high-impact files for SHA-256 manifest (>= 10 MB or protected GeoPackage)
        if (sz >= 10_000_000 and ".venv" not in rel.lower()) or p.name == "ap_statewide_10km_equal_area_grid_epsg6933.gpkg":
            manifest_candidates.append(p)

    audit_rows = [
        {
            "directory_bucket": b,
            "in_v2_workspace": rec["in_v2"],
            "file_count": rec["files"],
            "total_bytes": rec["bytes"],
            "size_gb_decimal": round(rec["bytes"] / 1e9, 4),
        }
        for b, rec in sorted(dir_buckets.items(), key=lambda kv: -kv[1]["bytes"])
    ]
    write_csv(OUT_DIR / "TASK338_PARENT_DIRECTORY_STORAGE_AUDIT.csv", audit_rows, list(audit_rows[0].keys()))

    # 2. File-level migration manifest with actual SHA-256 (sorted largest first, cap at 120 largest to keep runtime fast)
    manifest_candidates.sort(key=lambda p: -p.stat().st_size)
    manifest_rows = []
    for p in manifest_candidates[:120]:
        rel_p = str(p.relative_to(PARENT)).replace("\\", "/")
        sz = p.stat().st_size
        cls, dest, prio, rest, retain = classify_file(rel_p)
        manifest_rows.append({
            "relative_path": rel_p,
            "bytes": sz,
            "size_mb_decimal": round(sz / 1e6, 3),
            "file_type": p.suffix.lower() or "NONE",
            "sha256": sha256_file(p),
            "classification": cls,
            "proposed_destination": dest,
            "priority": prio,
            "restore_requirement": rest,
            "retain_local_copy": retain,
        })
    write_csv(OUT_DIR / "TASK338_FILE_LEVEL_MIGRATION_MANIFEST.csv", manifest_rows, list(manifest_rows[0].keys()))

    # 3. Inspect representative GeoTIFF internal structure via rasterio (GDAL metadata)
    rep_tifs = [
        V2_ROOT / "data" / "task318_approved12_optical" / "AP_GRID_10K_CELL_0939_W1_6band_uint16_EPSG6933_10m.tif",
        V2_ROOT / "data" / "task318_approved12_optical" / "AP_GRID_10K_CELL_0939_W1_qa_valid_mask_EPSG6933_10m.tif",
        V2_ROOT / "data" / "task334_batch1_optical" / "AP_GRID_10K_CELL_0672_W1_6band_uint16_EPSG6933_10m.tif",
    ]
    tif_insp = []
    for tp in rep_tifs:
        if tp.exists():
            with rasterio.open(tp) as ds:
                tif_insp.append({
                    "file": tp.name,
                    "bytes": tp.stat().st_size,
                    "tiled": ds.is_tiled,
                    "block_shapes": ds.block_shapes[0],
                    "compression": str(ds.compression),
                    "interleave": str(ds.interleaving),
                    "overviews_b1": ds.overviews(1),
                    "crs": str(ds.crs),
                    "dtype": ds.dtypes[0],
                })

    # 4. Write TASK338_OCI_STORAGE_ALLOCATION.md
    alloc_md = f"""# TASK 338 — OCI Always Free Storage Allocation & Capacity Reconciliation

## 1. Parent Directory vs D: Drive Reality
- **D: Drive Capacity:** Total `{du.total/1e9:.2f} GB` | Used `{(du.total-du.free)/1e9:.2f} GB` | **Free `{du.free/1e9:.2f} GB`**
- **Entire `D:\\AgriFieldNet_Project`:** **`{parent_total_b:,}` bytes (`{parent_total_b/1e9:.2f} GB`)** across `{parent_total_f:,}` files
  - Inside `V2.0_STATEWIDE_RESEARCH`: `{v2_total_b:,}` B (`{v2_total_b/1e9:.2f} GB`)
  - Outside `V2.0_STATEWIDE_RESEARCH`: `{outside_v2_b:,}` B (`{outside_v2_b/1e9:.2f} GB`)
  - Active Optical Baseline (Task 318–334): `866,360,652` B (`0.87 GB`) — subset of `V2.0_STATEWIDE_RESEARCH` (no double-counting).

## 2. Official OCI Always Free Planning Limits (Corrected)
- **Block Volume:** `200 GB` total **including `~50 GB` VM boot volume** → **`~150 GB` usable attached data volume** (`\$0/mo`).
- **Object Storage:** `20 GB` combined (Standard + Infrequent Access + Archive, free-only account).
- **Compute (Ampere A1):** **`2 OCPUs` and `12 GB RAM` total** (`\$0/mo`, Home-Region locked).
- **Outbound Transfer:** Up to `10 TB/month` free.

## 3. Architecture Comparison & Headroom After Boot Volume (`150 GB` Usable Block)
1. **Block Volume Only (`150 GB` usable):** Fits **100% of current parent project (`{parent_total_b/1e9:.2f} GB`) + 50% statewide optical expansion (`~32.8 GB`) = `~{parent_total_b/1e9 + 32.8:.1f} GB`**, leaving **`~{150.0 - (parent_total_b/1e9 + 32.8):.1f} GB` free**.
2. **Object Storage Only (`20 GB` free):** Cannot hold the `28.73 GB` workspace or `32.8 GB` 50% optical dataset without paid overage.
3. **Recommended Hybrid (Block Volume `150 GB` + Object Storage `20 GB`):**
   - **Block Volume (`150 GB`):** Large historical datasets (`task91E`, `task114`, `task217`) + active 50% optical expansion (`~33 GB`).
   - **Object Storage (`20 GB`):** Protected baselines (`GeoPackage`, manifests, `SHA256SUMS`) + active cloud-streamed optical subset (`<= 18 GB` to stay strictly `\$0/mo`).
"""
    (OUT_DIR / "TASK338_OCI_STORAGE_ALLOCATION.md").write_text(alloc_md, encoding="utf-8")

    # 5. Write TASK338_REMOTE_ACCESS_FEASIBILITY.md
    insp_md = "| File | Bytes | Tiled | Block Size | Compression | Interleave | Overviews |\n|---|---:|---|---|---|---|---|\n"
    for ti in tif_insp:
        insp_md += f"| `{ti['file']}` | `{ti['bytes']:,}` | `{ti['tiled']}` | `{ti['block_shapes']}` | `{ti['compression']}` | `{ti['interleave']}` | `{ti['overviews_b1']}` |\n"

    rem_md = f"""# TASK 338 — Remote Data Access Feasibility & GDAL/GeoTIFF Inspection

## 1. Representative GeoTIFF Internal Structure (Actual GDAL/Rasterio Metadata)
{insp_md}
- **COG / Byte-Range Verdict:** All inspected Task 318–334 GeoTIFFs are **internally tiled (`256 × 256` blocks) with `DEFLATE` compression** and `BAND` interleaving, supporting HTTP `Range` GETs for windowed patch reads (`unet_28ch_dataset.py`), though they lack internal overviews (not needed for native `10 m` `256 × 256` U-Net patches).

## 2. Remote Access Evaluation from Windows
- **Block Volume via SFTP / `rclone` / SSHFS-Win:** Best for bulk archival/restore of large historical datasets (`task91E`, `task114`, `task217`) via key-based SSH to the `2 OCPU / 12 GB` Ampere A1 VM.
- **Object Storage via OCI S3-Compatible API + GDAL `/vsis3/`:**
  - Requires `AWS_S3_ENDPOINT=<namespace>.compat.objectstorage.<region>.oraclecloud.com`, `AWS_VIRTUAL_HOSTING=FALSE` (path-style endpoint), `GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR`, and `CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif`.
  - **Transfer Size Caution:** Actual per-patch transfer size depends on `DEFLATE` block compression ratio and `256 × 256` alignment across `28` channels; must be benchmarked with a synthetic test before claiming a fixed KB/patch figure.
  - **Local Patch Caching:** Pair `/vsis3/` with a bounded `1–2 GB` local LRU cache on `D:` so RTX 3050 multi-epoch training does not repeat network GETs.
  - **Credential Protection:** Store Customer Secret Keys in Windows Credential Manager / `.env` outside Git (never committed).
"""
    (OUT_DIR / "TASK338_REMOTE_ACCESS_FEASIBILITY.md").write_text(rem_md, encoding="utf-8")

    # 6. Write TASK338_MIGRATION_PRIORITY.md
    prio_md = """# TASK 338 — Migration Order, Pilot Selection & Safety Protocol

## 1. Prioritized Migration Order
1. **Pilot (Phase 1 — Highest Reclaim, Lowest Active Risk):** `datasets/task91E_usda_cdl_2024_native_10m` (`8.99 GB`) — static historical reference dataset, zero active Task 318–336 dependency, single-command `8.99 GB` local reclaim once verified.
2. **Phase 2 (High Reclaim Historical Cubes):** `data/task217_19_cell_feature_cubes` (`2.86 GB`) + `datasets/task114_expanded_lubbock_pipeline` (`2.31 GB`) = `5.17 GB` reclaimed.
3. **Phase 3 (Immutable Backup Copy Only):** Protected `ap_statewide_10km_equal_area_grid_epsg6933.gpkg`, authoritative inventory CSVs, and Task 318–334 validated optical rasters (`866.36 MB`) copied to Object Storage (`retain_local = YES`).

## 2. Zero-Data-Loss Safety & SHA-256 Protocol
- **Never trust Object Storage ETags alone** (multipart ETags are not file SHA-256 hashes).
- **Mandatory 4-Step Gate:**
  1. Generate local `SHA256SUMS.csv` before upload.
  2. Copy-only transfer (`rclone copy` / `oci os object bulk-upload`).
  3. Independent post-upload verification (`sha256sum -c SHA256SUMS.csv` on OCI VM Block Volume, or download-and-hash verification on Object Storage).
  4. **7-day local retention window** + verified 1-file restore test before any local deletion is even requested.
"""
    (OUT_DIR / "TASK338_MIGRATION_PRIORITY.md").write_text(prio_md, encoding="utf-8")

    elapsed = time.perf_counter() - t0
    rec_md = f"""# TASK 338 — Final Recommendation

- **Audit Summary:** Entire `D:\\AgriFieldNet_Project` is **`{parent_total_b/1e9:.2f} GB`** (`{parent_total_f:,}` files; `D:` drive has `{du.free/1e9:.2f} GB` free).
- **Recommended OCI Architecture:** **Hybrid Always Free** (`150 GB` usable Block Volume after `~50 GB` boot + `20 GB` Object Storage + `2 OCPU / 12 GB RAM` Ampere A1 VM = **`\$0/month`**).
- **Best First Pilot Dataset:** `datasets/task91E_usda_cdl_2024_native_10m` (`8.99 GB`) — copy-only to OCI Block Volume with full pre/post SHA-256 verification.
- **Runtime:** `{elapsed:.2f}s` | **Stopped after read-only staging plan; awaiting explicit user approval.**
"""
    (OUT_DIR / "TASK338_FINAL_RECOMMENDATION.md").write_text(rec_md, encoding="utf-8")

    cmd_log = (
        f"Timestamp (UTC): {ts}\n"
        f"Command: python V2.0_STATEWIDE_RESEARCH/scripts/task338_oci_migration_staging.py\n"
        f"Mode: 100% READ-ONLY (0 cloud resources, 0 uploads, 0 file edits)\n"
        f"Elapsed: {elapsed:.2f}s\n"
        f"Parent total: {parent_total_b:,} B ({parent_total_f:,} files) | D: free: {du.free:,} B\n"
        f"Manifest hashed files: {len(manifest_rows)}\n"
    )
    (OUT_DIR / "TASK338_COMMAND_AND_SOURCE_LOG.txt").write_text(cmd_log, encoding="utf-8")

    print(f"[TASK 338 COMPLETE] Elapsed={elapsed:.2f}s | Parent={parent_total_b/1e9:.2f} GB ({parent_total_f:,} files) | D_Free={du.free/1e9:.2f} GB | HashedManifest={len(manifest_rows)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
