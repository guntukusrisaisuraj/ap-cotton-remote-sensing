"""Master CLI Runner for AP Cotton Detection System V2.0 — Phases 1E, 1F, and 1G.

Subcommands:
1. `phase1e-prepare` : Execute Phase 1E (live or offline temporal suitability for Window A and Window B,
                       generate 20-product export manifest with canonical SHA-256, CSV inventory,
                       and SQLite registration in `AWAITING_APPROVAL` state). Never submits exports.
2. `phase1f-approve` : Record explicit user approval of an exact Phase 1E manifest SHA-256 checksum
                       and transition eligible `READY_FOR_EXPORT_PREPARATION` products to `APPROVED`.
3. `phase1f-submit`  : Submit approved exports to Earth Engine (requires `--enable-live-ee`,
                       `--confirm-submit`, AND a verified approval record matching `--manifest-sha256`).
4. `phase1f-poll`    : Poll live Earth Engine task statuses (`READY`, `RUNNING`, `COMPLETED`, `FAILED`,
                       `CANCELLED`, `UNKNOWN`) and update registry & append-only task history.
5. `phase1f-history` : Inspect current task registry and append-only status history.
6. `phase1g-validate`: Recover downloaded GeoTIFFs from a staging/Drive folder, organize into
                       `geospatial/outputs/rasters/{tile_id}/{window}/{resolution}/`, run full
                       Rasterio and spatial consistency validation, and generate Phase 1G reports.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Optional, Sequence

V2_ROOT = Path(__file__).resolve().parent.parent.parent
if str(V2_ROOT) not in sys.path:
    sys.path.insert(0, str(V2_ROOT))

from database.status_manager import StatusManager
from processing.raster.download_adapter import OfflineLocalFixtureRecoveryAdapter
from processing.satellite.phase1_master_pipeline import (
    DEFAULT_DRIVE_FOLDER,
    DEFAULT_PHASE1D_RECOMMENDED_JSON,
    DEFAULT_PHASE1E_INVENTORY_CSV,
    DEFAULT_PHASE1E_MANIFEST_JSON,
    DEFAULT_PHASE1E_SUITABILITY_JSON,
    DEFAULT_PHASE1F_HISTORY_CSV,
    DEFAULT_PHASE1F_REGISTRY_JSON,
    DEFAULT_PHASE1G_CHECKSUMS_SHA256,
    DEFAULT_PHASE1G_INVENTORY_CSV,
    DEFAULT_PHASE1G_VALIDATION_JSON,
    DEFAULT_RASTERS_ROOT_DIR,
    Phase1PipelineError,
    download_and_validate_phase1g_products,
    poll_phase1f_tasks,
    prepare_phase1e_exports,
    record_manifest_user_approval,
    submit_phase1f_approved_exports,
)
from processing.satellite.pilot_workflow import LiveEarthEngineBackendAdapter


def _cmd_phase1e_prepare(args: argparse.Namespace) -> int:
    manifest = prepare_phase1e_exports(
        gpkg_path=args.tile_grid.resolve(),
        phase1d_json_path=args.phase1d_json.resolve(),
        manifest_out_path=args.manifest_out.resolve(),
        suitability_out_path=args.suitability_out.resolve(),
        inventory_csv_path=args.inventory_csv.resolve(),
        drive_folder=args.drive_folder,
        enable_live_ee=args.enable_live_ee,
        cloud_project=args.project,
    )
    output_summary = {
        "status": "PHASE_1E_PREPARED_AWAITING_APPROVAL",
        "manifest_id": manifest["manifest_id"],
        "manifest_version": manifest["manifest_version"],
        "manifest_path": str(args.manifest_out.resolve()),
        "manifest_sha256": manifest["manifest_sha256"],
        "suitability_json_path": str(args.suitability_out.resolve()),
        "inventory_csv_path": str(args.inventory_csv.resolve()),
        "exports_submitted": manifest["exports_submitted"],
        "summary": manifest["summary"],
    }
    print(json.dumps(output_summary, indent=2, default=str))
    return 0


def _cmd_phase1f_approve(args: argparse.Namespace) -> int:
    export_ids = [x.strip() for x in args.export_ids.split(",") if x.strip()] if args.export_ids else None
    res = record_manifest_user_approval(
        manifest_path=args.manifest.resolve(),
        expected_manifest_sha256=args.manifest_sha256.strip(),
        approved_by=args.approved_by.strip(),
        approved_export_ids=export_ids,
    )
    print(json.dumps(res, indent=2, default=str))
    return 0


def _cmd_phase1f_submit(args: argparse.Namespace) -> int:
    if not args.enable_live_ee or not args.confirm_submit:
        print(
            "ERROR: Phase 1F submission is locked. Both --enable-live-ee and --confirm-submit are required.",
            file=sys.stderr,
        )
        return 1

    adapter = LiveEarthEngineBackendAdapter(
        cloud_project=args.project,
        allow_live_network=True,
        allow_export_submission=True,
    )
    init_res = adapter.initialize()
    if not init_res.get("initialized"):
        print(json.dumps(init_res, indent=2), file=sys.stderr)
        return 2

    res = submit_phase1f_approved_exports(
        manifest_path=args.manifest.resolve(),
        expected_manifest_sha256=args.manifest_sha256.strip(),
        enable_live_ee=args.enable_live_ee,
        confirm_submit=args.confirm_submit,
        live_adapter=adapter,
        registry_out_path=args.registry_out.resolve(),
        history_csv_path=args.history_csv.resolve(),
    )
    print(json.dumps(res, indent=2, default=str))
    return 0


def _cmd_phase1f_poll(args: argparse.Namespace) -> int:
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
        print(json.dumps(init_res, indent=2), file=sys.stderr)
        return 2

    res = poll_phase1f_tasks(
        live_adapter=adapter,
        registry_out_path=args.registry_out.resolve(),
        history_csv_path=args.history_csv.resolve(),
    )
    print(json.dumps(res, indent=2, default=str))
    return 0


def _cmd_phase1f_history(args: argparse.Namespace) -> int:
    mgr = StatusManager()
    with mgr._connect() as conn:
        products = [dict(r) for r in conn.execute("SELECT export_id, tile_id, temporal_window, product_resolution, suitability_classification, approval_status, lifecycle_state, ee_task_id, ee_task_state, retry_count FROM phase1_export_products ORDER BY export_id").fetchall()]
        history = [dict(r) for r in conn.execute("SELECT * FROM phase1f_task_history ORDER BY history_id ASC").fetchall()]
    print(
        json.dumps(
            {
                "product_count": len(products),
                "history_event_count": len(history),
                "products": products,
                "recent_history": history[-25:],
            },
            indent=2,
            default=str,
        )
    )
    return 0


def _cmd_phase1g_validate(args: argparse.Namespace) -> int:
    dl_adapter = OfflineLocalFixtureRecoveryAdapter(staging_dir=args.staging_dir.resolve())
    export_ids = [x.strip() for x in args.export_ids.split(",") if x.strip()] if args.export_ids else None
    res = download_and_validate_phase1g_products(
        manifest_path=args.manifest.resolve(),
        expected_manifest_sha256=args.manifest_sha256.strip(),
        download_adapter=dl_adapter,
        gpkg_path=args.tile_grid.resolve(),
        rasters_root_dir=args.rasters_dir.resolve(),
        validation_json_path=args.validation_json.resolve(),
        inventory_csv_path=args.inventory_csv.resolve(),
        checksums_sha256_path=args.checksums_out.resolve(),
        export_ids_filter=export_ids,
    )
    print(json.dumps(res, indent=2, default=str))
    return 0 if res["validation_failed_count"] == 0 and res["download_failed_count"] == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AP Cotton V2.0 — Phases 1E, 1F, and 1G Master Pipeline CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. phase1e-prepare
    p1e = sub.add_parser("phase1e-prepare", help="Run Phase 1E temporal suitability and export manifest preparation")
    p1e.add_argument(
        "--tile-grid",
        type=Path,
        default=V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg",
        help="Path to statewide_tile_grid_v2.gpkg",
    )
    p1e.add_argument(
        "--phase1d-json",
        type=Path,
        default=DEFAULT_PHASE1D_RECOMMENDED_JSON,
        help="Path to verified Phase 1D live preflight JSON",
    )
    p1e.add_argument("--manifest-out", type=Path, default=DEFAULT_PHASE1E_MANIFEST_JSON, help="Output manifest JSON")
    p1e.add_argument(
        "--suitability-out",
        type=Path,
        default=DEFAULT_PHASE1E_SUITABILITY_JSON,
        help="Output temporal suitability JSON",
    )
    p1e.add_argument(
        "--inventory-csv",
        type=Path,
        default=DEFAULT_PHASE1E_INVENTORY_CSV,
        help="Output export inventory CSV",
    )
    p1e.add_argument("--drive-folder", type=str, default=DEFAULT_DRIVE_FOLDER, help="Google Drive export folder")
    p1e.add_argument("--enable-live-ee", action="store_true", help="Query live EE for subwindow clear-pixel coverage")
    p1e.add_argument("--project", type=str, default=None, help="Optional Google Cloud Project ID for ee.Initialize")
    p1e.set_defaults(func=_cmd_phase1e_prepare)

    # 2. phase1f-approve
    p1f_app = sub.add_parser("phase1f-approve", help="Record explicit user approval of a Phase 1E manifest checksum")
    p1f_app.add_argument("--manifest", type=Path, default=DEFAULT_PHASE1E_MANIFEST_JSON, help="Manifest JSON path")
    p1f_app.add_argument("--manifest-sha256", type=str, required=True, help="Exact 64-char SHA-256 of the manifest")
    p1f_app.add_argument("--approved-by", type=str, required=True, help="User/operator recording approval")
    p1f_app.add_argument("--export-ids", type=str, default=None, help="Optional comma-separated subset of export IDs")
    p1f_app.set_defaults(func=_cmd_phase1f_approve)

    # 3. phase1f-submit
    p1f_sub = sub.add_parser("phase1f-submit", help="Submit approved Phase 1E exports to Earth Engine (locked)")
    p1f_sub.add_argument("--manifest", type=Path, default=DEFAULT_PHASE1E_MANIFEST_JSON, help="Manifest JSON path")
    p1f_sub.add_argument("--manifest-sha256", type=str, required=True, help="Exact 64-char SHA-256 of approved manifest")
    p1f_sub.add_argument("--enable-live-ee", action="store_true", help="Enable live Earth Engine connection")
    p1f_sub.add_argument("--confirm-submit", action="store_true", help="Confirm live task submission")
    p1f_sub.add_argument("--project", type=str, default=None, help="Optional Google Cloud Project ID")
    p1f_sub.add_argument("--registry-out", type=Path, default=DEFAULT_PHASE1F_REGISTRY_JSON, help="Task registry JSON")
    p1f_sub.add_argument("--history-csv", type=Path, default=DEFAULT_PHASE1F_HISTORY_CSV, help="Task history CSV")
    p1f_sub.set_defaults(func=_cmd_phase1f_submit)

    # 4. phase1f-poll
    p1f_poll = sub.add_parser("phase1f-poll", help="Poll live Earth Engine export task statuses")
    p1f_poll.add_argument("--enable-live-ee", action="store_true", help="Enable live Earth Engine connection")
    p1f_poll.add_argument("--project", type=str, default=None, help="Optional Google Cloud Project ID")
    p1f_poll.add_argument("--registry-out", type=Path, default=DEFAULT_PHASE1F_REGISTRY_JSON, help="Task registry JSON")
    p1f_poll.add_argument("--history-csv", type=Path, default=DEFAULT_PHASE1F_HISTORY_CSV, help="Task history CSV")
    p1f_poll.set_defaults(func=_cmd_phase1f_poll)

    # 5. phase1f-history
    p1f_hist = sub.add_parser("phase1f-history", help="Inspect Phase 1F task registry and status history")
    p1f_hist.set_defaults(func=_cmd_phase1f_history)

    # 6. phase1g-validate
    p1g = sub.add_parser("phase1g-validate", help="Recover and validate downloaded Phase 1G GeoTIFF products")
    p1g.add_argument("--manifest", type=Path, default=DEFAULT_PHASE1E_MANIFEST_JSON, help="Manifest JSON path")
    p1g.add_argument("--manifest-sha256", type=str, required=True, help="Exact 64-char SHA-256 of the manifest")
    p1g.add_argument("--staging-dir", type=Path, required=True, help="Directory containing downloaded GeoTIFF files")
    p1g.add_argument(
        "--tile-grid",
        type=Path,
        default=V2_ROOT / "geospatial" / "outputs" / "statewide_tile_grid_v2.gpkg",
        help="Path to statewide_tile_grid_v2.gpkg",
    )
    p1g.add_argument("--rasters-dir", type=Path, default=DEFAULT_RASTERS_ROOT_DIR, help="Organized V2 rasters root dir")
    p1g.add_argument("--validation-json", type=Path, default=DEFAULT_PHASE1G_VALIDATION_JSON, help="Output JSON")
    p1g.add_argument("--inventory-csv", type=Path, default=DEFAULT_PHASE1G_INVENTORY_CSV, help="Output CSV")
    p1g.add_argument("--checksums-out", type=Path, default=DEFAULT_PHASE1G_CHECKSUMS_SHA256, help="Output .sha256")
    p1g.add_argument("--export-ids", type=str, default=None, help="Optional comma-separated export IDs")
    p1g.set_defaults(func=_cmd_phase1g_validate)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Phase1PipelineError as exc:
        print(f"PHASE 1 PIPELINE ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
