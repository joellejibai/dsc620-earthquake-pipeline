
import json
import zipfile

import pandas as pd

from src.config import RAW_DIR, DATA_DIR, COUNTRIES


GEONAMES_COLUMNS = [
    "geoname_id",
    "name",
    "ascii_name",
    "alternate_names",
    "latitude",
    "longitude",
    "feature_class",
    "feature_code",
    "country_code",
    "cc2",
    "admin1_code",
    "admin2_code",
    "admin3_code",
    "admin4_code",
    "population",
    "elevation",
    "dem",
    "timezone",
    "modification_date",
]


def load_raw_usgs():
    """Read earthquake records listed in the raw manifest."""

    manifest_path = RAW_DIR / "usgs" / "manifest.json"

    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )

    records = []

    for item in manifest:
        file_path = RAW_DIR / item["file"]

        payload = json.loads(
            file_path.read_text(encoding="utf-8")
        )

        for event in payload["features"]:
            properties = event["properties"]
            geometry = event.get("geometry") or {}
            coordinates = geometry.get("coordinates") or []
            coordinates = (coordinates + [None] * 3)[:3]

            records.append({
                "event_id": event["id"],
                "time_ms": properties.get("time"),
                "updated_ms": properties.get("updated"),
                "magnitude": properties.get("mag"),
                "magnitude_type": properties.get("magType"),
                "place_description": properties.get("place"),
                "longitude": coordinates[0],
                "latitude": coordinates[1],
                "depth_km": coordinates[2],
                "event_type": properties.get("type"),
                "status": properties.get("status"),
                "tsunami": properties.get("tsunami"),
            })

    return pd.DataFrame(records)


def load_raw_geonames():
    """Read the original GeoNames country files."""

    frames = []

    for country_code in COUNTRIES:
        zip_path = (
            RAW_DIR / "geonames" / f"{country_code}.zip"
        )

        with zipfile.ZipFile(zip_path) as archive:
            with archive.open(f"{country_code}.txt") as file:

                df = pd.read_csv(
                    file,
                    sep="\t",
                    header=None,
                    names=GEONAMES_COLUMNS,
                    encoding="utf-8",
                    dtype=str,
                    keep_default_na=False,
                )

                frames.append(df)

    return pd.concat(frames, ignore_index=True)


def profile_dataframe(df, key_column):
    """Generate basic data profiling statistics."""

    return {
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": df.columns.tolist(),
        "data_types": df.dtypes.astype(str).to_dict(),
        "missing_values": (
            df.replace("", pd.NA)
            .isna()
            .sum()
            .to_dict()
        ),
        "duplicate_rows": int(df.duplicated().sum()),
        "duplicate_keys": int(
            df[key_column].duplicated().sum()
        ),
    }


def run_profiling():
    output_dir = DATA_DIR / "profiling"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Profile USGS
    usgs = load_raw_usgs()

    usgs_profile = profile_dataframe(
        usgs, "event_id"
    )

    usgs_profile["magnitude_statistics"] = (
        usgs["magnitude"].describe().to_dict()
    )

    usgs_profile["magnitude_types"] = (
        usgs["magnitude_type"]
        .fillna("Missing")
        .value_counts()
        .to_dict()
    )

    print("\n========== USGS PROFILE ==========")
    print(json.dumps(usgs_profile, indent=4))

    # Profile GeoNames
    geonames = load_raw_geonames()

    geonames_profile = profile_dataframe(
        geonames, "geoname_id"
    )

    geonames_profile["feature_classes"] = (
        geonames["feature_class"]
        .value_counts()
        .to_dict()
    )

    geonames_profile["records_by_country"] = (
        geonames["country_code"]
        .value_counts()
        .to_dict()
    )

    populated = geonames[
        geonames["feature_class"] == "P"
    ]

    geonames_profile["populated_places"] = len(populated)

    geonames_profile["populated_places_by_country"] = (
        populated["country_code"]
        .value_counts()
        .to_dict()
    )

    print("\n========== GEONAMES PROFILE ==========")
    print(json.dumps(geonames_profile, indent=4))

    # Save profiling reports
    for name, profile in [
        ("usgs", usgs_profile),
        ("geonames", geonames_profile),
    ]:
        path = output_dir / f"{name}_profile.json"

        path.write_text(
            json.dumps(profile, indent=4),
            encoding="utf-8",
        )

    print("\nData profiling completed successfully.")


if __name__ == "__main__":
    run_profiling()
