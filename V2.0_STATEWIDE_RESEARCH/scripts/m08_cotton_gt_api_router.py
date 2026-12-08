"""M08 — FastAPI Router & Service Handlers for Cotton Ground-Truth Collection.

Exposes non-destructive endpoints for listing, creating, updating, submitting
independent reviews, retrieving class distributions, and exporting verified records.
Never exposes unverified records as verified.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import task390_cotton_gt_store as cgt


def create_m08_service(db_path: Path) -> dict[str, Any]:
    store = cgt.CottonGroundTruthStore(db_path)
    return {
        "list_records": store.list_records,
        "create_record": store.add_primary_label,
        "update_record": store.update_label,
        "submit_review": store.independent_verify,
        "get_record": store.get,
        "class_distribution": store.get_class_distribution,
        "export_verified": store.export_verified_training_dataset,
        "training_gate": store.check_training_gate,
    }
