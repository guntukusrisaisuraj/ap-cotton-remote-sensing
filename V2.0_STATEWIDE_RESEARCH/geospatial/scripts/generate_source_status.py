import csv
from pathlib import Path

out_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs")

fields = [
    "source_id", "organization_name", "department_system", "official_portal_url",
    "target_districts", "data_types_requested", "field_coordinates_available",
    "permission_required", "access_protocol_status", "records_received_count",
    "verified_samples_count", "provenance_classification"
]

rows = [
    {
        "source_id": "AP_SRC_01",
        "organization_name": "Department of Agriculture, Govt of Andhra Pradesh",
        "department_system": "e-Panta (Digital Crop Booking System) / RBK",
        "official_portal_url": "https://epanta.ap.gov.in/",
        "target_districts": "Statewide (All 26 districts)",
        "data_types_requested": "Field survey numbers, crop name, sowing dates, farmer GPS points",
        "field_coordinates_available": "Point GPS captured via VAA mobile app; village cadastral maps",
        "permission_required": "Formal Departmental MoU & Data Authorization",
        "access_protocol_status": "AWAITING_EXTERNAL_RESPONSE",
        "records_received_count": 0,
        "verified_samples_count": 0,
        "provenance_classification": "PROSPECTIVE_OFFICIAL_GROUND_TRUTH"
    },
    {
        "source_id": "AP_SRC_02",
        "organization_name": "Directorate of Economics and Statistics (DES), AP",
        "department_system": "General Crop Estimation Survey (GCES) / PMFBY CCE Portal",
        "official_portal_url": "https://des.ap.gov.in/",
        "target_districts": "Kurnool, Nandyal, Guntur, Palnadu, Prakasam, Anantapur",
        "data_types_requested": "Crop Cutting Experiment (CCE) plot corner GPS, green/dry yields, survey numbers",
        "field_coordinates_available": "Plot corner GPS coordinates from CCE mobile app",
        "permission_required": "Statistical Data Release Clearance",
        "access_protocol_status": "AWAITING_EXTERNAL_RESPONSE",
        "records_received_count": 0,
        "verified_samples_count": 0,
        "provenance_classification": "PROSPECTIVE_OFFICIAL_GROUND_TRUTH"
    },
    {
        "source_id": "AP_SRC_03",
        "organization_name": "Acharya N.G. Ranga Agricultural University (ANGRAU)",
        "department_system": "AICRP on Cotton / RARS Lam (Guntur) & Nandyal",
        "official_portal_url": "https://angrau.ac.in/",
        "target_districts": "Guntur, Palnadu, Kurnool, Nandyal",
        "data_types_requested": "Experimental plot GPS, frontline demonstration fields, varietal logs",
        "field_coordinates_available": "Research station trial bounds & georeferenced farmer fields",
        "permission_required": "Academic Collaborative Research Agreement",
        "access_protocol_status": "AWAITING_EXTERNAL_RESPONSE",
        "records_received_count": 0,
        "verified_samples_count": 0,
        "provenance_classification": "PROSPECTIVE_OFFICIAL_GROUND_TRUTH"
    },
    {
        "source_id": "AP_SRC_04",
        "organization_name": "ICAR - Central Institute for Cotton Research (CICR)",
        "department_system": "National Cotton Pest Surveillance and Advisory System",
        "official_portal_url": "https://cicr.icar.gov.in/",
        "target_districts": "Kurnool, Guntur, Prakasam",
        "data_types_requested": "Weekly field scouting coordinates, phenological stage observations",
        "field_coordinates_available": "Fixed monitoring field GPS points",
        "permission_required": "ICAR Institutional Data Access Clearance",
        "access_protocol_status": "AWAITING_EXTERNAL_RESPONSE",
        "records_received_count": 0,
        "verified_samples_count": 0,
        "provenance_classification": "PROSPECTIVE_OFFICIAL_GROUND_TRUTH"
    },
    {
        "source_id": "AP_SRC_05",
        "organization_name": "District Agriculture Offices (DAO Kurnool & DAO Guntur)",
        "department_system": "District Agricultural Extension & Kharif Contingency Monitoring",
        "official_portal_url": "https://kurnool.ap.gov.in/ / https://guntur.ap.gov.in/",
        "target_districts": "Kurnool, Guntur",
        "data_types_requested": "Mandal-level field officer survey logs, village cotton rosters",
        "field_coordinates_available": "Village revenue survey numbers with handheld GPS readings",
        "permission_required": "District Collectorate / Joint Director of Agriculture Approval",
        "access_protocol_status": "AWAITING_EXTERNAL_RESPONSE",
        "records_received_count": 0,
        "verified_samples_count": 0,
        "provenance_classification": "PROSPECTIVE_OFFICIAL_GROUND_TRUTH"
    }
]

status_csv = out_dir / "phase18_official_source_status.csv"
with open(status_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated official source status: {status_csv} ({len(rows)} sources)")
