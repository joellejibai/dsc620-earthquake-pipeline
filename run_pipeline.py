
import logging
import json
from datetime import datetime, timezone

from src.config import DATA_DIR, RAW_DIR
from src.extract.usgs_extractor import extract_usgs
from src.extract.geonames_extractor import extract_geonames


def setup_logging():
    log_dir = DATA_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(
                log_dir / "pipeline.log",
                encoding="utf-8"
            ),
            logging.StreamHandler()
        ]
    )


def main():
    setup_logging()
    logger = logging.getLogger(__name__)

    start_time = datetime.now(timezone.utc)

    logger.info("Pipeline started")

    try:
        # Phase 1: Extraction
        logger.info("Starting USGS extraction")
        usgs_manifest = extract_usgs()

        logger.info("Starting GeoNames extraction")
        geonames_manifest = extract_geonames()

        # Combine extraction manifests
        manifest = {
            "extracted_at": start_time.isoformat(),
            "sources": usgs_manifest + geonames_manifest
        }

        manifest_path = RAW_DIR / "manifest.json"

        manifest_path.write_text(
            json.dumps(manifest, indent=4),
            encoding="utf-8"
        )

        logger.info("Extraction phase completed successfully")

        end_time = datetime.now(timezone.utc)
        duration = (end_time - start_time).total_seconds()

        logger.info("Duration: %.2f seconds", duration)
        logger.info("Pipeline completed successfully")

    except Exception:
        logger.exception("Pipeline failed")
        raise


if __name__ == "__main__":
    main()
