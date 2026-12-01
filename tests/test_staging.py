
import pandas as pd

from src.transform import staging


def test_usgs_timestamp_conversion(monkeypatch, tmp_path):
    """Verify Unix milliseconds are converted to UTC."""

    raw = pd.DataFrame({
        "event_id": ["test001"],
        "time_ms": [1577836800000],
        "updated_ms": [1577836800000],
        "magnitude": [4.5],
        "magnitude_type": [" MB "],
        "place_description": ["Test location"],
        "longitude": [35.0],
        "latitude": [34.0],
        "depth_km": [10.0],
        "event_type": ["earthquake"],
        "status": ["reviewed"],
        "tsunami": [0],
    })

    monkeypatch.setattr(
        staging, "load_raw_usgs",
        lambda: raw.copy()
    )

    monkeypatch.setattr(
        staging, "STAGING_DIR", tmp_path
    )

    result = staging.stage_usgs()

    assert len(result) == 1

    assert result.loc[0, "event_time_utc"] == (
        pd.Timestamp("2020-01-01T00:00:00Z")
    )

    assert result.loc[0, "year"] == 2020
    assert result.loc[0, "month"] == 1
    assert result.loc[0, "magnitude_type"] == "mb"


def test_geonames_feature_class_filter(
    monkeypatch, tmp_path
):
    """Verify only populated places are retained."""

    raw = pd.DataFrame({
        "geoname_id": ["1", "2", "3"],
        "name": ["Town", "Mountain", "River"],
        "ascii_name": ["Town", "Mountain", "River"],
        "latitude": [34.0, 34.1, 34.2],
        "longitude": [35.0, 35.1, 35.2],
        "feature_class": ["P", "T", "H"],
        "feature_code": ["PPL", "MT", "STM"],
        "country_code": ["LB", "LB", "LB"],
        "population": [1000, 0, 0],
    })

    monkeypatch.setattr(
        staging, "load_raw_geonames",
        lambda: raw.copy()
    )

    monkeypatch.setattr(
        staging, "STAGING_DIR", tmp_path
    )

    result = staging.stage_geonames()

    assert len(result) == 1
    assert result.iloc[0]["feature_class"] == "P"
    assert result.iloc[0]["name"] == "Town"
    assert result.iloc[0]["country_name"] == "Lebanon"
