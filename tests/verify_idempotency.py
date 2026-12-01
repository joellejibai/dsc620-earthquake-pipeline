
import hashlib
import json
import sqlite3
import logging

from src.config import DATABASE_PATH
from src.load.loader import load_warehouse


TABLE_KEYS = {
    "dim_date": "date_key",
    "dim_place": "place_key",
    "dim_magnitude_type": "magnitude_type_key",
    "fact_earthquake": "event_id",
    "quarantine_usgs": "quarantine_id",
    "quarantine_geonames": "quarantine_id",
}


def snapshot_database():
    """Calculate record counts and content hashes."""

    connection = sqlite3.connect(DATABASE_PATH)

    snapshot = {}

    try:
        for table, primary_key in TABLE_KEYS.items():

            rows = connection.execute(
                f"SELECT * FROM {table} "
                f"ORDER BY {primary_key}"
            ).fetchall()

            serialized = json.dumps(
                rows,
                ensure_ascii=False,
                allow_nan=False,
            )

            checksum = hashlib.sha256(
                serialized.encode("utf-8")
            ).hexdigest()

            snapshot[table] = {
                "row_count": len(rows),
                "sha256": checksum,
            }

    finally:
        connection.close()

    return snapshot


def verify_idempotency():
    """Verify that repeated loads produce identical data."""

    print("\n========== FIRST LOAD ==========")

    load_warehouse()

    first_snapshot = snapshot_database()

    print("\n========== SECOND LOAD ==========")

    load_warehouse()

    second_snapshot = snapshot_database()

    print("\n========== IDEMPOTENCY RESULTS ==========")

    results = []

    for table in TABLE_KEYS:

        first = first_snapshot[table]
        second = second_snapshot[table]

        identical = first == second

        status = "PASS" if identical else "FAIL"

        results.append({
            "table": table,
            "first_run": first,
            "second_run": second,
            "status": status,
        })

        print(f"\nTable: {table}")
        print(f"First run: {first['row_count']:,}")
        print(f"Second run: {second['row_count']:,}")
        print(f"Content hash identical: {identical}")
        print(f"Status: {status}")

    all_passed = all(
        result["status"] == "PASS"
        for result in results
    )

    summary = {
        "tables_checked": len(results),
        "tables_passed": sum(
            result["status"] == "PASS"
            for result in results
        ),
        "idempotency_passed": all_passed,
        "results": results,
    }

    output_path = (
        DATABASE_PATH.parent
        / "idempotency_results.json"
    )

    output_path.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    if not all_passed:
        raise RuntimeError(
            "Idempotency verification failed."
        )

    print("\nAll six tables are identical across runs.")
    print("IDEMPOTENCY VERIFICATION: PASSED")

    return summary


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    verify_idempotency()
