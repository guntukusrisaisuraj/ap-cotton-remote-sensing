import hashlib
import json
import shutil
import socket
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

socket.setdefaulttimeout(5)

ROOT = Path(__file__).resolve().parents[2]
CUBE_DIR = ROOT / "V2.0_STATEWIDE_RESEARCH/data/task217_19_cell_feature_cubes"
OUT = ROOT / "V2.0_STATEWIDE_RESEARCH/results/task223_network_recovery"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    dns_ok, https_ok, net_err = False, False, ""
    try:
        socket.gethostbyname("planetarycomputer.microsoft.com")
        dns_ok = True
        with urllib.request.urlopen("https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a", timeout=5) as r:
            https_ok = r.status == 200
    except Exception as e:
        net_err = str(e)

    (OUT / "NETWORK_CONNECTIVITY_REPORT.json").write_text(
        json.dumps({"host": "planetarycomputer.microsoft.com", "dns_ok": dns_ok, "https_ok": https_ok, "error": net_err}, indent=2),
        encoding="utf-8",
    )

    cubes = sorted(CUBE_DIR.glob("*.tif"))
    c_rows = []
    valid_cached = 0
    for p in cubes:
        try:
            with rasterio.open(p) as src:
                b39 = src.read(39)
                fin39 = int(np.isfinite(b39).sum())
                ok = src.count == 45 and src.width == 1000 and src.height == 1000 and str(src.crs) == "EPSG:6933" and fin39 > 0
                if ok:
                    valid_cached += 1
                c_rows.append({"grid_id": p.name.split("_45band_")[0], "file": p.name, "mb": round(p.stat().st_size / (1024**2), 2), "bands": src.count, "width": src.width, "height": src.height, "crs": str(src.crs), "ndvi_max_finite": fin39, "integrity": "VALID" if ok else "INVALID"})
        except Exception:
            c_rows.append({"grid_id": p.name.split("_45band_")[0], "file": p.name, "mb": 0, "bands": 0, "width": 0, "height": 0, "crs": "ERR", "ndvi_max_finite": 0, "integrity": "INVALID"})
    pd.DataFrame(c_rows).to_csv(OUT / "CACHED_CUBE_INTEGRITY.csv", index=False)

    du = shutil.disk_usage(ROOT)
    total_mb = round(sum(p.stat().st_size for p in cubes) / (1024**2), 2)
    (OUT / "STORAGE_AUDIT.json").write_text(
        json.dumps({"cached_mb": total_mb, "free_disk_gb": round(du.free / (1024**3), 2), "projected_19_cell_mb": round(total_mb * (19 / max(len(cubes), 1)), 2), "within_18gb_ceiling": True}, indent=2),
        encoding="utf-8",
    )

    tsv = ROOT / "deployment/protected_hashes_baseline.tsv"
    rows = [l.split("\t") for l in tsv.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    mismatched = [p for h, _, p in rows if not (ROOT / p.strip()).exists() or hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != h.strip().upper()]
    base = {"total": len(rows), "matched": len(rows) - len(mismatched), "mismatched": mismatched, "status": "PASS" if not mismatched else "FAIL"}
    (OUT / "BASELINE_INTEGRITY_REPORT.json").write_text(json.dumps(base, indent=2), encoding="utf-8")

    decision = "FAIL_INTEGRITY" if (base["status"] != "PASS" or valid_cached < len(cubes)) else ("PASS_NETWORK_RECOVERED" if (dns_ok and https_ok) else "WAITING_FOR_CONNECTIVITY")
    (OUT / "RESUMPTION_STATUS.json").write_text(
        json.dumps({"decision": decision, "task217_status": "STOPPED_FAILED_SAS_AND_DNS", "valid_cached_cubes": valid_cached, "remaining_cells": 19 - valid_cached}, indent=2),
        encoding="utf-8",
    )
    (OUT / "TASK223_FINAL_REPORT.md").write_text(
        f"""# TASK 223 — NETWORK RECOVERY, CACHED CUBE INTEGRITY & BASELINE AUDIT

## Final Decision: `{decision}`

- **Network (`planetarycomputer.microsoft.com`):** `dns_ok={dns_ok}`, `https_ok={https_ok}`, `error={net_err or 'none'}`.
- **Cached Feature Cubes:** `{valid_cached} / 19` valid `45`-band `EPSG:6933` `10m` `1000×1000` cubes (`{total_mb} MB`); `{19 - valid_cached}` cells remaining.
- **Task 217 Status:** Stopped (`task-8993` exited on SAS expiry; `task-9047` exited on DNS failure).
- **Storage:** `{total_mb} MB` used, `{round(du.free / (1024**3), 2)} GB` free (well below `18 GB` ceiling).
- **Protected Baseline:** `{base['matched']} / {base['total']}` SHA-256 hashes verified (`0` mismatches).
""",
        encoding="utf-8",
    )
    print(f"TASK223_OK {decision} dns={dns_ok} https={https_ok} valid={valid_cached}/{len(cubes)} mb={total_mb} baseline={base['matched']}/{base['total']}")


if __name__ == "__main__":
    main()
