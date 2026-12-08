import csv
import json
from datetime import datetime, timezone
from pathlib import Path

# Authoritative 26 districts of Andhra Pradesh
districts_26 = [
    {"name": "Alluri Sitharama Raju", "tier": "LOW", "target": 150},
    {"name": "Anakapalli", "tier": "MEDIUM", "target": 250},
    {"name": "Anantapur", "tier": "HIGH", "target": 500},
    {"name": "Annamayya", "tier": "MEDIUM", "target": 250},
    {"name": "Bapatla", "tier": "HIGH", "target": 450},
    {"name": "Chittoor", "tier": "MEDIUM", "target": 300},
    {"name": "Dr. B.R. Ambedkar Konaseema", "tier": "LOW", "target": 150},
    {"name": "East Godavari", "tier": "MEDIUM", "target": 250},
    {"name": "Eluru", "tier": "MEDIUM", "target": 300},
    {"name": "Guntur", "tier": "HIGH", "target": 600},
    {"name": "Kakinada", "tier": "LOW", "target": 150},
    {"name": "Krishna", "tier": "MEDIUM", "target": 300},
    {"name": "Kurnool", "tier": "HIGH", "target": 650},
    {"name": "NTR", "tier": "MEDIUM", "target": 300},
    {"name": "Nandyal", "tier": "HIGH", "target": 600},
    {"name": "Palnadu", "tier": "HIGH", "target": 600},
    {"name": "Parvathipuram Manyam", "tier": "LOW", "target": 150},
    {"name": "Prakasam", "tier": "HIGH", "target": 550},
    {"name": "Sri Potti Sriramulu Nellore", "tier": "MEDIUM", "target": 250},
    {"name": "Sri Sathya Sai", "tier": "HIGH", "target": 450},
    {"name": "Srikakulam", "tier": "LOW", "target": 150},
    {"name": "Tirupati", "tier": "LOW", "target": 150},
    {"name": "Visakhapatnam", "tier": "LOW", "target": 150},
    {"name": "Vizianagaram", "tier": "LOW", "target": 150},
    {"name": "West Godavari", "tier": "LOW", "target": 150},
    {"name": "YSR", "tier": "HIGH", "target": 450}
]

seasons = ["KHARIF_2023", "KHARIF_2024", "KHARIF_2025"]

sampling_rows = []
progress_rows = []

for d in sorted(districts_26, key=lambda x: x["name"]):
    name = d["name"]
    tier = d["tier"]
    target_annual = d["target"]
    cotton_target = int(target_annual * 0.5)
    non_cotton_target = target_annual - cotton_target

    sampling_rows.append({
        "district_name": name,
        "production_tier": tier,
        "priority_level": "P1" if tier == "HIGH" else ("P2" if tier == "MEDIUM" else "P3"),
        "annual_target_total": target_annual,
        "proposed_cotton_target": cotton_target,
        "proposed_non_cotton_target": non_cotton_target,
        "ratio_cotton_to_non_cotton": "1:1",
        "target_seasons": "KHARIF_2023, KHARIF_2024, KHARIF_2025",
        "min_geographic_separation_m": 30.0,
        "sampling_strategy": "STRATIFIED_CLUSTER_PER_MANDAL",
        "mandatory_evidence": "GEO_TAGGED_PHOTOS, CCE_RECORDS, FARMER_AADHAAR_HASH",
        "status_label": "PROPOSED_SAMPLING_TARGET"
    })

    progress_rows.append({
        "district_name": name,
        "production_tier": tier,
        "target_samples": target_annual,
        "verified_cotton_collected": 0,
        "verified_non_cotton_collected": 0,
        "pending_verification": 0,
        "rejected_samples": 0,
        "collection_progress_pct": 0.0,
        "readiness_status": "PENDING_FIELD_SURVEY",
        "last_audit_utc": datetime.now(timezone.utc).isoformat()
    })

out_dir = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\geospatial\outputs")
plan_csv = out_dir / "ap_cotton_sampling_plan_26_districts.csv"
with open(plan_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(sampling_rows[0].keys()))
    writer.writeheader()
    writer.writerows(sampling_rows)

prog_csv = out_dir / "ap_cotton_collection_progress.csv"
with open(prog_csv, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(progress_rows[0].keys()))
    writer.writeheader()
    writer.writerows(progress_rows)

print(f"Generated sampling plan: {plan_csv} ({len(sampling_rows)} districts)")
print(f"Generated collection progress: {prog_csv} ({len(progress_rows)} districts)")
