import csv
from pathlib import Path

out_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs")

fields = [
    "permission_id", "source_id", "target_organization", "dataset_requested",
    "permission_level_required", "legal_basis", "data_custodian",
    "requisition_package_ref", "current_permission_status", "submitted_with_user_auth",
    "response_received", "anonymization_required", "notes"
]

rows = [
    {
        "permission_id": "PERM_REQ_001",
        "source_id": "AP_SRC_01",
        "target_organization": "Department of Agriculture, Govt of Andhra Pradesh",
        "dataset_requested": "e-Panta Kharif 2020-2024 Crop Booking Geo-Database",
        "permission_level_required": "State Departmental Data Sharing Agreement",
        "legal_basis": "AP State Agricultural Research Data Policy",
        "data_custodian": "Commissioner of Agriculture, Guntur",
        "requisition_package_ref": "docs/PHASE18_OFFICIAL_DATA_REQUEST_PROTOCOL.md",
        "current_permission_status": "AWAITING_EXTERNAL_RESPONSE",
        "submitted_with_user_auth": False,
        "response_received": False,
        "anonymization_required": True,
        "notes": "Formal request package prepared. Submission strictly requires explicit user authorization."
    },
    {
        "permission_id": "PERM_REQ_002",
        "source_id": "AP_SRC_02",
        "target_organization": "Directorate of Economics and Statistics (DES), AP",
        "dataset_requested": "GCES / PMFBY Crop Cutting Experiment Plot Coordinates & Yields",
        "permission_level_required": "Directorate Statistical Release Authorization",
        "legal_basis": "Collection of Statistics Act / Official Research Use",
        "data_custodian": "Director, DES AP, Vijayawada",
        "requisition_package_ref": "docs/PHASE18_OFFICIAL_DATA_REQUEST_PROTOCOL.md",
        "current_permission_status": "AWAITING_EXTERNAL_RESPONSE",
        "submitted_with_user_auth": False,
        "response_received": False,
        "anonymization_required": True,
        "notes": "Covers primary cotton mandals in Kurnool and Guntur."
    },
    {
        "permission_id": "PERM_REQ_003",
        "source_id": "AP_SRC_03",
        "target_organization": "Acharya N.G. Ranga Agricultural University (ANGRAU)",
        "dataset_requested": "AICRP Cotton Trial Plots & Georeferenced FLD Fields",
        "permission_level_required": "Institutional Academic MoU",
        "legal_basis": "University Collaborative Research Framework",
        "data_custodian": "Director of Research, ANGRAU Lam Farm",
        "requisition_package_ref": "docs/PHASE18_OFFICIAL_DATA_REQUEST_PROTOCOL.md",
        "current_permission_status": "AWAITING_EXTERNAL_RESPONSE",
        "submitted_with_user_auth": False,
        "response_received": False,
        "anonymization_required": False,
        "notes": "Provides high-confidence Tier 1 research trial ground truth."
    }
]

perm_csv = out_dir / "phase18_data_permission_register.csv"
with open(perm_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated permission register: {perm_csv} ({len(rows)} requests)")
