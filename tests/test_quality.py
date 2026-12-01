
import pandas as pd
import pytest

from src.quality.validator import (
    validate_usgs,
    validate_geonames,
    run_validation,
)
from src.quality import validator


# ==========================================
# 1. Synthetic test fixtures
# ==========================================

@pytest.fixture
def valid_earthquakes():

    return pd.DataFrame({
        "event_id": ["eq001", "eq002"],
        "event_time_utc": [
            "2023-01-01T12:00:00Z",
            "2023-01-02T12:00:00Z",
        ],
        "latitude": [34.0, 35.0],
        "longitude": [35.0, 36.0],
        "magnitude": [4.5, 5.2],
        "magnitude_type": ["mb", "mww"],
        "event_type": ["earthquake", "earthquake"],
    })


@pytest.fixture
def valid_places():

    return pd.DataFrame({
        "geoname_id": ["101", "102"],
        "name": ["Town A", "Town B"],
        "latitude": [34.0, 35.0],
        "longitude": [35.0, 36.0],
        "feature_class": ["P", "P"],
        "country_code": ["LB", "TR"],
        "population": [1000, 2000],
    })


# ==========================================
# 2. USGS validation tests
# ==========================================

def test_valid_earthquakes_pass(valid_earthquakes):

    valid, quarantine, results = validate_usgs(
        valid_earthquakes
    )

    assert len(valid) == 2
    assert quarantine.empty

    assert all(
        result["status"] == "PASS"
        for result in results
    )


@pytest.mark.parametrize(
    "column, invalid_value, expected_reason",
    [
        ("event_id", None,
         "DQ01_missing_event_id"),

        ("latitude", 95.0,
         "DQ03_invalid_coordinates"),

        ("longitude", 190.0,
         "DQ03_invalid_coordinates"),

        ("magnitude", 3.0,
         "DQ04_invalid_magnitude"),

        ("magnitude", 11.0,
         "DQ04_invalid_magnitude"),

        ("event_time_utc", "invalid-date",
         "DQ05_invalid_timestamp"),

        ("event_time_utc", "2019-01-01T00:00:00Z",
         "DQ05_invalid_timestamp"),

        ("magnitude_type", "",
         "DQ06_missing_magnitude_type"),

        ("event_type", "explosion",
         "DQ07_invalid_event_type"),
    ],
)
def test_invalid_earthquake_quarantined(
    valid_earthquakes,
    column,
    invalid_value,
    expected_reason,
):

    valid_earthquakes.loc[0, column] = invalid_value

    valid, quarantine, results = validate_usgs(
        valid_earthquakes
    )

    assert len(valid) == 1
    assert len(quarantine) == 1

    assert expected_reason in (
        quarantine.iloc[0]["quarantine_reason"]
    )

    assert len(valid_earthquakes) == (
        len(valid) + len(quarantine)
    )


def test_duplicate_earthquake_ids(valid_earthquakes):

    valid_earthquakes.loc[1, "event_id"] = "eq001"

    valid, quarantine, _ = validate_usgs(
        valid_earthquakes
    )

    assert valid.empty
    assert len(quarantine) == 2

    assert quarantine["quarantine_reason"].str.contains(
        "DQ02_duplicate_event_id"
    ).all()


# ==========================================
# 3. GeoNames validation tests
# ==========================================

def test_valid_places_pass(valid_places):

    valid, quarantine, results = validate_geonames(
        valid_places
    )

    assert len(valid) == 2
    assert quarantine.empty

    assert all(
        result["status"] == "PASS"
        for result in results
    )


@pytest.mark.parametrize(
    "column, invalid_value, expected_reason",
    [
        ("geoname_id", None,
         "DQ01_missing_geoname_id"),

        ("latitude", 100.0,
         "DQ03_invalid_coordinates"),

        ("longitude", 200.0,
         "DQ03_invalid_coordinates"),

        ("feature_class", "T",
         "DQ08_invalid_feature_class"),

        ("country_code", "XX",
         "DQ09_invalid_country"),

        ("name", "",
         "DQ10_missing_place_name"),

        ("population", -100,
         "DQ11_invalid_population"),
    ],
)
def test_invalid_place_quarantined(
    valid_places,
    column,
    invalid_value,
    expected_reason,
):

    valid_places.loc[0, column] = invalid_value

    valid, quarantine, _ = validate_geonames(
        valid_places
    )

    assert len(valid) == 1
    assert len(quarantine) == 1

    assert expected_reason in (
        quarantine.iloc[0]["quarantine_reason"]
    )

    assert len(valid_places) == (
        len(valid) + len(quarantine)
    )


def test_duplicate_geoname_ids(valid_places):

    valid_places.loc[1, "geoname_id"] = "101"

    valid, quarantine, _ = validate_geonames(
        valid_places
    )

    assert valid.empty
    assert len(quarantine) == 2


def test_zero_population_is_retained(valid_places):

    valid_places.loc[0, "population"] = 0

    valid, quarantine, _ = validate_geonames(
        valid_places
    )

    assert len(valid) == 2
    assert quarantine.empty


# ==========================================
# 4. Quarantine behavior
# ==========================================

def test_multiple_failure_reasons(valid_earthquakes):

    valid_earthquakes.loc[0, "magnitude"] = 2.0
    valid_earthquakes.loc[0, "latitude"] = 95.0

    valid, quarantine, _ = validate_usgs(
        valid_earthquakes
    )

    assert len(valid) == 1

    # A record failing multiple rules is
    # quarantined only once.
    assert len(quarantine) == 1

    reason = quarantine.iloc[0]["quarantine_reason"]

    assert "DQ03_invalid_coordinates" in reason
    assert "DQ04_invalid_magnitude" in reason


def test_quarantine_files_created(
    valid_earthquakes,
    valid_places,
    monkeypatch,
    tmp_path,
):

    monkeypatch.setattr(
        validator, "QUALITY_DIR", tmp_path
    )

    valid_earthquakes.loc[0, "magnitude"] = 2.0
    valid_places.loc[0, "population"] = -100

    usgs, places = run_validation(
        valid_earthquakes,
        valid_places,
    )

    assert len(usgs) == 1
    assert len(places) == 1

    expected_files = [
        "valid_usgs.csv",
        "valid_geonames.csv",
        "quarantine_usgs.csv",
        "quarantine_geonames.csv",
        "test_results.csv",
        "quality_summary.json",
    ]

    for filename in expected_files:
        assert (tmp_path / filename).exists()

    rejected_usgs = pd.read_csv(
        tmp_path / "quarantine_usgs.csv"
    )

    rejected_places = pd.read_csv(
        tmp_path / "quarantine_geonames.csv"
    )

    assert len(rejected_usgs) == 1
    assert len(rejected_places) == 1

    assert "quarantine_reason" in rejected_usgs.columns
    assert "quarantine_reason" in rejected_places.columns
