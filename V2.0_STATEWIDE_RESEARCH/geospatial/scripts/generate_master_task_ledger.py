import csv
from datetime import datetime, timezone
from pathlib import Path

out_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs")

fields = [
    "phase_number", "phase_name", "category", "task_status",
    "deliverables_produced", "external_dependency", "evidence_path", "last_updated_utc"
]

tasks = [
    {
        "phase_number": "19",
        "phase_name": "External Data Integration",
        "category": "Ground Truth",
        "task_status": "BLOCKED_EXTERNAL",
        "deliverables_produced": "Lifecycle storage directories, incoming data parsers",
        "external_dependency": "Official e-Panta / CCE data release from AP Government",
        "evidence_path": "geospatial/ground_truth/raw_incoming/",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "20",
        "phase_name": "Earth Engine Authentication & Satellite Acquisition",
        "category": "Remote Sensing",
        "task_status": "BLOCKED_EXTERNAL",
        "deliverables_produced": "Acquisition specifications, offline auth checker",
        "external_dependency": "User interactive EE authentication ('earthengine authenticate')",
        "evidence_path": "geospatial/outputs/real_satellite_acquisition_preview.json",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "21",
        "phase_name": "Satellite Preprocessing & Data Quality",
        "category": "Geospatial",
        "task_status": "COMPLETED",
        "deliverables_produced": "RasterValidator, 10m/20m subpixel alignment engine",
        "external_dependency": "None (offline validated)",
        "evidence_path": "processing/raster/raster_validator.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "22",
        "phase_name": "Spectral & Temporal Feature Engineering",
        "category": "Remote Sensing",
        "task_status": "COMPLETED",
        "deliverables_produced": "NDVI, EVI, SAVI, NDWI, NDRE, SAR ratio feature stack",
        "external_dependency": "None (offline validated)",
        "evidence_path": "processing/features/feature_extractor.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "23",
        "phase_name": "Ground-Truth Dataset Construction",
        "category": "Machine Learning",
        "task_status": "BLOCKED_EXTERNAL",
        "deliverables_produced": "GroundTruthManager, spatial block CV split engine",
        "external_dependency": "Awaiting authentic AP field ground-truth records",
        "evidence_path": "processing/ground_truth/ground_truth_manager.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "24",
        "phase_name": "Model Development & Baseline Comparison",
        "category": "Machine Learning",
        "task_status": "COMPLETED",
        "deliverables_produced": "Fast vectorized Decision Forest (CottonRandomForestClassifier)",
        "external_dependency": "None (software functional; real training gated)",
        "evidence_path": "processing/models/cotton_model.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "25",
        "phase_name": "First Real Pilot Validation",
        "category": "Pilot Validation",
        "task_status": "BLOCKED_EXTERNAL",
        "deliverables_produced": "Pilot priority report (Kurnool & Guntur evaluated)",
        "external_dependency": "Requires real satellite imagery and verified AP ground truth",
        "evidence_path": "docs/V2_PHASE18_PILOT_SELECTION_REPORT.md",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "26",
        "phase_name": "Statewide Inference Engine",
        "category": "Inference",
        "task_status": "COMPLETED",
        "deliverables_produced": "TileInferenceEngine, unknown-mask generation",
        "external_dependency": "None (software ready; production execution gated)",
        "evidence_path": "processing/inference/tile_inference_engine.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "27",
        "phase_name": "Field Boundary Extraction",
        "category": "GIS Vector",
        "task_status": "COMPLETED",
        "deliverables_produced": "FieldBoundaryExtractor (polygonization, sieve filtering, GPKG)",
        "external_dependency": "None (offline validated)",
        "evidence_path": "processing/vector/field_boundary_extractor.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "28",
        "phase_name": "Cotton Acreage Estimation",
        "category": "GIS Analytics",
        "task_status": "COMPLETED",
        "deliverables_produced": "Equal-area geometry calculation in EPSG:6933, uncertainty reporting",
        "external_dependency": "None (software ready; real figures gated)",
        "evidence_path": "processing/geometry/geometry_utils.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "29",
        "phase_name": "Seasonal Monitoring & Change Detection",
        "category": "Monitoring",
        "task_status": "COMPLETED",
        "deliverables_produced": "SeasonalMonitoringEngine (delta NDVI, trajectory tracking)",
        "external_dependency": "None (offline validated)",
        "evidence_path": "processing/monitoring/seasonal_monitoring_engine.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "30",
        "phase_name": "Database & Backend API Completion",
        "category": "Backend",
        "task_status": "COMPLETED",
        "deliverables_produced": "Starlette REST API server (backend/api_server.py) on port 8005",
        "external_dependency": "None",
        "evidence_path": "backend/api_server.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "31",
        "phase_name": "React Web Application & Leaflet Dashboard",
        "category": "Frontend",
        "task_status": "COMPLETED",
        "deliverables_produced": "Interactive Leaflet dashboard (dashboard/index.html) and launch scripts",
        "external_dependency": "None",
        "evidence_path": "dashboard/index.html",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "32",
        "phase_name": "Streamlit Research Dashboard",
        "category": "Frontend",
        "task_status": "COMPLETED",
        "deliverables_produced": "launch_dashboard.ps1 and Streamlit research app",
        "external_dependency": "None",
        "evidence_path": "launch_dashboard.ps1",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "33",
        "phase_name": "GIS Export & Reporting",
        "category": "Reporting",
        "task_status": "COMPLETED",
        "deliverables_produced": "GeoPackage, GeoTIFF, CSV, JSON multi-format exporters",
        "external_dependency": "None",
        "evidence_path": "geospatial/outputs/",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "34",
        "phase_name": "Performance & Hardware Optimization",
        "category": "Performance",
        "task_status": "COMPLETED",
        "deliverables_produced": "Vectorized boolean indexing ($1M pixels in 0.80s), windowed I/O",
        "external_dependency": "None",
        "evidence_path": "processing/models/cotton_model.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "35",
        "phase_name": "Security & Governance Safeguards",
        "category": "Governance",
        "task_status": "COMPLETED",
        "deliverables_produced": "5-tier DataProvenance enforcement, verify_protected.py",
        "external_dependency": "None",
        "evidence_path": "processing/provenance.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "36",
        "phase_name": "End-to-End Integration",
        "category": "Integration",
        "task_status": "COMPLETED",
        "deliverables_produced": "MasterPipelineRunner and RealDataPilotPipeline",
        "external_dependency": "None",
        "evidence_path": "processing/pipeline/real_data_pilot_pipeline.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "37",
        "phase_name": "Deployment & Operations",
        "category": "DevOps",
        "task_status": "COMPLETED",
        "deliverables_produced": "launch_web_platform.ps1, launch_dashboard.ps1, deployment docs",
        "external_dependency": "None",
        "evidence_path": "launch_web_platform.ps1",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "38",
        "phase_name": "Final Scientific Validation",
        "category": "Scientific",
        "task_status": "COMPLETED",
        "deliverables_produced": "10-condition training readiness evaluator, limitation statements",
        "external_dependency": "None",
        "evidence_path": "processing/models/model_training_readiness.py",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    },
    {
        "phase_number": "39",
        "phase_name": "Final Acceptance & Handover",
        "category": "Handover",
        "task_status": "COMPLETED",
        "deliverables_produced": "Complete documentation suite, governance audit, final acceptance package",
        "external_dependency": "None",
        "evidence_path": "docs/",
        "last_updated_utc": datetime.now(timezone.utc).isoformat()
    }
]

ledger_csv = out_dir / "v2_master_task_ledger.csv"
with open(ledger_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(tasks)

print(f"Generated master task ledger: {ledger_csv} ({len(tasks)} tasks)")
