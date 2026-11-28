
import json
import logging

import numpy as np
import pandas as pd

from src.config import (
    DATA_DIR,
    STAGING_DIR,
    COUNTRIES,
    MIN_MAGNITUDE,
    START_DATE,
    END_DATE,
    MIN_LATITUDE,
    MAX_LATITUDE,
    MIN_LONGITUDE,
    MAX_LONGITUDE,
)

logger = logging.getLogger(__name__)

QUALITY_DIR = DATA_DIR / "quality"


def missing_text(series):
    """Identify missing or empty text values."""
    return (
        series.isna()
        | series.astype("string").str.strip().eq("")
    ).fillna(True)


def apply_rules(df, rules, source):
    """Separate valid records from failed records."""

    df = df.copy()

    reasons = pd.Series(
        "", index=df.index, dtype="string"
    )

    test_results = []

    for test_name, invalid_mask in rules.items():

        invalid_mask = invalid_mask.fillna(True).astype(bool)
        failed_count = int(invalid_mask.sum())

        reasons.loc[invalid_mask] = (
            reasons.loc[invalid_mask]
            + test_name
            + "; "
        )

        test_results.append({
            "source": source,
            "test": test_name,
            "failed_records": failed_count,
            "status": (
                "PASS" if failed_count == 0 else "FAIL"
            ),
        })

        print(
            f"{test_name}: "
            f"{failed_count:,} failed records"
        )

    invalid_rows = reasons.ne("")

    valid = df.loc[~invalid_rows].copy()

    quarantine = df.loc[invalid_rows].copy()
    quarantine["quarantine_reason"] = (
        reasons.loc[invalid_rows].str.rstrip("; ")
    )
    quarantine["source"] = source

    # Verify row-count reconciliation
    if len(df) != len(valid) + len(quarantine):
        raise RuntimeError(
            f"Row-count reconciliation failed: {source}"
        )

    print(f"Input records: {len(df):,}")
    print(f"Valid records: {len(valid):,}")
    print(f"Quarantined records: {len(quarantine):,}")
    print("Row-count reconciliation: PASSED")

    logger.info(
        "%s validation: input=%s valid=%s quarantine=%s",
        source,
        len(df),
        len(valid),
        len(quarantine),
    )

    return valid, quarantine, test_results


def validate_usgs(df):
    """Apply earthquake data-quality rules."""

    df = df.copy()

    df["event_time_utc"] = pd.to_datetime(
        df["event_time_utc"],
        utc=True,
        errors="coerce",
        format="mixed",
    )

    start = pd.Timestamp(START_DATE, tz="UTC")
    end = pd.Timestamp(END_DATE, tz="UTC")

    rules = {
        "DQ01_missing_event_id":
            missing_text(df["event_id"]),

        "DQ02_duplicate_event_id":
            df["event_id"].duplicated(keep=False),

        "DQ03_invalid_coordinates":
            ~df["latitude"].between(
                MIN_LATITUDE, MAX_LATITUDE
            )
            | ~df["longitude"].between(
                MIN_LONGITUDE, MAX_LONGITUDE
            ),

        "DQ04_invalid_magnitude":
            ~df["magnitude"].between(
                MIN_MAGNITUDE, 10
            ),

        "DQ05_invalid_timestamp":
            df["event_time_utc"].isna()
            | ~df["event_time_utc"].between(start, end),

        "DQ06_missing_magnitude_type":
            missing_text(df["magnitude_type"]),

        "DQ07_invalid_event_type":
            df["event_type"].ne("earthquake").fillna(True),
    }

    print("\n========== USGS VALIDATION ==========")

    return apply_rules(df, rules, "USGS")


def validate_geonames(df):
    """Apply populated-place data-quality rules."""

    rules = {
        "DQ01_missing_geoname_id":
            missing_text(df["geoname_id"]),

        "DQ02_duplicate_geoname_id":
            df["geoname_id"].duplicated(keep=False),

        "DQ03_invalid_coordinates":
            ~df["latitude"].between(-90, 90)
            | ~df["longitude"].between(-180, 180),

        "DQ08_invalid_feature_class":
            df["feature_class"].ne("P").fillna(True),

        "DQ09_invalid_country":
            ~df["country_code"].isin(COUNTRIES.keys()),

        "DQ10_missing_place_name":
            missing_text(df["name"]),

        "DQ11_invalid_population":
            df["population"].isna()
            | ~np.isfinite(df["population"])
            | (df["population"] < 0),
    }

    print("\n========== GEONAMES VALIDATION ==========")

    return apply_rules(df, rules, "GeoNames")


def run_validation(usgs=None, geonames=None):
    """Validate both staging datasets and save results."""

    QUALITY_DIR.mkdir(parents=True, exist_ok=True)

    if usgs is None:
        usgs = pd.read_csv(
            STAGING_DIR / "stg_usgs.csv",
            dtype={"event_id": "string"},
        )

    if geonames is None:
        geonames = pd.read_csv(
            STAGING_DIR / "stg_geonames.csv",
            dtype={"geoname_id": "string"},
        )

    valid_usgs, quarantine_usgs, usgs_tests = (
        validate_usgs(usgs)
    )

    valid_geonames, quarantine_geonames, geonames_tests = (
        validate_geonames(geonames)
    )

    # Save validated staging datasets
    valid_usgs.to_csv(
        QUALITY_DIR / "valid_usgs.csv",
        index=False,
    )

    valid_geonames.to_csv(
        QUALITY_DIR / "valid_geonames.csv",
        index=False,
    )

    # Preserve failed records with reasons
    quarantine_usgs.to_csv(
        QUALITY_DIR / "quarantine_usgs.csv",
        index=False,
    )

    quarantine_geonames.to_csv(
        QUALITY_DIR / "quarantine_geonames.csv",
        index=False,
    )

    # Save data-quality test results
    test_results = pd.DataFrame(
        usgs_tests + geonames_tests
    )

    test_results.to_csv(
        QUALITY_DIR / "test_results.csv",
        index=False,
    )

    summary = {
        "usgs": {
            "input": len(usgs),
            "valid": len(valid_usgs),
            "quarantined": len(quarantine_usgs),
        },
        "geonames": {
            "input": len(geonames),
            "valid": len(valid_geonames),
            "quarantined": len(quarantine_geonames),
        },
        "total_tests": len(test_results),
        "passed_tests": int(
            test_results["status"].eq("PASS").sum()
        ),
        "failed_tests": int(
            test_results["status"].eq("FAIL").sum()
        ),
    }

    (QUALITY_DIR / "quality_summary.json").write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    print("\n========== QUALITY SUMMARY ==========")
    print(json.dumps(summary, indent=4))
    print("\nData validation completed.")

    return valid_usgs, valid_geonames


if __name__ == "__main__":
    run_validation()
