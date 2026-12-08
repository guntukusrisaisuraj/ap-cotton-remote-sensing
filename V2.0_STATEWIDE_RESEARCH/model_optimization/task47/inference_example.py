import joblib
import numpy as np
import pandas as pd

model = joblib.load("extratrees_cotton_v1.joblib")

def predict_cotton(df_4band: pd.DataFrame) -> pd.DataFrame:
    b2, b3, b4, b8 = df_4band["B2"].astype(float), df_4band["B3"].astype(float), df_4band["B4"].astype(float), df_4band["B8"].astype(float)
    eps = 1e-6
    X = pd.DataFrame({
        "B2": b2, "B3": b3, "B4": b4, "B8": b8,
        "NDVI": (b8 - b4) / (b8 + b4 + eps),
        "NDWI": (b3 - b8) / (b3 + b8 + eps),
        "GNDVI": (b8 - b3) / (b8 + b3 + eps),
        "EVI": 2.5 * (b8 - b4) / (b8 + 6.0 * b4 - 7.5 * b2 + 1.0 + eps),
        "SAVI": 1.5 * (b8 - b4) / (b8 + b4 + 0.5 + eps),
        "RVI": b8 / (b4 + eps),
        "B8_B3_ratio": b8 / (b3 + eps),
        "B4_B3_ratio": b4 / (b3 + eps),
        "Brightness": (b2 + b3 + b4 + b8) / 4.0,
    }).replace([np.inf, -np.inf], np.nan)
    probs = model.predict_proba(X)[:, 1]
    preds = (probs >= 0.5).astype(int)
    return pd.DataFrame({"pred_class": preds, "cotton_prob": probs})
