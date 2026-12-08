import json, pandas as pd
from pathlib import Path
# Helper to convert exported JSON reviews to CSV
def export_reviews(json_path: str, csv_path: str) -> None:
    data = json.loads(Path(json_path).read_text(encoding='utf-8'))
    pd.DataFrame(data).to_csv(csv_path, index=False)
