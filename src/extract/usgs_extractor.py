
import json
import logging
from datetime import datetime, timedelta, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.config import (
    RAW_DIR,
    USGS_BASE_URL,
    START_DATE,
    END_DATE,
    MIN_LATITUDE,
    MAX_LATITUDE,
    MIN_LONGITUDE,
    MAX_LONGITUDE,
    MIN_MAGNITUDE,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
    USGS_PAGE_LIMIT,
)

logger = logging.getLogger(__name__)


def create_session():
    """Create an HTTP session with automatic retries."""

    session = requests.Session()

    retries = Retry(
        total=MAX_RETRIES,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=True,
    )

    session.mount(
        "https://",
        HTTPAdapter(max_retries=retries)
    )

    session.headers.update({
        "User-Agent": "DSC620-Earthquake-Pipeline/1.0"
    })

    return session


def extract_usgs():
    """Extract and verify all USGS earthquake records."""

    output_dir = RAW_DIR / "usgs"
    output_dir.mkdir(parents=True, exist_ok=True)

    session = create_session()
    manifest = []
    total_records = 0
    all_event_ids = set()

    start = datetime.fromisoformat(START_DATE)
    end = datetime.fromisoformat(END_DATE)

    for year in range(start.year, end.year + 1):

        period_start = max(start, datetime(year, 1, 1))

        period_end = min(
            end,
            datetime(year + 1, 1, 1)
            - timedelta(milliseconds=1)
        )

        params = {
            "starttime": period_start.isoformat(),
            "endtime": period_end.isoformat(),
            "minlatitude": MIN_LATITUDE,
            "maxlatitude": MAX_LATITUDE,
            "minlongitude": MIN_LONGITUDE,
            "maxlongitude": MAX_LONGITUDE,
            "minmagnitude": MIN_MAGNITUDE,
            "eventtype": "earthquake",
        }

        # Step 1: Obtain the expected number of events
        count_response = session.get(
            f"{USGS_BASE_URL}/count",
            params=params,
            timeout=REQUEST_TIMEOUT,
        )

        count_response.raise_for_status()
        expected_count = int(count_response.text.strip())

        count_path = output_dir / f"usgs_{year}_count.txt"
        count_path.write_bytes(count_response.content)

        print(f"\nYear {year}: {expected_count} expected events")

        received_count = 0
        offset = 1
        page = 1

        # Step 2: Retrieve every page
        while received_count < expected_count:

            query_params = {
                **params,
                "format": "geojson",
                "limit": min(USGS_PAGE_LIMIT, 1000),
                "offset": offset,
                "orderby": "time-asc",
            }

            response = session.get(
                f"{USGS_BASE_URL}/query",
                params=query_params,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()

            payload = response.json()
            features = payload["features"]
            page_count = len(features)

            if page_count == 0:
                raise RuntimeError(
                    f"Unexpected empty page for {year}"
                )

            # Preserve original response
            file_path = (
                output_dir /
                f"usgs_{year}_page_{page}.geojson"
            )

            file_path.write_bytes(response.content)

            # Verify event IDs are not duplicated
            for event in features:
                event_id = event["id"]

                if event_id in all_event_ids:
                    raise RuntimeError(
                        f"Duplicate event ID: {event_id}"
                    )

                all_event_ids.add(event_id)

            manifest.append({
                "source": "USGS",
                "year": year,
                "page": page,
                "url": response.url,
                "count_url": count_response.url,
                "extracted_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "file": str(file_path.relative_to(RAW_DIR)),
                "count_file": str(
                    count_path.relative_to(RAW_DIR)
                ),
                "record_count": page_count,
                "expected_year_count": expected_count,
            })

            received_count += page_count
            offset += page_count
            page += 1

        # Step 3: Verify extraction completeness
        if received_count != expected_count:
            raise RuntimeError(
                f"Count mismatch for {year}: "
                f"expected {expected_count}, "
                f"received {received_count}"
            )

        total_records += received_count

        print(
            f"Year {year}: {received_count} received "
            f"- completeness check PASSED"
        )

        logger.info(
            "USGS %s: expected=%s received=%s",
            year,
            expected_count,
            received_count,
        )

    # Step 4: Save extraction manifest
    manifest_path = output_dir / "manifest.json"

    manifest_path.write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    # Remove obsolete pages from earlier successful runs
    current_files = {
        RAW_DIR / item["file"] for item in manifest
    }

    for old_file in output_dir.glob("usgs_*_page_*.geojson"):
        if old_file not in current_files:
            old_file.unlink()

    session.close()

    print(f"\nTotal USGS earthquakes: {total_records}")
    print("USGS extraction completed successfully.")

    return manifest


if __name__ == "__main__":
    extract_usgs()
