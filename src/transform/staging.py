
import logging

import pandas as pd

from src.config import STAGING_DIR, COUNTRIES
from src.transform.profiler import (
    load_raw_usgs,
    load_raw_geonames,
)

logger = logging.getLogger(__name__)


def stage_usgs():
    """Standardize USGS earthquake records."""

    df = load_raw_usgs()
    raw_count = len(df)

    # Standardize missing values
    df = df.replace(r"^\s*$", pd.NA, regex=True)

    # Standardize text fields
    text_columns = [
        "event_id",
        "magnitude_type",
        "place_description",
        "event_type",
        "status",
    ]

    for column in text_columns:
        df[column] = df[column].astype("string").str.strip()

    df["magnitude_type"] = df["magnitude_type"].str.lower()
    df["event_type"] = df["event_type"].str.lower()
    df["status"] = df["status"].str.lower()

    # Convert Unix milliseconds to UTC datetime
    df["event_time_utc"] = pd.to_datetime(
        df["time_ms"],
        unit="ms",
        utc=True,
        errors="coerce",
    )

    df["updated_time_utc"] = pd.to_datetime(
        df["updated_ms"],
        unit="ms",
        utc=True,
        errors="coerce",
    )

    # Derive date attributes
    df["event_date"] = df["event_time_utc"].dt.date
    df["year"] = df["event_time_utc"].dt.year
    df["month"] = df["event_time_utc"].dt.month

    # Standardize numerical fields
    numeric_columns = [
        "magnitude",
        "latitude",
        "longitude",
        "depth_km",
        "tsunami",
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    # Preserve rows for subsequent quality validation
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        STAGING_DIR / "stg_usgs.csv",
        index=False,
        encoding="utf-8",
    )

    logger.info(
        "USGS staging: input=%s output=%s",
        raw_count,
        len(df),
    )

    print("\n========== USGS STAGING ==========")
    print(f"Raw records: {raw_count:,}")
    print(f"Staged records: {len(df):,}")
    print(f"Duplicate IDs: {df['event_id'].duplicated().sum()}")
    print("Timestamp conversion: UTC")

    return df


def stage_geonames():
    """Standardize and filter geographic records."""

    df = load_raw_geonames()
    raw_count = len(df)

    # Standardize missing values
    df = df.replace(r"^\s*$", pd.NA, regex=True)

    # Standardize classification and country codes
    for column in [
        "feature_class",
        "feature_code",
        "country_code",
    ]:
        df[column] = (
            df[column]
            .astype("string")
            .str.strip()
            .str.upper()
        )

    # Business rule: retain populated places
    df = df[df["feature_class"] == "P"].copy()

    excluded_count = raw_count - len(df)

    # Retain relevant attributes
    selected_columns = [
        "geoname_id",
        "name",
        "ascii_name",
        "latitude",
        "longitude",
        "feature_class",
        "feature_code",
        "country_code",
        "population",
    ]

    df = df[selected_columns].copy()

    # Standardize identifiers and names
    for column in ["geoname_id", "name", "ascii_name"]:
        df[column] = (
            df[column].astype("string").str.strip()
        )

    # Standardize numerical fields
    for column in [
        "latitude",
        "longitude",
        "population",
    ]:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    # Map country codes to readable names
    df["country_name"] = df["country_code"].map(
        COUNTRIES
    )

    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        STAGING_DIR / "stg_geonames.csv",
        index=False,
        encoding="utf-8",
    )

    logger.info(
        "GeoNames staging: input=%s excluded=%s output=%s",
        raw_count,
        excluded_count,
        len(df),
    )

    print("\n========== GEONAMES STAGING ==========")
    print(f"Raw records: {raw_count:,}")
    print(f"Excluded non-populated records: {excluded_count:,}")
    print(f"Staged populated places: {len(df):,}")
    print(f"Duplicate IDs: {df['geoname_id'].duplicated().sum()}")

    print("\nPopulated places by country:")
    print(df["country_name"].value_counts())

    return df


def run_staging():
    """Execute staging for both sources."""

    usgs = stage_usgs()
    geonames = stage_geonames()

    print("\nStaging completed successfully.")

    return usgs, geonames


if __name__ == "__main__":
    run_staging()
