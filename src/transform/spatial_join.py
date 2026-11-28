
import json
import logging

import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

from src.config import (
    STAGING_DIR,
    DATA_DIR,
    MAX_DISTANCE_KM,
    EARTH_RADIUS_KM,
)

logger = logging.getLogger(__name__)

QUALITY_DIR = DATA_DIR / "quality"


def find_nearest_places(earthquakes, places):
    """Associate each earthquake with its nearest eligible place."""

    earthquakes = earthquakes.copy().reset_index(drop=True)

    places = (
        places.copy()
        .sort_values("geoname_id")
        .reset_index(drop=True)
    )

    before_count = len(earthquakes)

    if places.empty:
        raise ValueError("No valid populated places available.")

    if earthquakes["event_id"].duplicated().any():
        raise ValueError("Duplicate earthquake IDs.")

    # Convert latitude and longitude to radians
    earthquake_coords = np.radians(
        earthquakes[["latitude", "longitude"]]
        .to_numpy(dtype=float)
    )

    place_coords = np.radians(
        places[["latitude", "longitude"]]
        .to_numpy(dtype=float)
    )

    # Build spatial search tree
    tree = BallTree(
        place_coords,
        metric="haversine"
    )

    # Find the nearest populated place
    distances, indices = tree.query(
        earthquake_coords,
        k=1
    )

    # Resolve equal-distance matches deterministically
    for i in range(len(earthquakes)):

        candidates, candidate_distances = tree.query_radius(
            earthquake_coords[i:i + 1],
            r=distances[i, 0] + 1e-12,
            return_distance=True,
        )

        minimum = candidate_distances[0].min()

        tied = candidates[0][
            np.isclose(
                candidate_distances[0],
                minimum,
                rtol=0,
                atol=1e-12,
            )
        ]

        selected = tied.min()

        indices[i, 0] = selected

        distances[i, 0] = candidate_distances[0][
            candidates[0] == selected
        ][0]

    # Convert angular distances to kilometers
    distance_km = (
        distances.flatten() * EARTH_RADIUS_KM
    )

    nearest = places.iloc[
        indices.flatten()
    ].reset_index(drop=True)

    # Preserve distance even for unmatched earthquakes
    earthquakes["nearest_distance_km"] = distance_km

    earthquakes["nearest_geoname_id"] = (
        nearest["geoname_id"].astype("string")
    )

    earthquakes["nearest_place_name"] = nearest["name"]

    earthquakes["nearest_place_country"] = (
        nearest["country_name"]
    )

    earthquakes["nearest_country_code"] = (
        nearest["country_code"]
    )

    earthquakes["nearest_place_population"] = (
        nearest["population"]
    )

    earthquakes["nearest_place_latitude"] = (
        nearest["latitude"]
    )

    earthquakes["nearest_place_longitude"] = (
        nearest["longitude"]
    )

    # Business rule: 100 km threshold
    within_threshold = (
        earthquakes["nearest_distance_km"]
        <= MAX_DISTANCE_KM
    )

    earthquakes["within_100km"] = within_threshold

    earthquakes["proximity_status"] = np.where(
        within_threshold,
        "Within 100 km",
        "No nearby populated place",
    )

    # Remove the place association for distant events,
    # while retaining the event and calculated distance
    association_columns = [
        "nearest_geoname_id",
        "nearest_place_name",
        "nearest_place_country",
        "nearest_country_code",
        "nearest_place_population",
        "nearest_place_latitude",
        "nearest_place_longitude",
    ]

    for column in association_columns:
        earthquakes.loc[
            ~within_threshold, column
        ] = pd.NA

    # Define dashboard country filter
    earthquakes["country_filter"] = (
        earthquakes["nearest_place_country"]
        .fillna("No nearby populated place")
    )

    # Verify join cardinality
    after_count = len(earthquakes)

    if before_count != after_count:
        raise RuntimeError("Join row count changed.")

    if earthquakes["event_id"].duplicated().any():
        raise RuntimeError("Join produced duplicate IDs.")

    # Verify relationships
    matched_ids = earthquakes[
        "nearest_geoname_id"
    ].dropna()

    if not matched_ids.isin(
        places["geoname_id"].astype("string")
    ).all():
        raise RuntimeError("Invalid place relationship.")

    if not np.isfinite(
        earthquakes["nearest_distance_km"]
    ).all():
        raise RuntimeError("Invalid distance.")

    return earthquakes


def run_spatial_join(usgs=None, geonames=None):
    """Execute the spatial transformation."""

    if usgs is None:
        usgs = pd.read_csv(
            QUALITY_DIR / "valid_usgs.csv",
            dtype={"event_id": "string"},
        )

    if geonames is None:
        geonames = pd.read_csv(
            QUALITY_DIR / "valid_geonames.csv",
            dtype={"geoname_id": "string"},
        )

    joined = find_nearest_places(usgs, geonames)

    matched = int(joined["within_100km"].sum())

    unmatched = len(joined) - matched

    summary = {
        "input_earthquakes": len(usgs),
        "eligible_places": len(geonames),
        "joined_earthquakes": len(joined),
        "matched_within_100km": matched,
        "no_place_within_100km": unmatched,
        "duplicate_event_ids": int(
            joined["event_id"].duplicated().sum()
        ),
        "minimum_distance_km": float(
            joined["nearest_distance_km"].min()
        ),
        "maximum_distance_km": float(
            joined["nearest_distance_km"].max()
        ),
        "join_cardinality": "PASS",
        "relationship_check": "PASS",
    }

    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    joined.to_csv(
        STAGING_DIR / "earthquakes_enriched.csv",
        index=False,
        encoding="utf-8",
    )

    QUALITY_DIR.mkdir(parents=True, exist_ok=True)

    (QUALITY_DIR / "join_summary.json").write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    print("\n========== SPATIAL JOIN SUMMARY ==========")
    print(json.dumps(summary, indent=4))

    print("\nEarthquakes by nearest-place country:")
    print(joined["country_filter"].value_counts())

    logger.info(
        "Spatial join: input=%s output=%s matched=%s unmatched=%s",
        len(usgs),
        len(joined),
        matched,
        unmatched,
    )

    print("\nSpatial join completed successfully.")

    return joined


if __name__ == "__main__":
    run_spatial_join()
