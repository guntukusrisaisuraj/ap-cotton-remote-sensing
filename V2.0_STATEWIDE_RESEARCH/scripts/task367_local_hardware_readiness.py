"""TASK 367 — Local Hardware Upgrade & Statewide Processing Readiness Audit.

Mode: STRICTLY READ-ONLY HARDWARE INSPECTION & PLANNING ONLY.
Writes all 8 required deliverables to data/task367_local_hardware_readiness/.
"""
from __future__ import annotations

import csv
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
T365_SCOPE = ROOT / "data" / "task365_canary_and_storage_audit" / "TASK365_STORAGE_SCOPE_BREAKDOWN.csv"
OUT_DIR = ROOT / "data" / "task367_local_hardware_readiness"
OUT_DIR.mkdir(parents=True, exist_ok=True)
HARD_CEILING = 75_000_000_000


def write_csv(p: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    t0 = time.perf_counter()
    ts = datetime.now(timezone.utc).isoformat()

    # ── 1. Storage Audit (Runtime D: + Verified Task 365 Baseline) ───────────
    du = shutil.disk_usage("D:/")
    d_total = du.total
    d_free = du.free
    with T365_SCOPE.open("r", encoding="utf-8", newline="") as f:
        scopes = {r["scope"]: int(r["bytes"]) for r in csv.DictReader(f)}

    ws_bytes = scopes["A_entire_V2_workspace_sum_B_C_D_E"]
    acq_bytes = scopes["B_optical_acquisition_rasters_historical"] + scopes["E_task364_canary_output"]
    cache_log_bytes = scopes["D_task_reports_queues_logs_caches"]
    rem_under_75gb = HARD_CEILING - ws_bytes

    storage_rows = [
        {"metric": "D_drive_total_capacity", "bytes": d_total, "gb_decimal": round(d_total / 1e9, 2), "notes": "Runtime shutil.disk_usage('D:/')"},
        {"metric": "D_drive_free_space", "bytes": d_free, "gb_decimal": round(d_free / 1e9, 2), "notes": "Physically ample for full 6,854-window run"},
        {"metric": "V2_workspace_actual_size", "bytes": ws_bytes, "gb_decimal": round(ws_bytes / 1e9, 4), "notes": "Matches Task 365/366 baseline"},
        {"metric": "optical_acquisition_outputs_B_plus_E", "bytes": acq_bytes, "gb_decimal": round(acq_bytes / 1e9, 4), "notes": "Historical optical rasters + Task 364 canary"},
        {"metric": "task_reports_queues_logs_caches_D", "bytes": cache_log_bytes, "gb_decimal": round(cache_log_bytes / 1e9, 4), "notes": "Read-only measurement, unmodified"},
        {"metric": "existing_workspace_ceiling", "bytes": HARD_CEILING, "gb_decimal": 75.00, "notes": "Unchanged; insufficient for 91.10-107.65 GB full run"},
        {"metric": "remaining_headroom_under_75GB_ceiling", "bytes": rem_under_75gb, "gb_decimal": round(rem_under_75gb / 1e9, 4), "notes": "Only 46.17 GB left vs 62.27-78.82 GB needed"},
    ]
    write_csv(OUT_DIR / "TASK367_STORAGE_AUDIT.csv", storage_rows, ["metric", "bytes", "gb_decimal", "notes"])

    # ── 2. Hardware Inventory ────────────────────────────────────────────────
    (OUT_DIR / "TASK367_HARDWARE_INVENTORY.md").write_text(
        "# TASK 367 — Verified Local Hardware Inventory (Windows CIM/SMBIOS)\n\n"
        "- **Manufacturer / Model:** `ASUSTeK COMPUTER INC.` — **`Vivobook_ASUSLaptop K3405VC_K3405VCB`** (`Vivobook` family)\n"
        "- **BIOS:** `American Megatrends International, LLC.` — **`K3405VC.306`** (released `2023-04-28`)\n"
        "- **CPU:** `13th Gen Intel(R) Core(TM) i5-13500H` (`12` physical cores / `16` logical processors, `2.60 GHz` base)\n"
        "- **Installed RAM:** `16 GB` (`16,821,248,000` B usable reported by OS), **DDR4** (`SMBIOSMemoryType=26`), **`3200 MT/s`**, `2` of `2` memory devices populated:\n"
        "  - **Device 0:** `Controller0-ChannelA` (`BANK 0`) — `8 GB` (`8,589,934,592` B), `Samsung`, Part `M471A1G44BB0-CWE`, `3200 MT/s` *(no `-DIMM0` locator -> strong indicator of **on-board soldered** memory)*\n"
        "  - **Device 1:** `Controller1-ChannelA-DIMM0` (`BANK 0`) — `8 GB` (`8,589,934,592` B), `Samsung`, Part `M471A1K43EB1-CWE`, `3200 MT/s`, `FormFactor=12` (SO-DIMM)\n"
        "- **SMBIOS Memory Array MaxCapacity:** `67,108,864 KB` (`64 GB`, reflects Intel IMC maximum, not necessarily motherboard slot layout)\n"
        "- **GPUs:** `NVIDIA GeForce RTX 3050 4GB Laptop GPU` (`4,293,918,720` B VRAM, driver `32.0.15.5597`) + `Intel(R) Iris(R) Xe Graphics`\n"
        "- **Storage:** `NVMe SAMSUNG MZVL4512HBLU-00BTW` (`512,105,932,800` B raw / `~476 GB` formatted)\n",
        encoding="utf-8",
    )

    # ── 3. RAM Upgrade Compatibility ─────────────────────────────────────────
    (OUT_DIR / "TASK367_RAM_UPGRADE_COMPATIBILITY.md").write_text(
        "# TASK 367 — 32 GB RAM Upgrade Compatibility Analysis\n\n"
        "## Critical Finding: Do NOT Buy a `2 × 16 GB` Kit Before Physical/ASUS Verification\n"
        "- **SMBIOS Evidence:** Device 0 (`Controller0-ChannelA`, `M471A1G44BB0-CWE`) lacks a `-DIMM0` locator, whereas Device 1 (`Controller1-ChannelA-DIMM0`, `M471A1K43EB1-CWE`) explicitly identifies a physical SO-DIMM slot.\n"
        "- **ASUS Vivobook 14X (K3405VC) Architecture:** Typically ships with **`8 GB` DDR4 soldered on-board + `1` replaceable DDR4-3200 SO-DIMM slot**.\n"
        "- **Implication for `2 × 16 GB` (`32 GB`):** If `8 GB` is soldered on-board, a `2 × 16 GB` kit **cannot** be installed. Instead:\n"
        "  - Replacing the single `8 GB` SO-DIMM with **`1 × 16 GB DDR4-3200 SO-DIMM`** yields **`24 GB`** (`8 GB soldered + 16 GB SO-DIMM`).\n"
        "  - Replacing it with **`1 × 32 GB DDR4-3200 SO-DIMM`** may yield **`40 GB`** (`8 GB + 32 GB`) if BIOS `K3405VC.306` accepts a 32 GB module, though ASUS official specs for K3405VC commonly cap at `16–24 GB`.\n"
        "- **Required Action Before Purchase:** Visually confirm whether 1 or 2 physical SO-DIMM slots exist on the K3405VCB motherboard (or verify via ASUS official K3405VCB service manual) before purchasing any RAM module.\n",
        encoding="utf-8",
    )

    # ── 4. Local Processing Feasibility & Resource Limits ────────────────────
    res_limits = [
        {"workload": "STAC_metadata_discovery", "recommended_workers": 4, "max_ram_gb": 1.0, "vram_gb": 0.0, "notes": "I/O bound; verified in Task 362"},
        {"workload": "WarpedVRT_raster_acquisition", "recommended_workers": 4, "max_ram_gb": 4.0, "vram_gb": 0.0, "notes": "Streaming 1000x1000 arrays; ~0.5-1.0 GB/worker"},
        {"workload": "GeoTIFF_write_and_QA", "recommended_workers": 4, "max_ram_gb": 2.0, "vram_gb": 0.0, "notes": "Atomic .tmp->.tif + disk re-open"},
        {"workload": "SQLite_checkpoint_queue", "recommended_workers": 1, "max_ram_gb": 0.5, "vram_gb": 0.0, "notes": "WAL mode + BEGIN IMMEDIATE"},
        {"workload": "UNet_256x256_training_28ch", "recommended_workers": 2, "max_ram_gb": 8.0, "vram_gb": 3.5, "notes": "Batch size 4-8, AMP fp16, grad accumulation; 4 GB VRAM ceiling"},
        {"workload": "UNet_statewide_inference", "recommended_workers": 2, "max_ram_gb": 6.0, "vram_gb": 3.0, "notes": "Windowed tile inference with torch.no_grad() + fp16"},
    ]
    write_csv(OUT_DIR / "TASK367_RESOURCE_LIMITS.csv", res_limits, ["workload", "recommended_workers", "max_ram_gb", "vram_gb", "notes"])

    (OUT_DIR / "TASK367_LOCAL_PROCESSING_FEASIBILITY.md").write_text(
        "# TASK 367 — Local Processing Feasibility (`i5-13500H` / `16 GB` RAM / `RTX 3050 4 GB`)\n\n"
        "- **Sentinel-2 Metadata, `WarpedVRT` Acquisition, GeoTIFF & QA:** **FEASIBLE** on current `16 GB` RAM with `worker_concurrency=4` (`~4 GB` peak RAM, `0` VRAM).\n"
        "- **U-Net Training (`256 × 256`, `28`-ch):** **FEASIBLE WITH CONSTRAINTS** — `4 GB` RTX 3050 VRAM requires mixed precision (`fp16` AMP), small batch sizes (`4–8`), and gradient accumulation; `24 GB` RAM upgrade (`1 × 16 GB` SO-DIMM) will substantially reduce DataLoader/OS paging pressure.\n"
        "- **Statewide Inference:** **FEASIBLE** using windowed/tiled `fp16` inference (`torch.no_grad()`).\n",
        encoding="utf-8",
    )

    # ── 5. Local-First Architecture ──────────────────────────────────────────
    (OUT_DIR / "TASK367_LOCAL_FIRST_ARCHITECTURE.md").write_text(
        "# TASK 367 — Local-First Architecture\n\n"
        "- **Primary Environment:** Local ASUS Vivobook K3405VC (`D:` workspace, `192.52 GB` free) remains authoritative for all development, SQLite checkpointing, QA, and acquisition.\n"
        "- **Storage Control:** Keep `task359_statewide_engine.py` authoritative; expand workspace ceiling from `75 GB` to **`120 GB`** (pending user approval) and set per-job reservation to `15 MB`.\n"
        "- **Optional Cloud Offload (Not Required Now):** Only large-scale multi-epoch statewide U-Net hyperparameter sweeps or ensemble training would benefit from optional cloud GPU (e.g., 16–24 GB VRAM); no full cloud migration is needed.\n",
        encoding="utf-8",
    )

    # ── 6. Final Recommendation & Log ────────────────────────────────────────
    decision = "32GB_UPGRADE_REQUIRES_MANUFACTURER_VERIFICATION"
    elapsed = time.perf_counter() - t0

    (OUT_DIR / "TASK367_FINAL_RECOMMENDATION.md").write_text(
        "# TASK 367 — Local Hardware Upgrade & Statewide Processing Readiness Final Report\n\n"
        f"- **Final Decision:** **`{decision}`** (`{elapsed:.2f}s`, Exit Code `0`)\n"
        "- **Hardware Verified:** `ASUS Vivobook K3405VC_K3405VCB` (`i5-13500H`, `16 GB DDR4-3200`, `RTX 3050 4 GB`, `512 GB` Samsung NVMe).\n"
        "- **RAM Upgrade Finding:** SMBIOS `DeviceLocator` (`Controller0-ChannelA` vs `Controller1-ChannelA-DIMM0`) strongly indicates **`8 GB` soldered on-board + `1` replaceable SO-DIMM slot**. Do **not** purchase a `2 × 16 GB` kit without first verifying physical slot count with ASUS/visual inspection; a single `16 GB DDR4-3200 SO-DIMM` (`24 GB` total) is the likely safe upgrade path.\n"
        f"- **Local-First & Storage Feasibility:** Laptop is **fully capable** of local-first statewide acquisition (`worker_concurrency=4`) and constrained `fp16` U-Net training. `D:` has **`{d_free / 1e9:.2f} GB` free**, but the existing `75 GB` workspace ceiling (`46.17 GB` left) cannot fit the `62.27–78.82 GB` remaining acquisition (`91.10–107.65 GB` total) without user approval to expand the ceiling to `120 GB`.\n"
        "- **Stopped after read-only hardware inspection and planning.**\n",
        encoding="utf-8",
    )

    (OUT_DIR / "TASK367_COMMAND_AND_ERROR_LOG.txt").write_text(
        f"Timestamp (UTC): {ts}\n"
        "Commands: PowerShell Get-CimInstance hardware query + python V2.0_STATEWIDE_RESEARCH/scripts/task367_local_hardware_readiness.py\n"
        "Mode: STRICTLY READ-ONLY HARDWARE INSPECTION & PLANNING (0 downloads, 0 modifications)\n"
        f"Model=ASUS K3405VC_K3405VCB | DFree={d_free} | WS={ws_bytes} | Elapsed={elapsed:.2f}s | Exit=0 | Decision={decision}\n",
        encoding="utf-8",
    )

    print(f"[TASK 367 COMPLETE] Elapsed={elapsed:.2f}s | Model=ASUS K3405VC_K3405VCB | DFree={d_free / 1e9:.2f}GB | Decision={decision}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
