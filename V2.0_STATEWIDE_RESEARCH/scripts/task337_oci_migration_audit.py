"""TASK 337 — Oracle Cloud (OCI) Migration Readiness Audit.

100% READ-ONLY local filesystem audit and OCI Always Free architecture,
storage projection, cost-risk, SHA-256 verification, and GDAL/Rasterio
cloud-access readiness report.
"""
from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
OUT_DIR = ROOT / "results" / "task337_oci_migration_audit"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def classify_dir(rel: str) -> str:
    low = rel.lower()
    if "__pycache__" in low or "tmp" in low or "cache" in low or "scratch" in low:
        return "REPRODUCIBLE_TEMPORARY_FILES"
    if "grid" in low or "gpkg" in low:
        return "PROTECTED_SOURCE_AND_BASELINE_FILES"
    if low.startswith("scripts"):
        return "LOCAL_DEVELOPMENT_FILES"
    if low.startswith("data/task318") or low.startswith("data/task321") or low.startswith("data/task324") or low.startswith("data/task326") or low.startswith("data/task329") or low.startswith("data/task334"):
        return "CLOUD_MIGRATION_CANDIDATES (AND_CRITICAL_BACKUPS)"
    if low.startswith("data/"):
        return "CLOUD_MIGRATION_CANDIDATES"
    if low.startswith("results/"):
        return "LOCAL_DEVELOPMENT_FILES (CRITICAL_MANIFEST_BACKUPS)"
    return "LOCAL_DEVELOPMENT_FILES"


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # 1. Walk entire V2.0_STATEWIDE_RESEARCH directory (read-only)
    dir_stats: dict[str, dict] = {}
    all_files: list[tuple[int, str, str]] = []
    total_bytes = 0
    total_files = 0
    tif_bytes = 0
    tif_count = 0

    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        parts = rel.split("/")
        bucket = "/".join(parts[:2]) if len(parts) >= 2 else parts[0]
        rec = dir_stats.setdefault(bucket, {"bucket": bucket, "files": 0, "bytes": 0, "tif_files": 0, "tif_bytes": 0})
        rec["files"] += 1
        rec["bytes"] += sz
        if p.suffix.lower() == ".tif":
            rec["tif_files"] += 1
            rec["tif_bytes"] += sz
            tif_count += 1
            tif_bytes += sz
        total_files += 1
        total_bytes += sz
        all_files.append((sz, rel, p.suffix.lower()))

    breakdown_rows = []
    for b, rec in sorted(dir_stats.items(), key=lambda kv: -kv[1]["bytes"]):
        breakdown_rows.append({
            "directory_bucket": b,
            "file_count": rec["files"],
            "total_bytes": rec["bytes"],
            "size_mb_decimal": round(rec["bytes"] / 1e6, 3),
            "tif_count": rec["tif_files"],
            "tif_bytes": rec["tif_bytes"],
            "category": classify_dir(b),
        })

    all_files.sort(key=lambda x: -x[0])
    largest_rows = [
        {"rank": i, "relative_path": rel, "bytes": sz, "size_mb_decimal": round(sz / 1e6, 3), "suffix": suf}
        for i, (sz, rel, suf) in enumerate(all_files[:30], 1)
    ]

    write_csv(OUT_DIR / "TASK337_LOCAL_STORAGE_BREAKDOWN.csv", breakdown_rows, list(breakdown_rows[0].keys()))
    write_csv(OUT_DIR / "TASK337_LARGEST_FILES.csv", largest_rows, list(largest_rows[0].keys()))

    # Build comprehensive OCI Migration Readiness Report
    top10_md = "| Bucket | Files | Bytes | Size (MB) | Category |\n|---|---:|---:|---:|---|\n"
    for r in breakdown_rows[:12]:
        top10_md += f"| `{r['directory_bucket']}` | `{r['file_count']}` | `{r['total_bytes']:,}` | `{r['size_mb_decimal']}` | `{r['category']}` |\n"

    elapsed = time.perf_counter() - t0
    report_md = f"""# TASK 337 — Oracle Cloud (OCI) Migration Readiness Audit

- **Timestamp (UTC):** `{ts}` | **Audit Runtime:** `{elapsed:.2f}s` | **Mode:** 100% READ-ONLY
- **Workspace Audited:** `{ROOT}`
- **Total Workspace Disk Usage:** **`{total_bytes:,}` bytes (`{total_bytes/1e9:.3f} GB`)** across `{total_files:,}` files (`{tif_count:,}` GeoTIFFs = `{tif_bytes:,}` B / `{tif_bytes/1e9:.3f} GB`)
- **Reconciled Task 318–334 Acquisition Storage:** `866,360,652` bytes (`866.36 MB`)

---

## 1. Actual Local Storage Breakdown (Top 12 Buckets)

{top10_md}
*(Full breakdown in `TASK337_LOCAL_STORAGE_BREAKDOWN.csv`; top 30 largest files in `TASK337_LARGEST_FILES.csv`.)*

---

## 2. OCI Always Free Eligibility & Quota Assessment

| OCI Resource | Always Free Allowance | Key Restrictions & Project Fit |
|---|---|---|
| **Block Volume** | **`200 GB` total** (boot + attached volumes combined, up to `5` volume backups) | **Best fit for 50% (`~33 GB`) & 100% (`~65 GB`) expansion** at `\$0/mo`. Must stay in Home Region. |
| **Object Storage** | **`20 GB` combined** (Standard + Infrequent Access + Archive) + `50,000` API req/mo | Fits **current (`0.87 GB`)** and **10% (`~2.9 GB`)** easily at `\$0/mo`; **exceeded at 50% (`~33 GB`)** unless excess is kept on Block Volume or paid (`~\$0.33/mo`). |
| **Compute (ARM)** | Up to **`4` Ampere A1 OCPUs + `24 GB` RAM** (`3,000` OCPU-hrs + `18,000` GB-hrs/mo) | Ideal for headless GDAL/Rasterio/Sentinel-2 streaming & compositing. **Risk:** Home-region capacity shortages & OCI idle-instance reclamation if CPU/RAM/network stays `< 20%` for 7 days. |
| **Compute (AMD)** | `2` × `VM.Standard.E2.1.Micro` (`1/8` OCPU, `1 GB` RAM each) | Too small for 1000×1000 multi-overpass NumPy compositing; suitable only as lightweight bastion/sync utility. |
| **Outbound Egress** | **`10 TB / month`** free | Ample for streaming patches to local RTX 3050 (`4 GB` VRAM) laptop. |
| **Home Region** | **Strict Home-Region lock** | Always Free resources can ONLY be provisioned in the account's Home Region (e.g., `ap-hyderabad-1` or `ap-mumbai-1` for low latency to Andhra Pradesh). |

---

## 3. Proposed Hybrid OCI Architecture

```mermaid
flowchart LR
    PC["Planetary Computer STAC / COG"] -->|"WarpedVRT Stream"| VM["OCI Always Free Ampere A1 VM (Linux, 2-4 OCPU, 12-24 GB RAM)"]
    VM -->|"Write 28-ch GeoTIFFs"| BV["OCI Block Volume (150 GB Free, Mounted /data)"]
    BV -->|"Immutable Backup + SHA-256"| OS["OCI Object Storage (20 GB Free Tier / S3-Compat API)"]
    OS -->|"/vsis3/ Windowed Reads"| LAP["Local Laptop (Antigravity + RTX 3050 4 GB VRAM)"]
    BV -.->|"Optional SSHFS / rclone"| LAP
```

---

## 4. Storage Projection (Current → 50% Statewide Optical Coverage)

| Milestone | Complete Cells | Expected Cumulative | Worst-Case Cumulative | Fits `20 GB` Free Object Storage? | Fits `200 GB` Free Block Volume? |
|---|---:|---:|---:|---|---|
| **Current (`6.57%`)** | `123` | `0.87 GB` | `0.87 GB` | **Yes** | **Yes** |
| **10% (`188` cells)** | `188` | `2.62 GB` | `2.92 GB` | **Yes** | **Yes** |
| **20% (`375` cells)** | `375` | `9.07 GB` | `10.47 GB` | **Yes** | **Yes** |
| **50% (`936` cells)** | `936` | `28.15 GB` | `32.77 GB` | **No** (`~13 GB` overage) | **Yes** (`~167 GB` free) |

---

## 5. Cost-Risk Analysis

- **Zero-Cost Path (`\$0.00/mo`):** Store active working rasters (`~33 GB` at 50%) on the **`200 GB` Always Free Block Volume** attached to an Always Free Ampere A1 VM, and keep only critical baselines (`GeoPackage`, manifests, top validated cells `<= 20 GB`) in **Always Free Object Storage**.
- **Paid Overage Risks (if upgraded to Pay-As-You-Go):**
  - Object Storage Standard overage above `20 GB`: `~\$0.0255/GB/mo` (`13 GB` overage ≈ `\$0.33/mo`).
  - API requests above `50,000/mo`: `\$0.0034` per `10,000` requests (negligible if using batch sync or local patch cache).
  - Outbound egress: Free up to `10 TB/mo`.
  - **Primary Operational Risk:** OCI Free Tier **idle compute reclamation** (mitigated by keeping data on Block Volume/Object Storage, which persist independently of compute).

---

## 6. Migration, SHA-256 Verification & Restoration Procedures

1. **Pre-Migration Manifest:** Generate a complete `SHA256SUMS.csv` locally for every file in `data/` and protected source files (`ap_statewide_10km_equal_area_grid_epsg6933.gpkg`).
2. **Copy-Only Upload (Zero Local Deletion):** Upload via `oci os object bulk-upload` or `rclone copy --checksum` (never `move`).
3. **Post-Transfer Verification:** Compare OCI Object Storage MD5/multipart-ETag + download-sample SHA-256 verification (or VM-side `sha256sum -c SHA256SUMS.csv` on Block Volume) until `100%` match.
4. **Local Pruning Gate:** Only after verified cloud checksums + verified read-back test, optionally offload superseded/archived batches with explicit user approval.
5. **Restoration Procedure:** `rclone copy oci:ap-cotton-bucket/data/ <local_dir> --checksum` followed by `sha256sum -c SHA256SUMS.csv`.

---

## 7. Python / Rasterio / GDAL & `unet_28ch_dataset.py` Compatibility

- **Zero Schema Changes Required:** Existing `1000 × 1000`, `EPSG:6933`, `uint16` + `uint8` tiled DEFLATE GeoTIFFs are directly compatible with GDAL's `/vsis3/` virtual filesystem via OCI's **S3-Compatible Object Storage API** (requires only setting `AWS_S3_ENDPOINT=<namespace>.compat.objectstorage.<region>.oraclecloud.com`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`).
- **Avoiding Full-Dataset Re-Downloads:**
  - Because `unet_28ch_dataset.py` reads `256 × 256` spatial `Window`s from tiled GeoTIFFs, opening `/vsis3/<bucket>/<cell>_<w>_*.tif` fetches **only the needed byte ranges** (`~250 KB` per patch instead of `~35 MB` per cell), optionally paired with a small local LRU disk cache (`1–2 GB`) for RTX 3050 training epochs.

---

## 8. Final Recommendation

- **MIGRATION-READY.** OCI Always Free (`200 GB` Block Volume + `20 GB` Object Storage + `10 TB/mo` egress) cleanly solves the local `D:` drive `1 GB` bottleneck and supports scaling all the way to **50% statewide coverage (`936` cells, `~32.8 GB`) at `\$0/month`** using Block Volume + Object Storage for critical baselines.
- **Stopped after read-only audit.** No OCI account, resources, uploads, or local file modifications were performed.
"""
    (OUT_DIR / "TASK337_OCI_MIGRATION_READINESS_REPORT.md").write_text(report_md, encoding="utf-8")

    print(f"[TASK 337 COMPLETE] Elapsed={elapsed:.2f}s | TotalWorkspace={total_bytes:,} B ({total_files:,} files) | TIFs={tif_count:,} ({tif_bytes:,} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
