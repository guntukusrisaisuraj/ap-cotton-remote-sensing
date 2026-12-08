"""Task 315 post-fix: replace unverified narrative text in the failure-analysis CSV. No network access."""
import pandas as pd
from pathlib import Path

d = Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\results\task315_w1_coverage_recovery")
p = d / "TASK315_ORIGINAL_FAILURE_RECOVERY_ANALYSIS.csv"
df = pd.read_csv(p)
df["consequence_if_lt40cc_relaxed"] = (
    "NOT_EVALUATED: no search with cloud >=40% was run (query cap), so the effect of relaxing the W1 cloud rule is unquantified; "
    "any admitted scene would carry higher cloud/shadow risk for the 80% pixel-validity gate."
)
df["root_cause_and_verdict"] = (
    "NOT_RECOVERABLE_UNDER_LT40CC_WITH_SAVED_TASK314_SCENES: seasonal union "
    + df["deduplicated_seasonal_union_w1_pct"].round(2).astype(str)
    + "% < 80%. The saved search only returned scenes with cloud <40%; no returned W1 scene covers the uncovered part. "
    "Why the rest is uncovered (orbit/tile with cloud >=40% vs no acquisition) was not retrieved."
)
df.to_csv(p, index=False)
print("patched", len(df))
