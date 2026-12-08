import pandas as pd
p = r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH\results\task316_pilot_batch_optimization\TASK316_CANDIDATE_ELIGIBILITY_AUDIT.csv"
df = pd.read_csv(p)
m = df.project_cell_id == "AP_GRID_10K_CELL_1025"
df.loc[m, "eligibility_status"] = "EXCLUDED_ADJACENT_TO_RETAINED"
df.loc[m, "reason"] = "Passes data checks but is 10 km from retained CELL_0989 (adjacent); excluded by the spacing rule"
df.to_csv(p, index=False)
print(df.eligibility_status.value_counts().to_string())
