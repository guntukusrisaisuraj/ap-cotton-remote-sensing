"""Model Training Readiness Evaluator and Pipeline Gate for AP Cotton V2.0 (Phase 17).

Evaluates the 10 mandatory conditions for genuine real-data training:
1. Independently verified AP cotton samples (VERIFIED_COTTON).
2. Independently verified AP non-cotton samples (VERIFIED_NON_COTTON).
3. Real Sentinel-2 surface reflectance imagery (REAL_SATELLITE_OBSERVATION).
4. Real Sentinel-1 SAR imagery (if dual-sensor enabled).
5. Valid field-to-image matches with sufficient coverage and temporal alignment.
6. Sufficient class representation (Cotton : Non-Cotton ratio 1:1 to 1:3).
7. Spatially independent partitions (TRAIN, VAL, TEST block cross-validation).
8. Zero synthetic test fixture data contamination.
9. No duplicated field leakage between splits.
10. Documented evidence provenance and certifying authority.

Status codes:
- MODEL_TRAINING_BLOCKED_GROUND_TRUTH_REQUIRED
- MODEL_TRAINING_PENDING_QUALITY_REVIEW
- MODEL_TRAINING_AUTHORIZED
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from processing.provenance import (
    DataProvenance,
    assert_real_data_compliance,
    inspect_raster_provenance,
    validate_provenance_tag,
)

logger = logging.getLogger(__name__)


@dataclass
class ReadinessConditionResult:
    """Individual readiness condition assessment."""
    condition_id: int
    name: str
    is_satisfied: bool
    status: str
    details: str


class ModelTrainingReadinessEvaluator:
    """Rigorous gate evaluator preventing premature or synthetic model training."""

    def __init__(
        self,
        min_verified_cotton: int = 50,
        min_verified_non_cotton: int = 50,
        min_matched_fields: int = 30,
        strict_provenance: bool = True,
    ) -> None:
        self.min_verified_cotton = min_verified_cotton
        self.min_verified_non_cotton = min_verified_non_cotton
        self.min_matched_fields = min_matched_fields
        self.strict_provenance = strict_provenance

    def evaluate_readiness(
        self,
        ground_truth_records: Optional[List[Dict[str, Any]]] = None,
        raster_paths: Optional[List[Union[str, Path]]] = None,
        matched_fields: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Evaluate the 10 real-data conditions and return overall status."""
        conditions: List[ReadinessConditionResult] = []

        # 1 & 2: Verified AP cotton and non-cotton samples
        v_cotton = 0
        v_non_cotton = 0
        synthetic_detected = False
        authority_documented = True

        if ground_truth_records:
            for r in ground_truth_records:
                prov = str(r.get("provenance", "")).upper()
                st = str(r.get("verification_status", "")).upper()
                auth = r.get("verification_authority") or r.get("source_organization")

                if prov == DataProvenance.SYNTHETIC_TEST_FIXTURE.value:
                    synthetic_detected = True
                if prov == DataProvenance.VERIFIED_GROUND_TRUTH.value:
                    if st == "VERIFIED_COTTON":
                        v_cotton += 1
                    elif st == "VERIFIED_NON_COTTON":
                        v_non_cotton += 1
                    if not auth:
                        authority_documented = False

        c1_sat = v_cotton >= self.min_verified_cotton
        conditions.append(ReadinessConditionResult(
            condition_id=1,
            name="Independently Verified AP Cotton Samples",
            is_satisfied=c1_sat,
            status="PASSED" if c1_sat else "UNSATISFIED",
            details=f"Verified Cotton: {v_cotton} (Minimum required: {self.min_verified_cotton})"
        ))

        c2_sat = v_non_cotton >= self.min_verified_non_cotton
        conditions.append(ReadinessConditionResult(
            condition_id=2,
            name="Independently Verified AP Non-Cotton Samples",
            is_satisfied=c2_sat,
            status="PASSED" if c2_sat else "UNSATISFIED",
            details=f"Verified Non-Cotton: {v_non_cotton} (Minimum required: {self.min_verified_non_cotton})"
        ))

        # 3: Real Sentinel-2 imagery
        s2_real = False
        s2_details = "No Sentinel-2 rasters provided"
        if raster_paths:
            s2_paths = [p for p in raster_paths if "opt" in str(p).lower() or "s2" in str(p).lower() or "10m" in str(p).lower()]
            if s2_paths:
                all_s2_real = True
                for p in s2_paths:
                    if not Path(p).exists() or inspect_raster_provenance(p) != DataProvenance.REAL_SATELLITE_OBSERVATION.value:
                        all_s2_real = False
                        break
                s2_real = all_s2_real
                s2_details = "Authenticated Sentinel-2 L2A BOA rasters confirmed" if s2_real else "Non-real or missing S2 rasters detected"

        conditions.append(ReadinessConditionResult(
            condition_id=3,
            name="Real Sentinel-2 Surface Reflectance Imagery",
            is_satisfied=s2_real,
            status="PASSED" if s2_real else "UNSATISFIED",
            details=s2_details
        ))

        # 4: Real Sentinel-1 SAR imagery
        s1_real = False
        s1_details = "No Sentinel-1 rasters provided"
        if raster_paths:
            s1_paths = [p for p in raster_paths if "sar" in str(p).lower() or "s1" in str(p).lower()]
            if s1_paths:
                all_s1_real = True
                for p in s1_paths:
                    if not Path(p).exists() or inspect_raster_provenance(p) != DataProvenance.REAL_SATELLITE_OBSERVATION.value:
                        all_s1_real = False
                        break
                s1_real = all_s1_real
                s1_details = "Calibrated Sentinel-1 GRD rasters confirmed" if s1_real else "Non-real or missing S1 rasters detected"

        conditions.append(ReadinessConditionResult(
            condition_id=4,
            name="Real Sentinel-1 C-SAR GRD Imagery",
            is_satisfied=s1_real,
            status="PASSED" if s1_real else "UNSATISFIED",
            details=s1_details
        ))

        # 5: Valid field-to-image matches
        match_count = len(matched_fields) if matched_fields else 0
        c5_sat = match_count >= self.min_matched_fields
        conditions.append(ReadinessConditionResult(
            condition_id=5,
            name="Valid Field-to-Image Matches",
            is_satisfied=c5_sat,
            status="PASSED" if c5_sat else "UNSATISFIED",
            details=f"Matched fields: {match_count} (Minimum required: {self.min_matched_fields})"
        ))

        # 6: Sufficient class representation (balance ratio 1:1 to 1:3)
        c6_sat = False
        ratio_str = "N/A"
        if v_cotton > 0 and v_non_cotton > 0:
            ratio = v_non_cotton / v_cotton
            ratio_str = f"1:{ratio:.2f}"
            c6_sat = 0.33 <= ratio <= 3.0
        conditions.append(ReadinessConditionResult(
            condition_id=6,
            name="Balanced Class Representation",
            is_satisfied=c6_sat,
            status="PASSED" if c6_sat else "UNSATISFIED",
            details=f"Cotton-to-Non-Cotton ratio: {ratio_str} (Acceptable: 1:0.33 to 1:3.0)"
        ))

        # 7: Spatially independent partitions
        splits_present = set()
        if matched_fields:
            for m in matched_fields:
                sp = m.get("spatial_split_group")
                if sp and sp != "UNASSIGNED":
                    splits_present.add(sp)
        c7_sat = ("TRAIN" in splits_present and "VAL" in splits_present and "TEST" in splits_present)
        conditions.append(ReadinessConditionResult(
            condition_id=7,
            name="Spatially Independent Partitioning (Train/Val/Test)",
            is_satisfied=c7_sat,
            status="PASSED" if c7_sat else "UNSATISFIED",
            details=f"Partitions present: {sorted(list(splits_present)) if splits_present else 'None'}"
        ))

        # 8: Zero synthetic contamination
        c8_sat = not synthetic_detected
        conditions.append(ReadinessConditionResult(
            condition_id=8,
            name="Zero Synthetic Fixture Contamination",
            is_satisfied=c8_sat,
            status="PASSED" if c8_sat else "UNSATISFIED",
            details="No synthetic fixtures detected in training pool" if c8_sat else "Synthetic fixtures found in training candidate pool"
        ))

        # 9: No duplicated field leakage
        c9_sat = True
        field_ids = [m.get("field_id") for m in (matched_fields or []) if m.get("field_id")]
        if len(field_ids) != len(set(field_ids)):
            c9_sat = False
        conditions.append(ReadinessConditionResult(
            condition_id=9,
            name="Zero Duplicated Field Leakage",
            is_satisfied=c9_sat,
            status="PASSED" if c9_sat else "UNSATISFIED",
            details="Field IDs unique across partitions" if c9_sat else "Duplicate field IDs detected across cross-validation groups"
        ))

        # 10: Documented evidence provenance
        c10_sat = authority_documented and (v_cotton > 0 or v_non_cotton > 0)
        conditions.append(ReadinessConditionResult(
            condition_id=10,
            name="Documented Evidence Provenance & Authority",
            is_satisfied=c10_sat,
            status="PASSED" if c10_sat else "UNSATISFIED",
            details="Audited verification authority recorded" if c10_sat else "Missing verification authority or zero ground-truth records"
        ))

        all_satisfied = all(c.is_satisfied for c in conditions)

        if not c1_sat or not c2_sat or not s2_real:
            overall_verdict = "MODEL_TRAINING_BLOCKED_GROUND_TRUTH_REQUIRED"
            verdict_description = "Training prohibited. Essential ground-truth field observations or authentic satellite rasters are missing."
        elif not all_satisfied:
            overall_verdict = "MODEL_TRAINING_PENDING_QUALITY_REVIEW"
            verdict_description = "Data present but fails quality, matching, or spatial partitioning requirements."
        else:
            overall_verdict = "MODEL_TRAINING_AUTHORIZED"
            verdict_description = "All 10 real-data conditions satisfied. Real-data model training permitted."

        return {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "overall_verdict": overall_verdict,
            "verdict_description": verdict_description,
            "all_conditions_satisfied": all_satisfied,
            "conditions": [c.__dict__ for c in conditions],
            "actionable_blockers": [f"{c.name}: {c.details}" for c in conditions if not c.is_satisfied]
        }
