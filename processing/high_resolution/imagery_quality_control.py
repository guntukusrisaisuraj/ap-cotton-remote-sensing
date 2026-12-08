"""Quality control checks for high-resolution imagery."""
from __future__ import annotations

from typing import List, Set

from processing.high_resolution.imagery_ingestion import HighResImageRecord


def check_duplicate_image_ids(records: List[HighResImageRecord]) -> List[str]:
    seen: Set[str] = set()
    dups: List[str] = []
    for r in records:
        if r.image_id in seen:
            dups.append(r.image_id)
        seen.add(r.image_id)
    return dups
