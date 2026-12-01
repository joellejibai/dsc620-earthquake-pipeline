
import json

import numpy as np
import pandas as pd
import pytest

from src.transform import spatial_join
from src.transform.spatial_join import find_nearest_places
from src.config import EARTH_RADIUS_KM


# ==========================================
# 1. Synthetic test fixtures
# ==========================================

@pytest.fixture
def places():

    return pd.DataFrame({
        "geoname_id": ["101", "102"],
        "name": ["Town A", "Town B"],
        "country_name": ["Lebanon", "Turkey"],
        "country_code": ["LB", "TR"],
        "latitude": [34.0, 38.0],
        "longitude": [35.0, 35.0],
        "population": [1000, 2000],
    })


def make_earthquake(latitude, longitude):

    return pd.DataFrame({
        "event_id": ["eq001"],
        "latitude": [latitude],
        "longitude": [longitude],
        "magnitude": [4.5],
    })


# ==========================================
# 2. Distance and nearest-place tests
# ==========================================

def test_zero_distance(places):

    earthquakes = make_earthquake(34.0, 35.0)

    result = find_nearest_places(
        earthquakes, places
    )

    assert result.iloc[0]["nearest_distance_km"] == (
        pytest.approx(0.0, abs=1e-8)
    )

    assert result.iloc[0]["nearest_geoname_id"] == "101"


def test_haversine_distance_accuracy(places):

    earthquakes = make_earthquake(34.5, 35.0)

    result = find_nearest_places(
        earthquakes, places
    )

    expected_distance = (
        EARTH_RADIUS_KM * np.radians(0.5)
    )

    assert result.iloc[0]["nearest_distance_km"] == (
        pytest.approx(expected_distance, rel=1e-6)
    )


def test_nearest_place_selection(places):

    earthquakes = make_earthquake(37.9, 35.0)

    result = find_nearest_places(
        earthquakes, places
    )

    assert result.iloc[0]["nearest_geoname_id"] == "102"
    assert result.iloc[0]["nearest_place_name"] == "Town B"
    assert result.iloc[0]["country_filter"] == "Turkey"


# ==========================================
# 3. Proximity threshold tests
# ==========================================

@pytest.mark.parametrize(
    "distance_km, expected_match",
    [
        (0.0, True),
        (50.0, True),
        (99.999, True),
        (100.001, False),
        (150.0, False),
    ],
)
def test_proximity_threshold(
    places, distance_km, expected_match
):

    # Use a single eligible place
    single_place = places.iloc[[0]].copy()

    latitude_offset = np.degrees(
        distance_km / EARTH_RADIUS_KM
    )

    earthquakes = make_earthquake(
        34.0 + latitude_offset,
        35.0,
    )

    result = find_nearest_places(
        earthquakes, single_place
    )

    row = result.iloc[0]

    assert bool(row["within_100km"]) == expected_match

    assert row["nearest_distance_km"] == (
        pytest.approx(distance_km, abs=1e-6)
    )

    if expected_match:

        assert row["nearest_geoname_id"] == "101"
        assert row["country_filter"] == "Lebanon"

    else:

        assert pd.isna(row["nearest_geoname_id"])

        assert row["country_filter"] == (
            "No nearby populated place"
        )


def test_exact_threshold(places, monkeypatch):

    earthquakes = make_earthquake(34.5, 35.0)

    first_result = find_nearest_places(
        earthquakes, places
    )

    exact_distance = first_result.iloc[0][
        "nearest_distance_km"
    ]

    monkeypatch.setattr(
        spatial_join,
        "MAX_DISTANCE_KM",
        exact_distance,
    )

    result = find_nearest_places(
        earthquakes, places
    )

    assert bool(result.iloc[0]["within_100km"])


def test_unmatched_event_is_retained(places):

    earthquakes = make_earthquake(30.0, 35.0)

    result = find_nearest_places(
        earthquakes, places
    )

    assert len(result) == 1
    assert result.iloc[0]["event_id"] == "eq001"

    assert not bool(
        result.iloc[0]["within_100km"]
    )

    assert pd.isna(
        result.iloc[0]["nearest_place_name"]
    )

    assert result.iloc[0]["nearest_distance_km"] > 100


# ==========================================
# 4. Cardinality and reproducibility tests
# ==========================================

def test_join_preserves_cardinality(places):

    earthquakes = pd.DataFrame({
        "event_id": ["eq001", "eq002", "eq003"],
        "latitude": [34.0, 38.0, 30.0],
        "longitude": [35.0, 35.0, 35.0],
        "magnitude": [4.5, 5.0, 6.0],
    })

    result = find_nearest_places(
        earthquakes, places
    )

    assert len(result) == len(earthquakes)

    assert result["event_id"].is_unique

    assert set(result["event_id"]) == (
        set(earthquakes["event_id"])
    )

    assert int(result["within_100km"].sum()) == 2


def test_deterministic_tie_breaking(places):

    tied_places = places.copy()

    tied_places["latitude"] = 34.0
    tied_places["longitude"] = 35.0

    earthquakes = make_earthquake(34.0, 35.0)

    first_result = find_nearest_places(
        earthquakes, tied_places
    )

    second_result = find_nearest_places(
        earthquakes,
        tied_places.iloc[::-1],
    )

    assert (
        first_result.iloc[0]["nearest_geoname_id"]
        == "101"
    )

    pd.testing.assert_frame_equal(
        first_result, second_result
    )


def test_original_inputs_unchanged(places):

    earthquakes = make_earthquake(34.0, 35.0)

    original_earthquakes = earthquakes.copy(deep=True)
    original_places = places.copy(deep=True)

    find_nearest_places(earthquakes, places)

    pd.testing.assert_frame_equal(
        earthquakes, original_earthquakes
    )

    pd.testing.assert_frame_equal(
        places, original_places
    )


# ==========================================
# 5. Failure handling
# ==========================================

def test_empty_places_rejected(places):

    earthquakes = make_earthquake(34.0, 35.0)

    with pytest.raises(ValueError):

        find_nearest_places(
            earthquakes,
            places.iloc[0:0],
        )


def test_duplicate_event_ids_rejected(places):

    earthquakes = make_earthquake(34.0, 35.0)

    duplicates = pd.concat(
        [earthquakes, earthquakes],
        ignore_index=True,
    )

    with pytest.raises(ValueError):

        find_nearest_places(
            duplicates, places
        )


# ==========================================
# 6. Output generation
# ==========================================

def test_spatial_join_output_files(
    places, monkeypatch, tmp_path
):

    staging_dir = tmp_path / "staging"
    quality_dir = tmp_path / "quality"

    monkeypatch.setattr(
        spatial_join, "STAGING_DIR", staging_dir
    )

    monkeypatch.setattr(
        spatial_join, "QUALITY_DIR", quality_dir
    )

    earthquakes = make_earthquake(34.0, 35.0)

    result = spatial_join.run_spatial_join(
        earthquakes, places
    )

    assert len(result) == 1

    output_file = (
        staging_dir / "earthquakes_enriched.csv"
    )

    summary_file = quality_dir / "join_summary.json"

    assert output_file.exists()
    assert summary_file.exists()

    summary = json.loads(
        summary_file.read_text(encoding="utf-8")
    )

    assert summary["input_earthquakes"] == 1
    assert summary["joined_earthquakes"] == 1
    assert summary["matched_within_100km"] == 1
    assert summary["no_place_within_100km"] == 0
    assert summary["duplicate_event_ids"] == 0
    assert summary["join_cardinality"] == "PASS"
    assert summary["relationship_check"] == "PASS"
