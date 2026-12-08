# AP Cotton V2.0 — Official Data Acquisition Request Protocol (Phase 18)

## 1. Purpose & Administrative Framework

This protocol specifies the formal procedure for requesting, acquiring, and registering authentic agricultural field data from the Government of Andhra Pradesh (Department of Agriculture, DES) and agricultural research bodies (ANGRAU, ICAR-CICR) to support the AP Cotton Detection System V2.0.

In strict accordance with Phase 18 governance rules:
- **No data requests are submitted without explicit user authorization.**
- **All prepared requisition packages are archived in `AWAITING_EXTERNAL_RESPONSE` status.**
- **No official responses, letters, or approvals may be simulated or fabricated.**

---

## 2. Requisition Package Components

Every formal data requisition package includes:
1. **Official Covering Requisition Letter:** Addressed to the designated Data Custodian (Commissioner of Agriculture / Director of Statistics).
2. **Technical Data Requirements Specification:** Complete specification detailing requested fields, geographic scope, temporal windows, and delivery formats (refer to `PHASE18_DATA_REQUIREMENTS_SPECIFICATION.md`).
3. **Data Protection & Anonymization Undertaking:** Commitment to hash or remove personal identifiers (Aadhaar, mobile numbers) prior to algorithmic processing.
4. **Non-Commercial Research Declaration:** Affirmation that data will be utilized strictly for open scientific agricultural monitoring and public crop risk analysis.

---

## 3. Data Ingestion & Audit Pipeline

Upon receipt of an authentic dataset through authorized channels:
1. **Cryptographic Sealing:** Raw received files (CSV, XLSX, GeoJSON, Shapefile) are saved to `geospatial/ground_truth/raw_incoming/<SOURCE_ID>/` as immutable evidence with SHA-256 checksums recorded immediately.
2. **Schema & Spatial Validation:** Ingested via `GroundTruthManager.ingest_official_records()`, verifying AP boundary containment and schema conformance.
3. **Status Staging:** Imported records enter the system as `PENDING_INSPECTION`.
4. **Independent Certification:** Records are only elevated to `VERIFIED_COTTON` or `VERIFIED_NON_COTTON` after independent agronomist sign-off or Tier 2 CCE confirmation. No automatic elevation occurs.
