
PRAGMA foreign_keys = ON;

-- Date dimension
CREATE TABLE IF NOT EXISTS dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date TEXT NOT NULL UNIQUE,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    day INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    month_name TEXT NOT NULL,
    quarter INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4)
);

-- Populated-place dimension
CREATE TABLE IF NOT EXISTS dim_place (
    place_key TEXT PRIMARY KEY NOT NULL,
    place_name TEXT NOT NULL,
    ascii_name TEXT,
    country_code TEXT NOT NULL,
    country_name TEXT NOT NULL,
    latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    population INTEGER CHECK (population >= 0),
    feature_code TEXT
);

-- Magnitude type dimension
CREATE TABLE IF NOT EXISTS dim_magnitude_type (
    magnitude_type_key INTEGER PRIMARY KEY,
    magnitude_type TEXT NOT NULL UNIQUE
);

-- Earthquake fact table
CREATE TABLE IF NOT EXISTS fact_earthquake (
    event_id TEXT PRIMARY KEY NOT NULL,

    date_key INTEGER NOT NULL,
    place_key TEXT,
    magnitude_type_key INTEGER NOT NULL,

    event_time_utc TEXT NOT NULL,
    updated_time_utc TEXT,
    magnitude REAL NOT NULL CHECK (magnitude BETWEEN 4 AND 10),
    depth_km REAL,
    latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),

    place_description TEXT,
    event_status TEXT,
    tsunami INTEGER,

    nearest_distance_km REAL NOT NULL
        CHECK (nearest_distance_km >= 0),

    within_100km INTEGER NOT NULL
        CHECK (within_100km IN (0, 1)),

    FOREIGN KEY (date_key)
        REFERENCES dim_date(date_key),

    FOREIGN KEY (place_key)
        REFERENCES dim_place(place_key),

    FOREIGN KEY (magnitude_type_key)
        REFERENCES dim_magnitude_type(magnitude_type_key),

    CHECK (
        (within_100km = 1
         AND place_key IS NOT NULL
         AND nearest_distance_km <= 100)
        OR
        (within_100km = 0
         AND place_key IS NULL
         AND nearest_distance_km > 100)
    )
);

-- Quarantine tables
CREATE TABLE IF NOT EXISTS quarantine_usgs (
    quarantine_id INTEGER PRIMARY KEY,
    event_id TEXT,
    quarantine_reason TEXT NOT NULL,
    record_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quarantine_geonames (
    quarantine_id INTEGER PRIMARY KEY,
    geoname_id TEXT,
    quarantine_reason TEXT NOT NULL,
    record_json TEXT NOT NULL
);

-- Indexes for dashboard queries
CREATE INDEX IF NOT EXISTS idx_fact_date
ON fact_earthquake(date_key);

CREATE INDEX IF NOT EXISTS idx_fact_place
ON fact_earthquake(place_key);

CREATE INDEX IF NOT EXISTS idx_fact_magnitude_type
ON fact_earthquake(magnitude_type_key);

CREATE INDEX IF NOT EXISTS idx_fact_magnitude
ON fact_earthquake(magnitude);
