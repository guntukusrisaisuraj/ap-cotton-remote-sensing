"""Design-based area estimate helpers; refuses unsupported reference samples."""
from __future__ import annotations
import json, math
from pathlib import Path
import pandas as pd

def estimate(strata:pd.DataFrame, pixel_area_ha:float)->dict:
    required={"stratum","mapped_area_ha","sample_weight","reference_cotton"}
    if not required.issubset(strata.columns): raise ValueError(f"missing fields: {sorted(required-set(strata.columns))}")
    if strata.reference_cotton.isna().any(): raise ValueError("unverified/unknown reference outcomes cannot estimate adjusted area")
    if (strata.groupby('stratum').reference_cotton.nunique()<2).any():
        # A one-class sample can be valid only if its design explicitly records the probability sample; demand adequate n.
        if strata.groupby('stratum').size().min()<30: raise ValueError("insufficient probability-sample support per stratum")
    total=float(strata.mapped_area_ha.sum()); adjusted=0.; var=0.
    for _,g in strata.groupby('stratum'):
        w=float(g.mapped_area_ha.iloc[0]); p=float(g.reference_cotton.mean()); n=len(g); adjusted+=w*p; var+=w*w*p*(1-p)/max(n-1,1)
    se=math.sqrt(var); return {"candidate_mapped_area_ha":total,"accuracy_adjusted_cotton_area_ha":adjusted,"standard_error_ha":se,"ci95_ha":[max(0,adjusted-1.96*se),adjusted+1.96*se],"reference_area_ha":None,"interpretation":"Design-based estimate only if sample_weight and strata derive from a documented probability sample."}
