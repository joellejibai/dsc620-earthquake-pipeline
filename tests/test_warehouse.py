
import sqlite3

import pandas as pd
import pytest

from src.load import warehouse, loader


# ==========================================
# 1. Temporary database fixture
# ==========================================

@pytest.fixture
def database(monkeypatch, tmp_path):

    db_path = tmp_path / "test_earthquakes.db"

    monkeypatch.setattr(
        warehouse, "DATABASE_PATH", db_path
    )

    monkeypatch.setattr(
        loader, "DATABASE_PATH", db_path
    )

    warehouse.initialize_database()

    connection = sqlite3.connect(db_path)

    connection.execute("PRAGMA foreign_keys = ON")

    # Insert synthetic dimension records
    connection.execute("""
        INSERT INTO dim_date
        VALUES (20230101, '2023-01-01',
                2023, 1, 1, 'January', 1)
    """)

    connection.execute("""
        INSERT INTO dim_place (
            place_key, place_name, country_code,
            country_name, latitude, longitude,
            population
        )
        VALUES ('101', 'Test Town', 'LB',
                'Lebanon', 34.0, 35.0, 1000)
    """)

    connection.execute("""
        INSERT INTO dim_magnitude_type
        VALUES (1, 'mb')
    """)

    connection.commit()

    yield connection

    connection.close()


def insert_earthquake(connection, **overrides):

    record = {
        "event_id": "eq001",
        "date_key": 20230101,
        "place_key": "101",
        "magnitude_type_key": 1,
        "event_time_utc": "2023-01-01T12:00:00Z",
        "magnitude": 4.5,
        "depth_km": 10.0,
        "latitude": 34.0,
        "longitude": 35.0,
        "nearest_distance_km": 10.0,
        "within_100km": 1,
    }

    record.update(overrides)

    loader.insert_dataframe(
        connection,
        "fact_earthquake",
        pd.DataFrame([record]),
    )


# ==========================================
# 2. Schema and integrity tests
# ==========================================

def test_schema_contains_six_tables(database):

    tables = database.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
    """).fetchall()

    actual = {row[0] for row in tables}

    expected = {
        "dim_date",
        "dim_place",
        "dim_magnitude_type",
        "fact_earthquake",
        "quarantine_usgs",
        "quarantine_geonames",
    }

    assert actual == expected


def test_foreign_keys_enabled(database):

    result = database.execute(
        "PRAGMA foreign_keys"
    ).fetchone()[0]

    assert result == 1


def test_valid_earthquake_inserted(database):

    insert_earthquake(database)

    count = database.execute("""
        SELECT COUNT(*) FROM fact_earthquake
    """).fetchone()[0]

    assert count == 1


def test_duplicate_event_id_rejected(database):

    insert_earthquake(database)

    with pytest.raises(sqlite3.IntegrityError):

        insert_earthquake(database)


@pytest.mark.parametrize(
    "column, invalid_value",
    [
        ("date_key", 99999999),
        ("place_key", "nonexistent"),
        ("magnitude_type_key", 999),
    ],
)
def test_invalid_foreign_key_rejected(
    database, column, invalid_value
):

    with pytest.raises(sqlite3.IntegrityError):

        insert_earthquake(
            database,
            **{column: invalid_value}
        )


# ==========================================
# 3. Database constraint tests
# ==========================================

@pytest.mark.parametrize(
    "column, invalid_value",
    [
        ("magnitude", 3.0),
        ("magnitude", 11.0),
        ("latitude", 95.0),
        ("longitude", 190.0),
        ("nearest_distance_km", -1.0),
        ("within_100km", 2),
        ("event_id", None),
        ("event_time_utc", None),
    ],
)
def test_invalid_fact_values_rejected(
    database, column, invalid_value
):

    with pytest.raises(sqlite3.IntegrityError):

        insert_earthquake(
            database,
            **{column: invalid_value}
        )


# ==========================================
# 4. Proximity business rules
# ==========================================

def test_exact_100km_is_matched(database):

    insert_earthquake(
        database,
        nearest_distance_km=100.0,
        within_100km=1,
    )

    result = database.execute("""
        SELECT within_100km
        FROM fact_earthquake
    """).fetchone()[0]

    assert result == 1


def test_unmatched_event_retained(database):

    insert_earthquake(
        database,
        place_key=None,
        nearest_distance_km=150.0,
        within_100km=0,
    )

    result = database.execute("""
        SELECT place_key, within_100km
        FROM fact_earthquake
    """).fetchone()

    assert result == (None, 0)


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "place_key": None,
            "within_100km": 1,
        },
        {
            "nearest_distance_km": 150.0,
            "within_100km": 1,
        },
        {
            "place_key": "101",
            "nearest_distance_km": 150.0,
            "within_100km": 0,
        },
        {
            "place_key": None,
            "nearest_distance_km": 50.0,
            "within_100km": 0,
        },
    ],
)
def test_inconsistent_proximity_rejected(
    database, overrides
):

    with pytest.raises(sqlite3.IntegrityError):

        insert_earthquake(
            database, **overrides
        )


# ==========================================
# 5. Transaction and rollback tests
# ==========================================

def test_transaction_rollback(database):

    insert_earthquake(database)

    database.commit()

    before = database.execute("""
        SELECT * FROM fact_earthquake
    """).fetchall()

    # Simulate a failed full-refresh transaction
    database.execute("BEGIN")

    try:

        database.execute("""
            DELETE FROM fact_earthquake
        """)

        insert_earthquake(
            database,
            event_id="eq002",
        )

        # Deliberately insert an invalid magnitude
        insert_earthquake(
            database,
            event_id="eq003",
            magnitude=99.0,
        )

    except sqlite3.IntegrityError:

        database.rollback()

    else:

        pytest.fail(
            "Invalid record should have caused an error"
        )

    after = database.execute("""
        SELECT * FROM fact_earthquake
    """).fetchall()

    assert before == after


def test_successful_transaction_committed(database):

    database.execute("BEGIN")

    insert_earthquake(database)

    database.commit()

    assert not database.in_transaction

    count = database.execute("""
        SELECT COUNT(*) FROM fact_earthquake
    """).fetchone()[0]

    assert count == 1


# ==========================================
# 6. Loader utility tests
# ==========================================

def test_missing_values_converted_to_null(database):

    insert_earthquake(
        database,
        place_key=pd.NA,
        nearest_distance_km=150.0,
        within_100km=0,
    )

    result = database.execute("""
        SELECT place_key
        FROM fact_earthquake
    """).fetchone()[0]

    assert result is None


def test_magnitude_dimension_deterministic():

    earthquakes = pd.DataFrame({
        "magnitude_type": [
            "mww", "mb", "mwr", "mb"
        ]
    })

    first = loader.build_magnitude_dimension(
        earthquakes
    )

    second = loader.build_magnitude_dimension(
        earthquakes.iloc[::-1]
    )

    pd.testing.assert_frame_equal(
        first, second
    )

    assert len(first) == 3

    assert first["magnitude_type"].is_unique


def test_date_dimension_has_unique_keys():

    result = loader.build_date_dimension()

    assert result["date_key"].is_unique

    assert result["full_date"].is_unique

    assert len(result) > 0

    assert result["month"].between(1, 12).all()

    assert result["quarter"].between(1, 4).all()


def test_foreign_key_integrity(database):

    insert_earthquake(database)

    violations = database.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    assert violations == []


# ==========================================
# 7. Actual warehouse loader integration tests
# ==========================================

@pytest.fixture
def loader_inputs(monkeypatch, tmp_path):

    staging_dir = tmp_path / "staging"
    quality_dir = tmp_path / "quality"

    staging_dir.mkdir()
    quality_dir.mkdir()

    monkeypatch.setattr(
        loader, "STAGING_DIR", staging_dir
    )

    monkeypatch.setattr(
        loader, "QUALITY_DIR", quality_dir
    )

    earthquakes = pd.DataFrame({
        "event_id": ["eq_new"],
        "event_time_utc": ["2023-01-01T12:00:00Z"],
        "updated_time_utc": ["2023-01-01T13:00:00Z"],
        "magnitude": [4.5],
        "magnitude_type": ["mb"],
        "depth_km": [10.0],
        "latitude": [34.0],
        "longitude": [35.0],
        "place_description": ["Test location"],
        "status": ["reviewed"],
        "tsunami": [0],
        "nearest_geoname_id": ["101"],
        "nearest_distance_km": [10.0],
        "within_100km": [True],
    })

    places = pd.DataFrame({
        "geoname_id": ["101"],
        "name": ["Test Town"],
        "ascii_name": ["Test Town"],
        "country_code": ["LB"],
        "country_name": ["Lebanon"],
        "latitude": [34.0],
        "longitude": [35.0],
        "population": [1000],
        "feature_code": ["PPL"],
    })

    earthquakes.to_csv(
        staging_dir / "earthquakes_enriched.csv",
        index=False,
    )

    places.to_csv(
        quality_dir / "valid_geonames.csv",
        index=False,
    )

    pd.DataFrame(
        columns=["event_id", "quarantine_reason"]
    ).to_csv(
        quality_dir / "quarantine_usgs.csv",
        index=False,
    )

    pd.DataFrame(
        columns=["geoname_id", "quarantine_reason"]
    ).to_csv(
        quality_dir / "quarantine_geonames.csv",
        index=False,
    )


def test_actual_loader_success(database, loader_inputs):

    summary = loader.load_warehouse()

    assert summary["status"] == "SUCCESS"

    assert summary["table_counts"]["fact_earthquake"] == 1

    assert summary["foreign_key_violations"] == 0

    assert summary["duplicate_event_ids"] == 0

    result = database.execute("""
        SELECT event_id
        FROM fact_earthquake
    """).fetchall()

    assert result == [("eq_new",)]


def test_actual_loader_rollback(
    database, loader_inputs, monkeypatch
):

    # Preserve an existing valid earthquake
    insert_earthquake(database)
    database.commit()

    tables = [
        "dim_date",
        "dim_place",
        "dim_magnitude_type",
        "fact_earthquake",
        "quarantine_usgs",
        "quarantine_geonames",
    ]

    def snapshot():

        return {
            table: database.execute(
                f"SELECT * FROM {table} ORDER BY 1"
            ).fetchall()
            for table in tables
        }

    before = snapshot()

    original_insert = loader.insert_dataframe

    def failing_insert(connection, table, df):

        if table == "fact_earthquake":

            invalid = df.copy()
            invalid["magnitude"] = 99.0

            return original_insert(
                connection, table, invalid
            )

        return original_insert(
            connection, table, df
        )

    monkeypatch.setattr(
        loader,
        "insert_dataframe",
        failing_insert,
    )

    # Trigger failure inside the real loader
    with pytest.raises(sqlite3.IntegrityError):

        loader.load_warehouse()

    after = snapshot()

    # All six tables must retain their original data
    assert before == after
