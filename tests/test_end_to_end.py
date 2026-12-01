
import json
import shutil
import sqlite3
import subprocess
import sys
import zipfile

from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


# ==========================================
# 1. Generate synthetic USGS raw data
# ==========================================

def create_usgs_fixture(raw_dir):

    usgs_dir = raw_dir / "usgs"
    usgs_dir.mkdir(parents=True)

    def make_event(event_id, lat, lon, magnitude):

        return {
            "type": "Feature",
            "id": event_id,
            "properties": {
                "time": 1672574400000,
                "updated": 1672578000000,
                "mag": magnitude,
                "magType": "mb",
                "place": "Synthetic test location",
                "type": "earthquake",
                "status": "reviewed",
                "tsunami": 0,
            },
            "geometry": {
                "type": "Point",
                "coordinates": [lon, lat, 10.0],
            },
        }

    features = [
        make_event("eq001", 34.0, 35.0, 4.5),
        make_event("eq002", 38.0, 37.0, 5.2),
        make_event("eq003", 32.0, 25.0, 4.8),
        make_event("eq004", 34.0, 35.0, 3.0),
    ]

    payload = {
        "type": "FeatureCollection",
        "metadata": {
            "count": len(features),
        },
        "features": features,
    }

    filename = "usgs_2023_page_1.geojson"

    (usgs_dir / filename).write_text(
        json.dumps(payload, indent=4),
        encoding="utf-8",
    )

    count_filename = "usgs_2023_count.txt"

    (usgs_dir / count_filename).write_text(
        str(len(features)),
        encoding="utf-8",
    )

    manifest = [{
        "source": "USGS",
        "year": 2023,
        "page": 1,
        "url": "synthetic-fixture",
        "count_url": "synthetic-fixture",
        "extracted_at": "2026-11-12T00:00:00Z",
        "file": f"usgs/{filename}",
        "count_file": f"usgs/{count_filename}",
        "record_count": len(features),
        "expected_year_count": len(features),
    }]

    (usgs_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    return manifest


# ==========================================
# 2. Generate synthetic GeoNames raw data
# ==========================================

def create_geonames_fixture(raw_dir):

    geonames_dir = raw_dir / "geonames"
    geonames_dir.mkdir(parents=True)

    countries = {
        "LB": ("Lebanon", 34.0, 35.0),
        "TR": ("Turkey", 38.0, 37.0),
        "CY": ("Cyprus", 35.0, 33.0),
        "GR": ("Greece", 38.0, 24.0),
        "SY": ("Syria", 35.0, 38.0),
    }

    manifest = []

    for i, (code, details) in enumerate(
        countries.items(), start=1
    ):

        country, latitude, longitude = details

        # GeoNames requires exactly 19 columns.
        rows = [[
            str(100 + i),
            f"Test Town {code}",
            f"Test Town {code}",
            "",
            str(latitude),
            str(longitude),
            "P",
            "PPL",
            code,
            "",
            "",
            "",
            "",
            "",
            "1000",
            "",
            "100",
            "Etc/UTC",
            "2026-11-12",
        ]]

        # Add a mountain to verify feature-class filtering.
        if code == "LB":

            mountain = rows[0].copy()

            mountain[0] = "999"
            mountain[1] = "Test Mountain"
            mountain[2] = "Test Mountain"
            mountain[6] = "T"
            mountain[7] = "MT"
            mountain[14] = "0"

            rows.append(mountain)

        content = "\n".join(
            "\t".join(row) for row in rows
        ) + "\n"

        zip_path = geonames_dir / f"{code}.zip"

        with zipfile.ZipFile(
            zip_path, "w", zipfile.ZIP_DEFLATED
        ) as archive:

            archive.writestr(
                f"{code}.txt",
                content,
            )

        manifest.append({
            "source": "GeoNames",
            "country_code": code,
            "country_name": country,
            "url": "synthetic-fixture",
            "extracted_at": "2026-11-12T00:00:00Z",
            "file": f"geonames/{code}.zip",
            "record_count": len(rows),
        })

    (geonames_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    return manifest


# ==========================================
# 3. Isolated project environment
# ==========================================

@pytest.fixture
def isolated_project(tmp_path):

    project = tmp_path / "mini_project"
    project.mkdir()

    # Copy production code, not actual project data.
    shutil.copytree(
        PROJECT_ROOT / "src",
        project / "src",
        ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc"
        ),
    )

    shutil.copy2(
        PROJECT_ROOT / "run_pipeline.py",
        project / "run_pipeline.py",
    )

    raw_dir = project / "data" / "raw"

    usgs_manifest = create_usgs_fixture(raw_dir)

    geonames_manifest = create_geonames_fixture(
        raw_dir
    )

    manifest = {
        "extracted_at": "2026-11-12T00:00:00Z",
        "sources": usgs_manifest + geonames_manifest,
    }

    (raw_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    return project


# ==========================================
# 4. Execute the actual pipeline command
# ==========================================

def execute_pipeline(project):

    result = subprocess.run(
        [
            sys.executable,
            "run_pipeline.py",
            "--skip-extract",
        ],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )

    assert result.returncode == 0, (
        result.stdout + "\n" + result.stderr
    )

    combined_output = (
        result.stdout + "\n" + result.stderr
    )

    assert (
        "Pipeline completed successfully"
        in combined_output
    )

    return combined_output


# ==========================================
# 5. Warehouse snapshot
# ==========================================

def warehouse_snapshot(db_path):

    tables = [
        "dim_date",
        "dim_place",
        "dim_magnitude_type",
        "fact_earthquake",
        "quarantine_usgs",
        "quarantine_geonames",
    ]

    connection = sqlite3.connect(db_path)

    try:

        return {
            table: sorted(
                connection.execute(
                    f"SELECT * FROM {table}"
                ).fetchall(),
                key=repr,
            )
            for table in tables
        }

    finally:

        connection.close()


# ==========================================
# 6. End-to-end integration test
# ==========================================

def test_small_end_to_end_pipeline(
    isolated_project
):

    project = isolated_project

    # First pipeline execution
    execute_pipeline(project)

    db_path = (
        project
        / "data"
        / "warehouse"
        / "earthquakes.db"
    )

    assert db_path.exists()

    connection = sqlite3.connect(db_path)

    try:

        def count(table):

            return connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

        # Record-count reconciliation
        assert count("fact_earthquake") == 3
        assert count("dim_place") == 5
        assert count("dim_magnitude_type") == 1

        assert count("quarantine_usgs") == 1
        assert count("quarantine_geonames") == 0

        # All valid earthquake IDs are preserved.
        event_ids = connection.execute("""
            SELECT event_id
            FROM fact_earthquake
            ORDER BY event_id
        """).fetchall()

        assert event_ids == [
            ("eq001",),
            ("eq002",),
            ("eq003",),
        ]

        # Verify proximity business rule.
        proximity = connection.execute("""
            SELECT event_id, within_100km
            FROM fact_earthquake
            ORDER BY event_id
        """).fetchall()

        assert proximity == [
            ("eq001", 1),
            ("eq002", 1),
            ("eq003", 0),
        ]

        # Unmatched earthquake remains in warehouse.
        unmatched = connection.execute("""
            SELECT place_key, nearest_distance_km
            FROM fact_earthquake
            WHERE event_id = 'eq003'
        """).fetchone()

        assert unmatched[0] is None
        assert unmatched[1] > 100

        # Referential integrity
        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        assert violations == []

        # No duplicate event IDs
        duplicates = connection.execute("""
            SELECT event_id
            FROM fact_earthquake
            GROUP BY event_id
            HAVING COUNT(*) > 1
        """).fetchall()

        assert duplicates == []

    finally:

        connection.close()

    # Verify profiling outputs.
    profiling_dir = project / "data" / "profiling"

    assert (
        profiling_dir / "usgs_profile.json"
    ).exists()

    assert (
        profiling_dir / "geonames_profile.json"
    ).exists()

    # Verify pipeline logging.
    log_path = (
        project / "data" / "logs" / "pipeline.log"
    )

    assert log_path.exists()

    assert "Pipeline completed successfully" in (
        log_path.read_text(encoding="utf-8")
    )

    # Second execution: verify idempotency.
    first_snapshot = warehouse_snapshot(db_path)

    execute_pipeline(project)

    second_snapshot = warehouse_snapshot(db_path)

    assert first_snapshot == second_snapshot

    print("\nSMALL END-TO-END PIPELINE: PASSED")
    print("Raw earthquakes: 4")
    print("Valid earthquakes: 3")
    print("Matched earthquakes: 2")
    print("Unmatched earthquakes: 1")
    print("Quarantined earthquakes: 1")
    print("Eligible populated places: 5")
    print("Foreign key violations: 0")
    print("Idempotency: PASSED")
