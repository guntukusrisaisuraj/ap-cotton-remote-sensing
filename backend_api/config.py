import os
import sys
from pathlib import Path

# Base Paths (defaulting to current repo layout with environment override support)
BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_MASTER = BACKEND_DIR.parent
DEFAULT_ROOT = DEFAULT_MASTER.parent

PROJECT_ROOT = Path(os.environ.get("PROJECT_ROOT", str(DEFAULT_ROOT)))
MASTER_DIR = Path(os.environ.get("MASTER_DIR", str(DEFAULT_MASTER)))

# Subsystem directories
EXP_DIR = Path(os.environ.get("EXP_DIR", str(PROJECT_ROOT / "experimental_sentinel2_detection")))
FAST_DIR = Path(os.environ.get("FAST_DIR", str(PROJECT_ROOT / "fast_training")))
PROTOTYPE_DIR = Path(os.environ.get("PROTOTYPE_DIR", str(MASTER_DIR / "prototype_v1")))
PILOT_DIR = EXP_DIR / "pilot_outputs"

# Protected datasets
GPKG_PATH = Path(os.environ.get("GPKG_PATH", str(EXP_DIR / "candidate_review_v1" / "outputs" / "exports" / "candidate_review.gpkg")))
REVIEW_DB_PATH = Path(os.environ.get("REVIEW_DB_PATH", str(EXP_DIR / "candidate_review_v1" / "data" / "review_database" / "reviews.sqlite")))
FIELD_METRICS_CSV = Path(os.environ.get("FIELD_METRICS_CSV", str(EXP_DIR / "candidate_review_v1" / "outputs" / "exports" / "candidate_field_metrics.csv")))
CANDIDATE_POINTS_CSV = Path(os.environ.get("CANDIDATE_POINTS_CSV", str(PROTOTYPE_DIR / "outputs" / "PROTOTYPE_V1_CANDIDATES.csv")))
POINT_VALIDATION_JSON = Path(os.environ.get("POINT_VALIDATION_JSON", str(PROTOTYPE_DIR / "outputs" / "candidate_point_validation.json")))
DISTRICT_GEOJSON_PATH = Path(os.environ.get("DISTRICT_GEOJSON_PATH", str(FAST_DIR / "data" / "reference_boundaries" / "andhra_pradesh_districts_geoboundaries_2021.geojson")))
STATE_GEOJSON_PATH = Path(os.environ.get("STATE_GEOJSON_PATH", str(FAST_DIR / "data" / "reference_boundaries" / "andhra_pradesh_state_geoboundaries_2021.geojson")))
MODEL_PATH = Path(os.environ.get("MODEL_PATH", str(FAST_DIR / "model_output" / "cotton_spectral_random_forest.joblib")))
MODEL_REPORT_PATH = Path(os.environ.get("MODEL_REPORT_PATH", str(FAST_DIR / "model_output" / "evaluation_report.json")))
SAME_FOOTPRINT_DIR = EXP_DIR / "same_footprint_v4_20261104" / "outputs"

# Persistence storage directory
DATA_DIR = Path(os.environ.get("PERSISTENT_DATA_DIR", str(BACKEND_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SAVED_FARMS_PATH = DATA_DIR / "saved_farms.json"
ACTIVITY_LOG_PATH = DATA_DIR / "activity_log.json"

# Database Configuration (PostgreSQL / PostGIS for Cloud SQL vs Local JSON/SQLite)
DATABASE_URL = os.environ.get("DATABASE_URL", "")  # e.g. postgresql://user:pass@host:5432/ap_cotton

# Google Cloud Storage bucket configuration for asset caching
GCS_BUCKET_NAME = os.environ.get("GCS_BUCKET_NAME", "")

# Firebase Configuration
FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "")
USE_FIREBASE_AUTH = os.environ.get("USE_FIREBASE_AUTH", "false").lower() in ("true", "1", "yes")

# Ensure Prototype is in sys.path
if str(PROTOTYPE_DIR) not in sys.path:
    sys.path.insert(0, str(PROTOTYPE_DIR))
