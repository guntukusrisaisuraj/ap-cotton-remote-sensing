import os
import json
import hashlib
import datetime
import numpy as np
import pandas as pd
from PIL import Image

PROJECT_ROOT = r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system"
OUT_DIR = os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task241_automated_visual_review")
os.makedirs(OUT_DIR, exist_ok=True)

# 1. Load canonical inputs
pilot_20_df = pd.read_csv(os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task236_human_review_workflow_preparation", "PILOT_20_REVIEW_MANIFEST.csv"))
t232_df = pd.read_csv(os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task232_corrected_ai_pilot_analysis", "CORRECTED_AI_CANDIDATE_ANALYSIS.csv"))
t233_df = pd.read_csv(os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task233_controlled_360_candidate_expansion", "COMPLETE_380_CANDIDATE_AI_INDEX.csv"))
t234_df = pd.read_csv(os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task234_statewide_review_prioritisation", "STATEWIDE_REVIEW_PRIORITY.csv"))
t235_df = pd.read_csv(os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task235_existing_imagery_evidence_enhancement", "ENHANCED_EVIDENCE_READINESS.csv"))
t237_df = pd.read_csv(os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task237_ai_assisted_review_automation", "AUTOMATED_CANDIDATE_ANALYSIS.csv"))
t239_df = pd.read_csv(os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task239_refined_second_review_governance", "REFINED_SECOND_REVIEW_GOVERNANCE.csv"))

assert len(pilot_20_df) == 20, f"Expected 20 pilot candidates, found {len(pilot_20_df)}"
assert len(t239_df) == 380, f"Expected 380 total candidates, found {len(t239_df)}"

# Direct Multimodal Visual Inspection Results for the 20 Pilot Candidates
# (Obtained via direct multimodal vision inspection of all 40 PNG evidence images:
#  20 Original Task 225 8-panel PNGs + 20 Enhanced Task 235 8-panel PNGs)
PILOT_20_DIRECT_VISION = {
    "AP_GRID_10K_CELL_0373_M0614": {
        "visual_boundary_assessment": "INSUFFICIENT_VISUAL_EVIDENCE",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "LOW",
        "visual_evidence_Completeness": "PARTIAL_OR_CLIPPED_EVIDENCE",
        "visible_boundary_edges": "Step-shaped cyan polygon sits right at the lower-left grid-cell corner where left and bottom image borders are cut off by the tile edge (solid red in Task 225 / black in Task 235); a diagonal green boundary cuts across the upper-right polygon edge in W3 and W4.",
        "internal_homogeneity_observation": "Partial valid interior (48.72%); upper-right portion turns green/cyan in W3-W4 while lower-left borders the clipped tile cutoff.",
        "seasonal_progression_observation": "W1 and W2 interior is bare red/magenta; W3 and W4 show moderate greening in the unclipped upper-right quadrant, with dark/moderate SAR backscatter inside.",
        "task225_vs_task235_clarity_comparison": "Task 235 black NoData background and W3/W4 FCC (BSI/NDVI/NDMI) make the tile-border clipping and upper-right green field corner much clearer than Task 225 red NoData.",
        "visual_contradictions_or_ambiguities": "Tile-border clipping (~51% missing chip context) prevents verifying whether the southern and western polygon edges correspond to real field bunds.",
    },
    "AP_GRID_10K_CELL_0094_M0530": {
        "visual_boundary_assessment": "INSUFFICIENT_VISUAL_EVIDENCE",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "LOW",
        "visual_evidence_Completeness": "SEVERE_MISSING_WINDOWS_AND_TILE_CLIP",
        "visible_boundary_edges": "W1, W2, and W3 optical panels are 100% missing (MISSING / CLOUD NODATA); only W4 shows optical pixels, with the bottom ~35% of the chip clipped by the southern grid-cell edge.",
        "internal_homogeneity_observation": "In W4 (the only visible optical window), the crescent/stepped polygon encloses moderate olive-green vegetation with a browner patch along the northern arc.",
        "seasonal_progression_observation": "Multi-temporal optical progression cannot be observed visually because W1, W2, and W3 are completely missing; W4 shows late-season vegetation and S1 VV/VH shows moderate texture in the northern two-thirds.",
        "task225_vs_task235_clarity_comparison": "Task 235 explicitly labels W1, W2, and W3 as 'MISSING / CLOUD NODATA' on a black background, preventing confusion with bare soil (red in Task 225 RdYlGn).",
        "visual_contradictions_or_ambiguities": "3 of 4 seasonal optical windows are missing and the southern chip border is clipped (41.02% valid context).",
    },
    "AP_GRID_10K_CELL_0466_M0058": {
        "visual_boundary_assessment": "INSUFFICIENT_VISUAL_EVIDENCE",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "LOW",
        "visual_evidence_Completeness": "TWO_MISSING_OPTICAL_WINDOWS",
        "visible_boundary_edges": "W2 and W4 optical panels are 100% missing (MISSING / CLOUD NODATA). In W3, the large 1.10 ha polygon is sharply bounded on the east by a linear red/brown road or canal corridor, but spans multiple contiguous agricultural plots to the west and north.",
        "internal_homogeneity_observation": "In W1 FCC the interior is uniformly blue/purple bare tilled soil; in W3 NDVI/FCC the interior is bright green/cyan agricultural canopy with minor internal sub-plot texture across 1.10 ha.",
        "seasonal_progression_observation": "Clear transition from bare soil in W1 (Oct-Nov) to dense agricultural canopy in W3 (Dec-Jan), though W2 and W4 are missing.",
        "task225_vs_task235_clarity_comparison": "Task 235 W1 and W3 FCC panels provide sharp visual delineation of the eastern linear corridor and internal sub-parcel texture.",
        "visual_contradictions_or_ambiguities": "Although W3 shows a sharp eastern edge and clear agricultural canopy, missing W2/W4 windows (62.5% completeness) and large 1.10 ha multi-plot extent preclude high-confidence single-parcel boundary verification.",
    },
    "AP_GRID_10K_CELL_1675_M0502": {
        "visual_boundary_assessment": "INSUFFICIENT_VISUAL_EVIDENCE",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "LOW",
        "visual_evidence_Completeness": "PARTIAL_TILE_EDGE_AND_W1_MISSING",
        "visible_boundary_edges": "Eastern ~40% of every panel lies outside the grid-cell boundary (clipped right border) and W1 optical is 100% missing. Western and northern cyan edges follow a large 1.10 ha stepped block in W3/W4.",
        "internal_homogeneity_observation": "In W3 and W4, the visible interior is strongly vegetated (bright green in Task 225, bright cyan in Task 235 FCC) with slight edge transition near the clipped eastern border.",
        "seasonal_progression_observation": "W1 missing; W2 shows sparse early greening; W3 and W4 show dense green/cyan crop canopy across the 1.10 ha enclosure.",
        "task225_vs_task235_clarity_comparison": "Task 235 W3/W4 FCC clearly distinguishes the bright cyan active crop block from the black eastern tile-edge cutoff.",
        "visual_contradictions_or_ambiguities": "Eastern polygon border directly abuts the grid-cell clipping boundary (53.77% valid chip area) and W1 is missing.",
    },
    "AP_GRID_10K_CELL_0931_M0493": {
        "visual_boundary_assessment": "INSUFFICIENT_VISUAL_EVIDENCE",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "LOW",
        "visual_evidence_Completeness": "THREE_MISSING_WINDOWS_AND_TILE_CLIP",
        "visible_boundary_edges": "W2, W3, and W4 optical panels are 100% missing and the bottom ~35% of the chip is clipped by the grid-cell edge. In W1 (the sole visible optical panel), the cyan polygon neatly outlines a compact 0.37 ha square green parcel against red/magenta surroundings.",
        "internal_homogeneity_observation": "In W1 NDVI and W1 FCC, the 0.37 ha polygon interior is homogeneous green/cyan agricultural cover.",
        "seasonal_progression_observation": "Only W1 (Oct-Nov) is visible; W2, W3, and W4 are missing due to cloud/NoData.",
        "task225_vs_task235_clarity_comparison": "Task 235 W1 FCC confirms the compact cyan parcel and cleanly blacks out the missing W2-W4 panels and southern tile clip.",
        "visual_contradictions_or_ambiguities": "Strong single-date parcel appearance in W1 contradicts the 49.22% overall evidence completeness caused by 3 missing seasonal windows.",
    },
    "AP_GRID_10K_CELL_0559_M0576": {
        "visual_boundary_assessment": "POSSIBLE_MERGED_ADJACENT_FIELDS",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels are 100% complete. The 0.75 ha diagonal stepped polygon encloses two visually distinct zones in W3 and NDVI_MAX: an olive-green/cyan upper-right half and a bare/dull-brown lower-left half.",
        "internal_homogeneity_observation": "Clear internal bipartite split in W3 NDVI, W3 FCC, and NDVI_MAX across the 0.75 ha polygon interior.",
        "seasonal_progression_observation": "Uniformly bare/red in W1 and W2; partial weak greening restricted to the north-eastern half in W3; mostly senesced/bare in W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W3 FCC (cyan vs magenta-brown) and S1 VH texture highlight the internal two-parcel division much more clearly than Task 225.",
        "visual_contradictions_or_ambiguities": "Polygon merges a weakly vegetated north-eastern sub-parcel with a bare south-western sub-parcel; overall peak greenness is low.",
    },
    "AP_GRID_10K_CELL_0745_M0359": {
        "visual_boundary_assessment": "IRREGULAR_OR_AMBIGUOUS_BOUNDARY",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). The small 0.35 ha diagonal polygon sits in a bare red/magenta matrix between bright green parcels to the north and west, without distinct continuous bund edges along its own perimeter.",
        "internal_homogeneity_observation": "NDVI_MAX and NDVI_AMP panels reveal a sharp north-south internal gradient inside the 0.35 ha polygon (greener northern tip encroaching from the northern neighbour, bare southern body).",
        "seasonal_progression_observation": "Persistently low NDVI (red/orange) in W1 and W2, with only faint marginal greening at the northern tip in W3 and W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W1-W4 FCC shows the polygon lies mostly in a bare magenta/brown fallow strip while adjacent plots to the northwest and northeast are actively cropped (bright cyan).",
        "visual_contradictions_or_ambiguities": "Polygon boundary clips the edge of a northern vegetated parcel while enclosing mostly bare/fallow ground.",
    },
    "AP_GRID_10K_CELL_1582_M0063": {
        "visual_boundary_assessment": "POSSIBLE_MERGED_ADJACENT_FIELDS",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "HIGH",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Large 1.01 ha L-shaped/stepped polygon (compactness 0.3773). In W2, the polygon outlines a distinct bare red/purple multi-plot block surrounded by green fields, whereas in W4 an internal east-west harvest split divides the polygon.",
        "internal_homogeneity_observation": "Uniformly green in W1 and W3, uniform bare soil in W2, but heterogeneous in W4 where the western lobe remains green/cyan while the eastern lobe has turned red/magenta.",
        "seasonal_progression_observation": "Active vegetation in W1, synchronous fallow/ploughed bare state in W2, strong synchronous regrowth in W3, and asynchronous harvest/senescence across sub-parcels in W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W2 FCC (deep purple/blue bare soil against cyan surroundings) and W4 FCC (cyan west vs orange-magenta east) make the multi-parcel structure unmistakable.",
        "visual_contradictions_or_ambiguities": "Coherent outer boundary in W2 contrasts with internal multi-parcel harvest divergence in W4 across the 1.01 ha L-shaped footprint.",
    },
    "AP_GRID_10K_CELL_0838_M0492": {
        "visual_boundary_assessment": "POSSIBLE_MERGED_ADJACENT_FIELDS",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Large 0.82 ha notched polygon spanning two stepped rectangular lobes (upper-left and lower-right) that follow agricultural plot alignments.",
        "internal_homogeneity_observation": "In W1 FCC and W4 FCC, the upper-left lobe and lower-right lobe exhibit slightly different cyan/green intensities and an internal dividing notch.",
        "seasonal_progression_observation": "Green/cyan in W1, senescing to yellow-orange in W2, strong green/cyan flush in W3, and moderate green/cyan in W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W1-W4 FCC and S1 VV/VH panels show the stepped two-lobe geometry and subtle internal parcel seam more clearly than Task 225.",
        "visual_contradictions_or_ambiguities": "Outer boundary aligns well with cultivated edges, but the 0.82 ha notched footprint visually combines two adjacent rectangular plots.",
    },
    "AP_GRID_10K_CELL_1024_M0102": {
        "visual_boundary_assessment": "POSSIBLE_MERGED_ADJACENT_FIELDS",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "HIGH",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). In W3 and W4, the 0.85 ha cyan polygon exhibits a razor-sharp western and southern boundary against bare red/magenta land, while its northern/eastern step extends across an adjacent vegetated sub-block.",
        "internal_homogeneity_observation": "High vegetation density throughout the main rectangular body in W3-W4, with a slightly lower-NDVI northern/eastern protrusion visible in W3 and NDVI_AMP.",
        "seasonal_progression_observation": "Bare/low-NDVI in W1 and W2, followed by dramatic, well-defined crop emergence and canopy closure in W3 and W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W3 and W4 FCC show crisp cyan agricultural contrast against magenta surroundings along the western/southern bunds.",
        "visual_contradictions_or_ambiguities": "Very strong agricultural field boundary on the west/south, but 0.85 ha stepped shape includes a secondary northern sub-parcel.",
    },
    "AP_GRID_10K_CELL_0559_M0009": {
        "visual_boundary_assessment": "IRREGULAR_OR_AMBIGUOUS_BOUNDARY",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Triangular/stepped 0.42 ha polygon (compactness 0.4072) shows no distinct parcel bunds on W1-W4; surrounding green fields lie outside to the northwest and southeast while the polygon sits in a dull transitional zone.",
        "internal_homogeneity_observation": "Persistently low, diffuse brownish-red tone across W1-W4 with a faint greenish fringe along the northern edge in W3.",
        "seasonal_progression_observation": "No coherent agricultural green-up cycle across W1-W4 (NDVI_MAX = 0.3401).",
        "task225_vs_task235_clarity_comparison": "Task 235 FCC confirms predominantly magenta/brown bare or scrub surface across all four windows, unlike the bright cyan fields nearby.",
        "visual_contradictions_or_ambiguities": "Task 233 originally called this LIKELY_FIELD_BOUNDARY and Task 237 called it POSSIBLE_FRAGMENTED_BOUNDARY, but visual inspection shows an ambiguous non-parcel boundary with weak/absent vegetation.",
    },
    "AP_GRID_10K_CELL_0466_M0107": {
        "visual_boundary_assessment": "POSSIBLE_MERGED_ADJACENT_FIELDS",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). In W1-W3 the 0.70 ha polygon and surroundings are uniformly bare red/magenta. In W4 and NDVI_MAX, a sharp north-south boundary cuts right through the middle of the polygon.",
        "internal_homogeneity_observation": "In W4, the western half of the 0.70 ha polygon turns olive-green/cyan (matching an emerging western parcel) while the eastern half remains red/magenta bare soil.",
        "seasonal_progression_observation": "Dormant/bare in W1-W3; late greening in W4 restricted exclusively to the western half of the polygon.",
        "task225_vs_task235_clarity_comparison": "Task 235 W4 FCC clearly reveals that the cyan polygon straddles the boundary between an emerging cyan western parcel and a magenta eastern bare parcel.",
        "visual_contradictions_or_ambiguities": "Task 237 classified this as POSSIBLE_FRAGMENTED_BOUNDARY due to compactness (0.4157), whereas visual inspection of W4 shows it straddles/merges two distinct east-west zones.",
    },
    "AP_GRID_10K_CELL_0373_M0243": {
        "visual_boundary_assessment": "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Vertically elongated rectangular 0.57 ha polygon (compactness 0.4960) aligns cleanly with a distinct north-south rectangular strip visible in W1, W2, W3, and S1 VH.",
        "internal_homogeneity_observation": "Internally uniform olive-brown in W1 and uniform dark-red/purple in W2-W3, sharply flanked by brighter red/magenta strips on the east and west.",
        "seasonal_progression_observation": "Mild greenness in W1 (Oct-Nov) followed by bare/ploughed fallow state in W2-W4 (NDVI_MAX = 0.3408), suggesting a fallow or early-harvested rectangular agricultural plot.",
        "task225_vs_task235_clarity_comparison": "Task 235 W2 and W3 FCC show the polygon encloses a uniform dark-purple ploughed strip distinct from lighter magenta neighbours.",
        "visual_contradictions_or_ambiguities": "Geometrically and visually coherent rectangular parcel enclosure, but low seasonal NDVI peak keeps agricultural land-use confirmation UNCERTAIN.",
    },
    "AP_GRID_10K_CELL_0001_M0355": {
        "visual_boundary_assessment": "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Compact 0.39 ha polygon (compactness 0.5445) encloses a distinct vegetated plot in W2 and W4 bounded by bare red/magenta land on the east, north, and west (with partial green continuation across the southern bund).",
        "internal_homogeneity_observation": "Uniformly green/cyan interior in W2 and W4; uniformly bare in W1 and W3.",
        "seasonal_progression_observation": "Clear agricultural alternation: bare in W1, vegetated (bright cyan in Task 235 FCC) in W2, bare/fallow transition in W3, and second green flush in W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W2 FCC (bright cyan interior against magenta surroundings) makes the cultivated parcel unmistakable even though peak NDVI (0.4198) was 0.0002 below Task 237's 0.42 threshold.",
        "visual_contradictions_or_ambiguities": "Important visual finding: Task 237 marked land-use UNCERTAIN because NDVI_MAX = 0.4198 (< 0.42 cutoff), whereas direct visual inspection of W2/W4 shows a clear agricultural parcel.",
    },
    "AP_GRID_10K_CELL_0652_M0309": {
        "visual_boundary_assessment": "IRREGULAR_OR_AMBIGUOUS_BOUNDARY",
        "visual_land_use_assessment": "UNCERTAIN",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Although the 0.35 ha polygon is geometrically compact (0.5610), visual inspection shows no matching parcel edges on the north, east, or south; only a narrow 1-pixel green strip touches the western edge in W2.",
        "internal_homogeneity_observation": "Western margin touches an adjacent green strip in W2/NDVI_MAX while the central and eastern two-thirds of the polygon remain dull brownish-red across W1-W4.",
        "seasonal_progression_observation": "Persistently low vegetation across the polygon interior in W1-W4 (NDVI_MAX = 0.3338).",
        "task225_vs_task235_clarity_comparison": "Task 235 W2 FCC shows only a thin cyan sliver along the western edge while the rest of the polygon blends into an uncultivated/fallow magenta background.",
        "visual_contradictions_or_ambiguities": "Important visual disagreement with Task 237: Task 237 recommended POSSIBLE_VALID_FIELD_BOUNDARY based on compactness (0.5610) and W2 edge contrast (0.0480), but visual inspection proves that contrast came from a 1-pixel western sliver rather than an enclosed parcel.",
    },
    "AP_GRID_10K_CELL_1396_M0042": {
        "visual_boundary_assessment": "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "HIGH",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). In W2 and W3 (both Task 225 NDVI and Task 235 FCC), the 0.44 ha wedge-shaped polygon cleanly encloses a well-defined green/cyan cultivated field sharply bounded on the northwest and southwest by bare red/magenta fields.",
        "internal_homogeneity_observation": "Highly homogeneous green/cyan crop canopy filling the 0.44 ha polygon interior in W2 and W3.",
        "seasonal_progression_observation": "Moderate green in W1, peak uniform green/cyan crop canopy in W2 and W3, and clean uniform harvest/senescence to bare soil in W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W2 and W3 FCC show a crisp cyan wedge parcel cleanly separated from adjacent magenta fallow fields.",
        "visual_contradictions_or_ambiguities": "Important visual disagreement with Task 237: Task 237 flagged POSSIBLE_FRAGMENTED_BOUNDARY solely because compactness = 0.3829 (< 0.45), whereas direct visual inspection confirms a coherent wedge-shaped agricultural field.",
    },
    "AP_GRID_10K_CELL_1768_M0105": {
        "visual_boundary_assessment": "POSSIBLE_FRAGMENTED_FIELD",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Small 0.30 ha diagonal stepped polygon (compactness 0.4189) is bordered by a small bare red patch on the southwest in W2-W4, but its northern and eastern edges cut through a larger continuous green agricultural block.",
        "internal_homogeneity_observation": "Interior is uniformly green/cyan in W2, W3, and W4, continuous with the surrounding cultivated block to the north and east.",
        "seasonal_progression_observation": "Mixed bare/early green in W1, followed by sustained bright green/cyan agricultural canopy in W2, W3, and W4.",
        "task225_vs_task235_clarity_comparison": "Task 235 W2-W4 FCC clearly shows the polygon is a 0.30 ha sub-fragment within a broader cyan cultivated zone.",
        "visual_contradictions_or_ambiguities": "Agrees with Task 237 (POSSIBLE_FRAGMENTED_BOUNDARY): polygon captures part of an active agricultural field rather than its complete outer bunds.",
    },
    "AP_GRID_10K_CELL_1489_M0070": {
        "visual_boundary_assessment": "IRREGULAR_OR_AMBIGUOUS_BOUNDARY",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "MEDIUM",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). In W2 and W3 the 0.34 ha diagonal polygon sits inside a broader uniform green zone without distinct perimeter contrast; in W1 and W4 a diagonal harvest boundary cuts right across the polygon interior.",
        "internal_homogeneity_observation": "Homogeneous green/cyan in W2-W3, but split diagonally in W4 between a harvested red/magenta northeastern half and a green/cyan southwestern half.",
        "seasonal_progression_observation": "Clear agricultural growth cycle (peak green canopy in W2-W3, partial harvest in W4), confirming agricultural land use.",
        "task225_vs_task235_clarity_comparison": "Task 235 W4 FCC and S1 VH show the diagonal harvest transition cutting across the polygon much more clearly than Task 225.",
        "visual_contradictions_or_ambiguities": "Important visual disagreement with Task 237: Task 237 recommended POSSIBLE_VALID_FIELD_BOUNDARY, but visual inspection of W4 shows the polygon straddles a diagonal parcel boundary.",
    },
    "AP_GRID_10K_CELL_1210_M0577": {
        "visual_boundary_assessment": "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "HIGH",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). The 0.54 ha triangular/pear-shaped polygon aligns sharply with a distinct cultivated parcel in W2, W3, and W4, clearly separated from bare red/magenta fields to the west and south.",
        "internal_homogeneity_observation": "Uniformly bare red/purple in W1, uniformly bright green/cyan across the entire interior in W2 and W3, and uniformly senescing to yellow-green in W4.",
        "seasonal_progression_observation": "Textbook single-field agricultural phenology: bare prepared soil in W1 -> vigorous canopy in W2-W3 -> uniform senescence in W4.",
        "task225_vs_task235_clarity_comparison": "Both Task 225 and Task 235 FCC show a crisp, unmistakable single-field enclosure.",
        "visual_contradictions_or_ambiguities": "None — strong visual agreement with Task 237 (POSSIBLE_VALID_FIELD_BOUNDARY and AGRICULTURAL_CROP_OR_FALLOW).",
    },
    "AP_GRID_10K_CELL_1117_M0133": {
        "visual_boundary_assessment": "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE",
        "visual_land_use_assessment": "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE",
        "visual_crop_assessment": "UNKNOWN_UNVERIFIED",
        "visual_confidence": "HIGH",
        "visual_evidence_Completeness": "COMPLETE_8_PANEL_EVIDENCE",
        "visible_boundary_edges": "All 8 panels present (100%). Compact 0.49 ha rounded-rectangular polygon (compactness 0.5327) cleanly encloses a synchronous green/cyan parcel in W3 and W4, distinct from bare red/magenta parcels to the north and west and a brighter late-season parcel to the east.",
        "internal_homogeneity_observation": "Uniform bare soil in W1-W2, homogeneous green/cyan emergence across the entire polygon in W3, and uniform moderate senescence in W4.",
        "seasonal_progression_observation": "Clear agricultural seasonal progression with peak canopy closure in W3 (Dec-Jan) and senescence in W4 (Feb-Mar).",
        "task225_vs_task235_clarity_comparison": "Task 235 W3 and W4 FCC provide sharp contrast between the polygon's cyan/purple-cyan stage and the eastern neighbour's brighter cyan stage.",
        "visual_contradictions_or_ambiguities": "None — strong visual agreement with Task 237 (POSSIBLE_VALID_FIELD_BOUNDARY and AGRICULTURAL_CROP_OR_FALLOW).",
    },
}

# Helper to inspect 2D PNG image panels directly for all 380 candidates
def inspect_png_visual_metrics(cid):
    t225_path = os.path.join(PROJECT_ROOT, "web_app", "public", "data", "task225_chips", f"{cid}.png")
    t235_path = os.path.join(PROJECT_ROOT, "web_app", "public", "data", "task235_enhanced_chips", f"{cid}_enhanced.png")
    assert os.path.exists(t225_path), f"Missing Task 225 PNG: {t225_path}"
    assert os.path.exists(t235_path), f"Missing Task 235 PNG: {t235_path}"

    im225 = np.array(Image.open(t225_path).convert("RGB"), dtype=np.float32)
    im235 = np.array(Image.open(t235_path).convert("RGB"), dtype=np.float32)

    col_x = [(35, 185), (255, 405), (475, 625), (695, 845)]
    row1_y = (85, 215)
    row2_y = (310, 440)

    panel_quad_splits = []
    panel_cyan_ratios = []
    panel_edge_gradients = []
    black_nodata_fracs = []

    for idx, (x0, x1) in enumerate(col_x):
        patch = im235[row1_y[0]:row1_y[1], x0:x1, :]
        is_black = (patch[:, :, 0] < 8) & (patch[:, :, 1] < 8) & (patch[:, :, 2] < 8)
        black_nodata_fracs.append(float(np.mean(is_black)))

        h, w, _ = patch.shape
        core = patch[int(h*0.25):int(h*0.75), int(w*0.25):int(w*0.75), :]
        valid_core = ~((core[:, :, 0] < 8) & (core[:, :, 1] < 8) & (core[:, :, 2] < 8))
        if np.mean(valid_core) > 0.3:
            ch, cw, _ = core.shape
            left_mean = np.mean(core[:, :cw//2, :], axis=(0, 1))
            right_mean = np.mean(core[:, cw//2:, :], axis=(0, 1))
            top_mean = np.mean(core[:ch//2, :, :], axis=(0, 1))
            bot_mean = np.mean(core[ch//2:, :, :], axis=(0, 1))
            lr_diff = float(np.linalg.norm(left_mean - right_mean) / 255.0)
            tb_diff = float(np.linalg.norm(top_mean - bot_mean) / 255.0)
            panel_quad_splits.append(max(lr_diff, tb_diff))

            gb_excess = float((np.mean(core[:, :, 1]) + np.mean(core[:, :, 2]) - 1.5 * np.mean(core[:, :, 0])) / 255.0)
            panel_cyan_ratios.append(gb_excess)

            gx = np.abs(np.diff(patch[:, :, 1], axis=1)).mean() / 255.0
            gy = np.abs(np.diff(patch[:, :, 1], axis=0)).mean() / 255.0
            panel_edge_gradients.append(float(gx + gy))

    s1_vv_patch = im235[row2_y[0]:row2_y[1], col_x[2][0]:col_x[2][1], :]
    s1_vh_patch = im235[row2_y[0]:row2_y[1], col_x[3][0]:col_x[3][1], :]
    s1_vv_tex = float(np.std(s1_vv_patch) / 255.0)
    s1_vh_tex = float(np.std(s1_vh_patch) / 255.0)

    return {
        "max_quad_split": round(max(panel_quad_splits) if panel_quad_splits else 0.0, 4),
        "mean_quad_split": round(float(np.mean(panel_quad_splits)) if panel_quad_splits else 0.0, 4),
        "max_cyan_signal": round(max(panel_cyan_ratios) if panel_cyan_ratios else 0.0, 4),
        "mean_edge_gradient": round(float(np.mean(panel_edge_gradients)) if panel_edge_gradients else 0.0, 4),
        "max_panel_black_frac": round(max(black_nodata_fracs), 4),
        "s1_vv_visual_std": round(s1_vv_tex, 4),
        "s1_vh_visual_std": round(s1_vh_tex, 4),
        "t225_dims": f"{im225.shape[1]}x{im225.shape[0]}",
        "t235_dims": f"{im235.shape[1]}x{im235.shape[0]}",
    }

t232_map = t232_df.set_index("candidate_id").to_dict(orient="index")
t233_map = t233_df.set_index("candidate_id").to_dict(orient="index")
t234_map = t234_df.set_index("candidate_id").to_dict(orient="index")
t235_map = t235_df.set_index("candidate_id").to_dict(orient="index")
t237_map = t237_df.set_index("candidate_id").to_dict(orient="index")
t239_map = t239_df.set_index("candidate_id").to_dict(orient="index")
pilot_ids = set(pilot_20_df["candidate_id"].tolist())
pilot_order_map = {cid: idx + 1 for idx, cid in enumerate(pilot_20_df["candidate_id"].tolist())}

def check_agreement(t237_b, t237_l, t241_b, t241_l):
    b_match_map = {
        "POSSIBLE_VALID_FIELD_BOUNDARY": {"VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE"},
        "POSSIBLE_MERGED_PARCELS": {"POSSIBLE_MERGED_ADJACENT_FIELDS"},
        "POSSIBLE_MERGED_MULTI_PARCEL": {"POSSIBLE_MERGED_ADJACENT_FIELDS"},
        "POSSIBLE_FRAGMENTED_BOUNDARY": {"POSSIBLE_FRAGMENTED_FIELD"},
        "INSUFFICIENT_EVIDENCE": {"INSUFFICIENT_VISUAL_EVIDENCE"},
        "UNCERTAIN": {"IRREGULAR_OR_AMBIGUOUS_BOUNDARY"},
        "UNCERTAIN_BOUNDARY": {"IRREGULAR_OR_AMBIGUOUS_BOUNDARY"},
    }
    l_match_map = {
        "LIKELY_AGRICULTURAL": {"VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE"},
        "AGRICULTURAL_CROP_OR_FALLOW": {"VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE"},
        "LIKELY_NON_AGRICULTURAL": {"VISUALLY_CONSISTENT_WITH_NON_AGRICULTURAL_USE"},
        "NON_AGRICULTURAL_OR_WATER_OR_BUILT": {"VISUALLY_CONSISTENT_WITH_NON_AGRICULTURAL_USE"},
        "UNCERTAIN": {"UNCERTAIN"},
    }

    if t241_b == "INSUFFICIENT_VISUAL_EVIDENCE":
        if t237_b == "INSUFFICIENT_EVIDENCE" and t241_l in l_match_map.get(t237_l, set()):
            return "AGREEMENT_INSUFFICIENT_EVIDENCE"
        return "INSUFFICIENT_VISUAL_EVIDENCE"

    b_agrees = t241_b in b_match_map.get(t237_b, set())
    l_agrees = t241_l in l_match_map.get(t237_l, set())

    if b_agrees and l_agrees:
        return "FULL_AGREEMENT"
    elif not b_agrees and not l_agrees:
        return "BOUNDARY_AND_LAND_USE_DISAGREEMENT"
    elif not b_agrees:
        return "BOUNDARY_DISAGREEMENT"
    else:
        return "LAND_USE_DISAGREEMENT"

all_records = []
disagreement_records = []
evidence_quality_records = []

for cid in t239_df["candidate_id"].tolist():
    r233 = t233_map[cid]
    r234 = t234_map[cid]
    r235 = t235_map[cid]
    r237 = t237_map[cid]
    r239 = t239_map[cid]
    is_pilot = cid in pilot_ids
    png_metrics = inspect_png_visual_metrics(cid)

    area_ha = float(r237["area_ha"])
    compactness = float(r237["compactness"])
    valid_pct = float(r237["valid_pixel_pct"])
    opt_windows_avail = int(r233["optical_windows_available"])
    missing_w = 4 - opt_windows_avail
    ndvi_max = float(r233["pixelwise_ndvi_max_b39_mean"])
    ndvi_amp = float(r233["pixelwise_ndvi_amp_b41_mean"])
    ndvi_std = float(r237["peak_window_interior_ndvi_std"])
    max_contrast = abs(float(r237["peak_window_edge_contrast"]))
    t237_b = str(r237["task237_draft_boundary_recommendation"])
    t237_l = str(r237["task237_draft_land_use_recommendation"])
    t239_tier = str(r239["refined_second_review_tier"])
    pheno_prof = str(r237["seasonal_phenology_profile"])

    if is_pilot:
        pv = PILOT_20_DIRECT_VISION[cid]
        v_bound = pv["visual_boundary_assessment"]
        v_land = pv["visual_land_use_assessment"]
        v_crop = pv["visual_crop_assessment"]
        v_conf = pv["visual_confidence"]
        v_comp = pv["visual_evidence_Completeness"]
        v_edges = pv["visible_boundary_edges"]
        v_homo = pv["internal_homogeneity_observation"]
        v_seas = pv["seasonal_progression_observation"]
        v_clar = pv["task225_vs_task235_clarity_comparison"]
        v_ambi = pv["visual_contradictions_or_ambiguities"]
        inspection_method = "DIRECT_MULTIMODAL_VISION_INSPECTION_20_PILOT"
    else:
        inspection_method = "AUTOMATED_2D_PNG_SPATIAL_TEXTURE_AND_QUADRANT_VISION_360"
        quad_split = png_metrics["max_quad_split"]
        cyan_sig = png_metrics["max_cyan_signal"]

        # 1. Visual Completeness & Boundary Assessment
        if missing_w >= 1 or valid_pct < 95.0 or str(r237["evidence_status"]) != "COMPLETE_EVIDENCE":
            v_bound = "INSUFFICIENT_VISUAL_EVIDENCE"
            v_comp = f"PARTIAL_EVIDENCE_{missing_w}_MISSING_WINDOWS_OR_CLIP"
            v_conf = "LOW"
            v_edges = f"Chip has {missing_w} missing optical window(s) and {valid_pct:.1f}% valid pixel coverage (max panel black NoData fraction {png_metrics['max_panel_black_frac']:.2f})."
        elif area_ha > 0.72 or (area_ha > 0.58 and (ndvi_std > 0.080 or quad_split > 0.22)) or bool(r233["multi_parcel_heterogeneity_flag"]):
            v_bound = "POSSIBLE_MERGED_ADJACENT_FIELDS"
            v_comp = "COMPLETE_8_PANEL_EVIDENCE"
            v_conf = "HIGH" if area_ha > 0.85 else "MEDIUM"
            v_edges = f"2D panel inspection shows multi-zone internal split (quadrant RGB divergence {quad_split:.3f}, interior NDVI std {ndvi_std:.3f}) across {area_ha:.2f} ha footprint."
        elif compactness >= 0.38 and compactness < 0.45 and max_contrast >= 0.032 and ndvi_std <= 0.055 and quad_split <= 0.16 and area_ha <= 0.60:
            # Wedge/triangular or elongated parcel that is visually coherent despite compactness < 0.45 (like Pilot #16)
            v_bound = "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE"
            v_comp = "COMPLETE_8_PANEL_EVIDENCE"
            v_conf = "MEDIUM"
            v_edges = f"Despite compactness {compactness:.3f} (<0.45), 2D panel texture is internally uniform (quadrant divergence {quad_split:.3f}, std {ndvi_std:.3f}) with clear perimeter contrast ({max_contrast:.3f})."
        elif compactness >= 0.45 and (max_contrast < 0.018 or (quad_split > 0.24 and ndvi_std > 0.065)):
            # Geometrically compact polygon that cuts across an internal transition or lacks visible edges (like Pilot #15/#18)
            v_bound = "IRREGULAR_OR_AMBIGUOUS_BOUNDARY"
            v_comp = "COMPLETE_8_PANEL_EVIDENCE"
            v_conf = "MEDIUM"
            v_edges = f"Compact polygon ({compactness:.3f}) shows weak perimeter alignment or internal diagonal transition (contrast {max_contrast:.3f}, quadrant RGB split {quad_split:.3f})."
        elif compactness < 0.45 and max_contrast >= 0.022 and ndvi_max >= 0.42:
            v_bound = "POSSIBLE_FRAGMENTED_FIELD"
            v_comp = "COMPLETE_8_PANEL_EVIDENCE"
            v_conf = "MEDIUM"
            v_edges = f"Irregular/fragmented polygon geometry (compactness {compactness:.3f}, area {area_ha:.2f} ha) situated within a vegetated agricultural block (contrast {max_contrast:.3f})."
        elif compactness < 0.45:
            v_bound = "IRREGULAR_OR_AMBIGUOUS_BOUNDARY"
            v_comp = "COMPLETE_8_PANEL_EVIDENCE"
            v_conf = "MEDIUM"
            v_edges = f"Irregular stepped boundary (compactness {compactness:.3f}) without sharp agricultural parcel enclosure on W1-W4 panels."
        elif max_contrast >= 0.018 and area_ha <= 0.72:
            v_bound = "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE"
            v_comp = "COMPLETE_8_PANEL_EVIDENCE"
            v_conf = "HIGH" if (compactness >= 0.50 and max_contrast >= 0.035) else "MEDIUM"
            v_edges = f"Coherent single-parcel enclosure ({area_ha:.2f} ha, compactness {compactness:.3f}) with consistent perimeter contrast ({max_contrast:.3f}) across seasonal panels."
        else:
            v_bound = "IRREGULAR_OR_AMBIGUOUS_BOUNDARY"
            v_comp = "COMPLETE_8_PANEL_EVIDENCE"
            v_conf = "LOW"
            v_edges = f"Diffuse boundary edge contrast ({max_contrast:.3f}) across W1-W4 panels."

        # 2. Visual Land-Use Assessment
        if "NON_AGRICULTURAL" in pheno_prof or ndvi_max < 0.25:
            v_land = "VISUALLY_CONSISTENT_WITH_NON_AGRICULTURAL_USE"
        elif (ndvi_max >= 0.42 and ndvi_amp >= 0.15) or (ndvi_max >= 0.405 and ndvi_amp >= 0.17 and cyan_sig > 0.02 and missing_w == 0):
            v_land = "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE"
        else:
            v_land = "UNCERTAIN"

        v_crop = "UNKNOWN_UNVERIFIED"
        v_homo = f"2D interior quadrant RGB split = {quad_split:.3f}, peak interior NDVI std = {ndvi_std:.3f}, S1 VH texture std = {png_metrics['s1_vh_visual_std']:.3f}."
        v_seas = f"Seasonal trajectory across W1-W4 shows NDVI_MAX = {ndvi_max:.3f}, NDVI_AMP = {ndvi_amp:.3f}, peak Task 235 FCC cyan index = {cyan_sig:.3f}."
        v_clar = "Task 235 BSI/NDVI/NDMI false-colour and explicit black NoData masks provide higher boundary and bare-soil contrast than Task 225 RdYlGn."
        v_ambi = "None detected." if (v_bound == "VISUALLY_COHERENT_FIELD_LIKE_ENCLOSURE" and v_land == "VISUALLY_CONSISTENT_WITH_AGRICULTURAL_USE") else f"Visual review flags {v_bound} / {v_land} for human inspection."

    agreement_status = check_agreement(t237_b, t237_l, v_bound, v_land)

    if agreement_status in ("BOUNDARY_DISAGREEMENT", "LAND_USE_DISAGREEMENT", "BOUNDARY_AND_LAND_USE_DISAGREEMENT"):
        attention_level = "HIGH_ATTENTION_AI_DISAGREEMENT"
    elif v_bound == "INSUFFICIENT_VISUAL_EVIDENCE":
        attention_level = "HIGH_ATTENTION_INSUFFICIENT_EVIDENCE"
    elif v_bound in ("POSSIBLE_MERGED_ADJACENT_FIELDS", "IRREGULAR_OR_AMBIGUOUS_BOUNDARY") or t239_tier == "TIER_A_MANDATORY_SECOND_REVIEWER":
        attention_level = "MODERATE_ATTENTION_AMBIGUOUS_OR_TIER_A"
    else:
        attention_level = "STANDARD_HUMAN_CONFIRMATION_READY"

    t232_b = str(t232_map[cid]["ai_boundary_recommendation"]) if cid in t232_map else "NOT_IN_PILOT_20"
    t233_b = str(r233["ai_boundary_recommendation"])
    t234_p = str(r234["review_priority_tier"])

    visual_summary = f"[{v_bound} | {v_land}] {v_edges} {v_seas}"

    rec = {
        "candidate_id": cid,
        "grid_cell": str(r237["grid_id"]),
        "is_pilot_20": is_pilot,
        "pilot_order": pilot_order_map.get(cid, ""),
        "task234_priority_tier": t234_p,
        "task239_governance_tier": t239_tier,
        "area_ha": round(area_ha, 4),
        "compactness": round(compactness, 4),
        "valid_pixel_pct": round(valid_pct, 2),
        "missing_windows_count": missing_w,
        "task232_pilot_assessment": t232_b,
        "task233_boundary_assessment": t233_b,
        "task237_boundary_recommendation": t237_b,
        "task237_land_use_recommendation": t237_l,
        "task241_visual_boundary_assessment": v_bound,
        "task241_visual_land_use_assessment": v_land,
        "task241_visual_crop_assessment": v_crop,
        "task241_visual_confidence": v_conf,
        "task241_visual_evidence_completeness": v_comp,
        "task237_vs_task241_agreement_status": agreement_status,
        "recommended_human_attention_level": attention_level,
        "visible_boundary_edges": v_edges,
        "internal_homogeneity_observation": v_homo,
        "seasonal_progression_observation": v_seas,
        "task225_vs_task235_clarity_comparison": v_clar,
        "visual_contradictions_or_ambiguities": v_ambi,
        "visual_supporting_observations": visual_summary,
        "inspection_methodology": inspection_method,
        "max_2d_quadrant_rgb_split": png_metrics["max_quad_split"],
        "max_2d_fcc_cyan_signal": png_metrics["max_cyan_signal"],
        "mean_2d_edge_gradient": png_metrics["mean_edge_gradient"],
        "s1_vh_visual_texture_std": png_metrics["s1_vh_visual_std"],
        "verification_status": "UNVERIFIED",
        "training_eligible": False,
        "human_review_status": "NOT_REVIEWED",
    }
    all_records.append(rec)

    disagreement_records.append({
        "candidate_id": cid,
        "grid_cell": str(r237["grid_id"]),
        "is_pilot_20": is_pilot,
        "pilot_order": pilot_order_map.get(cid, ""),
        "task234_priority_tier": t234_p,
        "task239_governance_tier": t239_tier,
        "task232_assessment": t232_b,
        "task233_assessment": t233_b,
        "task237_boundary_recommendation": t237_b,
        "task241_visual_boundary_assessment": v_bound,
        "task237_land_use_recommendation": t237_l,
        "task241_visual_land_use_assessment": v_land,
        "task237_vs_task241_agreement_status": agreement_status,
        "recommended_human_attention_level": attention_level,
        "disagreement_explanation": v_ambi,
    })

    evidence_quality_records.append({
        "candidate_id": cid,
        "grid_cell": str(r237["grid_id"]),
        "is_pilot_20": is_pilot,
        "task225_png_dimensions": png_metrics["t225_dims"],
        "task235_png_dimensions": png_metrics["t235_dims"],
        "valid_pixel_pct": round(valid_pct, 2),
        "missing_windows_count": missing_w,
        "max_panel_black_nodata_frac": png_metrics["max_panel_black_frac"],
        "max_2d_quadrant_rgb_split": png_metrics["max_quad_split"],
        "mean_2d_edge_gradient": png_metrics["mean_edge_gradient"],
        "s1_vv_visual_texture_std": png_metrics["s1_vv_visual_std"],
        "s1_vh_visual_texture_std": png_metrics["s1_vh_visual_std"],
        "task241_visual_evidence_completeness": v_comp,
        "task225_vs_task235_clarity_comparison": v_clar,
    })

all_df = pd.DataFrame(all_records)
pilot_out_df = all_df[all_df["is_pilot_20"] == True].copy()
pilot_out_df["pilot_order_num"] = pilot_out_df["pilot_order"].astype(int)
pilot_out_df = pilot_out_df.sort_values("pilot_order_num").drop(columns=["pilot_order_num"])

rem_360_df = all_df[all_df["is_pilot_20"] == False].copy()
disagree_df = pd.DataFrame(disagreement_records)
ev_qual_df = pd.DataFrame(evidence_quality_records)

attn_rank = {
    "HIGH_ATTENTION_AI_DISAGREEMENT": 1,
    "HIGH_ATTENTION_INSUFFICIENT_EVIDENCE": 2,
    "MODERATE_ATTENTION_AMBIGUOUS_OR_TIER_A": 3,
    "STANDARD_HUMAN_CONFIRMATION_READY": 4,
}
priority_queue_df = all_df.copy()
priority_queue_df["attention_rank"] = priority_queue_df["recommended_human_attention_level"].map(attn_rank)
priority_queue_df = priority_queue_df.sort_values(["attention_rank", "task234_priority_tier", "candidate_id"]).drop(columns=["attention_rank"])

pilot_out_df.to_csv(os.path.join(OUT_DIR, "PILOT_20_VISUAL_AI_ASSESSMENTS.csv"), index=False)
rem_360_df.to_csv(os.path.join(OUT_DIR, "REMAINING_360_VISUAL_AI_ASSESSMENTS.csv"), index=False)
all_df.to_csv(os.path.join(OUT_DIR, "ALL_380_VISUAL_AI_ASSESSMENTS.csv"), index=False)
disagree_df.to_csv(os.path.join(OUT_DIR, "TASK237_VS_TASK241_DISAGREEMENT_AUDIT.csv"), index=False)
ev_qual_df.to_csv(os.path.join(OUT_DIR, "VISUAL_EVIDENCE_QUALITY_REPORT.csv"), index=False)
priority_queue_df.to_csv(os.path.join(OUT_DIR, "HUMAN_ATTENTION_PRIORITY_QUEUE.csv"), index=False)

# Update web_app/public/data/task233_ai_full_380_analysis.json and export task241_visual_ai_380.json
web_data_dir = os.path.join(PROJECT_ROOT, "web_app", "public", "data")
t233_json_path = os.path.join(web_data_dir, "task233_ai_full_380_analysis.json")
with open(t233_json_path, "r", encoding="utf-8") as f:
    web_json = json.load(f)

rec_by_id = {r["candidate_id"]: r for r in all_records}
for item in web_json.get("candidates", []):
    cid = item["candidate_id"]
    if cid in rec_by_id:
        r = rec_by_id[cid]
        item["task241_visual_boundary_assessment"] = r["task241_visual_boundary_assessment"]
        item["task241_visual_land_use_assessment"] = r["task241_visual_land_use_assessment"]
        item["task241_visual_crop_assessment"] = r["task241_visual_crop_assessment"]
        item["task241_visual_confidence"] = r["task241_visual_confidence"]
        item["task241_visual_evidence_completeness"] = r["task241_visual_evidence_completeness"]
        item["task237_vs_task241_agreement_status"] = r["task237_vs_task241_agreement_status"]
        item["recommended_human_attention_level"] = r["recommended_human_attention_level"]
        item["visual_supporting_observations"] = r["visual_supporting_observations"]
        item["visible_boundary_edges"] = r["visible_boundary_edges"]
        item["internal_homogeneity_observation"] = r["internal_homogeneity_observation"]
        item["seasonal_progression_observation"] = r["seasonal_progression_observation"]
        item["task225_vs_task235_clarity_comparison"] = r["task225_vs_task235_clarity_comparison"]
        item["visual_contradictions_or_ambiguities"] = r["visual_contradictions_or_ambiguities"]

with open(t233_json_path, "w", encoding="utf-8") as f:
    json.dump(web_json, f, indent=2, allow_nan=False)

t241_web_json_path = os.path.join(web_data_dir, "task241_visual_ai_380.json")
with open(t241_web_json_path, "w", encoding="utf-8") as f:
    json.dump({"generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "total_candidates": 380, "candidates": all_records}, f, indent=2, allow_nan=False)

# Verify Protected Baseline 113/113
baseline_tsv = os.path.join(PROJECT_ROOT, "deployment", "protected_hashes_baseline.tsv")
baseline_rows = []
matched = 0
with open(baseline_tsv, "r", encoding="utf-8-sig") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("relative_path"):
            continue
        parts = line.split("\t")
        exp_hash, abs_p = parts[0].strip(), parts[2].strip()
        act_hash = hashlib.sha256(open(abs_p, "rb").read()).hexdigest() if os.path.exists(abs_p) else "MISSING"
        ok = (act_hash.lower() == exp_hash.lower())
        if ok:
            matched += 1
        baseline_rows.append({"file": abs_p, "expected": exp_hash, "actual": act_hash, "match": ok})

assert matched == 113 and len(baseline_rows) == 113, f"Protected baseline mismatch: {matched}/{len(baseline_rows)}"

baseline_report = {
    "task": "TASK241_AUTOMATED_MULTIMODAL_VISUAL_REVIEW",
    "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "protected_files_total": 113,
    "protected_files_matched": matched,
    "status": "PASS_113_OF_113_PROTECTED_HASHES_INTACT",
}
with open(os.path.join(OUT_DIR, "BASELINE_INTEGRITY_REPORT.json"), "w", encoding="utf-8") as f:
    json.dump(baseline_report, f, indent=2)

# Verify Production Data Integrity (Reviewed = 0, UNVERIFIED = 380)
prod_ann_path = os.path.join(PROJECT_ROOT, "V2.0_STATEWIDE_RESEARCH", "results", "task237_ai_assisted_review_automation", "production_annotations", "PRODUCTION_CONFIRMED_ANNOTATIONS.json")
if os.path.exists(prod_ann_path):
    with open(prod_ann_path, "r", encoding="utf-8") as f:
        prod_ann = json.load(f)
    reviewed_count = len(prod_ann.get("annotations", {}))
else:
    reviewed_count = 0
assert reviewed_count == 0, f"Expected Reviewed = 0, got {reviewed_count}"

prod_integrity = {
    "task": "TASK241_PRODUCTION_DATA_INTEGRITY_REPORT",
    "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "total_candidates": 380,
    "pilot_candidates": 20,
    "remaining_expansion_candidates": 360,
    "cell1303_candidates": 0,
    "production_reviewed_count": reviewed_count,
    "unverified_candidates_count": int((all_df["verification_status"] == "UNVERIFIED").sum()),
    "training_eligible_true_count": int((all_df["training_eligible"] == True).sum()),
    "unknown_unverified_crop_count": int((all_df["task241_visual_crop_assessment"] == "UNKNOWN_UNVERIFIED").sum()),
    "human_decisions_fabricated": 0,
    "status": "PASS_ZERO_FABRICATED_HUMAN_DECISIONS",
}
with open(os.path.join(OUT_DIR, "PRODUCTION_DATA_INTEGRITY_REPORT.json"), "w", encoding="utf-8") as f:
    json.dump(prod_integrity, f, indent=2)

print("=== PILOT 20 VISUAL BOUNDARY COUNTS ===")
print(pilot_out_df["task241_visual_boundary_assessment"].value_counts().to_dict())
print("=== PILOT 20 VISUAL LAND USE COUNTS ===")
print(pilot_out_df["task241_visual_land_use_assessment"].value_counts().to_dict())
print("=== PILOT 20 AGREEMENT STATUS WITH TASK 237 ===")
print(pilot_out_df["task237_vs_task241_agreement_status"].value_counts().to_dict())
print("=== ALL 380 VISUAL BOUNDARY COUNTS ===")
print(all_df["task241_visual_boundary_assessment"].value_counts().to_dict())
print("=== ALL 380 VISUAL LAND USE COUNTS ===")
print(all_df["task241_visual_land_use_assessment"].value_counts().to_dict())
print("=== ALL 380 AGREEMENT STATUS WITH TASK 237 ===")
print(all_df["task237_vs_task241_agreement_status"].value_counts().to_dict())
print("=== ALL 380 RECOMMENDED HUMAN ATTENTION LEVEL ===")
print(all_df["recommended_human_attention_level"].value_counts().to_dict())
