
import json
import logging
import sqlite3

import pandas as pd

from src.config import (
    DATABASE_PATH,
    DATA_DIR,
    STAGING_DIR,
    START_DATE,
    END_DATE,
)

from src.load.warehouse import initialize_database

logger = logging.getLogger(__name__)

QUALITY_DIR = DATA_DIR / "quality"


def insert_dataframe(connection, table, df):
    """Insert a DataFrame into an existing SQL table."""

    columns = ", ".join(df.columns)
    placeholders = ", ".join(["?"] * len(df.columns))

    # Convert pandas missing values into SQL NULL
    clean_df = df.astype(object).where(
        pd.notna(df), None
    )

    rows = list(
        clean_df.itertuples(index=False, name=None)
    )

    connection.executemany(
        f"INSERT INTO {table} ({columns}) "
        f"VALUES ({placeholders})",
        rows,
    )


def build_date_dimension():
    """Create a complete calendar for the study period."""

    dates = pd.date_range(
        START_DATE,
        END_DATE,
        freq="D",
    )

    return pd.DataFrame({
        "date_key": dates.strftime("%Y%m%d").astype(int),
        "full_date": dates.strftime("%Y-%m-%d"),
        "year": dates.year,
        "month": dates.month,
        "day": dates.day,
        "month_name": dates.month_name(),
        "quarter": dates.quarter,
    })


def build_place_dimension(places):
    """Create the populated-place dimension."""

    dimension = places[
        [
            "geoname_id",
            "name",
            "ascii_name",
            "country_code",
            "country_name",
            "latitude",
            "longitude",
            "population",
            "feature_code",
        ]
    ].copy()

    dimension = dimension.rename(columns={
        "geoname_id": "place_key",
        "name": "place_name",
    })

    return dimension.sort_values(
        "place_key"
    ).reset_index(drop=True)


def build_magnitude_dimension(earthquakes):
    """Create deterministic magnitude type identifiers."""

    types = sorted(
        earthquakes["magnitude_type"].unique()
    )

    return pd.DataFrame({
        "magnitude_type_key": range(1, len(types) + 1),
        "magnitude_type": types,
    })


def build_fact_table(earthquakes, magnitude_dimension):
    """Create one fact record per earthquake."""

    fact = earthquakes.copy()

    timestamps = pd.to_datetime(
        fact["event_time_utc"],
        utc=True,
        format="mixed",
        errors="raise",
    )

    fact["date_key"] = (
        timestamps.dt.strftime("%Y%m%d").astype(int)
    )

    magnitude_mapping = dict(zip(
        magnitude_dimension["magnitude_type"],
        magnitude_dimension["magnitude_type_key"],
    ))

    fact["magnitude_type_key"] = (
        fact["magnitude_type"].map(magnitude_mapping)
    )

    fact = fact.rename(columns={
        "nearest_geoname_id": "place_key",
        "status": "event_status",
    })

    fact["within_100km"] = (
        fact["within_100km"]
        .map({
            True: 1,
            False: 0,
            "True": 1,
            "False": 0,
        })
        .astype(int)
    )

    columns = [
        "event_id",
        "date_key",
        "place_key",
        "magnitude_type_key",
        "event_time_utc",
        "updated_time_utc",
        "magnitude",
        "depth_km",
        "latitude",
        "longitude",
        "place_description",
        "event_status",
        "tsunami",
        "nearest_distance_km",
        "within_100km",
    ]

    return fact[columns].sort_values(
        "event_id"
    ).reset_index(drop=True)


def build_quarantine_table(path, key_column):
    """Preserve rejected records and their failure reasons."""

    df = pd.read_csv(
        path,
        dtype={key_column: "string"},
        keep_default_na=False,
        na_values=[""],
    )

    records = []

    for index, record in enumerate(
        json.loads(df.to_json(orient="records")),
        start=1,
    ):

        records.append({
            "quarantine_id": index,
            key_column: record.get(key_column),
            "quarantine_reason": record["quarantine_reason"],
            "record_json": json.dumps(
                record,
                ensure_ascii=False,
            ),
        })

    return pd.DataFrame(
        records,
        columns=[
            "quarantine_id",
            key_column,
            "quarantine_reason",
            "record_json",
        ],
    )


def load_warehouse():
    """Load all warehouse tables transactionally."""

    initialize_database()

    # Read validated and enriched datasets
    earthquakes = pd.read_csv(
        STAGING_DIR / "earthquakes_enriched.csv",
        dtype={
            "event_id": "string",
            "nearest_geoname_id": "string",
        },
        keep_default_na=False,
        na_values=[""],
    )

    places = pd.read_csv(
        QUALITY_DIR / "valid_geonames.csv",
        dtype={"geoname_id": "string"},
        keep_default_na=False,
        na_values=[""],
    )

    # Build dimensions
    dim_date = build_date_dimension()
    dim_place = build_place_dimension(places)

    dim_magnitude = build_magnitude_dimension(
        earthquakes
    )

    # Build fact table
    fact = build_fact_table(
        earthquakes,
        dim_magnitude,
    )

    # Build quarantine tables
    quarantine_usgs = build_quarantine_table(
        QUALITY_DIR / "quarantine_usgs.csv",
        "event_id",
    )

    quarantine_geonames = build_quarantine_table(
        QUALITY_DIR / "quarantine_geonames.csv",
        "geoname_id",
    )

    tables = {
        "dim_date": dim_date,
        "dim_place": dim_place,
        "dim_magnitude_type": dim_magnitude,
        "fact_earthquake": fact,
        "quarantine_usgs": quarantine_usgs,
        "quarantine_geonames": quarantine_geonames,
    }

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        # Begin a single transaction
        connection.execute("BEGIN")

        # Remove previous records in dependency order
        delete_order = [
            "fact_earthquake",
            "dim_date",
            "dim_place",
            "dim_magnitude_type",
            "quarantine_usgs",
            "quarantine_geonames",
        ]

        for table in delete_order:
            connection.execute(
                f"DELETE FROM {table}"
            )

        # Insert dimensions before fact records
        for table, dataframe in tables.items():

            insert_dataframe(
                connection,
                table,
                dataframe,
            )

            logger.info(
                "Loaded %s: %s records",
                table,
                len(dataframe),
            )

        # Verify warehouse row counts
        counts = {}

        for table, dataframe in tables.items():

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            counts[table] = count

            if count != len(dataframe):
                raise RuntimeError(
                    f"Row-count mismatch in {table}"
                )

        # Verify foreign-key relationships
        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise RuntimeError(
                f"Foreign-key violations: {violations}"
            )

        # Verify unique earthquake identifiers
        total, unique = connection.execute(
            """
            SELECT COUNT(*), COUNT(DISTINCT event_id)
            FROM fact_earthquake
            """
        ).fetchone()

        if total != unique:
            raise RuntimeError(
                "Duplicate earthquake records detected."
            )

        # Verify the proximity business rule
        matched, unmatched = connection.execute(
            """
            SELECT
                SUM(CASE WHEN within_100km = 1
                    THEN 1 ELSE 0 END),
                SUM(CASE WHEN within_100km = 0
                    THEN 1 ELSE 0 END)
            FROM fact_earthquake
            """
        ).fetchone()

        matched = matched or 0
        unmatched = unmatched or 0

        if matched + unmatched != len(earthquakes):
            raise RuntimeError(
                "Proximity reconciliation failed."
            )

        # Publish all tables only after checks pass
        connection.commit()

        summary = {
            "table_counts": counts,
            "matched_earthquakes": matched,
            "unmatched_earthquakes": unmatched,
            "duplicate_event_ids": total - unique,
            "foreign_key_violations": len(violations),
            "row_count_reconciliation": "PASS",
            "status": "SUCCESS",
        }

        print("\n========== WAREHOUSE LOAD SUMMARY ==========")
        print(json.dumps(summary, indent=4))

        logger.info(
            "Warehouse loading completed: %s earthquakes",
            total,
        )

    except Exception:
        connection.rollback()
        logger.exception("Warehouse loading failed")
        raise

    finally:
        connection.close()

    summary_path = (
        DATABASE_PATH.parent / "load_summary.json"
    )

    summary_path.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    print("\nWarehouse loaded successfully.")

    return summary


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    load_warehouse()
