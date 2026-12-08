"""Dedicated Phase 1B Earth Engine Pilot Runner for AP Cotton Detection System V2.0.

Designed for safe execution from the user's authenticated Windows PowerShell session
using the existing `.venv_gis` environment, while also supporting offline prerequisite checks.

Supported subcommands:
1. `check-prereqs`  : Offline verification of AP boundaries, tile grid existence, unique tile IDs,
                      and pilot date window. Reports BLOCKED if the tile grid GPKG is absent.
2. `probe-ee`       : Read-only live Earth Engine connectivity and `COPERNICUS/S2_SR_HARMONIZED`
                      collection probe (requires `--enable-live-ee` in an external PowerShell session).
3. `prepare-pilot`  : Prepares (without submitting) export plans for at most 5 verified AP tiles
                      and writes a review manifest JSON.
4. `submit-pilot`   : Submits a prepared manifest ONLY when `--enable-live-ee` AND `--confirm-submit`
                      are explicitly provided by the user after reviewing the manifest.
5. `poll-tasks`     : Polls live Earth Engine export task statuses (`EXPORT_COMPLETED` vs `EXPORT_REQUESTED`).
                      Never marks tiles `DOWNLOADED` or `VALIDATED` from EE status alone.
6. `validate-local` : Stages/recovers downloaded 10m and 20m GeoTIFFs from a local directory,
                      validates via Rasterio, computes genuine SHA-256 checksums, and updates SQLite.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

# Ensure V2_ROOT is on sys.path when invoked as a script
V2_ROOT = Path(__file__).resolve().parent.parent.parent
if str(V2_ROOT) not in sys.path:
    sys.path.insert(0, str(V2_ROOT))

from shapely import wkt as shapely_wkt
from shapely.geometry import Polygon

from config.settings import ProcessingConfig, load_config
from database.status_manager import StatusManager
from processing.raster.download_adapter import OfflineLocalFixtureRecoveryAdapter
from processing.satellite.pilot_workflow import (
    MAX_PILOT_TILES,
    LiveEarthEngineBackendAdapter,
    OfflineMockEEAdapter,
    PilotWorkflowError,
    check_pilot_prerequisites,
    prepare_pilot_exports,
    recover_and_validate_pilot_tile,
    submit_approved_pilot_exports,
    update_export_task_statuses_from_ee,
)
from processing.satellite.sentinel2_pipeline import build_collection_filter_spec


DEFAULT_MANIFEST_OUT = V2_ROOT / "geospatial" / "outputs" / "phase1b_pilot_export_manifest.json"


def _cmd_check_prereqs(args: argparse.Namespace) -> int:
    cfg = load_config(
        overrides={
            "start_date": args.start_date,
            "end_date": args.end_date,
        }
    )
    tile_ids = [t.strip() for t in args.tile_ids.split(",") if t.strip()] if args.tile_ids else None
    report = check_pilot_prerequisites(
        config=cfg,
        tile_grid_path=args.tile_grid,
        requested_tile_ids=tile_ids,
        max_pilot_tiles=args.max_tiles,
    )
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["status"] == "READY" else 2


def _cmd_probe_ee(args: argparse.Namespace) -> int:
    cfg = load_config(
        overrides={
            "start_date": args.start_date,
            "end_date": args.end_date,
        }
    )
    adapter = LiveEarthEngineBackendAdapter(
        cloud_project=args.project,
        allow_live_network=args.enable_live_ee,
        allow_export_submission=False,
    )
    init_res = adapter.initialize()
    if not init_res.get("initialized"):
        print(json.dumps(init_res, indent=2))
        return 2

    # Use a small verified sample footprint inside Guntur district, Andhra Pradesh (~80.35..80.45E, 16.25..16.35N)
    probe_poly = Polygon(
        [
            (80.35, 16.25),
            (80.45, 16.25),
            (80.45, 16.35),
            (80.35, 16.35),
            (80.35, 16.25),
        ]
    )
    filter_spec = build_collection_filter_spec(
        tile_id="AP_READONLY_PROBE_GUNTUR",
        tile_geom=probe_poly,
        config=cfg,
        tile_crs="EPSG:4326",
    )
    inspection = adapter.inspect_collection(filter_spec)
    output = {
        "status": "READY" if inspection.get("scene_count", 0) > 0 else "EMPTY_COLLECTION",
        "ee_initialization": init_res,
        "probe_region": "Guntur_AP_Sample_Box_EPSG4326",
        "date_window": {"start_date": cfg.start_date, "end_date": cfg.end_date},
        "collection_inspection": inspection,
    }
    print(json.dumps(output, indent=2))
    return 0


def _cmd_prepare_pilot(args: argparse.Namespace) -> int:
    if args.max_tiles > MAX_PILOT_TILES or args.max_tiles <= 0:
        print(f"ERROR: --max-tiles must be between 1 and {MAX_PILOT_TILES} (got {args.max_tiles})", file=sys.stderr)
        return 1

    cfg = load_config(
        overrides={
            "start_date": args.start_date,
            "end_date": args.end_date,
        }
    )
    tile_ids = [t.strip() for t in args.tile_ids.split(",") if t.strip()] if args.tile_ids else None

    if args.enable_live_ee:
        adapter = LiveEarthEngineBackendAdapter(
            cloud_project=args.project,
            allow_live_network=True,
            allow_export_submission=False,
        )
        init_res = adapter.initialize()
        if not init_res.get("initialized"):
            print(json.dumps(init_res, indent=2))
            return 2
    else:
        adapter = OfflineMockEEAdapter()

    mgr = StatusManager(db_path=cfg.database_path)
    result = prepare_pilot_exports(
        config=cfg,
        adapter=adapter,
        status_manager=mgr,
        run_id=args.run_id,
        tile_grid_path=args.tile_grid,
        requested_tile_ids=tile_ids,
        max_pilot_tiles=args.max_tiles,
        drive_folder=args.drive_folder,
    )

    if result["status"] == "BLOCKED":
        print(json.dumps(result, indent=2, default=str))
        return 2

    out_path = Path(args.manifest_out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"status": result["status"], "manifest_path": str(out_path), "run_id": args.run_id}, indent=2))
    return 0


def _cmd_submit_pilot(args: argparse.Namespace) -> int:
    if not args.enable_live_ee or not args.confirm_submit:
        print(
            "ERROR: Live submission requires BOTH --enable-live-ee and --confirm-submit after reviewing the manifest.",
            file=sys.stderr,
        )
        return 1

    manifest_path = Path(args.manifest).resolve()
    if not manifest_path.is_file():
        print(f"ERROR: Prepared manifest not found: {manifest_path}", file=sys.stderr)
        return 2

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    adapter = LiveEarthEngineBackendAdapter(
        cloud_project=args.project,
        allow_live_network=True,
        allow_export_submission=True,
    )
    init_res = adapter.initialize()
    if not init_res.get("initialized"):
        print(json.dumps(init_res, indent=2))
        return 2

    mgr = StatusManager()
    sub_res = submit_approved_pilot_exports(
        prepared_manifest=manifest,
        live_adapter=adapter,
        status_manager=mgr,
        user_approved=True,
    )
    print(json.dumps(sub_res, indent=2))
    return 0


def _cmd_poll_tasks(args: argparse.Namespace) -> int:
    if not args.enable_live_ee:
        print("ERROR: Task polling requires --enable-live-ee in an external PowerShell session.", file=sys.stderr)
        return 1

    adapter = LiveEarthEngineBackendAdapter(
        cloud_project=args.project,
        allow_live_network=True,
        allow_export_submission=False,
    )
    init_res = adapter.initialize()
    if not init_res.get("initialized"):
        print(json.dumps(init_res, indent=2))
        return 2

    mgr = StatusManager()
    res = update_export_task_statuses_from_ee(
        run_id=args.run_id,
        live_adapter=adapter,
        status_manager=mgr,
    )
    print(json.dumps(res, indent=2))
    return 0


def _cmd_validate_local(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest).resolve()
    if not manifest_path.is_file():
        print(f"ERROR: Prepared manifest not found: {manifest_path}", file=sys.stderr)
        return 2

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    run_id = manifest["run_id"]
    staging_dir = Path(args.staging_dir).resolve()
    outputs_dir = Path(args.outputs_dir).resolve()
    dl_adapter = OfflineLocalFixtureRecoveryAdapter(staging_dir=staging_dir)
    mgr = StatusManager()

    prereq_tiles = {
        t["tile_id"]: t for t in manifest["Prerequisites"]["tile_grid"]["selected_pilot_tiles"]
    }
    date_range = f"{manifest['Prerequisites']['pilot_design']['start_date']}_{manifest['Prerequisites']['pilot_design']['end_date']}"

    validation_summaries = []
    all_validated = True
    for plan in manifest.get("tile_plans", []):
        tid = plan["tile_id"]
        t_rec = prereq_tiles[tid]
        geom = shapely_wkt.loads(t_rec["geometry_wkt"])
        f10 = plan["products"]["10m"]["expected_filename"]
        f20 = plan["products"]["20m"]["expected_filename"]
        res = recover_and_validate_pilot_tile(
            run_id=run_id,
            tile_id=tid,
            tile_geom=geom,
            tile_crs=t_rec["crs"],
            expected_10m_filename=f10,
            expected_20m_filename=f20,
            date_range=date_range,
            download_adapter=dl_adapter,
            status_manager=mgr,
            outputs_dir=outputs_dir,
        )
        if not res["both_products_validated"]:
            all_validated = False
        validation_summaries.append(res)

    out = {
        "run_id": run_id,
        "all_pilot_tiles_validated": all_validated,
        "tile_results": validation_summaries,
    }
    print(json.dumps(out, indent=2, default=str))
    return 0 if all_validated else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AP Cotton V2.0 - Phase 1B Earth Engine 5-Tile Pilot Runner"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. check-prereqs
    p_chk = sub.add_parser("check-prereqs", help="Verify AP boundaries, tile grid, and pilot prerequisites")
    p_chk.add_argument("--tile-grid", type=Path, default=None, help="Optional path to AP tile grid GPKG")
    p_chk.add_argument("--tile-ids", type=str, default=None, help="Optional comma-separated tile IDs (max 5)")
    p_chk.add_argument("--max-tiles", type=int, default=MAX_PILOT_TILES, help="Maximum pilot tiles (<= 5)")
    p_chk.add_argument("--start-date", type=str, default="2024-09-01", help="Pilot window start date (YYYY-MM-DD)")
    p_chk.add_argument("--end-date", type=str, default="2024-11-30", help="Pilot window end date (YYYY-MM-DD)")
    p_chk.set_defaults(func=_cmd_check_prereqs)

    # 2. probe-ee
    p_prb = sub.add_parser("probe-ee", help="Read-only Earth Engine connectivity and S2 collection probe")
    p_prb.add_argument("--project", type=str, default=None, help="Optional Google Cloud Project ID for ee.Initialize")
    p_prb.add_argument("--enable-live-ee", action="store_true", help="Enable live EE network calls (external PS only)")
    p_prb.add_argument("--start-date", type=str, default="2024-09-01", help="Probe start date (YYYY-MM-DD)")
    p_prb.add_argument("--end-date", type=str, default="2024-11-30", help="Probe end date (YYYY-MM-DD)")
    p_prb.set_defaults(func=_cmd_probe_ee)

    # 3. prepare-pilot
    p_prep = sub.add_parser("prepare-pilot", help="Prepare (without submitting) at most 5 AP pilot tiles")
    p_prep.add_argument("--run-id", type=str, default="PHASE1B_PILOT_RUN_001", help="Unique processing run ID")
    p_prep.add_argument("--tile-grid", type=Path, default=None, help="Path to verified AP tile grid GPKG")
    p_prep.add_argument("--tile-ids", type=str, default=None, help="Optional comma-separated tile IDs (max 5)")
    p_prep.add_argument("--max-tiles", type=int, default=MAX_PILOT_TILES, help="Max pilot tiles (1..5)")
    p_prep.add_argument("--start-date", type=str, default="2024-09-01", help="Pilot window start date")
    p_prep.add_argument("--end-date", type=str, default="2024-11-30", help="Pilot window end date")
    p_prep.add_argument("--drive-folder", type=str, default="AP_Cotton_V2_Sentinel2_Pilot", help="Google Drive folder")
    p_prep.add_argument("--project", type=str, default=None, help="Optional GCP project ID for EE")
    p_prep.add_argument("--enable-live-ee", action="store_true", help="Query live EE scene counts during preparation")
    p_prep.add_argument("--manifest-out", type=Path, default=DEFAULT_MANIFEST_OUT, help="Output manifest JSON path")
    p_prep.set_defaults(func=_cmd_prepare_pilot)

    # 4. submit-pilot
    p_sub = sub.add_parser("submit-pilot", help="Submit prepared pilot exports after explicit user confirmation")
    p_sub.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_OUT, help="Path to reviewed manifest JSON")
    p_sub.add_argument("--project", type=str, default=None, help="Optional GCP project ID for EE")
    p_sub.add_argument("--enable-live-ee", action="store_true", help="Enable live EE network calls")
    p_sub.add_argument("--confirm-submit", action="store_true", help="Explicit user confirmation to start exports")
    p_sub.set_defaults(func=_cmd_submit_pilot)

    # 5. poll-tasks
    p_poll = sub.add_parser("poll-tasks", help="Poll live Earth Engine export task statuses")
    p_poll.add_argument("--run-id", type=str, default="PHASE1B_PILOT_RUN_001", help="Processing run ID to poll")
    p_poll.add_argument("--project", type=str, default=None, help="Optional GCP project ID for EE")
    p_poll.add_argument("--enable-live-ee", action="store_true", help="Enable live EE network calls")
    p_poll.set_defaults(func=_cmd_poll_tasks)

    # 6. validate-local
    p_val = sub.add_parser("validate-local", help="Recover and validate downloaded 10m and 20m pilot GeoTIFFs")
    p_val.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_OUT, help="Path to pilot manifest JSON")
    p_val.add_argument(
        "--staging-dir",
        type=Path,
        default=V2_ROOT / "geospatial" / "outputs" / "drive_downloads",
        help="Directory where Google Drive GeoTIFF exports were downloaded",
    )
    p_val.add_argument(
        "--outputs-dir",
        type=Path,
        default=V2_ROOT / "geospatial" / "outputs",
        help="Validated V2.0 outputs directory",
    )
    p_val.set_defaults(func=_cmd_validate_local)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except PilotWorkflowError as exc:
        print(f"PILOT_WORKFLOW_ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
