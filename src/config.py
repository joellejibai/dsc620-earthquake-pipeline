
from pathlib import Path

# Project directories
ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
STAGING_DIR = DATA_DIR / "staging"
WAREHOUSE_DIR = DATA_DIR / "warehouse"

# USGS API
USGS_BASE_URL = "https://earthquake.usgs.gov/fdsnws/event/1"

# Study period
START_DATE = "2020-01-01"
END_DATE = "2026-11-12"

# Geographic boundaries
MIN_LATITUDE = 32
MAX_LATITUDE = 43
MIN_LONGITUDE = 25
MAX_LONGITUDE = 42

MIN_MAGNITUDE = 4.0

# GeoNames source
GEONAMES_BASE_URL = "https://download.geonames.org/export/dump"

COUNTRIES = {
    "LB": "Lebanon",
    "TR": "Turkey",
    "CY": "Cyprus",
    "GR": "Greece",
    "SY": "Syria"
}

# Business rules
MAX_DISTANCE_KM = 100
EARTH_RADIUS_KM = 6371.0088
TIMEZONE = "UTC"

# Extraction settings
REQUEST_TIMEOUT = 120
MAX_RETRIES = 3
USGS_PAGE_LIMIT = 20000

# Warehouse
DATABASE_PATH = WAREHOUSE_DIR / "earthquakes.db"
