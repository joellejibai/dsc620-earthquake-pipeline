
import json
import logging
import zipfile
from datetime import datetime, timezone

from src.config import (
    RAW_DIR,
    GEONAMES_BASE_URL,
    COUNTRIES,
    REQUEST_TIMEOUT,
)

from src.extract.usgs_extractor import create_session

logger = logging.getLogger(__name__)


def extract_geonames():
    """Download and preserve original GeoNames datasets."""

    output_dir = RAW_DIR / "geonames"
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest = []
    total_records = 0

    with create_session() as session:

        for country_code, country_name in COUNTRIES.items():

            url = f"{GEONAMES_BASE_URL}/{country_code}.zip"

            print(f"\nDownloading {country_name}...")

            response = session.get(
                url,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()

            # Preserve the original ZIP file
            file_path = output_dir / f"{country_code}.zip"
            temporary_path = output_dir / f"{country_code}.zip.tmp"

            temporary_path.write_bytes(response.content)

            # Validate the ZIP and count source records
            with zipfile.ZipFile(temporary_path) as archive:

                damaged_file = archive.testzip()

                if damaged_file is not None:
                    raise RuntimeError(
                        f"Corrupted ZIP member: {damaged_file}"
                    )

                with archive.open(f"{country_code}.txt") as source:
                    record_count = sum(1 for line in source)

            if record_count == 0:
                raise RuntimeError(
                    f"Empty GeoNames dataset: {country_name}"
                )

            temporary_path.replace(file_path)

            total_records += record_count

            # Record extraction metadata
            manifest.append({
                "source": "GeoNames",
                "country_code": country_code,
                "country_name": country_name,
                "url": response.url,
                "extracted_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "file": str(file_path.relative_to(RAW_DIR)),
                "record_count": record_count,
                "file_size_bytes": file_path.stat().st_size,
            })

            print(
                f"{country_name}: "
                f"{record_count:,} records downloaded"
            )

            logger.info(
                "GeoNames %s: records=%s",
                country_code,
                record_count,
            )

    # Save extraction manifest
    manifest_path = output_dir / "manifest.json"

    manifest_path.write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    print(f"\nTotal GeoNames records: {total_records:,}")
    print("GeoNames extraction completed successfully.")

    return manifest


if __name__ == "__main__":
    extract_geonames()
