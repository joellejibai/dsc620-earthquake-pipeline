
import json
import subprocess
import sys

from src.config import ROOT_DIR, DATABASE_PATH
from tests.verify_idempotency import snapshot_database


def run_pipeline():
    """Execute the pipeline using existing raw data."""

    subprocess.run(
        [
            sys.executable,
            "run_pipeline.py",
            "--skip-extract",
        ],
        cwd=ROOT_DIR,
        check=True,
    )


def verify_pipeline():
    """Verify reproducibility across two pipeline runs."""

    print("\n========== PIPELINE RUN 1 ==========", flush=True)

    run_pipeline()

    first_snapshot = snapshot_database()

    print("\n========== PIPELINE RUN 2 ==========", flush=True)

    run_pipeline()

    second_snapshot = snapshot_database()

    print("\n========== REPRODUCIBILITY RESULTS ==========")

    results = []

    for table in first_snapshot:

        first = first_snapshot[table]
        second = second_snapshot[table]

        identical = first == second

        result = {
            "table": table,
            "first_run": first,
            "second_run": second,
            "status": "PASS" if identical else "FAIL",
        }

        results.append(result)

        print(f"\nTable: {table}")
        print(f"Run 1 records: {first['row_count']:,}")
        print(f"Run 2 records: {second['row_count']:,}")
        print(f"Identical content: {identical}")
        print(f"Status: {result['status']}")

    all_passed = all(
        result["status"] == "PASS"
        for result in results
    )

    summary = {
        "verification": "Pipeline reproducibility",
        "input_mode": "Identical existing raw data",
        "pipeline_runs": 2,
        "tables_checked": len(results),
        "tables_passed": sum(
            result["status"] == "PASS"
            for result in results
        ),
        "reproducibility_passed": all_passed,
        "results": results,
    }

    output_path = (
        DATABASE_PATH.parent
        / "pipeline_reproducibility.json"
    )

    output_path.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    if not all_passed:
        raise RuntimeError(
            "Pipeline reproducibility verification failed."
        )

    print("\nAll warehouse tables are identical.")
    print("PIPELINE REPRODUCIBILITY: PASSED")

    return summary


if __name__ == "__main__":
    verify_pipeline()
